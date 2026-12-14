"""
tools/modal_step11_qwen4_lexicon.py
===================================
Step 11 Phase 11A:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 (64 GiB RAM for PLE offload) in a
single container invocation over both Step 11 queues (raw_data/step11_queue.json):
  - Queue A (12,000 deep_proper_entities)
  - Queue B (10,000 deep_modern_lexicon)

Saves structured classification results + timing metadata to
raw_data/step11_qwen4_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step11_qwen4_lexicon.py
"""
from __future__ import annotations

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

app = modal.App("turkspell-step11-qwen4-lexicon")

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

# ---------------------------------------------------------------------------
# Queue A: deep_proper_entities prompt & few-shot
# ---------------------------------------------------------------------------
QA_SYSTEM_PROMPT = """You are an expert Turkish lexicographer following strict TDK (Türk Dil Kurumu) orthography.
For each capitalized input item (`entity`, `freq`, `cap_ratio`, optional `examples`), classify it and output a JSON array of objects with exact fields:
- "entity": exact input "entity" string
- "category": one of:
  * "proper_noun_turkish": genuine Turkish person name, Turkish surname, Turkish city/district/town/village/geographic feature, Turkish historical/cultural name, or major legitimate Turkish brand/institution (e.g. "Lütfü", "Nuriye", "Hayriye", "Ragıp", "Macit", "Leman", "Uçhisar", "Saruhan", "Demirdöküm", "Medicana", "Kerbela", "Ergüçlü", "Demiröz").
  * "proper_noun_foreign": widely used international person, place, country, city, literary/historical work, mythology, or legitimate non-gambling tech/cultural brand (e.g. "Beckett", "Shelley", "Oblomov", "Horus", "Disneyland", "Chromecast", "Bollywood", "Dreamweaver").
  * "missed_typo_or_circumflex": TDK spelling/circumflex/transliteration typo or missing diacritic that should be corrected via REP replacement, NOT added as a proper noun (e.g. "Pekala" -> "pekâlâ", "Kaşif" -> "kâşif", "Arefe" -> "arife", "Kabe" -> "Kâbe", "Davud" -> "Davut", "Allahü" -> "Allah").
  * "valid_lowercase_or_inflected": genuine common Turkish word or inflected form of a missing common Turkish lemma wrongly capitalized, NOT a proper noun (provide citation "base_lemma").
  * "spam_gambling_or_noise": betting/casino/adult spam brands ("Queenbet", "Jasminbet", "Hilbet", "Fashionbet", "Magnumbet", "Betcup", "Galaxybetting"), generic English common words ("Country", "Finder", "Tools", "Interactive", "Forest", "Iron"), broken abbreviations ("Prof", "Maks"), OCR/URL junk, or gibberish.
- "canonical": exact canonical Turkish capitalization (with circumflex/diacritics if standard, e.g. "Lütfü", "Uçhisar", "Kerbela", "Beckett"), or null for missed_typo_or_circumflex / valid_lowercase_or_inflected / spam_gambling_or_noise.
- "harmony": Turkish pronunciation suffix vowel harmony ("back_unrounded" [a/ı], "back_rounded" [o/u], "front_unrounded" [e/i], "front_rounded" [ö/ü]), or null if not proper_noun_*. Watch silent English letters and Turkish letter/word pronunciation (e.g. "Chromecast" -> "back_unrounded" [kromkest/kromkast - check Bilge], "Dreamweaver" -> "back_unrounded" [drimvivır], "Lütfü" -> "front_rounded").
- "needs_bilge_harmony": boolean (true for foreign names/brands or non-obvious Turkish/loan pronunciation; false for transparent native Turkish phonology).
- "base_lemma": citation lemma string if "valid_lowercase_or_inflected", else null.
- "correction": exact TDK string if "missed_typo_or_circumflex", else null.
- "confidence": "high", "medium", or "low".

Respond ONLY with a valid JSON array. No markdown fences or commentary."""

