"""
tools/modal_step13_qwen4_audit.py
=================================
Step 13 Phase 13A:
Runs Qwen/Qwen4-35B-A3B-FP8 on Modal H100 across all 5,832 stems in
raw_data/step13_queue.json (1,370 existing C1..C4 + 4,462 candidates) to
adjudicate Turkish CompoundP3sg (-sI possessive compound) status and
plural devoicing behavior.

Saves raw_data/step13_qwen4_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step13_qwen4_audit.py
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

app = modal.App("turkspell-step13-qwen4-audit")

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

SYSTEM_PROMPT = """You are an expert Turkish morphologist following strict TDK (Türk Dil Kurumu) grammar and orthography.
You are auditing Turkish words ending in -ı/-i/-u/-ü to determine whether each word is a Turkish 3rd-person singular possessive compound (belirtisiz isim tamlaması kalıbında birleşik sözcük, Hunspell `CompoundP3sg` = C1..C4).

For each input item (`word`, `pos`, `fw_base`, `fw_c`, `fw_b`, `pl_c`, `pl_b`, `sg_c_loc`, `sg_b_loc`), output a JSON array of objects with exact fields:
- "word": exact input "word" string
- "role": one of:
  * "strict_compound_p3sg": True Turkish -(s)I possessive compound whose final vowel IS the 3sg possessive suffix. In Turkish it inflects ONLY as a possessive compound: plural uses -(l)ArI (stripping final -ı/-i/-u/-ü, stripping buffer -s-, and devoicing stem-final b->p, c->ç, d->t, ğ->k EXCEPT intrinsic d/ğ like soyadı/zeytinyağı/buzdağı -> soyadları/zeytinyağları/buzdağları), and singular cases take pronominal -n- (`adaçayları`, `adaçayında`, `adaçayını`; `buzdolapları`, `buzdolabında`; `denizanası -> denizanaları`, `denizanasında`; `gökcismi -> gökcisimleri`, `gökcisminde`; `başsağlığı -> başsağlıkları`, `başsağlığında`; `anadili -> anadilleri`, `anadilinde`; `bilinçaltı -> bilinçaltında`). Forms like `*adaçayılar`, `*adaçayıda`, `*adaçayısı`, `*buzdolabılar`, `*buzdolabıda`, `*buzdolabısı` are UNGRAMMATICAL.
  * "dual_compound_and_lexicalized": Rare word genuinely standard in BOTH paradigms (e.g. `denizaltı`: undersea `denizaltında/denizaltına` AND lexicalized submarine `denizaltılar/denizaltıda/denizaltısı`; `elebaşı`: `elebaşları` AND `elebaşısı`). Use ONLY when both forms are genuinely normal Turkish!
  * "regular_non_compound": NOT a CompoundP3sg! Takes ordinary `-lar/-ler`, `-da/-de`, `-sı/-si` (e.g. `-i` loanwords `teknoloji`, `ekonomi`, `akademi`, `müşteri`, `kategori`, `istihbari`, `hesabi`, `askeri`; lexicalized `ayakkabı`, `kahvaltı`, `tamsayı`, `ataerki`; simulative/verbal/agentive `-sı/-ıcı/-lı/-cı` like `eylemsi`, `heykelsi`, `demirsi`, `ayrıksı`, `dondurucu`, `arabulucu`, `başeczacı`, `akromegali`, `anomali`).
  * "corrupted_or_inflected_surface": NOT a citation lemma (an inflected surface word wrongly in dictionary like `bazıları`, `kontrolleri`, `geceleri`, `önceleri`, `başkaları`, `birileri`) or non-Turkish junk.
