"""
tools/modal_step20_qwen4_audit.py
=================================
Step 20 Phase 20A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step20_queue.json
(`qwen_items`) across 5 tracks:
  - fw2_typos
  - gen_stem_reps
  - proper_flag_leaks
  - tdk_proper_precision
  - apostrophe_reps

Saves raw_data/step20_qwen4_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step20_qwen4_audit.py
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

app = modal.App("turkspell-step20-qwen4-audit")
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

SYSTEM_PROMPT = """You are a strict Turkish orthography expert following official TDK (Türk Dil Kurumu) Writing Guide (2026) rules.
For each input JSON object (`id`, `track`, `token`, `context`), output a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict":
  * For track="fw2_typos":
    - "valid_typo_rep": unambiguous Turkish typo/colloquial/loanword/missing-space/circumflex error with exact TDK correction in "canonical" (use underscore "_" for spaces in multi-word corrections like "her_şey", "bir_anda", "ne_olacak"). Prefer real standard Turkish words over rare stems.
    - "valid_word_missing_lexicon": genuinely valid standard Turkish word/inflection missing from the dictionary (do NOT turn into a typo).
    - "proper_noun_or_foreign": proper noun, brand, foreign word, URL/code, or abbreviation fragment (skip REP).
    - "ambiguous_or_junk": ambiguous token (multiple equally likely corrections), OCR garbage, or slang that should not get a REP rule.
  * For track="gen_stem_reps":
    - "safe_general_rep": prefix replacement `^badstem -> goodstem` is unambiguously safe for all inflected Turkish forms (does not collide with any valid Turkish stem). Put `goodstem` in "canonical".
    - "unsafe_collision": prefix replacement could corrupt valid words or is too short/broad.
  * For track="proper_flag_leaks":
    - "strip_plain_flags_proper_only": strictly a proper noun (e.g., country, city, person) that MUST require an apostrophe before case suffixes (`Kolombiya'da`, `Peru'nun`, `Şili'de`, `Alice'in`) and must NOT carry plain common-noun case flags.
    - "keep_homograph_dual": legitimate lowercase Turkish common noun homograph (e.g., `Ada`/`ada`, `Deniz`/`deniz`, `Gül`/`gül`, `Bakanlık`/`bakanlık`) that legitimately needs plain flags when used as a common noun.
    - "valid_apostropheless_derivative": valid TDK proper-noun derivative or title that does NOT take an apostrophe before suffixes (e.g., `Türkçe`, `Ankaralı`, `Atatürkçülük`, `İstanbullu`).
    - "uncertain": genuinely ambiguous.
  * For track="tdk_proper_precision":
    - "valid_tdk_derived_or_voicing_add": valid under official TDK 2026 rules and should be accepted in the TDK profile.
    - "dd_only_keep_rejected_tdk": Dil Derneği-only or non-TDK spelling/voicing; keep rejected in strict TDK profile.
    - "uncertain": ambiguous.
  * For track="apostrophe_reps":
    - "safe_apostrophe_rep": unambiguously correct REP mapping from missing-apostrophe proper noun to `Proper'suffix`, or from false-apostrophe derived proper noun (`Türkçe'de`) to `Türkçede`. Put exact target in "canonical".
    - "unsafe_or_ambiguous": ambiguous (e.g., could be common noun without apostrophe, or invalid stem/suffix/harmony).
- "canonical": exact target spelling (or original token if skip/uncertain).
- "note": brief 3-8 word TDK rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "1b:herkez", "track": "fw2_typos", "token": "herkez", "context": {"freq": 900, "reason": "freq50_weak_top1", "top5": [{"s": "herkes", "f": 500000}]}},
    {"id": "1b:farketmek", "track": "fw2_typos", "token": "farketmek", "context": {"freq": 500, "reason": "freq50_weak_top1", "top5": [{"s": "fark etmek", "f": 0}]}},
    {"id": "1bg:labratuv>laboratuv", "track": "gen_stem_reps", "token": "^labratuv", "context": {"target": "laboratuv", "count": 3, "examples": ["labratuvar->laboratuvar", "labratuvara->laboratuvara"]}},
    {"id": "2a:dual:Kolombiya", "track": "proper_flag_leaks", "token": "Kolombiya", "context": {"kind": "dual_flagged", "has_lower_stem": False, "accepts_unapostrophed": ["Kolombiyada"]}},
    {"id": "2a:dual:Deniz", "track": "proper_flag_leaks", "token": "Deniz", "context": {"kind": "dual_flagged", "has_lower_stem": True, "accepts_unapostrophed": ["Denizde"]}},
    {"id": "2c:miss:Ankarada", "track": "apostrophe_reps", "token": "Ankarada", "context": {"kind": "missing_apostrophe", "target": "Ankara'da", "freq": 5000, "top5": ["Ankara da"]}},
    {"id": "2c:fals:Türkçe'de", "track": "apostrophe_reps", "token": "Türkçe'de", "context": {"kind": "false_apostrophe", "target": "Türkçede", "freq": 2000, "top5": ["Türkçe de"]}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "1b:herkez", "verdict": "valid_typo_rep", "canonical": "herkes", "note": "Classic Turkish misspelling"},
    {"id": "1b:farketmek", "verdict": "valid_typo_rep", "canonical": "fark_etmek", "note": "Open compound verb"},
    {"id": "1bg:labratuv>laboratuv", "verdict": "safe_general_rep", "canonical": "laboratuv", "note": "No valid Turkish stem starts with labratuv"},
    {"id": "2a:dual:Kolombiya", "verdict": "strip_plain_flags_proper_only", "canonical": "Kolombiya", "note": "Country name requires apostrophe"},
    {"id": "2a:dual:Deniz", "verdict": "keep_homograph_dual", "canonical": "Deniz", "note": "Common noun deniz homograph"},
    {"id": "2c:miss:Ankarada", "verdict": "safe_apostrophe_rep", "canonical": "Ankara'da", "note": "City name requires apostrophe"},
    {"id": "2c:fals:Türkçe'de", "verdict": "safe_apostrophe_rep", "canonical": "Türkçede", "note": "Language name takes no apostrophe"},
], ensure_ascii=False)


