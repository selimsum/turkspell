"""
tools/modal_step5_qwen4_lexicon.py
==================================
Step 5 Phase 5A:
Classifies the 20,000-word queue (raw_data/step5_vocab_queue.json) with
Qwen/Qwen4-35B-A3B-FP8 via vLLM on Modal H100 (64 GiB RAM for PLE offload)
in checkpointed chunks of 10,000, saving to raw_data/step5_qwen4_lexicon.json.

Usage:
  modal run tools/modal_step5_qwen4_lexicon.py
"""

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step5-qwen4-lexicon")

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

SYSTEM_PROMPT = """You are an expert Turkish lexicographer and morphologist following TDK (Türk Dil Kurumu) orthography.
For each unrecognized lowercase web token, classify whether it (or its grammatical lemma) is a genuinely missing valid Turkish word, a missing proper noun, a typo/non-TDK/ASCII-folded form, or foreign/English/spam/slang.

Return a JSON array of objects with exact fields:
- "word": exact input string
- "category": one of:
  * "valid_turkish_lemma": genuine standard, modern, technical, scientific, medical, or established loanword Turkish word (or an inflected form of such a word) that a Turkish spellchecker should accept (e.g., "modu"->"mod", "bonusu"->"bonus", "vegan"->"vegan", "metabolik"->"metabolik", "ikonik"->"ikonik", "mental"->"mental", "parsiyel"->"parsiyel", "espor"->"espor", "kovid"->"kovid", "soyad"->"soyad", "podcast"->"podcast", "kripto"->"kripto", "steroid"->"steroid", "terapist"->"terapist").
  * "valid_turkish_proper": genuine Turkish or well-known person/place/nationality proper noun accidentally lowercased here ("erkan"->"Erkan", "akif"->"Akif", "suudi"->"Suudi", "yusuf"->"Yusuf").
  * "typo_or_non_tdk": typo, missing diacritics/ASCII-folded Turkish ("tesbit", "tevbe", "eposta", "hoşgeldin", "omuza", "ınternet"), archaic/non-TDK spelling, undotted abbreviation ("prof", "doç", "bkz"), or isolated broken suffix ("nın", "dan", "dir").
  * "foreign_spam_or_slang": untranslated English/foreign word ("online", "email", "full", "play", "hotel", "game", "trade"), gambling/adult spam ("casino", "escort", "slot", "mostbet", "cepbank"), vulgar slang ("sakso"), or gibberish/code.
- "lemma": canonical Turkish lemma (lowercase for valid_turkish_lemma with -mak/-mek for verbs; TitleCase for valid_turkish_proper; null for typo_or_non_tdk and foreign_spam_or_slang).
- "pos": "Noun", "Adjective", "Verb", "Adverb", "ProperNoun", or null.
- "attributes": list subset of ["Voicing", "NoVoicing", "InverseHarmony", "CompoundP3sg", "LastVowelDrop", "Doubling"] ([] if none or null).
- "tdk_compatible": boolean (true if accepted/compatible with standard TDK Turkish orthography; false for informal/newer borrowings suited only for universal).
- "confidence": "high", "medium", or "low".

CRITICAL RULES:
- Extract the bare LEMMA, NOT an inflected surface form! E.g. "bonusu"/"bonusların" -> lemma "bonus"; "modunda"/"modu" -> lemma "mod"; "veganlar" -> lemma "vegan"; "steroidin" -> lemma "steroid".
- Isolated Turkish suffixes ("nın", "dan", "dir", "tir") and undotted abbrevs ("prof", "doç", "bkz", "örn") MUST be "typo_or_non_tdk", NOT valid_turkish_lemma!
- Respond ONLY with a valid JSON array. No markdown fences or commentary."""