- "plural_stem_behavior":
  * "none" if role is "regular_non_compound" or "corrupted_or_inflected_surface"
  * "strip_v": drop final -ı/-i/-u/-ü before -ları/-leri (`adaçayı -> adaçayları`, `yayınevi -> yayınevleri`, `başörtüsü -> başörtüleri`)
  * "strip_sv": drop -s- + final vowel (`denizanası -> denizanaları`, `hanımelisi` / `kuşkonmaz...` / `acemlalesi -> acemlaleleri`)
  * "devoice_bcdg": devoice b->p, c->ç, d->t, ğ->k before -ları/-leri (`buzdolabı -> buzdolapları`, `ipucu -> ipuçları`, `alabalığı -> alabalıkları`, `ağustosböceği -> ağustosböcekleri`)
  * "keep_dg": keep intrinsic d or ğ without devoicing (`soyadı -> soyadları`, `zeytinyağı -> zeytinyağları`, `tereyağı -> tereyağları`, `buzdağı -> buzdağları`, `yanardağı -> yanardağları`, `üzümbağı -> üzümbağları`, `ortaçağı -> ortaçağları`)
- "confidence": "high", "medium", or "low".

Respond ONLY with a valid JSON array matching input length. No markdown fences or commentary."""

FEW_SHOT_USER = json.dumps([
    {"word": "adaçayı", "pos": "Noun", "fw_base": 3826, "fw_c": 420, "fw_b": 2, "pl_c": "adaçayları", "pl_b": "adaçayılar", "sg_c_loc": "adaçayında", "sg_b_loc": "adaçayıda"},
    {"word": "denizanası", "pos": "Noun", "fw_base": 1200, "fw_c": 500, "fw_b": 0, "pl_c": "denizanaları", "pl_b": "denizanasılar", "sg_c_loc": "denizanasında", "sg_b_loc": "denizanasıda"},
    {"word": "buzdolabı", "pos": "Noun", "fw_base": 9500, "fw_c": 45000, "fw_b": 15, "pl_c": "buzdolapları", "pl_b": "buzdolabılar", "sg_c_loc": "buzdolabında", "sg_b_loc": "buzdolabıda"},
    {"word": "zeytinyağı", "pos": "Noun", "fw_base": 24000, "fw_c": 12000, "fw_b": 0, "pl_c": "zeytinyağları", "pl_b": "zeytinyağılar", "sg_c_loc": "zeytinyağında", "sg_b_loc": "zeytinyağıda"},
    {"word": "denizaltı", "pos": "Noun", "fw_base": 6000, "fw_c": 22000, "fw_b": 4500, "pl_c": "denizaltları", "pl_b": "denizaltılar", "sg_c_loc": "denizaltında", "sg_b_loc": "denizaltıda"},
    {"word": "ayakkabı", "pos": "Noun", "fw_base": 59760, "fw_c": 109, "fw_b": 29100, "pl_c": "ayakkapları", "pl_b": "ayakkabılar", "sg_c_loc": "ayakkabında", "sg_b_loc": "ayakkabıda"},
    {"word": "heykelsi", "pos": "Adjective", "fw_base": 40, "fw_c": 0, "fw_b": 5, "pl_c": "heykelleri", "pl_b": "heykelsiler", "sg_c_loc": "heykelsinde", "sg_b_loc": "heykelside"},
    {"word": "tamsayı", "pos": "Noun", "fw_base": 413, "fw_c": 0, "fw_b": 91, "pl_c": "tamsayları", "pl_b": "tamsayılar", "sg_c_loc": "tamsayında", "sg_b_loc": "tamsayıda"},
    {"word": "kontrolleri", "pos": "Noun", "fw_base": 15534, "fw_c": 8206, "fw_b": 0, "pl_c": "kontrollerleri", "pl_b": "kontrolleriler", "sg_c_loc": "kontrollerinde", "sg_b_loc": "kontrolleride"},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "adaçayı", "role": "strict_compound_p3sg", "plural_stem_behavior": "strip_v", "confidence": "high"},
    {"word": "denizanası", "role": "strict_compound_p3sg", "plural_stem_behavior": "strip_sv", "confidence": "high"},
    {"word": "buzdolabı", "role": "strict_compound_p3sg", "plural_stem_behavior": "devoice_bcdg", "confidence": "high"},
    {"word": "zeytinyağı", "role": "strict_compound_p3sg", "plural_stem_behavior": "keep_dg", "confidence": "high"},
    {"word": "denizaltı", "role": "dual_compound_and_lexicalized", "plural_stem_behavior": "strip_v", "confidence": "high"},
    {"word": "ayakkabı", "role": "regular_non_compound", "plural_stem_behavior": "none", "confidence": "high"},
    {"word": "heykelsi", "role": "regular_non_compound", "plural_stem_behavior": "none", "confidence": "high"},
    {"word": "tamsayı", "role": "regular_non_compound", "plural_stem_behavior": "none", "confidence": "high"},
    {"word": "kontrolleri", "role": "corrupted_or_inflected_surface", "plural_stem_behavior": "none", "confidence": "high"},
], ensure_ascii=False)


def extract_json_array(text: str):
    if not text:
        return None
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        pass
    start = text.find("[")
    if start == -1:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == '"':
            in_str = not in_str
        elif not in_str:
            if ch == "[":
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
def audit_compound_p3sg(items: list[dict], batch_size: int = 30) -> dict:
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

    sampling_params = SamplingParams(temperature=0.0, max_tokens=2048)

    def _run_chat(convs):
        try:
            return llm.chat(
                messages=convs,
                sampling_params=sampling_params,
                chat_template_kwargs={"enable_thinking": False},
            )
        except TypeError:
            return llm.chat(messages=convs, sampling_params=sampling_params)

    def _payload(b):
        return [
            {
                "word": it["word"],
                "pos": it["pos"],
                "fw_base": it["fw_base"],
                "fw_c": it["fw_c"],
                "fw_b": it["fw_b"],
                "pl_c": it["forms"]["pl_c"],
                "pl_b": it["forms"]["pl_b"],
                "sg_c_loc": it["forms"]["sg_c_loc"],
                "sg_b_loc": it["forms"]["sg_b_loc"],
            }
            for it in b
        ]

    batches = [items[i : i + batch_size] for i in range(0, len(items), batch_size)]
    convs = [
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": json.dumps(_payload(b), ensure_ascii=False)},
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
        print(f"  Retrying {len(retry_items)} items (sub-batch=10)...")
        r_batches = [retry_items[i : i + 10] for i in range(0, len(retry_items), 10)]
        r_convs = [
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": FEW_SHOT_USER},
                {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
                {"role": "user", "content": json.dumps(_payload(rb), ensure_ascii=False)},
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
    print(f"[OK] Audited {len(ordered):,}/{len(items):,} in {gen_time:.1f}s (init_partial={len(failed_batches)}, retry_fail={retry_failures})")
    return {
        "model": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "gen_time_s": round(gen_time, 1),
        "parsed": len(ordered),
        "total_input": len(items),
        "init_partial": len(failed_batches),
        "retry_failures": retry_failures,
        "results": ordered,
    }


@app.local_entrypoint()
def main():
    root = Path(__file__).resolve().parent.parent
    q_path = root / "raw_data" / "step13_queue.json"
    out_path = root / "raw_data" / "step13_qwen4_results.json"

    data = json.loads(q_path.read_text(encoding="utf-8"))
    items = data["items"]

    print(f"[*] Submitting {len(items):,} stems to {MODEL_ID} on Modal H100...")
    t_wall = time.time()
    res = audit_compound_p3sg.remote(items, batch_size=30)
    wall_s = round(time.time() - t_wall, 1)

    # H100 cost ($3.95/hr = $0.0010972/s)
    est_cost = round((res["load_time_s"] + res["gen_time_s"]) * (3.95 / 3600.0), 4)
    role_counts = Counter(x.get("role") for x in res["results"])
    print("Role breakdown:", dict(role_counts))

    out = {
        "meta": {
            "model": res["model"],
            "gpu": res["gpu"],
            "load_time_s": res["load_time_s"],
            "gen_time_s": res["gen_time_s"],
            "wall_time_s": wall_s,
            "parsed": res["parsed"],
            "total_input": res["total_input"],
            "init_partial": res["init_partial"],
            "retry_failures": res["retry_failures"],
            "est_cost_usd": est_cost,
            "role_counts": dict(role_counts),
        },
        "results": res["results"],
    }
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Saved {out_path} in {wall_s:.1f}s (GPU cost ~${est_cost:.4f})")
