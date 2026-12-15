"""
tools/modal_step12_bilge_score.py
===============================
Step 12 Phase 12A:
Scores surgical rare-spoiler NoSuggest candidates (1,036) and generalized REP
representative examples (800) with BILGEM-AI/Bilge-9B-base on Modal L4
(pure log-probability scoring ONLY in bfloat16; zero generation/chat).

Saves raw_data/step12_bilge_scores.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step12_bilge_score.py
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

app = modal.App("turkspell-step12-bilge-score")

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
            if b_idx % 20 == 0 or b_idx == total_batches:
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
    root = Path(__file__).resolve().parent.parent
    sp_data = json.loads((root / "raw_data/step12_spoiler_candidates.json").read_text(encoding="utf-8"))["items"]
    rep_json = json.loads((root / "raw_data/step12_rep_candidates.json").read_text(encoding="utf-8"))
    all_reps = rep_json["prefix"] + rep_json["suffix"] + rep_json["mid"]

    unique_sents: list[str] = []
    seen_s: set[str] = set()

    def _add(s: str) -> None:
        if s not in seen_s:
            seen_s.add(s)
            unique_sents.append(s)

    for it in sp_data:
        for w in (it["rare"], it["top_neighbor"]):
            _add(f"Bu cümlede {w} kelimesi geçti.")
            _add(f"Bu durum {w} olarak bilinir.")

    for r in all_reps:
        _add(f"Bu {r['example_correct']} çok önemli.")
        _add(f"Bu {r['example_ascii']} çok önemli.")

    print("=" * 84)
    print(f"TURKSPELL STEP 12A: BILGE-9B SCORING ({len(sp_data):,} spoilers + {len(all_reps):,} REPs = {len(unique_sents):,} unique sentences)")
    print("=" * 84)

    t_wall = time.time()
    res = score_sentences_l4.remote(unique_sents, batch_size=batch_size)
    wall_s = round(time.time() - t_wall, 1)
    est_cost = round(wall_s * (0.80 / 3600.0), 4)

    smap = dict(zip(unique_sents, res["scores"]))

    spoiler_scores = []
    for it in sp_data:
        r_w = it["rare"]
        c_w = it["top_neighbor"]
        lp1_r = smap[f"Bu cümlede {r_w} kelimesi geçti."]
        lp1_c = smap[f"Bu cümlede {c_w} kelimesi geçti."]
        lp2_r = smap[f"Bu durum {r_w} olarak bilinir."]
        lp2_c = smap[f"Bu durum {c_w} olarak bilinir."]
        gap = round(0.5 * ((lp1_c - lp1_r) + (lp2_c - lp2_r)), 4)
        spoiler_scores.append({
            **it,
            "bilge_obscurity_gap": gap,
            "gap_frame1": round(lp1_c - lp1_r, 4),
            "gap_frame2": round(lp2_c - lp2_r, 4),
        })
    spoiler_scores.sort(key=lambda x: -x["bilge_obscurity_gap"])

    rep_scores = []
    for r in all_reps:
        lp_ok = smap[f"Bu {r['example_correct']} çok önemli."]
        lp_asc = smap[f"Bu {r['example_ascii']} çok önemli."]
        rep_scores.append({
            **r,
            "lp_correct": lp_ok,
            "lp_ascii": lp_asc,
            "bilge_delta": round(lp_ok - lp_asc, 4),
        })

    out_path = root / "raw_data/step12_bilge_scores.json"
    out_path.write_text(
        json.dumps(
            {
                "model_id": res["model_id"],
                "gpu": res["gpu"],
                "wall_time_s": wall_s,
                "est_cost_usd": est_cost,
                "load_time_s": res["load_time_s"],
                "score_time_s": res["score_time_s"],
                "unique_sentences": len(unique_sents),
                "spoiler_scores": spoiler_scores,
                "rep_scores": rep_scores,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    rep_pos = sum(1 for r in rep_scores if r["bilge_delta"] > 0)
    gap_ge4 = sum(1 for s in spoiler_scores if s["bilge_obscurity_gap"] >= 4.0)
    print(f"\n[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.4f} L4)")
    print(f"  Spoilers with obscurity_gap >= 4.0: {gap_ge4} / {len(spoiler_scores)}")
    print(f"  REP representatives with delta > 0: {rep_pos} / {len(rep_scores)}")
    print("  Top 15 rarest spoilers by gap:", [(s["rare"], s["top_neighbor"], s["bilge_obscurity_gap"]) for s in spoiler_scores[:15]])
    print("  Bottom 10 spoilers by gap:", [(s["rare"], s["top_neighbor"], s["bilge_obscurity_gap"]) for s in spoiler_scores[-10:]])
