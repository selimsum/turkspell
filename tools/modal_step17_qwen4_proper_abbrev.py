"""
tools/modal_step17_qwen4_proper_abbrev.py
=========================================
Step 17 Phase 17A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step17_queue.json
(`qwen_items`) across 4 tracks:
  - lowercase_collision (nato -> Natoya class)
  - dotted_abbrev (missing/multi-harmony dotted Turkish abbreviations)
  - acronym_harmony (Turkish reading vowel harmony & buffer for ALL-CAPS acronyms)
  - missing_proper (high-FW2 rejected proper nouns & acronyms)

Saves raw_data/step17_qwen4_proper_abbrev.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step17_qwen4_proper_abbrev.py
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

app = modal.App("turkspell-step17-qwen4-proper-abbrev")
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

SYSTEM_PROMPT = """You are a strict Turkish orthography expert following official TDK (Türk Dil Kurumu) Writing Guide rules.
For each input JSON object (`id`, `track`, `token`, `context`), output a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict":
  * For track="lowercase_collision":
    - "pure_proper_or_acronym_leak": lowercase entry is NOT a genuine standard Turkish common noun; it is only an acronym/proper noun that should require capitalization & apostrophe (e.g., "nato" for NATO, "unesco" for UNESCO, "tbmm" for TBMM, "kpss" for KPSS).
    - "valid_common_noun_homonym": lowercase word IS a real standard Turkish common noun/verb/adjective (e.g., "at", "ay", "el", "kar", "gül", "bar", "kod", "pin", "ece" only if common).
    - "uncertain": ambiguous/rare.
  * For track="dotted_abbrev":
    - "valid_tdk_dotted_abbrev": standard TDK dotted abbreviation (e.g., "Dr.", "Prof.", "vb.", "yy.", "No.", "Apt.", "T.C.", "İng.", "bkz.").
    - "valid_dotted_inflection": valid Turkish inflected dotted abbrev (no apostrophe after dot, e.g., "yy.da", "vb.leri", "İng.yi").
    - "invalid_or_typo": domain, URL, typo, missing dot/apostrophe error, or non-TDK fragment (e.g., "v.b", "s.a.v", "a.s", "com.tr").
  * For track="acronym_harmony":
    - "valid_acronym": standard acronym in Turkish text.
    - "invalid_or_junk": not a real acronym (noise, typo, random letters).
  * For track="missing_proper":
    - "valid_proper_noun": genuine Turkish/international person, city, country, org, or major brand worth adding.
    - "valid_acronym": genuine Turkish/international acronym worth adding.
    - "common_noun": ordinary common word, not a proper noun.
    - "spam_or_foreign_junk": betting/casino spam, typo, or obscure junk.
