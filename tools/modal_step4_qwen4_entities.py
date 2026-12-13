"""
tools/modal_step4_qwen4_entities.py
===================================
Step 4 Phase 4A:
Runs Qwen/Qwen4-35B-A3B-FP8 via vLLM on Modal H100 (64 GiB RAM for PLE offload)
to classify:
  1. 5,000 capitalized entity candidates -> proper_noun / compound_proper_head /
     tdk_forbidden_apostrophe / spam_gambling_or_noise + pronunciation harmony
  2. 1,000 abbreviation/acronym candidates -> valid_acronym / valid_dotted_abbrev /
     typo_abbrev / spam_or_noise + harmony

Saves output to raw_data/step4_qwen4_entities.json.

Usage:
  modal run tools/modal_step4_qwen4_entities.py
"""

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

app = modal.App("turkspell-step4-qwen4-entities")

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

PROPER_SYSTEM_PROMPT = """You are an expert Turkish lexicographer following strict TDK (Türk Dil Kurumu) orthography.
For each capitalized input item (with whether its lowercase form is in tr.dic, top corpus suffixes, and rejected examples), classify it and return a JSON array of objects with exact fields:
- "entity": exact input string
- "category": one of:
  * "proper_noun": genuine person/surname, place/country/city, team, institution, language/nationality base, brand, currency, or foreign proper name that takes Turkish apostrophe suffixes (e.g. "Erdoğan", "Galatasaray", "Fenerbahçe", "Trump", "Bitcoin", "Euro", "Putin", "Microsoft").
  * "compound_proper_head": lowercase-originated Turkish common noun/possessive headword used at the END of multi-word proper names so TDK requires an apostrophe in proper titles (e.g., "Bölgesi" in Marmara Bölgesi'nde, "İlçesi", "Köyü", "Günü", "Grubu", "Kupası", "Bayramı", "Festivali", "Şampiyonası", "Gazetesi", "Bölümü", "Fuarı", "Konseyi", "Örgütü", "Üniversitesi", "Meydanı", "Cadde", "Bey", "Paşa", "Hoca", "Efendi").
  * "tdk_forbidden_apostrophe": ordinary common noun, adjective, sentence-start word, derived nationality/language (-ça/-çe/-lı/-li/-lık/-lık suffix where TDK forbids apostrophes), or broken apostrophe artifact that should NOT take apostrophe suffixes in a spellchecker (e.g., "Başbakan", "Anayasa", "Türkçe", "İngilizce", "Gazete", "Hikaye", "Kur" from broken Kur'an).
  * "spam_gambling_or_noise": gambling/betting/casino/adult spam brands ("Casino", "Mostbet", "Betwinner", "Bets10", "Tipobet"), garbled OCR, URLs, random foreign stopwords, or gibberish.
- "harmony": Turkish PRONUNCIATION suffix vowel harmony for proper_noun ("back_unrounded" [a/ı], "back_rounded" [o/u], "front_unrounded" [e/i], "front_rounded" [ö/ü]), or null if not proper_noun. Watch English silent letters and pronunciation: "iPhone"->"back_rounded" (ayfon), "Bitcoin"->"front_unrounded" (bitkoin), "Store"->"back_rounded" (stor), "Euro"->"back_rounded" (yuro), "Trump"->"back_unrounded" (tramp), "Forex"->"front_unrounded" (foreks), "Nike"->"back_unrounded" (nayk), "Google"->"back_rounded" (gugıl/'da/'a).
- "needs_bilge_harmony": boolean (true for foreign names/brands/loans or ambiguous/silent-vowel pronunciation needing LM verification; false for obvious native Turkish phonology like "Erdoğan", "Galatasaray", "Kılıçdaroğlu").
- "confidence": "high", "medium", or "low".

Respond ONLY with a valid JSON array. No markdown fences or commentary."""

PROPER_FEW_SHOT_USER = json.dumps([
    {"entity": "Erdoğan", "has_lower_in_dic": False, "examples": ["Erdoğan'ın", "Erdoğan'a"]},
    {"entity": "Trump", "has_lower_in_dic": False, "examples": ["Trump'ın", "Trump'a"]},
    {"entity": "Bitcoin", "has_lower_in_dic": False, "examples": ["Bitcoin'in", "Bitcoin'i"]},
    {"entity": "Mostbet", "has_lower_in_dic": False, "examples": ["Mostbet'te", "Mostbet'in"]},
    {"entity": "Casino", "has_lower_in_dic": True, "examples": ["Casino'da", "Casino'nun"]},
    {"entity": "Bölgesi", "has_lower_in_dic": False, "examples": ["Bölgesi'nde", "Bölgesi'nin"]},
    {"entity": "Türkçe", "has_lower_in_dic": True, "examples": ["Türkçe'ye", "Türkçe'nin"]},
    {"entity": "Başbakan", "has_lower_in_dic": True, "examples": ["Başbakan'ın", "Başbakan'a"]},
    {"entity": "Bey", "has_lower_in_dic": True, "examples": ["Bey'in", "Bey'e"]},
], ensure_ascii=False)

