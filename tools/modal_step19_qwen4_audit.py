"""
tools/modal_step19_qwen4_audit.py
=================================
Step 19 Phase 19A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step19_queue.json
(`qwen_items`) across 4 tracks:
  - missing_hatted_tdk
  - leaked_unhatted_tdk
  - missing_tdk_abbrev
  - dotted_rep_collision

Saves raw_data/step19_qwen4_audit.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step19_qwen4_audit.py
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

app = modal.App("turkspell-step19-qwen4-audit")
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
  * For track="missing_hatted_tdk":
    - "valid_tdk_common_add": valid TDK lowercase hatted word (e.g., "pişekâr", "pişekârlık", "babagân", "edirnekâri", "habeşî", "mağribî").
    - "valid_tdk_proper_only": genuine TDK proper noun requiring capitalization (e.g., "elâzığ" -> "Elâzığ", "hakkâri" -> "Hakkâri", "kâbe" -> "Kâbe", "mikâil" -> "Mikâil", "lâdik" -> "Lâdik", "milâs" -> "Milâs").
    - "archaic_or_errata_skip": obsolete, errata, or malformed entry that should not be added.
  * For track="leaked_unhatted_tdk":
    - "valid_noun_inflection_homograph": legitimate Turkish noun+possessive/accusative/plural inflection that happens to spell the same as an unhatted nispet adjective (e.g., "askeri" = onun askeri, "dini" = onun dini, "fikri" = onun fikri, "adedi" = onun adedi, "cevizi" = onun cevizi, "demiri" = onun demiri). MUST be kept accepted!
    - "illicit_unhatted_leak_tdk_only": unhatted spelling acceptable in Dil Derneği, but ILLICIT in strict TDK (e.g., "halen" for "hâlen", "haliyle" for "hâliyle", "daimi" for "daimî").
    - "illicit_unhatted_leak_both": unhatted derivative/spelling that is ILLICIT in BOTH TDK and DD (e.g., "alimce" for "âlimce", "amelilik" for "amelîlik", "ezelilik" for "ezelîlik", "fanilik" for "fanîlik", "ferdilik" for "ferdîlik", "gayriresmi" for "gayriresmî", "hayalilik" for "hayalîlik").
    - "uncertain": genuinely ambiguous.
  * For track="missing_tdk_abbrev":
    - "valid_tdk_abbrev_add": official single-token TDK abbreviation to add.
    - "multiword_skip": multi-word dotted abbreviation (e.g. "Arş. Gör.") handled separately.
    - "uncertain": ambiguous/rare.
  * For track="dotted_rep_collision":
    - "safe_abbrev_rep": safe REP mapping from missing-dot or wrong-case probe to official TDK dotted abbreviation (e.g., "Bşk" -> "Bşk.", "Uzm" -> "Uzm.", "Tümh" -> "Tümh.", "Müd" -> "Müd.", "geom" -> "geom.", "dilb" -> "dilb.", "DİLB." -> "dilb.", "BİY." -> "biy.", "ZOOL." -> "zool.").
    - "unsafe_common_word_collision": probe is a common Turkish word, valid typo for a very common word, or 1-letter ambiguity (e.g., "s" -> "s.", "biy" if common typo for "bir"/"bi", "fiz" if ambiguous).
    - "uncertain": ambiguous.
- "canonical": correct target spelling (e.g., "Elâzığ", "hâlen", "Bşk.").
- "note": brief 3-8 word TDK rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "1a:kâbe", "track": "missing_hatted_tdk", "token": "kâbe", "context": {"miss_tdk": True, "in_tdk_words": True}},
    {"id": "1b:askeri", "track": "leaked_unhatted_tdk", "token": "askeri", "context": {"hatted": "askerî", "kind": "lemma_twin", "in_dd": True, "morph_tdk": ["st:asker fl:..."]}},
    {"id": "1b:gayriresmi", "track": "leaked_unhatted_tdk", "token": "gayriresmi", "context": {"hatted": "gayriresmî", "kind": "lemma_twin", "in_dd": False, "morph_tdk": ["st:gayriresmi"]}},
    {"id": "2b:Bşk>Bşk.", "track": "dotted_rep_collision", "token": "Bşk", "context": {"target": "Bşk.", "kind": "missing_dot", "top1": "Bk", "anlam": "Başkan"}},
    {"id": "2b:s>s.", "track": "dotted_rep_collision", "token": "s", "context": {"target": "s.", "kind": "missing_dot", "top1": "S", "anlam": "Sayfa"}},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "1a:kâbe", "verdict": "valid_tdk_proper_only", "canonical": "Kâbe", "note": "Proper noun Kaaba, requires circumflex"},
    {"id": "1b:askeri", "verdict": "valid_noun_inflection_homograph", "canonical": "askeri", "note": "Valid possessive/acc of asker"},
    {"id": "1b:gayriresmi", "verdict": "illicit_unhatted_leak_both", "canonical": "gayriresmî", "note": "Requires nispet circumflex î"},
    {"id": "2b:Bşk>Bşk.", "verdict": "safe_abbrev_rep", "canonical": "Bşk.", "note": "Unambiguous missing-dot TDK abbrev"},
    {"id": "2b:s>s.", "verdict": "unsafe_common_word_collision", "canonical": "s", "note": "Single letter is too ambiguous"},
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
    q = json.loads((root / "raw_data" / "step19_queue.json").read_text(encoding="utf-8"))
    items = q["qwen_items"]
    print(f"[*] Submitting {len(items):,} items to Qwen4-35B on Modal H100...")
    res = run_qwen4.remote(items)
    out = root / "raw_data" / "step19_qwen4_audit.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} | meta={res['meta']}")
