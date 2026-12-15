"""
tools/modal_step9_bilge_morph.py
================================
Step 9 Phase 9A:
Scores all 117,587 unique minimal-pair diagnostic sentences from
raw_data/step9_morph_queue.json using BILGEM-AI/Bilge-9B-base on Modal L4.

Pure log-probability scoring ONLY (summed sequence token log-prob in bfloat16;
zero generation, zero chat/instruction prompting).

Saves raw_data/step9_bilge_scores.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step9_bilge_morph.py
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

app = modal.App("turkspell-step9-bilge-morph")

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
            if b_idx % 100 == 0 or b_idx == total_batches:
                elapsed = time.time() - t_score
                rate = processed / elapsed if elapsed > 0 else 0.0
                print(f"  [Batch {b_idx}/{total_batches}] {processed:,}/{n:,} ({rate:.1f} sent/s)", flush=True)

    score_time = time.time() - t_score
    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 1),
        "scores": scores_out,
    }


@app.local_entrypoint()
def main(batch_size: int = 128):
    queue_path = Path("raw_data/step9_morph_queue.json")
    out_path = Path("raw_data/step9_bilge_scores.json")

    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    unique_sentences = queue["unique_sentences"]
    existing_scores = {}
    prev_meta = {}
    if out_path.exists():
        prev = json.loads(out_path.read_text(encoding="utf-8"))
        existing_scores = prev.get("sentence_scores", {})
        prev_meta = prev.get("meta", {})

    missing = [s for s in unique_sentences if s not in existing_scores]
    print(f"Loaded {len(unique_sentences):,} unique sentences ({len(queue['items']):,} stems); cached={len(existing_scores):,}, missing={len(missing):,}.")

    t0 = time.time()
    if missing:
        res = score_sentences_l4.remote(missing, batch_size=batch_size)
        for s, sc in zip(missing, res["scores"]):
            existing_scores[s] = sc
        wall_s = round(time.time() - t0, 1)
        gpu = res["gpu"]
        model_id = res["model_id"]
        inc_score_s = res["score_time_s"]
        inc_load_s = res["load_time_s"]
    else:
        wall_s = 0.0
        gpu = prev_meta.get("gpu", "NVIDIA L4")
        model_id = prev_meta.get("model_id", MODEL_ID)
        inc_score_s = 0.0
        inc_load_s = 0.0

    # Filter saved map down to active queue sentences + keep full meta
    final_scores = {s: existing_scores[s] for s in unique_sentences if s in existing_scores}
    payload = {
        "meta": {
            "model_id": model_id,
            "gpu": gpu,
            "load_time_s": prev_meta.get("load_time_s", inc_load_s),
            "score_time_s": round(prev_meta.get("score_time_s", 0.0) + inc_score_s, 1),
            "wall_time_s": round(prev_meta.get("wall_time_s", 0.0) + wall_s, 1),
            "incremental_scored": len(missing),
            "incremental_load_time_s": inc_load_s,
            "incremental_score_time_s": inc_score_s,
            "incremental_wall_time_s": wall_s,
            "unique_sentences": len(final_scores),
            "batch_size": batch_size,
        },
        "sentence_scores": final_scores,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {out_path}: {len(final_scores):,} sentences (+{len(missing):,} incremental in {wall_s:.1f}s)")
