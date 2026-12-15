"""
tools/modal_step14_bilge_score.py
================================
Step 14 Phase 14A:
Scores three clean candidate pools with BILGEM-AI/Bilge-9B-base on Modal L4
(pure bfloat16 sequence log-probability scoring ONLY; zero generation/chat):
  1. 2,774 lowercase obscure/archaic rank-stealer pairs (`rare` vs `top_neighbor`)
  2. Filtered Step 14 + reusable Step 8/11 Qwen4 REP pairs (guarded against
     proper-noun/acronym base-word corruption where Title/UPPER is valid in tr.dic)
  3. Safe generalized colloquial/phonetic/loanword REP examples

Saves raw_data/step14_bilge_scores.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step14_bilge_score.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

ROOT_DIR = Path(__file__).resolve().parent.parent
DICT_PATH = ROOT_DIR / "dist" / "turkspell-universal" / "tr"

app = modal.App("turkspell-step14-bilge-score")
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


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower() if s else ""


def tr_title(s: str) -> str:
    if not s:
        return ""
    first = "İ" if s[0] == "i" else ("I" if s[0] == "ı" else s[0].upper())
    return first + tr_lower(s[1:])


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper() if s else ""


def hunspell_accepted(words: list[str]) -> set[str]:
    sys.path.insert(0, str(ROOT_DIR / "build"))
    from build_common import find_hunspell

    hunspell_bin = find_hunspell() or "hunspell"
    uniq = sorted({w for w in words if w and "\n" not in w})
    acc: set[str] = set()
    for i in range(0, len(uniq), 40000):
        batch = uniq[i : i + 40000]
        p = subprocess.run(
            [hunspell_bin, "-d", str(DICT_PATH), "-i", "UTF-8", "-G"],
            input="\n".join(batch) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        )
        acc.update(ln for ln in p.stdout.splitlines() if ln)
    return acc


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
    sp_data = json.loads((ROOT_DIR / "raw_data/step14_spoiler_queue.json").read_text(encoding="utf-8"))
    stealers = sp_data["lowercase_stealers"]

    rep_pool = json.loads((ROOT_DIR / "raw_data/step14_rep_pool.json").read_text(encoding="utf-8"))
    raw_words = rep_pool["word_reps"]
    gen_reps = rep_pool["gen_reps"]

    # Guard against proper-noun / acronym corruption (e.g. tarık->tarak, rtük->örtük, izocam->izleyeceğim)
    case_variants = []
    for x in raw_words:
        w = x["word"]
        case_variants.append(tr_title(w))
        case_variants.append(tr_upper(w))
    acc_case = hunspell_accepted(case_variants)

    word_reps = []
    dropped_case_collision = 0
    for x in raw_words:
        w, c = x["word"], x["correction"]
        t_ok = tr_title(w) in acc_case
        u_ok = tr_upper(w) in acc_case
        if (t_ok or u_ok) and tr_lower(c) != w:
            dropped_case_collision += 1
            continue
        # Reject wrong case changes on Turkish words unless pure casing fix or genuine typo
        word_reps.append(x)
    # Prioritize all Step 14 items + top 2,000 reusable items = ~3,000 word REPs
    s14_only = [x for x in word_reps if x["source"] == "step14_qwen4"]
    reuse_only = [x for x in word_reps if x["source"] != "step14_qwen4"][:2000]
    word_reps = s14_only + reuse_only
    print(f"[*] Word REP filter: dropped {dropped_case_collision} case-colliding entities; kept {len(word_reps):,} ({len(s14_only)} step14 + {len(reuse_only)} reusable)")

    unique_sents: list[str] = []
    seen_s: set[str] = set()

    def _add(s: str) -> None:
        if s not in seen_s:
            seen_s.add(s)
            unique_sents.append(s)

    for it in stealers:
        for w in (it["rare"], it["top_neighbor"]):
            _add(f"Bu cümlede {w} kelimesi geçti.")
            _add(f"Bu durum {w} olarak bilinir.")

    for it in word_reps:
        _add(f"Bunu {it['word']} şeklinde yazdım.")
        _add(f"Bunu {it['correction']} şeklinde yazdım.")
        _add(f"Gerçekten {it['word']} gibiydi.")
        _add(f"Gerçekten {it['correction']} gibiydi.")

    for g in gen_reps:
        _add(f"Bu {g['example_bad']} çok önemli.")
        _add(f"Bu {g['example_good']} çok önemli.")

    print("=" * 84)
    print(f"TURKSPELL STEP 14A: BILGE-9B SCORING ({len(stealers):,} stealers, {len(word_reps):,} word REPs, {len(gen_reps):,} gen REPs -> {len(unique_sents):,} sents)")
    print("=" * 84)

    t_wall = time.time()
    res = score_sentences_l4.remote(unique_sents, batch_size=batch_size)
    wall_s = round(time.time() - t_wall, 1)
    # L4 pricing: ~$0.80/hr
    est_cost = round(wall_s * (0.80 / 3600.0), 4)

    smap = dict(zip(unique_sents, res["scores"]))

    spoiler_scores = []
    for it in stealers:
        rare = it["rare"]
        nbr = it["top_neighbor"]
        r_lp = 0.5 * (smap[f"Bu cümlede {rare} kelimesi geçti."] + smap[f"Bu durum {rare} olarak bilinir."])
        n_lp = 0.5 * (smap[f"Bu cümlede {nbr} kelimesi geçti."] + smap[f"Bu durum {nbr} olarak bilinir."])
        spoiler_scores.append({
            **it,
            "rare_lp": round(r_lp, 4),
            "neighbor_lp": round(n_lp, 4),
            "bilge_obscurity_gap": round(n_lp - r_lp, 4),
        })
    spoiler_scores.sort(key=lambda x: -x["bilge_obscurity_gap"])

    word_rep_scores = []
    for it in word_reps:
        w, c = it["word"], it["correction"]
        w_lp = 0.5 * (smap[f"Bunu {w} şeklinde yazdım."] + smap[f"Gerçekten {w} gibiydi."])
        c_lp = 0.5 * (smap[f"Bunu {c} şeklinde yazdım."] + smap[f"Gerçekten {c} gibiydi."])
        word_rep_scores.append({
            **it,
            "word_lp": round(w_lp, 4),
            "corr_lp": round(c_lp, 4),
            "bilge_delta": round(c_lp - w_lp, 4),
        })
    word_rep_scores.sort(key=lambda x: -x["bilge_delta"])

    gen_rep_scores = []
    for g in gen_reps:
        b_lp = smap[f"Bu {g['example_bad']} çok önemli."]
        g_lp = smap[f"Bu {g['example_good']} çok önemli."]
        gen_rep_scores.append({
            **g,
            "bilge_delta": round(g_lp - b_lp, 4),
        })
    gen_rep_scores.sort(key=lambda x: (-x["types_fixed"], -x["bilge_delta"]))

    out = {
        "model_id": MODEL_ID,
        "gpu": res["gpu"],
        "wall_time_s": wall_s,
        "load_time_s": res["load_time_s"],
        "score_time_s": res["score_time_s"],
        "est_cost_usd": est_cost,
        "unique_sentences": len(unique_sents),
        "dropped_case_collision": dropped_case_collision,
        "spoiler_scores": spoiler_scores,
        "word_rep_scores": word_rep_scores,
        "gen_rep_scores": gen_rep_scores,
    }
    out_path = ROOT_DIR / "raw_data/step14_bilge_scores.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.4f})")
