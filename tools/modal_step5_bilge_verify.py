"""
tools/modal_step5_bilge_verify.py
=================================
Step 5 Phase 5A:
Scores plausibility + Voicing + InverseHarmony + CompoundP3sg minimal pairs
across all unique high-confidence `valid_turkish_lemma` candidates from
raw_data/step5_qwen4_lexicon.json using BILGEM-AI/Bilge-9B-base on Modal L4.

Saves exact sequence log-probs and inferred morphological attributes to
raw_data/step5_bilge_verified.json.

Usage:
  modal run tools/modal_step5_bilge_verify.py
"""

import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step5-bilge-verify")

cache_volume = modal.Volume.from_name("turkspell-cache", create_if_missing=True)

bilge_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "torch",
        "transformers>=5",
        "accelerate",
        "huggingface-hub>=0.30.0",
    )
    .env({
        "HF_HOME": "/cache/huggingface",
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
)

MODEL_ID = "BILGEM-AI/Bilge-9B-base"
VOWELS = "aeıioöuüâîû"
VOICING_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ", "g": "ğ"}


def last_vowel(s: str) -> str:
    for ch in reversed(s):
        if ch in VOWELS:
            return ch
    return "e"


def harmony_vowels(lv: str) -> tuple[str, str]:
    """Return (back_narrow, front_narrow) accusative vowel."""
    if lv in "aıâ":
        return "ı", "i"
    if lv in "ouû":
        return "u", "ü"
    if lv in "eiî":
        return "ı", "i"
    return "u", "ü"


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=1800,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def score_sentences_l4(sentences: list[str], batch_size: int = 64) -> dict:
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(sentences):,} sentences...")

    t0 = time.time()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    model.eval()
    load_time = time.time() - t0
    print(f"  [{MODEL_ID}] Loaded in {load_time:.1f}s")

    sum_scores = []
    mean_scores = []
    t_score = time.time()
    total_batches = (len(sentences) + batch_size - 1) // batch_size

    with torch.no_grad():
        for b_idx, i in enumerate(range(0, len(sentences), batch_size), 1):
            batch_texts = sentences[i : i + batch_size]
            enc = tokenizer(
                batch_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=48,
            ).to(model.device)

            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :]
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].to(dtype=torch.float32)

            log_probs = F.log_softmax(shift_logits.float(), dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            seq_sums = (tok_lp * shift_mask).sum(dim=-1)
            tok_lens = shift_mask.sum(dim=-1).clamp(min=1.0)
            seq_means = seq_sums / tok_lens

            sum_scores.extend(seq_sums.cpu().tolist())
            mean_scores.extend(seq_means.cpu().tolist())

            if b_idx % 50 == 0 or b_idx == total_batches:
                elapsed = time.time() - t_score
                rate = len(sum_scores) / elapsed if elapsed > 0 else 0
                print(f"  [Batch {b_idx}/{total_batches}] {len(sum_scores):,}/{len(sentences):,} ({rate:.1f} sent/s)")

    score_time = time.time() - t_score
    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 1),
        "sum_scores": [round(s, 4) for s in sum_scores],
        "mean_scores": [round(s, 4) for s in mean_scores],
    }


@app.local_entrypoint()
def main(batch_size: int = 64):
    qwen_path = Path("raw_data/step5_qwen4_lexicon.json")
    out_path = Path("raw_data/step5_bilge_verified.json")

    qwen = json.loads(qwen_path.read_text(encoding="utf-8"))["results"]
    lemmas = {}
    for r in qwen:
        if r.get("category") != "valid_turkish_lemma" or r.get("confidence") != "high":
            continue
        lem = (r.get("lemma") or "").strip().lower()
        pos = r.get("pos") or "Noun"
        if not lem or not lem.isalpha() or len(lem) < 3 or pos not in ("Noun", "Adjective", "Verb", "Adverb"):
            continue
        if lem not in lemmas:
            lemmas[lem] = {"lemma": lem, "pos": pos}

    cand_list = sorted(lemmas.values(), key=lambda x: x["lemma"])
    sentences = []
    index_map = []  # (lemma, kind, opt_a, opt_b, sent_idx)

    for item in cand_list:
        lem = item["lemma"]
        pos = item["pos"]

        # 1. Plausibility frame
        p_idx = len(sentences)
        sentences.append(f"Türkçede {lem} oldukça yaygın kullanılır.")
        index_map.append((lem, "plausibility", p_idx))

        if pos == "Verb":
            continue

        lv = last_vowel(lem)
        is_back = lv in "aıouâû"
        back_v, front_v = harmony_vowels(lv)
        nat_v = back_v if is_back else front_v

        # 2. Voicing pair
        if lem[-1] in VOICING_MAP:
            v_stem = lem[:-1] + VOICING_MAP[lem[-1]]
            fa = f"{v_stem}{nat_v}"
            fb = f"{lem}{nat_v}"
            idx_a = len(sentences)
            sentences.append(f"Bu {fa} dikkatle inceledik.")
            idx_b = len(sentences)
            sentences.append(f"Bu {fb} dikkatle inceledik.")
            index_map.append((lem, "voicing", (fa, fb, idx_a, idx_b)))

        # 3. InverseHarmony pair (back last vowel ending in l/r/t/k/d/n)
        if is_back and lem[-1] in "lrtkdn":
            fa = f"{lem}{front_v}"
            fb = f"{lem}{back_v}"
            idx_a = len(sentences)
            sentences.append(f"Yeni {fa} bugün gördük.")
            idx_b = len(sentences)
            sentences.append(f"Yeni {fb} bugün gördük.")
            index_map.append((lem, "inverse_harmony", (fa, fb, idx_a, idx_b)))

        # 4. CompoundP3sg pair
        if lem[-1] in "ıiuü" and len(lem) >= 5:
            da_v = "da" if is_back else "de"
            fa = f"{lem}n{da_v}"
            fb = f"{lem}{da_v}"
            idx_a = len(sentences)
            sentences.append(f"Bu {fa} önemli bir detay var.")
            idx_b = len(sentences)
            sentences.append(f"Bu {fb} önemli bir detay var.")
            index_map.append((lem, "compound_p3sg", (fa, fb, idx_a, idx_b)))

    print("=" * 84)
    print(f"TURKSPELL STEP 5A: BILGE-9B-BASE VERIFY ({len(cand_list):,} lemmas, {len(sentences):,} sentences)")
    print("=" * 84)

    res = score_sentences_l4.remote(sentences, batch_size=batch_size)
    sums = res["sum_scores"]
    means = res["mean_scores"]

    by_lemma = {item["lemma"]: {"lemma": item["lemma"], "pos": item["pos"]} for item in cand_list}
    for lem, kind, meta in index_map:
        rec = by_lemma[lem]
        if kind == "plausibility":
            rec["plausibility_sum"] = sums[meta]
            rec["plausibility_mean"] = means[meta]
        else:
            fa, fb, ia, ib = meta
            sa, sb = sums[ia], sums[ib]
            rec[kind] = {
                "form_A": fa,
                "form_B": fb,
                "score_A": sa,
                "score_B": sb,
                "delta_A_minus_B": round(sa - sb, 4),
            }

    out_path.write_text(
        json.dumps(
            {
                "model_id": res["model_id"],
                "gpu": res["gpu"],
                "load_time_s": res["load_time_s"],
                "score_time_s": res["score_time_s"],
                "total_lemmas": len(by_lemma),
                "total_sentences": len(sentences),
                "lemmas": by_lemma,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"[DONE] Saved {out_path} ({len(by_lemma):,} lemmas verified in {res['score_time_s']}s)")


if __name__ == "__main__":
    pass
