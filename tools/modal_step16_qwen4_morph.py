"""
tools/modal_step16_qwen4_morph.py
=================================
Step 16 Phase 16A — Step 2:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 over raw_data/step16_suffix_queue.json
(`qwen_items`) to adjudicate whether each candidate stem + suffix pair represents
100% standard TDK-compliant productive morphology safe to add to tr.aff.

Saves raw_data/step16_qwen4_morph.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step16_qwen4_morph.py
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

app = modal.App("turkspell-step16-qwen4-morph")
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

SYSTEM_PROMPT = """You are a strict Turkish morphologist following official TDK (Türk Dil Kurumu) orthography and grammar.
For each input JSON item (`word`, `stem`, `suffix`, `stem_type`, `family`, `fw2`), output a JSON array of objects with exact fields:
- "word": exact input word
- "category": exactly one of:
  * "valid_tdk_morphology": 100% standard TDK-compliant inflected or derived Turkish word formed productively from `stem + suffix` (e.g., "yaparkenki", "yapanla", "olduğundandır", "yapılmışını", "yapamayış", "evdekindendir", "vazgeçilmezim", "yapacaklarımdaki").
  * "valid_nonstandard_or_archaic": understandable Turkish, but colloquial, slang, regional, redundant, or archaic/non-TDK (e.g., "olaraktan", "yaparaktan", "yapmağa", "vermeğe", "yapılabilinir", "edilebilinir", "annemgil", "dayımgil").
  * "valid_lexical_not_rule": valid Turkish word, compound, or loanword, NOT formed by a productive suffix rule on the guessed `stem` (e.g., "feragatname", "izahname", "steroidlerin", "kültürlerarası").
  * "typo_or_clitic_split": orthographic error, missing Turkish diacritic (ç/ğ/ı/ö/ş/ü/â/î/û), wrong voicing/harmony, or joined clitic like `de/da/ki/mı/mi` (e.g., "görmezden" typo, "yapiyor", "biliyorumki", "gelmis").
  * "proper_or_noise": proper name, brand, foreign word, URL fragment, or spam.
- "tdk_rule_safe": boolean — true ONLY if adding a general productive `suffix` rule to Hunspell `tr.aff` is grammatically valid in strict TDK Turkish without causing overgeneration. False for archaic/colloquial forms, lexical compounds, typos, or proper nouns.
- "note": brief 3-8 word linguistic explanation.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"word": "yaparkenki", "stem": "yap", "suffix": "arkenki", "stem_type": "verb", "family": "verb_kenki", "fw2": 254},
    {"word": "yapanla", "stem": "yap", "suffix": "anla", "stem_type": "verb", "family": "verb_an_instr_ki", "fw2": 135},
    {"word": "olaraktan", "stem": "ol", "suffix": "araktan", "stem_type": "verb", "family": "ctrl_arakten", "fw2": 997},
    {"word": "yapmağa", "stem": "yap", "suffix": "mağa", "stem_type": "verb", "family": "ctrl_maga", "fw2": 389},
    {"word": "yapılabilinir", "stem": "yap", "suffix": "ılabilinir", "stem_type": "verb", "family": "ctrl_ilabilinir", "fw2": 296},
    {"word": "annemgil", "stem": "anne", "suffix": "mgil", "stem_type": "noun", "family": "noun_kinship_gil", "fw2": 9},
    {"word": "feragatname", "stem": "feragat", "suffix": "name", "stem_type": "noun", "family": "tb_n_name", "fw2": 1033},
    {"word": "yapıyormu", "stem": "yap", "suffix": "ıyormu", "stem_type": "verb", "family": "tb_v_ıyormu", "fw2": 50},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "yaparkenki", "category": "valid_tdk_morphology", "tdk_rule_safe": True, "note": "Standard -rken + relative -ki"},
    {"word": "yapanla", "category": "valid_tdk_morphology", "tdk_rule_safe": True, "note": "Standard -An participle + instrumental -la"},
    {"word": "olaraktan", "category": "valid_nonstandard_or_archaic", "tdk_rule_safe": False, "note": "Colloquial redundant -tan after -arak"},
    {"word": "yapmağa", "category": "valid_nonstandard_or_archaic", "tdk_rule_safe": False, "note": "Archaic spelling; modern TDK uses yapmaya"},
    {"word": "yapılabilinir", "category": "valid_nonstandard_or_archaic", "tdk_rule_safe": False, "note": "Redundant double passive after -ebil"},
    {"word": "annemgil", "category": "valid_nonstandard_or_archaic", "tdk_rule_safe": False, "note": "Colloquial kinship plural -gil"},
    {"word": "feragatname", "category": "valid_lexical_not_rule", "tdk_rule_safe": False, "note": "Lexical Persian compound noun"},
    {"word": "yapıyormu", "category": "typo_or_clitic_split", "tdk_rule_safe": False, "note": "Question clitic mu must be separated"},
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
def adjudicate_chunk(items: list[dict], batch_size: int = 25) -> dict:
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

    def _mk_payload(b):
        return [
            {
                "word": it["word"],
                "stem": it["stem"],
                "suffix": it["suffix"],
                "stem_type": it["stem_type"],
                "family": it["family"],
                "fw2": it["fw2"],
            }
            for it in b
        ]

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
def main(batch_size: int = 25):
    queue_path = Path("raw_data/step16_suffix_queue.json")
    out_path = Path("raw_data/step16_qwen4_morph.json")
    queue_items = json.loads(queue_path.read_text(encoding="utf-8"))["qwen_items"]

    print("=" * 84)
    print(f"TURKSPELL STEP 16A: QWEN4-35B MORPHOTACTIC ADJUDICATION ({len(queue_items):,} items)")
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