FEW_SHOT_USER = json.dumps([
    {"word": "modunda"},
    {"word": "bonusların"},
    {"word": "vegan"},
    {"word": "metabolik"},
    {"word": "erkan"},
    {"word": "suudi"},
    {"word": "tesbit"},
    {"word": "hoşgeldin"},
    {"word": "prof"},
    {"word": "casino"},
    {"word": "online"},
    {"word": "nın"},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "modunda", "category": "valid_turkish_lemma", "lemma": "mod", "pos": "Noun", "attributes": [], "tdk_compatible": True, "confidence": "high"},
    {"word": "bonusların", "category": "valid_turkish_lemma", "lemma": "bonus", "pos": "Noun", "attributes": [], "tdk_compatible": True, "confidence": "high"},
    {"word": "vegan", "category": "valid_turkish_lemma", "lemma": "vegan", "pos": "Adjective", "attributes": [], "tdk_compatible": True, "confidence": "high"},
    {"word": "metabolik", "category": "valid_turkish_lemma", "lemma": "metabolik", "pos": "Adjective", "attributes": ["NoVoicing"], "tdk_compatible": True, "confidence": "high"},
    {"word": "erkan", "category": "valid_turkish_proper", "lemma": "Erkan", "pos": "ProperNoun", "attributes": [], "tdk_compatible": True, "confidence": "high"},
    {"word": "suudi", "category": "valid_turkish_proper", "lemma": "Suudi", "pos": "ProperNoun", "attributes": [], "tdk_compatible": True, "confidence": "high"},
    {"word": "tesbit", "category": "typo_or_non_tdk", "lemma": None, "pos": None, "attributes": [], "tdk_compatible": False, "confidence": "high"},
    {"word": "hoşgeldin", "category": "typo_or_non_tdk", "lemma": None, "pos": None, "attributes": [], "tdk_compatible": False, "confidence": "high"},
    {"word": "prof", "category": "typo_or_non_tdk", "lemma": None, "pos": None, "attributes": [], "tdk_compatible": False, "confidence": "high"},
    {"word": "casino", "category": "foreign_spam_or_slang", "lemma": None, "pos": None, "attributes": [], "tdk_compatible": False, "confidence": "high"},
    {"word": "online", "category": "foreign_spam_or_slang", "lemma": None, "pos": None, "attributes": [], "tdk_compatible": False, "confidence": "high"},
    {"word": "nın", "category": "typo_or_non_tdk", "lemma": None, "pos": None, "attributes": [], "tdk_compatible": False, "confidence": "high"},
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
def classify_chunk(items: list[dict], batch_size: int = 40) -> dict:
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

    batches = [items[i : i + batch_size] for i in range(0, len(items), batch_size)]
    convs = [
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": json.dumps([{"word": it["word"]} for it in b], ensure_ascii=False)},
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
                {"role": "user", "content": json.dumps([{"word": it["word"]} for it in rb], ensure_ascii=False)},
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
def main(chunk_size: int = 10000, batch_size: int = 40, max_items: int = 20000):
    queue_path = Path("raw_data/step5_vocab_queue.json")
    out_path = Path("raw_data/step5_qwen4_lexicon.json")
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
            print(f"[*] Resuming from {len(existing):,} already classified items.")
        except Exception:
            pass

    remaining = [it for it in queue_items if it["word"] not in existing]
    print("=" * 84)
    print(f"TURKSPELL STEP 5A: QWEN4 LEXICON MINING ({len(remaining):,} remaining / {len(queue_items):,} total)")
    print("=" * 84)

    for start in range(0, len(remaining), chunk_size):
        chunk = remaining[start : start + chunk_size]
        chunk_num = start // chunk_size + 1
        print(f"\n>>> Submitting Chunk {chunk_num} ({len(chunk):,} words)...")
        res = classify_chunk.remote(chunk, batch_size=batch_size)
        for obj in res["results"]:
            existing[obj["word"]] = obj
        chunk_stats.append({k: v for k, v in res.items() if k != "results"})

        ordered = [existing[it["word"]] for it in queue_items if it["word"] in existing]
        out_path.write_text(
            json.dumps(
                {
                    "model_id": MODEL_ID,
                    "total_classified": len(ordered),
                    "chunk_stats": chunk_stats,
                    "results": ordered,
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        print(f"  [CHECKPOINT] Saved {len(ordered):,} items to {out_path}")

    final_res = json.loads(out_path.read_text(encoding="utf-8"))["results"]
    cats = Counter(r.get("category") for r in final_res)
    vtl_lemmas = {
        r.get("lemma")
        for r in final_res
        if r.get("category") == "valid_turkish_lemma" and r.get("confidence") == "high" and r.get("lemma")
    }
    print(f"\n[DONE] Step 5A Qwen4 classification complete: {len(final_res):,}/{len(queue_items):,}")
    print(f"  Category breakdown: {dict(cats.most_common())}")
    print(f"  Unique high-conf valid_turkish_lemma: {len(vtl_lemmas):,}")


if __name__ == "__main__":
    pass
