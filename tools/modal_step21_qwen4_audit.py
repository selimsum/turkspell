"""
tools/modal_step21_qwen4_audit.py
=================================
Step 21 Phase 21A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step21_queue.json
to audit high-frequency NoSuggest-locked proper nouns for safe unlocking.

Saves raw_data/step21_qwen4_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step21_qwen4_audit.py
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

app = modal.App("turkspell-step21-qwen4-audit")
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

SYSTEM_PROMPT = """You are a strict Turkish orthography and spell-checker ranking expert.
Each input item is a capitalized single-word proper noun (`token`) currently locked behind Hunspell NOSUGGEST (∰), with FineWeb-2 metadata (`cap_freq`, `cap_ratio`, `len`, `is_english`, `ed1_common_neighbors`).
Output a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict": one of:
  * "unlock_safe_proper": genuine Turkish or well-known global proper noun correctly spelled in Turkish (Turkish given name/surname, city/district/neighborhood, country/region, famous historical/cultural/scientific figure, major sports club, major global brand/platform like Bluetooth/YouTube/Microsoft/Google) that SHOULD appear in spell-checker suggestions (e.g., `Tayyip`, `Faruk`, `Kenan`, `Selahattin`, `Alper`, `Şenol`, `Mevlüt`, `Cüneyt`, `Sibel`, `İlker`, `Abdurrahman`, `Vladimir`, `Michael`, `Donald`, `David`, `Suudi`, `Sovyetler`, `Kürtler`).
  * "keep_ns_english_or_common_risk": English common word, foreign word fragment, or word with risky everyday Turkish/English collision that should NOT hijack suggestions (e.g., `Real`, `Server`, `Turkey`, `Air`, `Jean`, `House`, `Dan`, `Best`, `Live`, `Star`, `Plus`, `Jack`, `Home`, `Play`, `Blue`, `Black`, `White`, `Gold`, `Free`, `Open`, `Time`, `Word`, `Back`, `Down`, `Part`).
  * "keep_ns_misspelled_or_variant": misspelled, non-canonical Turkish casing/diacritic, or dotless abbreviation (e.g., `İnstagram` instead of `Instagram`, `Hz` without dot, ASCII-stripped proper noun like `Istabul`, `Ankar`).
  * "keep_ns_obscure_or_ambiguous": rare/obscure/regional/fictional/ambiguous name or low-utility entry best kept hidden behind NOSUGGEST.
- "note": brief 3-7 word rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "21:Tayyip", "token": "Tayyip", "context": {"cap_freq": 106518, "cap_ratio": 0.99, "len": 6, "is_english": False, "ed1_common_neighbors": []}},
    {"id": "21:Real", "token": "Real", "context": {"cap_freq": 24554, "cap_ratio": 0.85, "len": 4, "is_english": True, "ed1_common_neighbors": [{"w": "reel", "f": 9000}]}},
    {"id": "21:İnstagram", "token": "İnstagram", "context": {"cap_freq": 12864, "cap_ratio": 0.36, "len": 9, "is_english": False, "ed1_common_neighbors": []}},
    {"id": "21:Selahattin", "token": "Selahattin", "context": {"cap_freq": 20133, "cap_ratio": 0.99, "len": 10, "is_english": False, "ed1_common_neighbors": []}},
    {"id": "21:Server", "token": "Server", "context": {"cap_freq": 18024, "cap_ratio": 0.72, "len": 6, "is_english": True, "ed1_common_neighbors": [{"w": "serger", "f": 500}]}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "21:Tayyip", "verdict": "unlock_safe_proper", "note": "Major Turkish given name"},
    {"id": "21:Real", "verdict": "keep_ns_english_or_common_risk", "note": "Common English word near reel"},
    {"id": "21:İnstagram", "verdict": "keep_ns_misspelled_or_variant", "note": "Turkish dotted İ misspelling of Instagram"},
    {"id": "21:Selahattin", "verdict": "unlock_safe_proper", "note": "Common Turkish given name"},
    {"id": "21:Server", "verdict": "keep_ns_english_or_common_risk", "note": "English tech common noun"},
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
    q = json.loads((root / "raw_data" / "step21_queue.json").read_text(encoding="utf-8"))
    items = q["qwen_items"]
    print(f"[*] Submitting {len(items):,} items to Qwen4-35B on Modal H100...")
    res = run_qwen4.remote(items)
    out = root / "raw_data" / "step21_qwen4_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
