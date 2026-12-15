"""
tools/modal_step8_qwen4_reps.py
===============================
Step 8 Phase 8A:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 (64 GiB RAM) over the 30,000-word
Step 8 queue (raw_data/step8_typo_queue.json) to adjudicate multi-diacritic
ASCII drops, joined compounds, and general high-freq Turkish typos.

Saves checkpointed results to raw_data/step8_qwen4_reps.json.
Usage:
  modal run tools/modal_step8_qwen4_reps.py
"""

import json
import re
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step8-qwen4-reps")

cache_volume = modal.Volume.from_name("turkspell-cache", create_if_missing=True)

qwen4_image = (
    modal.Image.from_registry("vllm/vllm-openai:qwen4")
    .entrypoint([])
    .run_commands(
        "PY=$(command -v python3 || ls /opt/venv/bin/python3 /usr/bin/python3* 2>/dev/null | head -n 1) && "
        "ln -sf \"$PY\" /usr/local/bin/python && "
        "ln -sf \"$PY\" /usr/bin/python && "
        "python -c 'import sys, vllm; print(sys.executable, sys.version, vllm.__version__)'"
    )
    .env({
        "HF_HOME": "/cache/huggingface",
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
)

MODEL_ID = "Qwen/Qwen4-35B-A3B-FP8"

SYSTEM_PROMPT = """You are an expert Turkish lexicographer following strict TDK (Türk Dil Kurumu) orthography.
For each input JSON item (`word`, `bucket`, optional `hint`), output a JSON array of objects with exact fields:
- "word": exact input word
- "category": one of:
  * "typo_single_word": genuine spelling/keyboard/transposition/ASCII-diacritic/circumflex/colloquial typo whose TDK correction is a SINGLE valid Turkish word (e.g., "calismalarindan" -> "çalışmalarından", "degistirmek" -> "değiştirmek", "orjinal" -> "orijinal", "yanlız" -> "yalnız", "gelecem" -> "geleceğim").
  * "typo_compound_split": joined compound, auxiliary verb, or clitic written together AGAINST TDK rules whose TDK correction is SPACE-SEPARATED words (e.g., "sözkonusu" -> "söz konusu", "haftaiçi" -> "hafta içi", "yüzyüze" -> "yüz yüze", "hoşgeldin" -> "hoş geldin", "farkettim" -> "fark ettim", "herşey" -> "her şey", "birşey" -> "bir şey", "bencede" -> "bence de", "varmı" -> "var mı").
  * "valid_or_entity": valid Turkish word, neologism, proper name, or brand where NO spelling correction applies ("correction": null).
  * "foreign_spam_or_slang": English/foreign word, gambling/casino/adult spam, URL fragment, or unintelligible gibberish ("correction": null).
- "correction": exact TDK-correct Turkish string (space-separated for `typo_compound_split`), or null for `valid_or_entity` / `foreign_spam_or_slang`.
- "confidence": "high", "medium", or "low".

CRITICAL RULES:
- `hint` is only a heuristic guess: NEVER accept a wrong `hint` (e.g., if a word is a genuine single Turkish word or proper noun/brand, mark `valid_or_entity`; if a word splits differently, give the true TDK split; if an ASCII word is actually English like "mental", "service", "system", check carefully — do NOT corrupt English words into weird Turkish).
- Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"word": "calismalarindan", "bucket": "multi_diacritic", "hint": "çalışmalarından"},
    {"word": "sözkonusu", "bucket": "joined_compound", "hint": "söz konusu"},
    {"word": "haftaiçi", "bucket": "joined_compound", "hint": "hafta içi"},
    {"word": "farketmek", "bucket": "joined_compound", "hint": "fark etmek"},
    {"word": "orjinal", "bucket": "general_typo", "hint": None},
    {"word": "gelecem", "bucket": "general_typo", "hint": None},
    {"word": "akdeniz", "bucket": "general_typo", "hint": None},
    {"word": "cryptocurrency", "bucket": "general_typo", "hint": None},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "calismalarindan", "category": "typo_single_word", "correction": "çalışmalarından", "confidence": "high"},
    {"word": "sözkonusu", "category": "typo_compound_split", "correction": "söz konusu", "confidence": "high"},
    {"word": "haftaiçi", "category": "typo_compound_split", "correction": "hafta içi", "confidence": "high"},
    {"word": "farketmek", "category": "typo_compound_split", "correction": "fark etmek", "confidence": "high"},
    {"word": "orjinal", "category": "typo_single_word", "correction": "orijinal", "confidence": "high"},
    {"word": "gelecem", "category": "typo_single_word", "correction": "geleceğim", "confidence": "high"},
    {"word": "akdeniz", "category": "valid_or_entity", "correction": None, "confidence": "high"},
    {"word": "cryptocurrency", "category": "foreign_spam_or_slang", "correction": None, "confidence": "high"},
], ensure_ascii=False)


def extract_json_array(text: str):
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"```(?:json)?\s*", "", text).strip()
    start = text.find("[")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "[":
            depth += 1
        elif text[i] == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    return None
    return None


@app.function(
    image=qwen4_image,
    gpu="H100",
    cpu=4.0,
    memory=65536,
    timeout=3600,
    volumes={"/cache": cache_volume},
)
def adjudicate_chunk(items: list[dict], batch_size: int = 40) -> dict:
    import torch
    from vllm import LLM, SamplingParams

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(items):,} words...")

    t0 = time.time()
    llm_kwargs = {
        "model": MODEL_ID,
        "max_model_len": 8192,
        "gpu_memory_utilization": 0.90,
        "trust_remote_code": True,
        "language_model_only": True,
        "enable_prefix_caching": True,
        "enforce_eager": False,
    }
    try:
        llm = LLM(**llm_kwargs)
    except Exception as exc:
        print(f"  [WARN] CUDA graph init failed ({exc}); retrying enforce_eager=True...")
        llm_kwargs["enforce_eager"] = True
        llm = LLM(**llm_kwargs)
    load_time = time.time() - t0
    print(f"  [{MODEL_ID}] Loaded in {load_time:.1f}s")

    sampling_params = SamplingParams(temperature=0.0, max_tokens=3072)

    def _run_chat(conversations):
        try:
            return llm.chat(
                messages=conversations,
                sampling_params=sampling_params,
                chat_template_kwargs={"enable_thinking": False},
            )
        except TypeError:
            return llm.chat(messages=conversations, sampling_params=sampling_params)

    def _mk_payload(b):
        return [
            {"word": it["word"], "bucket": it["bucket"], "hint": it.get("hint")}
            for it in b
        ]

    batches = [items[i : i + batch_size] for i in range(0, len(items), batch_size)]
    convs = [
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": json.dumps(_mk_payload(b), ensure_ascii=False)},
        ]
        for b in batches
    ]

    t_gen = time.time()
    outs = _run_chat(convs)
    results = {}
    failed_batches = []
    for b, out in zip(batches, outs):
        parsed = extract_json_array(out.outputs[0].text)
        if parsed and isinstance(parsed, list):
            got = set()
            for obj in parsed:
                if isinstance(obj, dict) and obj.get("word"):
                    results[obj["word"]] = obj
                    got.add(obj["word"])
            missing = [it for it in b if it["word"] not in got]
            if missing:
                failed_batches.append(missing)
        else:
            failed_batches.append(b)

    retry_failures = 0
    if failed_batches:
        retry_items = [it for fb in failed_batches for it in fb]
        print(f"  [*] Retrying {len(retry_items)} items from {len(failed_batches)} partial/failed batches (sub-batch=10)...")
        r_batches = [retry_items[i : i + 10] for i in range(0, len(retry_items), 10)]
        r_convs = [
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": FEW_SHOT_USER},
                {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
                {"role": "user", "content": json.dumps(_mk_payload(rb), ensure_ascii=False)},
            ]
            for rb in r_batches
        ]
        r_outs = _run_chat(r_convs)
        for rb, out in zip(r_batches, r_outs):
            parsed = extract_json_array(out.outputs[0].text)
            if parsed and isinstance(parsed, list):
                for obj in parsed:
                    if isinstance(obj, dict) and obj.get("word"):
                        results[obj["word"]] = obj
            else:
                retry_failures += 1

    gen_time = time.time() - t_gen
    ordered = [results[it["word"]] for it in items if it["word"] in results]
    wps = round(len(items) / gen_time, 1) if gen_time > 0 else 0.0
    print(
        f"[OK] Chunk complete: {len(ordered):,}/{len(items):,} in {gen_time:.1f}s "
        f"({wps} words/s, init_partial={len(failed_batches)}, retry_fail={retry_failures})"
    )
    return {
        "model_id": MODEL_ID,
        "load_time_s": round(load_time, 1),
        "gen_time_s": round(gen_time, 1),
        "words_per_sec": wps,
        "init_partial": len(failed_batches),
        "retry_failures": retry_failures,
        "results": ordered,
    }


@app.local_entrypoint()
def main(chunk_size: int = 15000, batch_size: int = 40, max_items: int = 30000):
    queue_path = Path("raw_data/step8_typo_queue.json")
    out_path = Path("raw_data/step8_qwen4_reps.json")
    queue_items = json.loads(queue_path.read_text(encoding="utf-8"))["items"][:max_items]

    existing = {}
    chunk_stats = []
    if out_path.exists():
        try:
            prev = json.loads(out_path.read_text(encoding="utf-8"))
            for r in prev.get("results", []):
                if isinstance(r, dict) and r.get("word"):
                    existing[r["word"]] = r
            chunk_stats = prev.get("chunk_stats", [])
            print(f"[*] Resuming from {len(existing):,} already adjudicated items.")
        except Exception:
            pass

    remaining = [it for it in queue_items if it["word"] not in existing]
    print("=" * 84)
    print(f"TURKSPELL STEP 8A: QWEN4 ROUND-2 REP ADJUDICATION ({len(remaining):,} remaining / {len(queue_items):,} total)")
    print("=" * 84)

    for start in range(0, len(remaining), chunk_size):
        chunk = remaining[start : start + chunk_size]
        chunk_num = start // chunk_size + 1
        print(f"\n>>> Submitting Chunk {chunk_num} ({len(chunk):,} words)...")
        res = adjudicate_chunk.remote(chunk, batch_size=batch_size)
        for obj in res["results"]:
            existing[obj["word"]] = obj
        chunk_stats.append({k: v for k, v in res.items() if k != "results"})

        ordered = [existing[it["word"]] for it in queue_items if it["word"] in existing]
        out_path.write_text(
            json.dumps(
                {
                    "model_id": MODEL_ID,
                    "total_adjudicated": len(ordered),
                    "chunk_stats": chunk_stats,
                    "results": ordered,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"  [CHECKPOINT] Saved {len(ordered):,} items to {out_path}")

    print("\n[DONE] Step 8A Qwen4 adjudication complete.")