def _extract_json_array(text: str) -> list[dict]:
    if not text:
        return []
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, list) else []
    except Exception:
        pass
    m = re.search(r"\[.*\]", text, flags=re.S)
    if not m:
        return []
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, list) else []
    except Exception:
        return []


@app.function(
    image=qwen4_image,
    gpu="H100",
    cpu=4.0,
    memory=65536,
    timeout=2400,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def run_qwen4(items: list[dict], batch_size: int = 25) -> dict:
    from vllm import LLM, SamplingParams

    t0 = time.time()
    print(f"[*] Loading {MODEL_ID} on H100 for {len(items):,} items...")
    llm = LLM(
        model=MODEL_ID,
        dtype="auto",
        max_model_len=8192,
        gpu_memory_utilization=0.90,
        trust_remote_code=True,
    )
    tokenizer = llm.get_tokenizer()
    load_s = time.time() - t0
    print(f"[+] Loaded in {load_s:.1f}s")

    def build_prompts(batch_items: list[dict], bs: int) -> list[str]:
        prompts = []
        for i in range(0, len(batch_items), bs):
            chunk = batch_items[i : i + bs]
            msgs = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": FEW_SHOT_USER},
                {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
                {"role": "user", "content": json.dumps(chunk, ensure_ascii=False)},
            ]
            try:
                p = tokenizer.apply_chat_template(
                    msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False
                )
            except TypeError:
                p = tokenizer.apply_chat_template(
                    msgs, tokenize=False, add_generation_prompt=True
                )
            prompts.append(p)
        return prompts

    sp = SamplingParams(temperature=0.0, max_tokens=2048)

    t_gen = time.time()
    outputs = llm.generate(build_prompts(items, batch_size), sp)
    results_by_id: dict[str, dict] = {}
    for out in outputs:
        for rec in _extract_json_array(out.outputs[0].text):
            if not isinstance(rec, dict):
                continue
            rid = rec.get("id")
            if rid and isinstance(rid, str):
                results_by_id[rid] = rec

    missing = [it for it in items if it["id"] not in results_by_id]
    init_partial = len(missing)
    retry_fail = 0
    if missing:
        print(f"[*] Retrying {len(missing)} missing items in batches of 10...")
        r_outs = llm.generate(build_prompts(missing, 10), sp)
        for out in r_outs:
            for rec in _extract_json_array(out.outputs[0].text):
                if not isinstance(rec, dict):
                    continue
                rid = rec.get("id")
                if rid and isinstance(rid, str):
                    results_by_id[rid] = rec
        retry_fail = sum(1 for it in items if it["id"] not in results_by_id)

    gen_s = time.time() - t_gen
    wall_s = time.time() - t0
    est_cost = wall_s * (3.95 / 3600.0)
    print(f"[+] Done: {len(results_by_id)}/{len(items)} (init_partial={init_partial}, retry_fail={retry_fail}) wall={wall_s:.1f}s est_cost=${est_cost:.4f}")
    return {
        "meta": {
            "model": MODEL_ID,
            "gpu": "H100",
            "total_items": len(items),
            "returned": len(results_by_id),
            "init_partial": init_partial,
            "retry_fail": retry_fail,
            "load_s": round(load_s, 1),
            "gen_s": round(gen_s, 1),
            "wall_s": round(wall_s, 1),
            "est_cost_usd": round(est_cost, 4),
        },
        "results": list(results_by_id.values()),
    }


@app.local_entrypoint()
def main() -> None:
    root = Path(__file__).resolve().parent.parent
    q = json.loads((root / "raw_data" / "step20_queue.json").read_text(encoding="utf-8"))
    items = q["qwen_items"]
    print(f"[*] Submitting {len(items):,} items to Qwen4-35B on Modal H100...")
    res = run_qwen4.remote(items)
    out = root / "raw_data" / "step20_qwen4_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
