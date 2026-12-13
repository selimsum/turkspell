"""
tools/modal_step6_bilge_fuzz.py
================================
Step 6 Phase 6A:
Scores all unique suspect forms and same-stem/source controls from
raw_data/step6_fuzz_queue.json.gz using BILGEM-AI/Bilge-9B-base on Modal L4.

Computes both:
  - target_nll_sum / target_nll_mean: exact NLL of ` {w}` given `Metinde`
  - sent_nll_sum / sent_nll_mean: full sentence NLL of `Metinde {w} ifadesi geçiyor.`

Saves raw_data/step6_bilge_fuzz_scores.json.gz.
Usage:
  modal run tools/modal_step6_bilge_fuzz.py
"""

import gzip
import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step6-bilge-fuzz")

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
def score_words_l4(words: list[str], batch_size: int = 128) -> dict:
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(words):,} unique words...")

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

    prefix_ids = tokenizer("Metinde", add_special_tokens=True)["input_ids"]
    p_len = len(prefix_ids)

    # Sort indices by word length for minimal padding overhead
    order = sorted(range(len(words)), key=lambda idx: len(words[idx]))
    n_words = len(words)

    sent_nll_sum = [0.0] * n_words
    sent_nll_mean = [0.0] * n_words
    tgt_nll_sum = [0.0] * n_words
    tgt_nll_mean = [0.0] * n_words
    tgt_tok_len = [0] * n_words

    t_score = time.time()
    total_batches = (n_words + batch_size - 1) // batch_size

    with torch.no_grad():
        for b_idx, start in enumerate(range(0, n_words, batch_size), 1):
            idxs = order[start : start + batch_size]
            batch_words = [words[i] for i in idxs]
            batch_sents = [f"Metinde {w} ifadesi geçiyor." for w in batch_words]
            batch_pw = [f"Metinde {w}" for w in batch_words]

            pw_encs = tokenizer(batch_pw, add_special_tokens=True, padding=False)["input_ids"]
            enc = tokenizer(
                batch_sents,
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
            tok_nll = -log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)

            s_sums = (tok_nll * shift_mask).sum(dim=-1)
            s_lens = shift_mask.sum(dim=-1).clamp(min=1.0)
            s_means = s_sums / s_lens

            # Target-span NLL over [p_len - 1 : pw_len - 1]
            t_sums = []
            t_lens = []
            seq_len_shift = shift_labels.size(1)
            for row, pw_ids in enumerate(pw_encs):
                span_start = max(0, p_len - 1)
                span_end = min(seq_len_shift, max(span_start + 1, len(pw_ids) - 1))
                val = tok_nll[row, span_start:span_end].sum().item()
                tl = max(1, span_end - span_start)
                t_sums.append(val)
                t_lens.append(tl)

            s_sums_l = s_sums.cpu().tolist()
            s_means_l = s_means.cpu().tolist()
            for row, orig_idx in enumerate(idxs):
                sent_nll_sum[orig_idx] = round(s_sums_l[row], 4)
                sent_nll_mean[orig_idx] = round(s_means_l[row], 4)
                tgt_nll_sum[orig_idx] = round(t_sums[row], 4)
                tgt_nll_mean[orig_idx] = round(t_sums[row] / t_lens[row], 4)
                tgt_tok_len[orig_idx] = t_lens[row]

            if b_idx % 50 == 0 or b_idx == total_batches:
                elapsed = time.time() - t_score
                done = min(n_words, b_idx * batch_size)
                rate = done / elapsed if elapsed > 0 else 0.0
                print(f"  [Batch {b_idx}/{total_batches}] {done:,}/{n_words:,} ({rate:.1f} words/s)")

    score_time = time.time() - t_score
    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 1),
        "sent_nll_sum": sent_nll_sum,
        "sent_nll_mean": sent_nll_mean,
        "tgt_nll_sum": tgt_nll_sum,
        "tgt_nll_mean": tgt_nll_mean,
        "tgt_tok_len": tgt_tok_len,
    }


@app.local_entrypoint()
def main(batch_size: int = 128):
    q_path = Path("raw_data/step6_fuzz_queue.json.gz")
    out_path = Path("raw_data/step6_bilge_fuzz_scores.json.gz")

    with gzip.open(q_path, "rt", encoding="utf-8") as f:
        q = json.load(f)

    items = q["items"]
    words = sorted({it["form"] for it in items} | {it["control"] for it in items})
    print(f"Scoring {len(words):,} unique words from {len(items):,} fuzzer items on Modal L4 (batch_size={batch_size})...")

    res = score_words_l4.remote(words, batch_size=batch_size)
    scores_map = {}
    for i, w in enumerate(words):
        scores_map[w] = {
            "sent_nll_sum": res["sent_nll_sum"][i],
            "sent_nll_mean": res["sent_nll_mean"][i],
            "tgt_nll_sum": res["tgt_nll_sum"][i],
            "tgt_nll_mean": res["tgt_nll_mean"][i],
            "tgt_tok_len": res["tgt_tok_len"][i],
        }

    payload = {
        "meta": {
            "model_id": res["model_id"],
            "gpu": res["gpu"],
            "load_time_s": res["load_time_s"],
            "score_time_s": res["score_time_s"],
            "unique_words": len(words),
        },
        "scores": scores_map,
    }
    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    print(f"[DONE] Saved {out_path} ({len(words):,} words scored in {res['score_time_s']}s)")
