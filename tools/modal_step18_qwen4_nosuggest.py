"""
tools/modal_step18_qwen4_nosuggest.py
=====================================
Step 18 Phase 18A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step18_queue.json
(`qwen_items`) across 3 tracks:
  - typo_stem_collision
  - stray_non_authority_lower
  - empirical_short_spoilers

Saves raw_data/step18_qwen4_nosuggest.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step18_qwen4_nosuggest.py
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

app = modal.App("turkspell-step18-qwen4-nosuggest")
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

SYSTEM_PROMPT = """You are a strict Turkish lexicography and Hunspell dictionary quality expert following TDK (Türk Dil Kurumu) standards.
For each input JSON object (`id`, `track`, `token`, `context`), output a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict": exactly one of:
  * "ocr_typo_or_corrupt": OCR error, typo, doubled vowel/consonant artifact, or malformed spelling inside the dictionary (e.g., "bopluk" for "boşluk", "başbakman" for "başbakan", "façizm" for "faşizm", "endometrjyum" for "endometriyum", "apityalizm" for "kapitalizm", "cakacııık").
  * "stray_foreign_or_acronym": English/tech acronym, software name, or foreign junk that should NOT exist as a lowercase Turkish dictionary word (e.g., "aptx", "divx", "comex", "besys", "ectd", "bcta").
  * "archaic_rare_nosuggest_safe": genuine TDK/DD/scientific/musical/dialectal word that is very rare, archaic, provincial, or ultra-niche jargon — it should STAY accepted in the dictionary, but tagged NOSUGGEST so it never hijacks everyday typos (e.g., "him", "iğ", "ti", "co", "zait", "manika", "abran", "ahlaf", "baloz").
  * "valid_everyday_keep": real, recognizable everyday or standard modern Turkish word/inflection that must NOT be suppressed from suggestions (e.g., "okul", "gün", "ara", "ses", "banlanmak", "bütçelenmek").
  * "uncertain": genuinely ambiguous.
- "canonical": correct standard Turkish word if verdict is "ocr_typo_or_corrupt" or "stray_foreign_or_acronym" (e.g., "boşluk", "DivX"), else same as `token`.
- "note": brief 3-8 word rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "typo_stem_collision:bopluk", "track": "typo_stem_collision", "token": "bopluk", "context": {"fw2": 0, "neighbor": "boşluk", "neighbor_fw2": 22381, "in_tdk": True, "in_dd": False, "in_bs": False, "in_ca": False, "wins": 0}},
    {"id": "stray_non_authority_lower:divx", "track": "stray_non_authority_lower", "token": "divx", "context": {"fw2": 0, "neighbor": "", "neighbor_fw2": 0, "in_tdk": False, "in_dd": False, "in_bs": False, "in_ca": False, "wins": 0}},
    {"id": "empirical_short_spoilers:zait", "track": "empirical_short_spoilers", "token": "zait", "context": {"fw2": 656, "neighbor": "saat", "neighbor_fw2": 180000, "in_tdk": True, "in_dd": True, "in_bs": False, "in_ca": False, "wins": 2}},
    {"id": "stray_non_authority_lower:banlanmak", "track": "stray_non_authority_lower", "token": "banlanmak", "context": {"fw2": 0, "neighbor": "", "neighbor_fw2": 0, "in_tdk": False, "in_dd": False, "in_bs": False, "in_ca": False, "wins": 0}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "typo_stem_collision:bopluk", "verdict": "ocr_typo_or_corrupt", "canonical": "boşluk", "note": "OCR p/ş typo for boşluk"},
    {"id": "stray_non_authority_lower:divx", "verdict": "stray_foreign_or_acronym", "canonical": "DivX", "note": "Foreign video codec brand name"},
    {"id": "empirical_short_spoilers:zait", "verdict": "archaic_rare_nosuggest_safe", "canonical": "zait", "note": "Archaic Ottoman term; hijacks saat"},
    {"id": "stray_non_authority_lower:banlanmak", "verdict": "valid_everyday_keep", "canonical": "banlanmak", "note": "Common modern Turkish passive verb"},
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

    def build_prompts(batch_items: list[dict]) -> list[str]:
        prompts = []
        for i in range(0, len(batch_items), batch_size):
            chunk = batch_items[i : i + batch_size]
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
    prompts = build_prompts(items)
    outputs = llm.generate(prompts, sp)
    results_by_id: dict[str, dict] = {}
    for out in outputs:
        txt = out.outputs[0].text
        for rec in _extract_json_array(txt):
            if not isinstance(rec, dict):
                continue
            rid = rec.get("id")
            if rid and isinstance(rid, str):
                results_by_id[rid] = rec

    missing = [it for it in items if it["id"] not in results_by_id]
    init_partial = len(missing)
    retry_fail = 0
    if missing:
        print(f"[*] Retrying {len(missing)} missing items in smaller batches of 10...")
        retry_prompts = []
        for i in range(0, len(missing), 10):
            chunk = missing[i : i + 10]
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
            retry_prompts.append(p)
        r_outs = llm.generate(retry_prompts, sp)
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
    q = json.loads((root / "raw_data" / "step18_queue.json").read_text(encoding="utf-8"))
    items = q["qwen_items"]
    print(f"[*] Submitting {len(items):,} items to Qwen4-35B on Modal H100...")
    res = run_qwen4.remote(items)
    out = root / "raw_data" / "step18_qwen4_nosuggest.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