PROPER_FEW_SHOT_ASSISTANT = json.dumps([
    {"entity": "Erdoğan", "category": "proper_noun", "harmony": "back_unrounded", "needs_bilge_harmony": False, "confidence": "high"},
    {"entity": "Trump", "category": "proper_noun", "harmony": "back_unrounded", "needs_bilge_harmony": True, "confidence": "high"},
    {"entity": "Bitcoin", "category": "proper_noun", "harmony": "front_unrounded", "needs_bilge_harmony": True, "confidence": "high"},
    {"entity": "Mostbet", "category": "spam_gambling_or_noise", "harmony": None, "needs_bilge_harmony": False, "confidence": "high"},
    {"entity": "Casino", "category": "spam_gambling_or_noise", "harmony": None, "needs_bilge_harmony": False, "confidence": "high"},
    {"entity": "Bölgesi", "category": "compound_proper_head", "harmony": "front_unrounded", "needs_bilge_harmony": False, "confidence": "high"},
    {"entity": "Türkçe", "category": "tdk_forbidden_apostrophe", "harmony": None, "needs_bilge_harmony": False, "confidence": "high"},
    {"entity": "Başbakan", "category": "tdk_forbidden_apostrophe", "harmony": None, "needs_bilge_harmony": False, "confidence": "high"},
    {"entity": "Bey", "category": "compound_proper_head", "harmony": "front_unrounded", "needs_bilge_harmony": False, "confidence": "high"},
], ensure_ascii=False)

ABBREV_SYSTEM_PROMPT = """You are an expert Turkish lexicographer specializing in TDK abbreviation and acronym orthography.
For each input candidate (with corpus examples and top suffixes), classify it and return a JSON array of objects with exact fields:
- "abbrev": exact input string
- "category": one of:
  * "valid_acronym": legitimate Turkish or international acronym/initialism/organization/ticker used in Turkish with apostrophe suffixes ("FETÖ", "YPG", "DEAŞ", "FED", "VİOP", "EYT", "NFT", "ETF", "URL", "GPU", "BİST", "GYO", "SEC", "TÜSİAD", "AFAD", "UEFA").
  * "valid_dotted_abbrev": legitimate standard TDK dotted abbreviation missing its trailing dot or already valid (prefer "typo_abbrev" if dots are wrong!).
  * "typo_abbrev": common misspelling of an abbreviation due to extra internal dots or wrong punctuation ("v.b" -> "vb.", "v.s" -> "vs.", "a.g.e" -> "a.g.e.", "s.a.v" -> "s.a.v.", "a.s" -> "a.s.", "c.c" -> "c.c.", "r.a" -> "r.a.").
  * "spam_or_noise": ordinary all-caps Turkish words ("ALICI", "SATICI", "ÖNEMLİ", "DİKKAT"), broken apostrophe stems ("Kur" from Kur'anı), spam/betting codes, URL fragments, or gibberish.
- "correction": exact TDK form if "typo_abbrev" (e.g., "vb.", "vs.", "a.g.e."), else null.
- "harmony": Turkish pronunciation harmony for valid_acronym ("back_unrounded" [a/ı/k/h], "back_rounded" [o/u], "front_unrounded" [e/i], "front_rounded" [ö/ü]), or null if not valid_acronym. Remember letter readings in Turkish ("FETÖ"->front_rounded, "YPG"->front_unrounded ye-pe-ge, "NFT"->front_unrounded en-ef-ti, "URL"->front_unrounded u-re-le, "GPU"->back_rounded ge-pe-u, "SEO"->back_rounded, "VİOP"->back_rounded, "AFAD"->back_unrounded, "FED"->front_unrounded, "DEAŞ"->back_unrounded).
- "confidence": "high", "medium", or "low".

Respond ONLY with a valid JSON array. No markdown fences or commentary."""

ABBREV_FEW_SHOT_USER = json.dumps([
    {"abbrev": "FETÖ", "is_dotted": False, "examples": ["FETÖ'nün", "FETÖ'den", "FETÖ'cü"]},
    {"abbrev": "v.b", "is_dotted": True, "examples": ["v.b"]},
    {"abbrev": "a.g.e", "is_dotted": True, "examples": ["a.g.e"]},
    {"abbrev": "VİOP", "is_dotted": False, "examples": ["VİOP'ta", "VİOP'un"]},
    {"abbrev": "ALICI", "is_dotted": False, "examples": ["ALICI'ya", "ALICI'nın"]},
    {"abbrev": "URL", "is_dotted": False, "examples": ["URL'yi", "URL'sini"]},
], ensure_ascii=False)