QA_FEW_SHOT_USER = json.dumps([
    {"entity": "Lütfü", "freq": 5804, "cap_ratio": 0.961, "examples": []},
    {"entity": "Demirdöküm", "freq": 4427, "cap_ratio": 0.92, "examples": []},
    {"entity": "Oblomov", "freq": 97, "cap_ratio": 0.98, "examples": ["Oblomov'un", "Oblomov'u"]},
    {"entity": "Chromecast", "freq": 98, "cap_ratio": 0.99, "examples": ["Chromecast'e", "Chromecast'i"]},
    {"entity": "Pekala", "freq": 5876, "cap_ratio": 0.532, "examples": []},
    {"entity": "Kabe", "freq": 2861, "cap_ratio": 0.914, "examples": []},
    {"entity": "Queenbet", "freq": 145, "cap_ratio": 1.0, "examples": ["Queenbet'e", "Queenbet'te"]},
    {"entity": "Tools", "freq": 98, "cap_ratio": 1.0, "examples": ["Tools'un"]},
], ensure_ascii=False)

QA_FEW_SHOT_ASSISTANT = json.dumps([
    {"entity": "Lütfü", "category": "proper_noun_turkish", "canonical": "Lütfü", "harmony": "front_rounded", "needs_bilge_harmony": False, "base_lemma": None, "correction": None, "confidence": "high"},
    {"entity": "Demirdöküm", "category": "proper_noun_turkish", "canonical": "Demirdöküm", "harmony": "front_rounded", "needs_bilge_harmony": False, "base_lemma": None, "correction": None, "confidence": "high"},
    {"entity": "Oblomov", "category": "proper_noun_foreign", "canonical": "Oblomov", "harmony": "back_rounded", "needs_bilge_harmony": True, "base_lemma": None, "correction": None, "confidence": "high"},
    {"entity": "Chromecast", "category": "proper_noun_foreign", "canonical": "Chromecast", "harmony": "back_unrounded", "needs_bilge_harmony": True, "base_lemma": None, "correction": None, "confidence": "high"},
    {"entity": "Pekala", "category": "missed_typo_or_circumflex", "canonical": None, "harmony": None, "needs_bilge_harmony": False, "base_lemma": None, "correction": "pekâlâ", "confidence": "high"},
    {"entity": "Kabe", "category": "missed_typo_or_circumflex", "canonical": None, "harmony": None, "needs_bilge_harmony": False, "base_lemma": None, "correction": "Kâbe", "confidence": "high"},
    {"entity": "Queenbet", "category": "spam_gambling_or_noise", "canonical": None, "harmony": None, "needs_bilge_harmony": False, "base_lemma": None, "correction": None, "confidence": "high"},
    {"entity": "Tools", "category": "spam_gambling_or_noise", "canonical": None, "harmony": None, "needs_bilge_harmony": False, "base_lemma": None, "correction": None, "confidence": "high"},
], ensure_ascii=False)

# ---------------------------------------------------------------------------
# Queue B: deep_modern_lexicon prompt & few-shot
# ---------------------------------------------------------------------------
QB_SYSTEM_PROMPT = """You are an expert Turkish lexicographer following strict TDK (Türk Dil Kurumu) orthography.
For each lowercase input item (`word`, `freq`, `cap_ratio`), classify it and output a JSON array of objects with exact fields:
- "word": exact input "word" string
- "category": one of:
  * "valid_tdk_compatible_lemma": genuine standard Turkish base/citation lemma (scientific, medical, academic, technical, cultural, or modern Turkish word; NOT an inflected surface form — e.g. "önbellekleme", "fotografik", "seminal", "antosiyanin", "borulama", "gözüpek", "devirdaim", "tanbur", "ribozom", "promotör", "piruvat", "seribaşı").
  * "valid_universal_loanword": widely established modern international loanword/tech/media term used in Turkish prose suitable for universal profile only (e.g. "sitcom", "podcast", "chatbot", "benchmark").
  * "inflected_of_missing_lemma": inflected/suffixed form of a valid missing Turkish lemma (MUST provide "base_lemma" in citation form: nouns/adjectives uninflected, verbs in -mak/-mek). Note: if the base lemma already exists in standard Turkish and this inflected form is a misspelling (e.g. "liyakata" -> "liyakate", "müttefiği" -> "müttefiki", "güçü" -> "gücü", "iştirakı" -> "iştiraki"), use "missed_typo_or_compound_split" instead!
  * "proper_noun_missed": actually a proper noun/brand/place/person that appeared mostly lowercase (MUST provide "canonical" capitalized form; NEVER add as lowercase!).
  * "missed_typo_or_compound_split": genuine TDK spelling, ASCII-diacritic, circumflex, voicing, harmony, or joined-compound/clitic typo (e.g. "kısmende" -> "kısmen de", "gayette" -> "gayet de", "katater" -> "kateter", "epostalar" -> "e-postalar", "sahane" -> "şahane", "yazisi" -> "yazısı", "külodu" -> "külotu", "liyakata" -> "liyakate", "müttefiği" -> "müttefiki" — MUST provide exact "correction").
  * "foreign_spam_or_slang": English/foreign common word ("accessing"), internet slang, typos without clear single correction, casino/betting/adult spam, or gibberish ("madı", "madığı", "mıyor", "rınd").
- "pos": "Noun", "Adjective", "Verb", "Adverb", or null.
- "base_lemma": citation lemma string or null (always set for "inflected_of_missing_lemma"; optionally set for citation forms if needed).
- "canonical": capitalized proper noun string or null (ONLY for "proper_noun_missed").
- "correction": exact TDK correction string or null (ONLY for "missed_typo_or_compound_split").
- "attributes": list subset of ["NoVoicing", "InverseHarmony", "VowelDrop"] (e.g. ["InverseHarmony"] for "seminal" or ["NoVoicing"] if final p/ç/t/k does not voice), or [].
- "confidence": "high", "medium", or "low".

Respond ONLY with a valid JSON array. No markdown fences or commentary."""

