"""
tools/modal_step4_bilge_harmony.py
==================================
Step 4 Phase 4A:
Scores 12 minimal-pair Turkish suffix frames per item using BILGEM-AI/Bilge-9B-base
on Modal L4 for:
  1. All Qwen4 high-confidence `valid_acronym` candidates
  2. All Qwen4 high-confidence `proper_noun` candidates with `needs_bilge_harmony=True`

For each item W, scores:
  - 4 locative frames: "Bu durum {W}'da/de/ta/te geçerli."
  - 8 genitive frames: "Şimdi {W}'ın/in/un/ün/nın/nin/nun/nün etkisi büyük."

Saves exact scores and inferred Bilge harmony + reading (vowel/consonant final)
to raw_data/step4_bilge_harmony.json.

Usage:
  modal run tools/modal_step4_bilge_harmony.py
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

app = modal.App("turkspell-step4-bilge-harmony")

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

LOC_SUFS = ["da", "de", "ta", "te"]
GEN_CONS_SUFS = ["ın", "in", "un", "ün"]
GEN_VOW_SUFS = ["nın", "nin", "nun", "nün"]
ALL_GEN_SUFS = GEN_CONS_SUFS + GEN_VOW_SUFS

VOWEL_TO_HARMONY = {
    "ı": "back_unrounded",
    "i": "front_unrounded",
    "u": "back_rounded",
    "ü": "front_rounded",
}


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
            sum_scores.extend(seq_sums.cpu().tolist())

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
        "scores": [round(s, 4) for s in sum_scores],
    }


def _gen_suf_to_harmony(suf: str) -> str:
    # First vowel in suffix ('ın' -> 'ı', 'nın' -> 'ı')
    for ch in suf:
        if ch in VOWEL_TO_HARMONY:
            return VOWEL_TO_HARMONY[ch]
    return "front_unrounded"


@app.local_entrypoint()
def main(batch_size: int = 64):
    qwen_path = Path("raw_data/step4_qwen4_entities.json")
    out_path = Path("raw_data/step4_bilge_harmony.json")
    qwen = json.loads(qwen_path.read_text(encoding="utf-8"))

    acronyms = [
        r for r in qwen["abbrev_results"]
        if r.get("category") == "valid_acronym" and r.get("confidence") == "high"
    ]
    propers = [
        r for r in qwen["proper_results"]
        if r.get("category") == "proper_noun" and r.get("confidence") == "high" and r.get("needs_bilge_harmony")
    ][:1500]

    targets = []
    for r in acronyms:
        targets.append({"kind": "acronym", "token": r["abbrev"], "qwen_harmony": r.get("harmony")})
    for r in propers:
        targets.append({"kind": "proper", "token": r["entity"], "qwen_harmony": r.get("harmony")})

    sentences = []
    for t in targets:
        w = t["token"]
        for s in LOC_SUFS:
            sentences.append(f"Bu durum {w}'{s} geçerli.")
        for s in ALL_GEN_SUFS:
            sentences.append(f"Şimdi {w}'{s} etkisi büyük.")

    print("=" * 84)
    print(f"TURKSPELL STEP 4A: BILGE-9B-BASE HARMONY ({len(acronyms)} acronyms + {len(propers)} proper = {len(targets)} items, {len(sentences):,} sentences)")
    print("=" * 84)

    res = score_sentences_l4.remote(sentences, batch_size=batch_size)
    scores = res["scores"]
    assert len(scores) == len(sentences)

    items_out = []
    stride = len(LOC_SUFS) + len(ALL_GEN_SUFS)  # 12
    for idx, t in enumerate(targets):
        off = idx * stride
        loc_scores = dict(zip(LOC_SUFS, scores[off : off + 4]))
        gen_scores = dict(zip(ALL_GEN_SUFS, scores[off + 4 : off + 12]))

        loc_sorted = sorted(loc_scores.items(), key=lambda kv: -kv[1])
        gen_sorted = sorted(gen_scores.items(), key=lambda kv: -kv[1])
        best_loc, best_loc_val = loc_sorted[0]
        loc_margin = round(best_loc_val - loc_sorted[1][1], 4)

        best_gen, best_gen_val = gen_sorted[0]
        gen_margin = round(best_gen_val - gen_sorted[1][1], 4)
        ends_vowel_sound = best_gen.startswith("n")
        bilge_harmony = _gen_suf_to_harmony(best_gen)
        loc_front_back = "front" if best_loc in ("de", "te") else "back"
        gen_front_back = "front" if bilge_harmony.startswith("front") else "back"

        items_out.append({
            "kind": t["kind"],
            "token": t["token"],
            "qwen_harmony": t["qwen_harmony"],
            "bilge_harmony": bilge_harmony,
            "ends_vowel_sound": ends_vowel_sound,
            "best_gen": best_gen,
            "gen_margin": gen_margin,
            "best_loc": best_loc,
            "loc_margin": loc_margin,
            "loc_gen_fb_agree": loc_front_back == gen_front_back,
            "loc_scores": loc_scores,
            "gen_scores": gen_scores,
        })

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "model_id": res["model_id"],
                "gpu": res["gpu"],
                "load_time_s": res["load_time_s"],
                "score_time_s": res["score_time_s"],
                "total_items": len(items_out),
                "total_sentences": len(sentences),
                "items": items_out,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    agree_q = sum(1 for x in items_out if x["qwen_harmony"] == x["bilge_harmony"])
    print(f"\n[DONE] Saved {out_path} ({res['score_time_s']}s)")
    print(f"  Qwen4 == Bilge exact 4-way harmony: {agree_q}/{len(items_out)} ({agree_q/max(len(items_out),1)*100:.1f}%)")
    print("  Sample acronyms:")
    for x in items_out[:12]:
        print(f"    {x['token']:10s} Q={str(x['qwen_harmony']):15s} Bilge={x['bilge_harmony']:15s} gen={x['best_gen']:4s}({x['gen_margin']:+.2f}) loc={x['best_loc']:2s} vow={x['ends_vowel_sound']}")


if __name__ == "__main__":
    pass