ABBREV_FEW_SHOT_ASSISTANT = json.dumps([
    {"abbrev": "FETÖ", "category": "valid_acronym", "correction": None, "harmony": "front_rounded", "confidence": "high"},
    {"abbrev": "v.b", "category": "typo_abbrev", "correction": "vb.", "harmony": None, "confidence": "high"},
    {"abbrev": "a.g.e", "category": "typo_abbrev", "correction": "a.g.e.", "harmony": None, "confidence": "high"},
    {"abbrev": "VİOP", "category": "valid_acronym", "correction": None, "harmony": "back_rounded", "confidence": "high"},
    {"abbrev": "ALICI", "category": "spam_or_noise", "correction": None, "harmony": None, "confidence": "high"},
    {"abbrev": "URL", "category": "valid_acronym", "correction": None, "harmony": "front_unrounded", "confidence": "high"},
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
    timeout=1800,
    volumes={"/cache": cache_volume},
)
def classify_step4_h100(proper_items: list[dict], abbrev_items: list[dict], batch_size: int = 40) -> dict:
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

    def _run_batched(items, payload_fn, sys_prompt, fs_u, fs_a, key_field):
        batches = [items[i : i + batch_size] for i in range(0, len(items), batch_size)]
        convs = [
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": fs_u},
                {"role": "assistant", "content": fs_a},
                {"role": "user", "content": json.dumps([payload_fn(it) for it in b], ensure_ascii=False)},
            ]
            for b in batches
        ]
        outs = _run_chat(convs)
        results = {}
        failed_batches = []
        for b, out in zip(batches, outs):
            parsed = extract_json_array(out.outputs[0].text)
            if parsed and isinstance(parsed, list):
                got_keys = set()
                for obj in parsed:
                    if isinstance(obj, dict) and obj.get(key_field):
                        results[obj[key_field]] = obj
                        got_keys.add(obj[key_field])
                missing_in_b = [it for it in b if it[key_field] not in got_keys]
                if missing_in_b:
                    failed_batches.append(missing_in_b)
            else:
                failed_batches.append(b)

        # Retry any failed/partial batches in smaller chunks of 10
        retry_failures = 0
        if failed_batches:
            retry_items = [it for fb in failed_batches for it in fb]
            print(f"  [*] Retrying {len(retry_items)} items from {len(failed_batches)} failed/partial batches (sub-batch=10)...")
            r_batches = [retry_items[i : i + 10] for i in range(0, len(retry_items), 10)]
            r_convs = [
                [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": fs_u},
                    {"role": "assistant", "content": fs_a},
                    {"role": "user", "content": json.dumps([payload_fn(it) for it in rb], ensure_ascii=False)},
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

        ordered = [results[it[key_field]] for it in items if it[key_field] in results]
        return ordered, len(failed_batches), retry_failures

    t1 = time.time()
    proper_res, p_fail1, p_fail_retry = _run_batched(
        proper_items,
        lambda it: {
            "entity": it["entity"],
            "has_lower_in_dic": it["has_lower_in_dic"],
            "examples": it.get("examples", [])[:3],
        },
        PROPER_SYSTEM_PROMPT,
        PROPER_FEW_SHOT_USER,
        PROPER_FEW_SHOT_ASSISTANT,
        "entity",
    )
    t2 = time.time()
    abbrev_res, a_fail1, a_fail_retry = _run_batched(
        abbrev_items,
        lambda it: {
            "abbrev": it["abbrev"],
            "is_dotted": it.get("is_dotted", False),
            "examples": it.get("examples", [])[:3],
        },
        ABBREV_SYSTEM_PROMPT,
        ABBREV_FEW_SHOT_USER,
        ABBREV_FEW_SHOT_ASSISTANT,
        "abbrev",
    )
    t3 = time.time()

    print(
        f"[OK] Proper: {len(proper_res)}/{len(proper_items)} in {t2-t1:.1f}s (init_partial={p_fail1}, retry_fail={p_fail_retry}); "
        f"Abbrev: {len(abbrev_res)}/{len(abbrev_items)} in {t3-t2:.1f}s (init_partial={a_fail1}, retry_fail={a_fail_retry})"
    )
    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "proper_gen_s": round(t2 - t1, 1),
        "abbrev_gen_s": round(t3 - t2, 1),
        "proper_retry_failures": p_fail_retry,
        "abbrev_retry_failures": a_fail_retry,
        "proper_results": proper_res,
        "abbrev_results": abbrev_res,
    }


@app.local_entrypoint()
def main(batch_size: int = 40):
    queue_path = Path("raw_data/step4_entities_queue.json")
    out_path = Path("raw_data/step4_qwen4_entities.json")
    q = json.loads(queue_path.read_text(encoding="utf-8"))
    proper_items = q["proper_entities"]
    abbrev_items = q["abbreviations"]

    print("=" * 84)
    print(f"TURKSPELL STEP 4A: QWEN4 CLASSIFICATION ({len(proper_items):,} proper, {len(abbrev_items):,} abbrevs)")
    print("=" * 84)

    res = classify_step4_h100.remote(proper_items, abbrev_items, batch_size=batch_size)
    out_path.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    p_cats = Counter(r.get("category") for r in res["proper_results"])
    a_cats = Counter(r.get("category") for r in res["abbrev_results"])
    print(f"\n[DONE] Saved {out_path}")
    print(f"  Proper classified: {len(res['proper_results'])}/{len(proper_items)} | cats={dict(p_cats.most_common())}")
    print(f"  Abbrev classified: {len(res['abbrev_results'])}/{len(abbrev_items)} | cats={dict(a_cats.most_common())}")


if __name__ == "__main__":
    pass