- "harmony": one of "B" (back unrounded: a/ı), "O" (back rounded: o/u), "F" (front unrounded: e/i), "U" (front rounded: ö/ü), or "N/A". Use TDK Turkish reading pronunciation! (e.g., PDF -> "F" [pe-de-fe], HTML -> "F", API -> "B" or "F" as commonly read, TDK -> "F" [te-de-ke], NATO -> "O" [na-to], UNESCO -> "O", T.C. -> "F" [te-ce], Prof. -> "O" [pro-fe-sör? wait TDK reads abbreviations by expansion for lowercase/title: Prof. -> "U" [profesör]!, Dr. -> "O" [doktor]!, yy. -> "B" [yüzyıl]!, vb. -> "F" [ve benzerleri]!, Doç. -> "F" [doçent]!).
- "canonical": standard form if different (e.g. "Dr." or "vb." or "NATO"), else same as `token`.
- "note": brief 3-8 word TDK explanation.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "t2:nato", "track": "lowercase_collision", "token": "nato", "context": {"kind": "acronym_collision", "upper_forms": ["NATO"], "in_tdk_exact_lc": False}},
    {"id": "t2:kar", "track": "lowercase_collision", "token": "kar", "context": {"kind": "acronym_collision", "upper_forms": ["KAR"], "in_tdk_exact_lc": True}},
    {"id": "t4d:Prof.", "track": "dotted_abbrev", "token": "Prof.", "context": {"fw2": 0, "source": "multi_harmony:NA,ND"}},
    {"id": "t4d:v.b", "track": "dotted_abbrev", "token": "v.b", "context": {"fw2": 8594, "source": "fineweb2_step1"}},
    {"id": "t4a:TDK", "track": "acronym_harmony", "token": "TDK", "context": {"fw2": 5000}},
    {"id": "t5:Erdoğan", "track": "missing_proper", "token": "Erdoğan", "context": {"fw2": 149595, "is_upper": False}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "t2:nato", "verdict": "pure_proper_or_acronym_leak", "harmony": "O", "canonical": "NATO", "note": "Acronym only; lowercase nato is invalid"},
    {"id": "t2:kar", "verdict": "valid_common_noun_homonym", "harmony": "B", "canonical": "kar", "note": "Standard Turkish common noun (snow)"},
    {"id": "t4d:Prof.", "verdict": "valid_tdk_dotted_abbrev", "harmony": "U", "canonical": "Prof.", "note": "Read as profesör (front rounded ö)"},
    {"id": "t4d:v.b", "verdict": "invalid_or_typo", "harmony": "N/A", "canonical": "vb.", "note": "TDK requires vb. without internal dot"},
    {"id": "t4a:TDK", "verdict": "valid_acronym", "harmony": "F", "canonical": "TDK", "note": "TDK reads letter-by-letter te-de-ke"},
    {"id": "t5:Erdoğan", "verdict": "valid_proper_noun", "harmony": "B", "canonical": "Erdoğan", "note": "Turkish surname, back unrounded -a/-ı"},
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
def adjudicate_chunk(items: list[dict], batch_size: int = 20) -> dict:
    import torch
    from vllm import LLM, SamplingParams

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(items):,} items...")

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
            {"role": "user", "content": json.dumps(b, ensure_ascii=False)},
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
                if isinstance(obj, dict) and obj.get("id"):
                    results[obj["id"]] = obj
                    got.add(obj["id"])
            missing = [it for it in b if it["id"] not in got]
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
                {"role": "user", "content": json.dumps(rb, ensure_ascii=False)},
            ]
            for rb in r_batches
        ]
        r_outs = _run_chat(r_convs)
        for rb, out in zip(r_batches, r_outs):
            parsed = extract_json_array(out.outputs[0].text)
            if parsed and isinstance(parsed, list):
                for obj in parsed:
                    if isinstance(obj, dict) and obj.get("id"):
                        results[obj["id"]] = obj
            else:
                retry_failures += 1

    gen_time = time.time() - t_gen
    ordered = [results[it["id"]] for it in items if it["id"] in results]
    wps = round(len(items) / gen_time, 1) if gen_time > 0 else 0.0
    print(
        f"[OK] Complete: {len(ordered):,}/{len(items):,} in {gen_time:.1f}s "
        f"({wps} items/s, init_partial={len(failed_batches)}, retry_fail={retry_failures})"
    )
    return {
        "model_id": MODEL_ID,
        "load_time_s": round(load_time, 1),
        "gen_time_s": round(gen_time, 1),
        "items_per_sec": wps,
        "init_partial": len(failed_batches),
        "retry_failures": retry_failures,
        "results": ordered,
    }


@app.local_entrypoint()
def main(batch_size: int = 20):
    queue_path = Path("raw_data/step17_queue.json")
    out_path = Path("raw_data/step17_qwen4_proper_abbrev.json")
    queue_items = json.loads(queue_path.read_text(encoding="utf-8"))["qwen_items"]

    print("=" * 84)
    print(f"TURKSPELL STEP 17A: QWEN4-35B PROPER/ABBREV ADJUDICATION ({len(queue_items):,} items)")
    print("=" * 84)

    t_wall = time.time()
    res = adjudicate_chunk.remote(queue_items, batch_size=batch_size)
    wall_s = round(time.time() - t_wall, 1)
    est_cost = round(wall_s * (3.95 / 3600.0), 4)

    out_path.write_text(
        json.dumps(
            {
                "model_id": MODEL_ID,
                "wall_time_s": wall_s,
                "est_cost_usd": est_cost,
                "load_time_s": res["load_time_s"],
                "gen_time_s": res["gen_time_s"],
                "items_per_sec": res["items_per_sec"],
                "init_partial": res["init_partial"],
                "retry_failures": res["retry_failures"],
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
