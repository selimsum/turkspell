"""
tools/modal_step20_bilge_audit.py
=================================
Step 20 Phase 20A — Step 3:
Scores minimal-pair neutral Turkish carrier sentences for Qwen4-positive Step 20
candidates using BILGEM-AI/Bilge-9B-base on Modal L4.

Pure log-probability scoring ONLY (summed sequence token log-prob in bfloat16;
zero generation, zero chat/instruction prompting).

Saves raw_data/step20_bilge_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step20_bilge_audit.py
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

app = modal.App("turkspell-step20-bilge-audit")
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
    q = json.loads((root / "raw_data" / "step20_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((root / "raw_data" / "step20_qwen4_audit.json").read_text(encoding="utf-8"))

    words: set[str] = set()
    for rec in qwen["results"]:
        rid = rec.get("id", "")
        it = qmap.get(rid)
        if not it:
            continue
        verdict = rec.get("verdict", "")
        canon = (rec.get("canonical") or "").strip()
        tok = it["token"]
        ctx = it["context"]

        if it["track"] == "fw2_typos" and verdict == "valid_typo_rep" and canon:
            words.add(tok)
            words.add(canon)
            top5 = ctx.get("top5", [])
            if top5 and top5[0].get("s"):
                words.add(top5[0]["s"])
        elif it["track"] == "gen_stem_reps" and verdict == "safe_general_rep":
            for ex in ctx.get("examples", []):
                if "->" in ex:
                    a, b = ex.split("->", 1)
                    words.add(a.strip())
                    words.add(b.strip())
        elif it["track"] == "apostrophe_reps" and verdict == "safe_apostrophe_rep" and canon:
            words.add(tok)
            words.add(canon)
            top5 = ctx.get("top5", [])
            if top5:
                words.add(top5[0])
        elif it["track"] == "tdk_proper_precision" and verdict == "valid_tdk_derived_or_voicing_add":
            if ctx.get("kind") == "derived_missing_tdk":
                words.add(tok)
            else:
                for f in ctx.get("only_univ", [])[:2] + ctx.get("only_tdk", [])[:2]:
                    words.add(f)

    sentences = sorted({_carrier(w) for w in words if w})
    print(f"[*] Submitting {len(sentences):,} unique carrier sentences ({len(words):,} forms) to Bilge-9B-base on Modal L4...")
    res = score_sentences_l4.remote(sentences)
    out = root / "raw_data" / "step20_bilge_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