QB_FEW_SHOT_USER = json.dumps([
    {"word": "önbellekleme", "freq": 370, "cap_ratio": 0.238},
    {"word": "seminal", "freq": 352, "cap_ratio": 0.200},
    {"word": "sitcom", "freq": 378, "cap_ratio": 0.196},
    {"word": "kısmende", "freq": 402, "cap_ratio": 0.002},
    {"word": "katater", "freq": 364, "cap_ratio": 0.225},
    {"word": "liyakata", "freq": 320, "cap_ratio": 0.163},
    {"word": "zeynebi", "freq": 140, "cap_ratio": 0.314},
    {"word": "accessing", "freq": 90, "cap_ratio": 0.122},
], ensure_ascii=False)

QB_FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "önbellekleme", "category": "valid_tdk_compatible_lemma", "pos": "Noun", "base_lemma": None, "canonical": None, "correction": None, "attributes": [], "confidence": "high"},
    {"word": "seminal", "category": "valid_tdk_compatible_lemma", "pos": "Adjective", "base_lemma": None, "canonical": None, "correction": None, "attributes": ["InverseHarmony"], "confidence": "high"},
    {"word": "sitcom", "category": "valid_universal_loanword", "pos": "Noun", "base_lemma": None, "canonical": None, "correction": None, "attributes": [], "confidence": "high"},
    {"word": "kısmende", "category": "missed_typo_or_compound_split", "pos": None, "base_lemma": None, "canonical": None, "correction": "kısmen de", "attributes": [], "confidence": "high"},
    {"word": "katater", "category": "missed_typo_or_compound_split", "pos": None, "base_lemma": None, "canonical": None, "correction": "kateter", "attributes": [], "confidence": "high"},
    {"word": "liyakata", "category": "missed_typo_or_compound_split", "pos": None, "base_lemma": None, "canonical": None, "correction": "liyakate", "attributes": [], "confidence": "high"},
    {"word": "zeynebi", "category": "proper_noun_missed", "pos": None, "base_lemma": None, "canonical": "Zeynep", "correction": None, "attributes": [], "confidence": "high"},
    {"word": "accessing", "category": "foreign_spam_or_slang", "pos": None, "base_lemma": None, "canonical": None, "correction": None, "attributes": [], "confidence": "high"},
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
    in_str = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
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
def adjudicate_step11(queue_a: list[dict], queue_b: list[dict], batch_size: int = 40) -> dict:
    import torch
    from vllm import LLM, SamplingParams

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM)...")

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

    def _process_queue(items, key_field, sys_prompt, fs_user, fs_assistant, payload_fn, label):
        batches = [items[i : i + batch_size] for i in range(0, len(items), batch_size)]
        convs = [
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": fs_user},
                {"role": "assistant", "content": fs_assistant},
                {"role": "user", "content": json.dumps(payload_fn(b), ensure_ascii=False)},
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
                    if isinstance(obj, dict) and obj.get(key_field):
                        results[obj[key_field]] = obj
                        got.add(obj[key_field])
                missing = [it for it in b if it[key_field] not in got]
                if missing:
                    failed_batches.append(missing)
            else:
                failed_batches.append(b)

        retry_failures = 0
        if failed_batches:
            retry_items = [it for fb in failed_batches for it in fb]
            print(f"  [{label}] Retrying {len(retry_items)} items from {len(failed_batches)} partial/failed batches (sub-batch=10)...")
            r_batches = [retry_items[i : i + 10] for i in range(0, len(retry_items), 10)]
            r_convs = [
                [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": fs_user},
                    {"role": "assistant", "content": fs_assistant},
                    {"role": "user", "content": json.dumps(payload_fn(rb), ensure_ascii=False)},
                ]
                for rb in r_batches
            ]
            r_outs = _run_chat(r_convs)
            for rb, out in zip(r_batches, r_outs):
                parsed = extract_json_array(out.outputs[0].text)
                if parsed and isinstance(parsed, list):
                    for obj in parsed:
                        if isinstance(obj, dict) and obj.get(key_field):
                            results[obj[key_field]] = obj
                else:
                    retry_failures += 1

        gen_time = time.time() - t_gen
        ordered = [results[it[key_field]] for it in items if it[key_field] in results]
        wps = round(len(items) / gen_time, 1) if gen_time > 0 else 0.0
        print(
            f"[OK] {label}: {len(ordered):,}/{len(items):,} in {gen_time:.1f}s "
            f"({wps} items/s, init_partial={len(failed_batches)}, retry_fail={retry_failures})"
        )
        return ordered, {
            "total_input": len(items),
            "parsed": len(ordered),
            "gen_time_s": round(gen_time, 1),
            "items_per_sec": wps,
            "init_partial": len(failed_batches),
            "retry_failures": retry_failures,
        }

    def _payload_a(b):
        return [
            {
                "entity": it["entity"],
                "freq": it["freq"],
                "cap_ratio": it["cap_ratio"],
                "examples": it.get("examples", [])[:3],
            }
            for it in b
        ]

    def _payload_b(b):
        return [
            {
                "word": it["word"],
                "freq": it["freq"],
                "cap_ratio": it["cap_ratio"],
            }
            for it in b
        ]

    res_a, stats_a = _process_queue(
        queue_a, "entity", QA_SYSTEM_PROMPT, QA_FEW_SHOT_USER, QA_FEW_SHOT_ASSISTANT, _payload_a, "QueueA"
    )
    res_b, stats_b = _process_queue(
        queue_b, "word", QB_SYSTEM_PROMPT, QB_FEW_SHOT_USER, QB_FEW_SHOT_ASSISTANT, _payload_b, "QueueB"
    )

    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "queue_a_stats": stats_a,
        "queue_b_stats": stats_b,
        "queue_a_results": res_a,
        "queue_b_results": res_b,
    }


