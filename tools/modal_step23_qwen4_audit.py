"""
tools/modal_step23_qwen4_audit.py
=================================
Step 23 Phase 23A — Step 3 (Review-Only, Zero Benchmark Leakage):
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over:
  - Task A (Track 2): derived_proper_audit (760 capitalized plain-case heads)
  - Task B (Track 3): dual_case_proper_leaks (481 proper-dominant dual-case items)
  - Task C (Track 4): harmony mismatches where Bilge disagrees with current_harmony
    (margin >= 1.0) + ALL existing proper_harmony_overrides where Bilge disagrees
    + all BRAND_FLAG_MAP entries.

Saves raw_data/step23_qwen4_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step23_qwen4_audit.py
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

app = modal.App("turkspell-step23-qwen4-audit")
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
  * track="derived_proper_audit":
    - "true_derived_no_apos": TDK derived proper noun (demonym, nationality, language, religion, movement, pluralized family/group name) that MUST NOT take an apostrophe (e.g., `Adanalı`, `İstanbullu`, `Almanca`, `Atatürkçü`, `Türklük`, `Müslümanlık`, `Aliler`, `Türkçe`).
    - "root_proper_needs_apos": place/city/district/neighborhood/person/brand proper noun whose name merely HAPPENS to end in `-li/-lı/-lu/-lü/-ca/-ce/-ci/-cı/-lık/-lik` (e.g., `Salihli`, `Turgutlu`, `Tavşanlı`, `Sungurlu`, `Kadirli`, `Muratlı`, `Kapaklı`, `Ferizli`, `Söğütlü`, `Taraklı`, `Ereğli`, `Alice`, `Akkoyunlu`, `Karaelmas`) — MUST take an apostrophe (`Salihli'de`, `Turgutlu'da`).
    - "common_noun_keep": genuine common noun or adjective where un-apostrophed sentence-initial usage is normal (e.g., `Batılı`, `Doğulu`, `Erdemli`, `Aydınlık`, `Demirci`, `Ekinci`, `Bahçeli` if also common adjective — judge carefully: if overwhelmingly a Turkish town/place vs common adjective, pick the dominant TDK reality).
  * track="dual_case_proper_leaks":
    - "genuine_common_noun_keep_lower": REAL standard modern Turkish common noun/adjective/verb stem in TDK that MUST stay lowercase (e.g., `ağrı`, `deniz`, `güneş`, `kaya`, `demir`, `aydın`, `kartal`, `şahin`, `van`, `muş`, `kars`, `bolu`, `adana`? WAIT: `adana` is NOT a common noun — `adanmak` is a verb! `bolu` is NOT — `bol` is! `van` IS a town, `muş` IS a tree/proper!). Carefully check whether the LOWERCASE word itself is a genuine everyday Turkish common noun/adjective/verb.
    - "proper_only_purge_lower": the lowercase entry is NOT a genuine standard lowercase Turkish common noun/adjective/verb (e.g., acronym/brand like `hdmi`, `a-bomb`, tribe/region/person/place name wrongly lowercased like `akabe`, `acara`, `hakkari`, `istanbul`), so the lowercase entry is a leak that wrongly accepts un-apostrophed proper-noun inflections!
    - "archaic_or_rare_common_nosuggest": technically exists in TDK only as an archaic/dialectal/rare botanical/zoological term (keep in TDK but flag for review).
  * track="proper_harmony_audit":
    Output exact spoken Turkish vowel harmony class for apostrophe suffixes in "harmony":
    - "B": back-unrounded (`'a`, `'ın`, `'da`, `'ı` — or `'ya`, `'nın` if pronounced vowel-final; e.g., `Trump`, `Google`, `Apple`, `Biden`, `Musk`, `Kars`, `Van`)
    - "O": back-rounded (`'a`, `'un`, `'da`, `'u` — e.g., `YouTube`, `iPhone`, `Store`, `OneNote`, `Ronaldo`)
    - "F": front-unrounded (`'e`, `'in`, `'de`, `'i` — e.g., `Kemal`, `İsmail`, `Chelsea`, `Arsenal`, `Mac`, `Twitter`, `iPad`, `CarPlay`)
    - "U": front-rounded (`'e`, `'ün`, `'de`, `'ü` — e.g., `Erol`, `Nikol`, `Münih`? no `Münih` is F, `Köln` is U, `Gül` is U)
    And set "verdict" to one of:
    - "confirm_harmony": clear single Turkish spoken harmony class in "harmony"
    - "dual_harmony_ok": genuinely both pronunciations are common in Turkish (put primary in "harmony")
    - "uncertain": unclear foreign pronunciation
    And set "silent_e" to `true` if word ends in a silent English/French `-e` (e.g., `Google`, `Apple`, `iPhone`, `YouTube`, `Nike`, `Skype`, `OneNote`, `Store`, `Chelsea` no — `Chelsea` ends in `a`), else `false`.
- "harmony": "B" | "O" | "F" | "U" (for proper_harmony_audit only, else "").
- "silent_e": true | false (for proper_harmony_audit only, else false).
- "note": brief 3-7 word TDK/pronunciation rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "t2:Adanalı", "track": "derived_proper_audit", "token": "Adanalı", "context": {"cap_freq": 5000}},
    {"id": "t2:Turgutlu", "track": "derived_proper_audit", "token": "Turgutlu", "context": {"cap_freq": 4000}},
    {"id": "t3t:Deniz", "track": "dual_case_proper_leaks", "token": "Deniz", "context": {"lower": "deniz", "in_tdk_words": True}},
    {"id": "t3t:Hdmi", "track": "dual_case_proper_leaks", "token": "Hdmi", "context": {"lower": "hdmi", "in_tdk_words": False}},
    {"id": "t4:Apple", "track": "proper_harmony_audit", "token": "Apple", "context": {"current": "MULTI:B+F", "bilge_best": "B", "bilge_margin": 3.2}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "t2:Adanalı", "verdict": "true_derived_no_apos", "harmony": "", "silent_e": False, "note": "TDK demonym derived from Adana"},
    {"id": "t2:Turgutlu", "verdict": "root_proper_needs_apos", "harmony": "", "silent_e": False, "note": "Turkish district name ending in -lu"},
    {"id": "t3t:Deniz", "verdict": "genuine_common_noun_keep_lower", "harmony": "", "silent_e": False, "note": "Standard Turkish common noun (sea)"},
    {"id": "t3t:Hdmi", "verdict": "proper_only_purge_lower", "harmony": "", "silent_e": False, "note": "Acronym HDMI, not a common noun"},
    {"id": "t4:Apple", "verdict": "confirm_harmony", "harmony": "B", "silent_e": True, "note": "Pronounced epıl; silent-e back-unrounded"},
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
    q = json.loads((root / "raw_data" / "step23_queue.json").read_text(encoding="utf-8"))
    bilge = json.loads((root / "raw_data" / "step23_bilge_audit.json").read_text(encoding="utf-8"))
    t4_m = bilge["track4_metrics"]
    t2_m = bilge["track2_metrics"]

    items: list[dict] = []
    # Task A: Track 2 derived/root proper nouns (enrich context with Bilge apos_delta)
    for it in q["track2_derived_proper"]:
        w = it["token"]
        bm = t2_m.get(w, {})
        ctx = dict(it["context"])
        ctx["bilge_apos_delta"] = bm.get("apos_delta")
        items.append({
            "id": it["id"],
            "track": "derived_proper_audit",
            "token": w,
            "context": ctx,
        })

    # Task B: Track 3 dual-case proper leaks
    for it in q["track3_dual_case_leaks"]:
        items.append(it)

    # Task C: Track 4 harmony mismatches (margin >= 1.0) + ALL existing override disagreements + BRAND_FLAG_MAP
    t4_selected = []
    for it in q["track4_harmony_audit"]:
        w = it["token"]
        bm = t4_m.get(w, {})
        best = bm.get("best_harmony", "")
        margin = bm.get("margin", 0.0)
        cur = it["current_harmony"]
        ov = it["existing_override"]
        is_brand = "brand_flag_map" in it["reasons"]
        ov_disagree = bool(ov and best != ov)
        cur_disagree = (best != cur and margin >= 1.0)
        if is_brand or ov_disagree or cur_disagree:
            t4_selected.append({
                "id": it["id"],
                "track": "proper_harmony_audit",
                "token": w,
                "context": {
                    "current": cur,
                    "existing_override": ov,
                    "last_vowel": it["last_vowel"],
                    "is_silent_e_cand": it["is_silent_e_cand"],
                    "cap_freq": it["cap_freq"],
                    "bilge_best": best,
                    "bilge_margin": margin,
                    "bilge_mode": bm.get("mode"),
                    "silent_e_delta": bm.get("silent_e_delta"),
                },
            })
    items.extend(t4_selected)

    print(
        f"[*] Submitting {len(items):,} items to Qwen4-35B on Modal H100 "
        f"(T2={len(q['track2_derived_proper'])}, T3={len(q['track3_dual_case_leaks'])}, T4={len(t4_selected)})..."
    )
    res = run_qwen4.remote(items)
    out = root / "raw_data" / "step23_qwen4_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
