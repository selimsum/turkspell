"""
tools/modal_step22_qwen4_audit.py
=================================
Step 22 Phase 22A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step22_queue.json
across 6 tracks, strictly enforcing TDK 2026 rules (explicitly marking
'İslâm' and archaic non-TDK circumflexes as INCORRECT).

Saves raw_data/step22_qwen4_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step22_qwen4_audit.py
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

app = modal.App("turkspell-step22-qwen4-audit")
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
CRITICAL RULE: "İslâm" is definitely INCORRECT under modern TDK 2026 (canonical: "İslam"). Never approve archaic non-TDK circumflex spellings such as "İslâm", "lâzım", "mânâ", "âyet", "belâ".

For each input JSON object (`id`, `track`, `token`, `context`), output a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict":
  * track="missing_proper_nouns":
    - "valid_proper_add": genuine Turkish or well-known global proper noun/brand missing from dictionary (e.g., `Erkan`, `Binali`, `PlayStation`, `Afad` only if Title-case proper noun — note acronyms like TBMM/KPSS are handled in another track). Put exact canonical casing in "canonical" and set "harmony" to one of "back_unrounded", "back_rounded", "front_unrounded", "front_rounded".
    - "typo_or_archaic_skip": misspelled, ASCII-stripped, inflected form, or archaic non-TDK spelling (e.g., `İslâm`, `Istanbul`, `Için`, `Türkiyenin`, `Covıd`).
    - "spam_or_junk_skip": gambling/spam/bot/obscure website name (e.g., `Mostbet`, `Binomo`, `Cepbank`).
  * track="titlecase_acronym_reps":
    - "safe_acronym_rep": Title-case acronym typo that unambiguously maps to ALL-CAPS official acronym in "canonical" (e.g., `Tbmm -> TBMM`, `Kpss -> KPSS`, `Tübitak -> TÜBİTAK`, `Ösym -> ÖSYM`, `Uefa -> UEFA`, `Toki -> TOKİ`, `Kktc -> KKTC`, `Afad -> AFAD`, `İşkur -> İŞKUR`, `Fetö -> FETÖ`).
    - "unsafe_collision_skip": Title-case word could be a genuine Turkish/proper word or ambiguous.
  * track="missing_modern_sci_words":
    - "valid_tdk_add": valid standard Turkish/TDK 2026 word or inflection missing from the dictionary.
    - "valid_universal_modern_add": legitimate modern/scientific/medical/tech loanword or compound widely used in Turkish (e.g., `hiperbarik`, `metformin`, `polivinil`, `vajinoplasti`, `biorezonans`, `aviatör`, `polyamid`, `ledli`) — add to Universal profile only.
    - "valid_proper_only": actually a proper noun/brand (e.g., `Selpak`, `Rafi`).
    - "typo_or_reject": misspelling, spam, archaic form, or invalid word (put standard fix in "canonical" if obvious).
  * track="tdk_dual_hatted_pairs":
    - "true_homograph_keep_both": genuine TDK 2026 minimal pair where unhatted and hatted have DISTINCT meanings (e.g., `kar`/`kâr`, `hal`/`hâl`, `adet`/`âdet`, `hakim`/`hâkim`, `ama`/`âmâ`, `alem`/`âlem`, `aşık`/`âşık`, `haya`/`hayâ`).
    - "illicit_unhatted_tdk_only": unhatted spelling is DD-only or incorrect in strict TDK 2026 (no distinct unhatted meaning).
    - "illicit_unhatted_both": unhatted spelling is incorrect in both TDK and DD.
    - "uncertain": genuinely ambiguous.
  * track="tdk_inflected_circumflex_leaks":
    - "valid_noun_inflection_homograph": legitimate noun+possessive/accusative/plural inflection that happens to spell identically (MUST keep accepted).
    - "illicit_unhatted_inflection_tdk_only": unhatted inflection incorrect under strict TDK 2026 (acceptable in DD).
    - "illicit_unhatted_inflection_both": unhatted inflection incorrect in both TDK and DD.
    - "uncertain": ambiguous.
  * track="archaic_hat_typos":
    - "safe_archaic_hat_rep": token uses an archaic/incorrect circumflex and should map to the TDK 2026 unhatted form in "canonical" (e.g., `İslâm -> İslam`, `mânâ -> mana`, `âyet -> ayet`, `belâ -> bela`).
    - "valid_hatted_keep": circumflex IS actually valid/required in Turkish (do NOT map away).
    - "unsafe_skip": ambiguous or junk.
- "canonical": exact canonical form (or original token if skip/uncertain).
- "harmony": (for valid_proper_add only, else "").
- "note": brief 3-7 word TDK rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "1ap:Erkan", "track": "missing_proper_nouns", "token": "Erkan", "context": {"cap_freq": 26801, "cap_ratio": 0.98}},
    {"id": "1ap:Mostbet", "track": "missing_proper_nouns", "token": "Mostbet", "context": {"cap_freq": 153397, "cap_ratio": 0.99}},
    {"id": "1aa:Tbmm>TBMM", "track": "titlecase_acronym_reps", "token": "Tbmm", "context": {"target": "TBMM", "cap_freq": 47834, "top3": ["TBMM"]}},
    {"id": "1b:metformin", "track": "missing_modern_sci_words", "token": "metformin", "context": {"freq": 465, "in_tdk_2026": False}},
    {"id": "2a:kar>kâr", "track": "tdk_dual_hatted_pairs", "token": "kar", "context": {"hatted": "kâr"}},
    {"id": "2c:İslâm>İslam", "track": "archaic_hat_typos", "token": "İslâm", "context": {"target": "İslam", "freq": 25322}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "1ap:Erkan", "verdict": "valid_proper_add", "canonical": "Erkan", "harmony": "back_unrounded", "note": "Common Turkish male given name"},
    {"id": "1ap:Mostbet", "verdict": "spam_or_junk_skip", "canonical": "Mostbet", "harmony": "", "note": "Online betting spam site"},
    {"id": "1aa:Tbmm>TBMM", "verdict": "safe_acronym_rep", "canonical": "TBMM", "harmony": "", "note": "Official Turkish parliament acronym"},
    {"id": "1b:metformin", "verdict": "valid_universal_modern_add", "canonical": "metformin", "harmony": "", "note": "Standard medical drug name"},
    {"id": "2a:kar>kâr", "verdict": "true_homograph_keep_both", "canonical": "kar", "harmony": "", "note": "snow (kar) vs profit (kâr)"},
    {"id": "2c:İslâm>İslam", "verdict": "safe_archaic_hat_rep", "canonical": "İslam", "harmony": "", "note": "TDK 2026 spells İslam without circumflex"},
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
    q = json.loads((root / "raw_data" / "step22_queue.json").read_text(encoding="utf-8"))
    items = q["qwen_items"]
    print(f"[*] Submitting {len(items):,} items to Qwen4-35B on Modal H100...")
    res = run_qwen4.remote(items)
    out = root / "raw_data" / "step22_qwen4_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
