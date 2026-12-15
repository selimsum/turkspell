"""
tools/modal_step14_qwen4_typos.py
================================
Step 14 Phase 14A:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over the 8,844-item Step 14 queue
(raw_data/step14_typo_queue.json) to adjudicate:
  - colloquial_spoken contractions (-cam/-cem/-yom/-yon/-yoz/biş/nap/nol/diil...)
  - loanword_phonetic modern/loanword spelling errors (eşortman, kıravat, profosyonel...)
  - general_high_freq unjudged FineWeb-2 OOV tokens (freq >= 40)

Saves raw_data/step14_qwen4_typos.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step14_qwen4_typos.py
"""
from __future__ import annotations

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

app = modal.App("turkspell-step14-qwen4-typos")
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
  * "typo_single_word": genuine spelling, keyboard, phonetic loanword, circumflex, or colloquial spoken contraction whose strict TDK correction is a SINGLE valid Turkish word (e.g., "yapıcam" -> "yapacağım", "edebilcem" -> "edebileceğim", "gidiyom" -> "gidiyorum", "yapıyoz" -> "yapıyoruz", "eşortman" -> "eşofman", "profosyonel" -> "profesyonel", "komunikasyon" -> "komünikasyon", "ekzersiz" -> "egzersiz", "kıravat" -> "kravat", "orjinal" -> "orijinal", "yanlız" -> "yalnız", "herkez" -> "herkes", "diil" -> "değil", "studyo" -> "stüdyo").
  * "typo_compound_split": joined spoken contraction, auxiliary verb, or clitic written together AGAINST TDK rules whose strict TDK correction is SPACE-SEPARATED words (e.g., "noldu" -> "ne oldu", "napıyorsun" -> "ne yapıyorsun", "bişey" -> "bir şey", "birşey" -> "bir şey", "herşey" -> "her şey", "kısmende" -> "kısmen de", "varmı" -> "var mı").
  * "valid_or_entity": valid Turkish word, valid inflected technical/modern term, proper name, or brand where NO spelling correction applies ("correction": null).
  * "foreign_spam_or_slang": English/foreign word, gambling/casino/adult spam, chat abbreviation ("tmm", "slm", "nbr", "mrb"), or unintelligible gibberish ("correction": null).
- "correction": exact TDK-correct Turkish string (space-separated for `typo_compound_split`), or null for `valid_or_entity` / `foreign_spam_or_slang`.
- "confidence": "high", "medium", or "low".

CRITICAL RULES:
- `hint` is only a heuristic guess: NEVER accept a wrong `hint` (e.g., if `word` is an English word like "studio", "platformer", "fitness", mark `foreign_spam_or_slang`; if it is a genuine proper noun/brand, mark `valid_or_entity`).
- For spoken verb reductions like `-cam/-cem/-yom/-yon/-yoz` on genuine Turkish verbs, provide the exact standard TDK conjugated form (e.g. "vercem" -> "vereceğim", "geliyom" -> "geliyorum", "gidecez" -> "gideceğiz").
- Preserve TDK circumflexes (`kâbus`, `zekâ`, `hâlâ`, `hikâye`) where standard TDK requires them.
- Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"word": "yapıcam", "bucket": "colloquial_spoken", "hint": None},
    {"word": "gidiyom", "bucket": "colloquial_spoken", "hint": "gidiyorum"},
    {"word": "noldu", "bucket": "colloquial_spoken", "hint": None},
    {"word": "eşortman", "bucket": "loanword_phonetic", "hint": "eşofman"},
    {"word": "profosyonel", "bucket": "loanword_phonetic", "hint": "profesyonel"},
    {"word": "ekzersiz", "bucket": "loanword_phonetic", "hint": "egzersiz"},
    {"word": "tmm", "bucket": "colloquial_spoken", "hint": None},
    {"word": "cryptocurrency", "bucket": "general_high_freq", "hint": None},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "yapıcam", "category": "typo_single_word", "correction": "yapacağım", "confidence": "high"},
    {"word": "gidiyom", "category": "typo_single_word", "correction": "gidiyorum", "confidence": "high"},
    {"word": "noldu", "category": "typo_compound_split", "correction": "ne oldu", "confidence": "high"},
    {"word": "eşortman", "category": "typo_single_word", "correction": "eşofman", "confidence": "high"},
    {"word": "profosyonel", "category": "typo_single_word", "correction": "profesyonel", "confidence": "high"},
    {"word": "ekzersiz", "category": "typo_single_word", "correction": "egzersiz", "confidence": "high"},
    {"word": "tmm", "category": "foreign_spam_or_slang", "correction": None, "confidence": "high"},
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
        return [{"word": it["word"], "bucket": it["bucket"], "hint": it.get("hint")} for it in b]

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
def main(batch_size: int = 40):
    queue_path = Path("raw_data/step14_typo_queue.json")
    out_path = Path("raw_data/step14_qwen4_typos.json")
    queue_items = json.loads(queue_path.read_text(encoding="utf-8"))["items"]

    print("=" * 84)
    print(f"TURKSPELL STEP 14A: QWEN4 COLLOQUIAL & LOANWORD ADJUDICATION ({len(queue_items):,} items)")
    print("=" * 84)

    t_wall = time.time()
    res = adjudicate_chunk.remote(queue_items, batch_size=batch_size)
    wall_s = round(time.time() - t_wall, 1)
    # H100 pricing: ~$3.95/hr = $0.001097/s
    est_cost = round(wall_s * (3.95 / 3600.0), 4)

    out_path.write_text(
        json.dumps(
            {
                "model_id": MODEL_ID,
                "wall_time_s": wall_s,
                "est_cost_usd": est_cost,
                "load_time_s": res["load_time_s"],
                "gen_time_s": res["gen_time_s"],
                "words_per_sec": res["words_per_sec"],
                "total_adjudicated": len(res["results"]),
                "results": res["results"],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[DONE] Saved {len(res['results']):,} items to {out_path} in {wall_s}s (~${est_cost:.4f})")