@app.local_entrypoint()
def main(batch_size: int = 40):
    q_path = Path("raw_data/step11_queue.json")
    out_path = Path("raw_data/step11_qwen4_results.json")
    q = json.loads(q_path.read_text(encoding="utf-8"))
    queue_a = q["deep_proper_entities"]
    queue_b = q["deep_modern_lexicon"]

    print("=" * 84)
    print(f"TURKSPELL STEP 11A: QWEN4-35B DUAL-QUEUE (Queue A={len(queue_a):,}, Queue B={len(queue_b):,})")
    print("=" * 84)

    t_wall = time.time()
    res = adjudicate_step11.remote(queue_a, queue_b, batch_size=batch_size)
    wall_s = round(time.time() - t_wall, 1)
    # Modal H100 rate: $3.95/hr = $0.001097/s
    est_cost = round(wall_s * (3.95 / 3600.0), 4)

    payload = {
        "model_id": res["model_id"],
        "gpu": res["gpu"],
        "wall_time_s": wall_s,
        "est_cost_usd": est_cost,
        "load_time_s": res["load_time_s"],
        "queue_a_stats": res["queue_a_stats"],
        "queue_b_stats": res["queue_b_stats"],
        "queue_a_results": res["queue_a_results"],
        "queue_b_results": res["queue_b_results"],
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    ca = Counter(r.get("category") for r in res["queue_a_results"])
    cb = Counter(r.get("category") for r in res["queue_b_results"])
    print(f"\n[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.3f} H100)")
    print("Queue A counts:", dict(ca))
    print("Queue B counts:", dict(cb))
