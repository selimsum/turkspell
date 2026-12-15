"""
tools/modal_step13_bilge_score.py
================================
Step 13 Phase 13A:
Scores 36,104 minimal-pair Turkish sentences across all 5,832 CompoundP3sg audit
stems using BILGEM-AI/Bilge-9B-base on Modal L4 (pure sequence log-probability
scoring ONLY in bfloat16; zero generation/chat).

Saves raw_data/step13_bilge_scores.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step13_bilge_score.py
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

app = modal.App("turkspell-step13-bilge-score")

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


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=1800,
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
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    model.eval()
    load_time = time.time() - t0
    print(f"  [{MODEL_ID}] Loaded in {load_time:.1f}s")

    n = len(sentences)
    order = sorted(range(n), key=lambda idx: len(sentences[idx]))
    scores_out = [0.0] * n
    total_batches = (n + batch_size - 1) // batch_size

    t_score = time.time()
    processed = 0
    with torch.no_grad():
        for b_idx, start in enumerate(range(0, n, batch_size), 1):
            idxs = order[start : start + batch_size]
            batch_texts = [sentences[i] for i in idxs]
            enc = tokenizer(
                batch_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=32,
            ).to(model.device)

            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :]
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].to(dtype=torch.float32)

            log_probs = F.log_softmax(shift_logits.float(), dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            seq_sums = (tok_lp * shift_mask).sum(dim=-1).cpu().tolist()

            for pos, orig_idx in enumerate(idxs):
                scores_out[orig_idx] = round(seq_sums[pos], 4)

            processed += len(idxs)
            if b_idx % 40 == 0 or b_idx == total_batches:
                elapsed = time.time() - t_score
                rate = processed / elapsed if elapsed > 0 else 0.0
                print(f"  [Batch {b_idx}/{total_batches}] {processed:,}/{n:,} ({rate:.1f} sent/s)", flush=True)

    score_time = time.time() - t_score
    return {
        "model": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 1),
        "total_sentences": n,
        "scores": scores_out,
    }


@app.local_entrypoint()
def main():
    root = Path(__file__).resolve().parent.parent
    q_path = root / "raw_data" / "step13_queue.json"
    out_path = root / "raw_data" / "step13_bilge_scores.json"

    data = json.loads(q_path.read_text(encoding="utf-8"))
    sentences = data["sentences"]
    items = data["items"]

    print(f"[*] Submitting {len(sentences):,} unique sentences ({len(items):,} stems) to {MODEL_ID} on Modal L4...")
    t_wall = time.time()
    res = score_sentences_l4.remote(sentences, batch_size=128)
    wall_s = round(time.time() - t_wall, 1)
    scores = res["scores"]

    per_word = {}
    for it in items:
        sids = it["sent_ids"]
        lp_pl_c = scores[sids["pl_c"]]
        lp_pl_b = scores[sids["pl_b"]]
        lp_loc_c = scores[sids["loc_c"]]
        lp_loc_b = scores[sids["loc_b"]]
        lp_p3_c = scores[sids["p3_c"]]
        lp_p3_b = scores[sids["p3_b"]]

        d_pl = round(lp_pl_c - lp_pl_b, 4)
        d_loc = round(lp_loc_c - lp_loc_b, 4)
        d_p3 = round(lp_p3_c - lp_p3_b, 4)
        mean_d = round((d_pl + d_loc + d_p3) / 3.0, 4)

        d_dev = None
        if sids.get("pl_c_dev") is not None and sids.get("pl_c_keep") is not None:
            d_dev = round(scores[sids["pl_c_dev"]] - scores[sids["pl_c_keep"]], 4)

        per_word[it["word"]] = {
            "d_pl": d_pl,
            "d_loc": d_loc,
            "d_p3": d_p3,
            "mean_c_delta": mean_d,
            "d_dev": d_dev,
            "lps": {
                "pl_c": lp_pl_c,
                "pl_b": lp_pl_b,
                "loc_c": lp_loc_c,
                "loc_b": lp_loc_b,
                "p3_c": lp_p3_c,
                "p3_b": lp_p3_b,
            },
        }

    # Estimated L4 cost ($0.80/hr = $0.0002222/s)
    est_cost = round((res["load_time_s"] + res["score_time_s"]) * (0.80 / 3600.0), 4)
    out = {
        "meta": {
            "model": res["model"],
            "gpu": res["gpu"],
            "load_time_s": res["load_time_s"],
            "score_time_s": res["score_time_s"],
            "wall_time_s": wall_s,
            "total_sentences": res["total_sentences"],
            "total_stems": len(per_word),
            "est_cost_usd": est_cost,
        },
        "scores_by_word": per_word,
    }
    out_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Saved {out_path} in {wall_s:.1f}s (GPU cost ~${est_cost:.4f})")
