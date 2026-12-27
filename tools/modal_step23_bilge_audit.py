"""
tools/modal_step23_bilge_audit.py
=================================
Step 23 Phase 23A — Step 2 (Review-Only, Zero Benchmark Leakage):
Pure log-probability scoring with BILGEM-AI/Bilge-9B-base on Modal L4 (bfloat16;
zero generation, zero chat/instruction prompting):
  - Track 4 (2,500 proper nouns): 4-way Turkish harmony probe via genitive
    ('ın/'un/'in/'ün for consonant-final, 'nın/'nun/'nin/'nün for vowel-final),
    plus silent-e test (consonant-like vs vowel-like genitive) for e-final stems.
  - Track 2 (760 derived/root proper nouns): apostrophe minimal pair
    ({w}'da vs {w}da or {w}'de vs {w}de matching orthographic last vowel).

Saves raw_data/step23_bilge_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step23_bilge_audit.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step23-bilge-audit")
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
BACK_VOWELS = set("aıouâû")
HARD_CONS = set("çfhkpsştxÇFHKPSŞTX")

GEN_CONS = {"B": "'ın", "O": "'un", "F": "'in", "U": "'ün"}
GEN_VOWEL = {"B": "'nın", "O": "'nun", "F": "'nin", "U": "'nün"}


def _carrier(word: str) -> str:
    return f"Bu metinde {word} hakkında bilgi var."


def _loc_suffix(word: str) -> str:
    lv = "a"
    for ch in reversed(word):
        cl = ch.replace("İ", "i").replace("I", "ı").lower()
        if cl in "aeıioöuüâîû":
            lv = cl
            break
    back = lv in BACK_VOWELS
    hard = word[-1] in HARD_CONS
    if hard:
        return "ta" if back else "te"
    return "da" if back else "de"


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=2400,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def score_sentences_l4(sentences: list[str], batch_size: int = 128) -> dict:
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(sentences):,} unique sentences...")

    t0 = time.time()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        dtype=torch.bfloat16,
        device_map="auto",
    )
    model.eval()
    load_s = time.time() - t0
    print(f"  [{MODEL_ID}] Loaded in {load_s:.1f}s")

    t_sc = time.time()
    scores: dict[str, float] = {}
    with torch.no_grad():
        for i in range(0, len(sentences), batch_size):
            batch = sentences[i : i + batch_size]
            enc = tokenizer(
                batch,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=64,
            ).to(model.device)
            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :].float()
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].float()
            log_probs = F.log_softmax(shift_logits, dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            seq_lp = (tok_lp * shift_mask).sum(dim=-1)
            for s, lp in zip(batch, seq_lp.tolist()):
                scores[s] = round(lp, 4)

    score_s = time.time() - t_sc
    wall_s = time.time() - t0
    est_cost = wall_s * (0.80 / 3600.0)
    print(f"[+] Scored {len(scores):,}/{len(sentences):,} in {score_s:.1f}s (wall={wall_s:.1f}s, est_cost=${est_cost:.4f})")
    return {
        "meta": {
            "model": MODEL_ID,
            "gpu": "L4",
            "total_sentences": len(sentences),
            "scored": len(scores),
            "load_s": round(load_s, 1),
            "score_s": round(score_s, 1),
            "wall_s": round(wall_s, 1),
            "est_cost_usd": round(est_cost, 4),
        },
        "scores": scores,
    }


@app.local_entrypoint()
def main() -> None:
    root = Path(__file__).resolve().parent.parent
    q = json.loads((root / "raw_data" / "step23_queue.json").read_text(encoding="utf-8"))

    words: set[str] = set()
    # Track 4: 4-way harmony probe via genitive + silent-e probe (consonant-like vs vowel-like)
    for it in q["track4_harmony_audit"]:
        w = it["token"]
        if it["is_silent_e_cand"]:
            for h in ("B", "O", "F", "U"):
                words.add(w + GEN_CONS[h])
                words.add(w + GEN_VOWEL[h])
        elif it["is_vowel_final"]:
            for h in ("B", "O", "F", "U"):
                words.add(w + GEN_VOWEL[h])
        else:
            for h in ("B", "O", "F", "U"):
                words.add(w + GEN_CONS[h])

    # Track 2: apostrophe vs no-apostrophe minimal pair
    for it in q["track2_derived_proper"]:
        w = it["token"]
        suf = _loc_suffix(w)
        words.add(f"{w}'{suf}")
        words.add(f"{w}{suf}")

    sentences = sorted({_carrier(w) for w in words})
    print(f"[*] Submitting {len(sentences):,} unique carrier sentences to Bilge-9B-base on Modal L4...")
    res = score_sentences_l4.remote(sentences)

    # Derive compact per-item metrics right here for downstream Qwen4 & analysis
    sc = res["scores"]
    track4_metrics = {}
    for it in q["track4_harmony_audit"]:
        w = it["token"]
        if it["is_silent_e_cand"]:
            c_scores = {h: sc.get(_carrier(w + GEN_CONS[h]), -999.0) for h in ("B", "O", "F", "U")}
            v_scores = {h: sc.get(_carrier(w + GEN_VOWEL[h]), -999.0) for h in ("B", "O", "F", "U")}
            best_c_h, best_c_v = max(c_scores.items(), key=lambda x: x[1])
            best_v_h, best_v_v = max(v_scores.items(), key=lambda x: x[1])
            use_scores = c_scores if best_c_v >= best_v_v else v_scores
            ranked = sorted(use_scores.items(), key=lambda x: -x[1])
            track4_metrics[w] = {
                "best_harmony": ranked[0][0],
                "margin": round(ranked[0][1] - ranked[1][1], 4),
                "mode": "silent_e_cons" if best_c_v >= best_v_v else "pronounced_vowel",
                "silent_e_delta": round(best_c_v - best_v_v, 4),
                "scores_cons": c_scores,
                "scores_vowel": v_scores,
            }
        else:
            tbl = GEN_VOWEL if it["is_vowel_final"] else GEN_CONS
            h_scores = {h: sc.get(_carrier(w + tbl[h]), -999.0) for h in ("B", "O", "F", "U")}
            ranked = sorted(h_scores.items(), key=lambda x: -x[1])
            track4_metrics[w] = {
                "best_harmony": ranked[0][0],
                "margin": round(ranked[0][1] - ranked[1][1], 4),
                "mode": "vowel" if it["is_vowel_final"] else "cons",
                "silent_e_delta": None,
                "scores": h_scores,
            }

    track2_metrics = {}
    for it in q["track2_derived_proper"]:
        w = it["token"]
        suf = _loc_suffix(w)
        lp_apos = sc.get(_carrier(f"{w}'{suf}"), -999.0)
        lp_plain = sc.get(_carrier(f"{w}{suf}"), -999.0)
        track2_metrics[w] = {
            "suffix": suf,
            "lp_apos": lp_apos,
            "lp_plain": lp_plain,
            "apos_delta": round(lp_apos - lp_plain, 4),
        }

    out = root / "raw_data" / "step23_bilge_audit.json"
    out.write_text(
        json.dumps(
            {
                "meta": res["meta"],
                "track4_metrics": track4_metrics,
                "track2_metrics": track2_metrics,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[+] Saved {out} | meta={res['meta']}")
    # Quick summary of Track 4 mismatches vs current harmony
    mm = sum(
        1 for it in q["track4_harmony_audit"]
        if track4_metrics[it["token"]]["best_harmony"] != it["current_harmony"]
        and track4_metrics[it["token"]]["margin"] >= 1.0
    )
    mm_ov = sum(
        1 for it in q["track4_harmony_audit"]
        if it["existing_override"] and track4_metrics[it["token"]]["best_harmony"] != it["existing_override"]
    )
    print(f"[+] Track 4 Bilge mismatches (margin>=1.0): {mm} | existing override disagrees: {mm_ov}")
