"""
tools/modal_step22_bilge_audit.py
=================================
Step 22 Phase 22A — Step 3:
Scores neutral Turkish minimal-pair carrier sentences for Qwen4-positive Step 22
candidates using BILGEM-AI/Bilge-9B-base on Modal L4.

Pure log-probability scoring ONLY (summed sequence token log-prob in bfloat16;
zero generation, zero chat/instruction prompting).

Saves raw_data/step22_bilge_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step22_bilge_audit.py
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

app = modal.App("turkspell-step22-bilge-audit")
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
VOICE_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}


def _carrier(word: str) -> str:
    return f"Bu metinde {word.replace('_', ' ')} geçmektedir."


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
                max_length=128,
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
    q = json.loads((root / "raw_data" / "step22_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((root / "raw_data" / "step22_qwen4_audit.json").read_text(encoding="utf-8"))

    words: set[str] = set()
    for rec in qwen["results"]:
        it = qmap.get(rec.get("id", ""))
        if not it:
            continue
        tr = it["track"]
        v = rec.get("verdict", "")
        canon = (rec.get("canonical") or "").strip()
        tok = it["token"]
        ctx = it["context"]

        if tr == "missing_proper_nouns" and v == "valid_proper_add" and canon:
            words.update([f"{canon}'a", f"{canon}'e", f"{canon}'da", f"{canon}'de"])
        elif tr == "titlecase_acronym_reps" and v == "safe_acronym_rep" and canon:
            words.update([tok, canon])
        elif tr == "missing_modern_sci_words" and v in ("valid_tdk_add", "valid_universal_modern_add"):
            w = canon or tok
            words.add(w)
            if w and w[-1] in VOICE_MAP:
                vw = w[:-1] + VOICE_MAP[w[-1]]
                words.update([f"{w}ı", f"{w}i", f"{vw}ı", f"{vw}i"])
            elif w and w.endswith("l"):
                words.update([f"{w}a", f"{w}e", f"{w}ı", f"{w}i"])
        elif tr == "tdk_dual_hatted_pairs" and v.startswith("illicit_unhatted"):
            words.update([tok, ctx["hatted"]])
        elif tr == "tdk_inflected_circumflex_leaks" and v.startswith("illicit_unhatted"):
            words.update([tok, ctx["hatted"]])
        elif tr == "archaic_hat_typos" and v == "safe_archaic_hat_rep" and canon:
            words.update([tok, canon])

    sentences = sorted({_carrier(w) for w in words if w})
    print(f"[*] Submitting {len(sentences):,} unique carrier sentences ({len(words):,} forms) to Bilge-9B-base on Modal L4...")
    res = score_sentences_l4.remote(sentences)
    out = root / "raw_data" / "step22_bilge_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
