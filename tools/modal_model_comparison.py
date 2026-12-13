"""
tools/modal_model_comparison.py
================================
Head-to-head comparison of Modal LLM models for Turkish morphological analysis & rule mining.
Evaluates accuracy across:
  1. Lemma / Root extraction
  2. Part of Speech (POS)
  3. Phonological Attributes (Voicing, NoVoicing, LastVowelDrop, Doubling, InverseHarmony, CompoundP3sg)
  4. Derivation Depth & Category (0: inflection, 1-2: productive derivation, 3+: lexicalized lemma, null: typo/foreign)

Usage:
    modal run tools/modal_model_comparison.py
"""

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

app = modal.App("turkspell-model-comparison")

cache_volume = modal.Volume.from_name("turkspell-cache", create_if_missing=True)

vllm_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "vllm>=0.19.0",
        "huggingface-hub>=0.30.0",
    )
    .env({
        "HF_HOME": "/cache/huggingface",
        "HF_XET_HIGH_PERFORMANCE": "1",
        "VLLM_USE_DEEP_GEMM": "0",
        "VLLM_USE_FLASHINFER_SAMPLER": "0",
    })
)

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

SYSTEM_PROMPT = """You are an expert Turkish morphological analyzer and lexicographer (TDK & Dil Derneği standards).
Analyze each input Turkish word and return a JSON array of objects with the following fields:

1. "word": The exact input word.
2. "lemma":
   - For simple inflected words (derivation_depth = 0), return the dictionary root lemma in lowercase Turkish:
     * Strip case/plural/possessive/copula suffixes from nouns/adjectives (e.g., "kitabından" -> "kitap", "ağzını" -> "ağız", "alkolü" -> "alkol", "koda" -> "kod", "hakkını" -> "hak").
     * For inflected verbs (tense/person/mood/negation/converbs), return the infinitive with -mak/-mek (e.g., "yapıvermişlerdi" -> "yapıvermek", "gidiyordu" -> "gitmek").
   - For derived words (derivation_depth >= 1), return the derived stem dictionary headword (stripped of case/plural/possessive inflections):
     * e.g., "gözlükçüden" -> "gözlükçü", "yerelleştirmesi" -> "yerelleştirme", "okunabilirliği" -> "okunabilirlik", "sürdürülebilirliklerinden" -> "sürdürülebilirlik", "kurumsallaştırılması" -> "kurumsallaştırılma", "biyouyumluluk" -> "biyouyumluluk", "dijitalleşme" -> "dijitalleşme".
3. "base_root":
   - The underlying root word in TDK/Dil Derneği before derivational suffixes (e.g., for "gözlükçüden" -> "göz", "yerelleştirmesi" -> "yerel", "sürdürülebilirliklerinden" -> "sürmek", "kurumsallaştırılması" -> "kurum", "kitabından" -> "kitap").
4. "derivation_depth": Integer (0, 1, 2, or 3):
   - 0: Inflection only (no derivational suffixes on the lemma, or inherent compound like "gökkuşağı", or loanword stem like "osteoklast", "nörolojik", "biyouyumluluk").
   - 1: 1 derivational suffix layer on a Turkish base root (e.g., "uzay-lı", "göz-lük", "dijital-leşme").
   - 2: 2 derivational suffix layers on a Turkish base root (e.g., "göz-lük-çü", "yerel-leş-tirme", "okun-abil-irlik").
   - 3: 3 or more derivational suffix layers (e.g., "sür-dür-ül-ebilir-lik" -> 3, "kurum-sal-laş-tır-ılma" -> 3).
5. "pos": Part of speech of "lemma": one of 'Noun', 'Verb', 'Adjective', 'Adverb'.
6. "attributes": Phonological attributes of "lemma" (JSON list of strings from this exact set, or []):
   - 'Voicing': ONLY if "lemma" ends in p, ç, t, k and softens to b, c, d, ğ/g before a vowel suffix (e.g., "kitap" -> kitabı, "renk" -> rengi, "okunabilirlik" -> okunabilirliği, "sürdürülebilirlik" -> sürdürülebilirliği, "biyouyumluluk" -> biyouyumluluğu). Words ending in a vowel NEVER have Voicing.
   - 'NoVoicing': ONLY if "lemma" ends in p, ç, t, k, g and does NOT soften before a vowel suffix (e.g., "kod" does not end in p/ç/t/k so []; "ahlak" -> ahlakı has 'NoVoicing'; "sepet" -> sepeti has 'NoVoicing'; "osteoklast" -> osteoklastı has 'NoVoicing').
   - 'LastVowelDrop': ONLY if the narrow vowel (ı, i, u, ü) in the final syllable of "lemma" drops before a vowel suffix (e.g., "ağız" -> ağzı, "burun" -> burnu, "beyin" -> beyni).
   - 'Doubling': ONLY if the final consonant of "lemma" doubles before a vowel suffix (e.g., "hak" -> hakkı, "hat" -> hattı, "ret" -> reddi, "zam" -> zammı).
   - 'InverseHarmony': ONLY if the last vowel of "lemma" is a back vowel (a, ı, o, u, â, û) and the word takes front-vowel suffixes due to a palatal consonant (e.g., "alkol" -> alkolü, "rol" -> rolü, "saat" -> saati, "amiral" -> amirali).
   - 'CompoundP3sg': ONLY for compound nouns ending in an inherent 3rd-person singular possessive suffix -(s)I that inflect with pronominal 'n' (e.g., "gökkuşağı" -> gökkuşağını, "yıldızlararası" -> yıldızlararasında, "denizaltı").

Rules:
- If a word is a misspelling/typo (e.g., "orjinal", "yalnış", "herkez"), a brand/proper name ("google", "instagram"), or a foreign word, set "lemma": null, "base_root": null, "derivation_depth": null, "pos": null, "attributes": null, and provide the corrected Turkish word in "correction" if it is a typo (e.g., "orjinal" -> "orijinal", "yalnış" -> "yanlış") or null if foreign/brand.
- Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = 'Input: ["kitabımızdan", "yapıvermiş", "gözlükçüden", "sürdürülebilirlikleri", "alkolün", "orjinal", "google"]'
FEW_SHOT_ASSISTANT = """[
  {"word": "kitabımızdan", "lemma": "kitap", "base_root": "kitap", "derivation_depth": 0, "pos": "Noun", "attributes": ["Voicing"], "correction": null},
  {"word": "yapıvermiş", "lemma": "yapıvermek", "base_root": "yapmak", "derivation_depth": 1, "pos": "Verb", "attributes": [], "correction": null},
  {"word": "gözlükçüden", "lemma": "gözlükçü", "base_root": "göz", "derivation_depth": 2, "pos": "Noun", "attributes": [], "correction": null},
  {"word": "sürdürülebilirlikleri", "lemma": "sürdürülebilirlik", "base_root": "sürmek", "derivation_depth": 3, "pos": "Noun", "attributes": ["Voicing"], "correction": null},
  {"word": "alkolün", "lemma": "alkol", "base_root": "alkol", "derivation_depth": 0, "pos": "Noun", "attributes": ["InverseHarmony"], "correction": null},
  {"word": "orjinal", "lemma": null, "base_root": null, "derivation_depth": null, "pos": null, "attributes": null, "correction": "orijinal"},
  {"word": "google", "lemma": null, "base_root": null, "derivation_depth": null, "pos": null, "attributes": null, "correction": null}
]"""

# 25-word comprehensive Ground Truth covering all 4 architectural categories
GROUND_TRUTH = {
    # Category 1: Inflection & Phonological Attributes
    "kitabından":                {"lemma": "kitap",              "pos": "Noun",               "attrs": ["Voicing"],        "depth": [0]},
    "ağzını":                    {"lemma": "ağız",               "pos": "Noun",               "attrs": ["LastVowelDrop"],  "depth": [0]},
    "burnundan":                 {"lemma": "burun",              "pos": "Noun",               "attrs": ["LastVowelDrop"],  "depth": [0]},
    "alkolü":                    {"lemma": "alkol",              "pos": "Noun",               "attrs": ["InverseHarmony"], "depth": [0]},
    "amiralin":                  {"lemma": "amiral",             "pos": "Noun",               "attrs": ["InverseHarmony"], "depth": [0]},
    "hakkını":                   {"lemma": "hak",                "pos": "Noun",               "attrs": ["Doubling"],       "depth": [0]},
    "zammın":                    {"lemma": "zam",                "pos": "Noun",               "attrs": ["Doubling"],       "depth": [0]},
    "ahlakı":                    {"lemma": "ahlak",              "pos": "Noun",               "attrs": ["NoVoicing"],      "depth": [0]},
    "osteoklastlar":             {"lemma": "osteoklast",         "pos": "Noun",               "attrs": ["NoVoicing", []],  "depth": [0]},
    "gökkuşağı":                 {"lemma": "gökkuşağı",          "pos": "Noun",               "attrs": ["CompoundP3sg"],   "depth": [0]},
    "yıldızlararası":            {"lemma": "yıldızlararası",     "pos": ["Noun", "Adjective"],"attrs": ["CompoundP3sg"],   "depth": [0, 1]},
    "nörolojik":                 {"lemma": "nörolojik",          "pos": "Adjective",          "attrs": ["NoVoicing", []],  "depth": [0, 1]},
    # Category 2: 1-2 Level Productive Derivations
    "uzaylıların":               {"lemma": "uzaylı",             "pos": ["Noun", "Adjective"],"attrs": [],                 "depth": [1]},
    "dijitalleşme":              {"lemma": "dijitalleşme",       "pos": "Noun",               "attrs": [],                 "depth": [1, 2]},
    "yapıvermişlerdi":           {"lemma": "yapıvermek",         "pos": "Verb",               "attrs": [],                 "depth": [0, 1]},
    "gözlükçüden":               {"lemma": "gözlükçü",           "pos": "Noun",               "attrs": [],                 "depth": [2]},
    "yerelleştirmesi":           {"lemma": ["yerelleştirme", "yerelleştirmek"], "pos": ["Noun", "Verb"], "attrs": [],      "depth": [2]},
    "okunabilirliği":            {"lemma": "okunabilirlik",      "pos": "Noun",               "attrs": ["Voicing"],        "depth": [2, 3]},
    # Category 3: 3+ Level Lexicalized Derivations
    "sürdürülebilirliklerinden": {"lemma": "sürdürülebilirlik",  "pos": "Noun",               "attrs": ["Voicing"],        "depth": [3]},
    "kurumsallaştırılması":      {"lemma": ["kurumsallaştırılma", "kurumsallaştırmak", "kurumsallaştırılmak"], "pos": ["Noun", "Verb"], "attrs": [], "depth": [3]},
    "biyouyumluluk":             {"lemma": "biyouyumluluk",      "pos": "Noun",               "attrs": ["Voicing", []],    "depth": [0, 2, 3]},
    # Category 4: Typos, Foreign & Brands
    "orjinal":                   {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "orijinal"},
    "yalnış":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "yanlış"},
    "google":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None]},
    "instagram":                 {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None]},
    # --- Expanded 50 hard Turkish cases (Full-75) ---
    # Phonological attributes: Voicing, NoVoicing, InverseHarmony, LastVowelDrop, Doubling, Combos, CompoundP3sg
    "kanadını":                  {"lemma": "kanat",              "pos": "Noun",               "attrs": ["Voicing"],        "depth": [0]},
    "renginden":                 {"lemma": "renk",               "pos": "Noun",               "attrs": ["Voicing"],        "depth": [0]},
    "kâğıdı":                    {"lemma": "kâğıt",              "pos": "Noun",               "attrs": ["Voicing"],        "depth": [0]},
    "çocuğumuz":                 {"lemma": "çocuk",              "pos": "Noun",               "attrs": ["Voicing"],        "depth": [0]},
    "ağacında":                  {"lemma": "ağaç",               "pos": "Noun",               "attrs": ["Voicing"],        "depth": [0]},
    "hukukunu":                  {"lemma": "hukuk",              "pos": "Noun",               "attrs": ["NoVoicing"],      "depth": [0]},
    "sepetinde":                 {"lemma": "sepet",              "pos": "Noun",               "attrs": ["NoVoicing"],      "depth": [0]},
    "evrakını":                  {"lemma": "evrak",              "pos": "Noun",               "attrs": ["NoVoicing"],      "depth": [0]},
    "devletimiz":                {"lemma": "devlet",             "pos": "Noun",               "attrs": ["NoVoicing"],      "depth": [0]},
    "merakından":                {"lemma": "merak",              "pos": "Noun",               "attrs": ["NoVoicing"],      "depth": [0]},
    "saatinde":                  {"lemma": "saat",               "pos": "Noun",               "attrs": [["InverseHarmony"], ["InverseHarmony", "NoVoicing"]], "depth": [0]},
    "petrolünü":                 {"lemma": "petrol",             "pos": "Noun",               "attrs": ["InverseHarmony"], "depth": [0]},
    "kalbinden":                 {"lemma": "kalp",               "pos": "Noun",               "attrs": ["Voicing", "InverseHarmony"], "depth": [0]},
    "hayalini":                  {"lemma": "hayal",              "pos": "Noun",               "attrs": ["InverseHarmony"], "depth": [0]},
    "sembolüdür":                {"lemma": "sembol",             "pos": "Noun",               "attrs": ["InverseHarmony"], "depth": [0]},
    "şehrinde":                  {"lemma": "şehir",              "pos": "Noun",               "attrs": ["LastVowelDrop"],  "depth": [0]},
    "beynini":                   {"lemma": "beyin",              "pos": "Noun",               "attrs": ["LastVowelDrop"],  "depth": [0]},
    "affına":                    {"lemma": "af",                 "pos": "Noun",               "attrs": ["Doubling"],       "depth": [0]},
    "tıbbın":                    {"lemma": "tıp",                "pos": "Noun",               "attrs": ["Voicing", "Doubling"], "depth": [0]},
    "hissini":                   {"lemma": "his",                "pos": "Noun",               "attrs": ["Doubling"],       "depth": [0]},
    "denizaltında":              {"lemma": "denizaltı",          "pos": "Noun",               "attrs": ["CompoundP3sg"],   "depth": [0]},
    "buzdolabından":             {"lemma": "buzdolabı",          "pos": "Noun",               "attrs": ["CompoundP3sg"],   "depth": [0]},
    "anaokuluna":                {"lemma": "anaokulu",           "pos": "Noun",               "attrs": ["CompoundP3sg"],   "depth": [0]},
    "ayakkabısını":              {"lemma": "ayakkabı",           "pos": "Noun",               "attrs": ["CompoundP3sg"],   "depth": [0]},
    # Circumflex-bearing valid stems
    "rüzgârda":                  {"lemma": "rüzgâr",             "pos": "Noun",               "attrs": [],                 "depth": [0]},
    "hikâyesi":                  {"lemma": "hikâye",             "pos": "Noun",               "attrs": [],                 "depth": [0]},
    "dâhilerin":                 {"lemma": "dâhi",               "pos": ["Noun", "Adjective"],"attrs": [],                 "depth": [0]},
    # Productive & Deep Derivations
    "görünmezlikleri":           {"lemma": "görünmezlik",        "pos": "Noun",               "attrs": ["Voicing"],        "depth": [2, 3]},
    "uygulanabilirliği":         {"lemma": "uygulanabilirlik",   "pos": "Noun",               "attrs": ["Voicing"],        "depth": [2, 3]},
    "ölçülemezlik":              {"lemma": "ölçülemezlik",       "pos": "Noun",               "attrs": ["Voicing"],        "depth": [2, 3]},
    "bilinçlendirilmesi":        {"lemma": ["bilinçlendirilme", "bilinçlendirmek", "bilinçlendirilmek"], "pos": ["Noun", "Verb"], "attrs": [], "depth": [2, 3]},
    "evrenselleşmesi":           {"lemma": ["evrenselleşme", "evrenselleşmek"], "pos": ["Noun", "Verb"], "attrs": [], "depth": [2, 3]},
    "çekingenliklerinden":       {"lemma": "çekingenlik",        "pos": "Noun",               "attrs": ["Voicing"],        "depth": [2, 3]},
    "dayanıklılığı":             {"lemma": "dayanıklılık",       "pos": "Noun",               "attrs": ["Voicing"],        "depth": [2, 3]},
    "karşılaştırılabilir":       {"lemma": ["karşılaştırılabilir", "karşılaştırılabilmek", "karşılaştırmak"], "pos": ["Adjective", "Verb"], "attrs": [], "depth": [2, 3]},
    # Typos, Merged Compounds, Proper Nouns & Foreign
    "herkez":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "herkes"},
    "yanlız":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "yalnız"},
    "şöför":                     {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "şoför"},
    "antreman":                  {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "antrenman"},
    "gardrop":                   {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "gardırop"},
    "mahkum":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "mahkûm"},
    "sukut":                     {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "sükût"},
    "mütevazi":                  {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "mütevazı"},
    "terketti":                  {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "terk etti"},
    "farketti":                  {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "fark etti"},
    "herşey":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "her şey"},
    "birşey":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None], "correction": "bir şey"},
    "ankara":                    {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None]},
    "whatsapp":                  {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None]},
    "kubernetes":                {"lemma": None,                 "pos": None,                 "attrs": None,               "depth": [None]},
}

TEST_WORDS = list(GROUND_TRUTH.keys())
ORIGINAL_25_TRUTH = {k: GROUND_TRUTH[k] for k in TEST_WORDS[:25]}


def turkish_lower(s):
    if s is None:
        return None
    return (
        str(s)
        .replace("I", "ı")
        .replace("İ", "i")
        .replace("Î", "î")
        .replace("Â", "â")
        .replace("Û", "û")
        .lower()
    )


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


def score_results(results: list[dict], ground_truth: dict) -> dict:
    correct_lemma = 0
    correct_pos = 0
    correct_attrs = 0
    correct_depth = 0
    correct_corr = 0
    total_corr = 0
    total = len(ground_truth)
    details = []

    by_word = {turkish_lower(r.get("word", "")): r for r in results if isinstance(r, dict)}

    for word, gt in ground_truth.items():
        res = by_word.get(turkish_lower(word))
        has_corr = gt.get("correction") is not None
        if has_corr:
            total_corr += 1

        if res is None:
            details.append(f"  [MISS] {word} (missing from output)")
            continue

        pred_lemma = turkish_lower(res.get("lemma"))
        gt_lemmas = [turkish_lower(x) for x in gt["lemma"]] if isinstance(gt["lemma"], list) else [turkish_lower(gt["lemma"])]
        lemma_ok = pred_lemma in gt_lemmas

        pred_pos = res.get("pos")
        gt_pos = gt["pos"]
        pos_ok = (pred_pos in gt_pos) if isinstance(gt_pos, list) else (pred_pos == gt_pos)

        pred_attrs = sorted(res.get("attributes") or []) if res.get("attributes") is not None else None
        gt_attrs = gt["attrs"]
        if gt_attrs is None:
            attrs_ok = pred_attrs is None
        elif any(isinstance(x, list) for x in gt_attrs):
            acceptable = [sorted(x) if isinstance(x, list) else [x] for x in gt_attrs]
            attrs_ok = pred_attrs in acceptable
        else:
            attrs_ok = pred_attrs == sorted(gt_attrs)

        pred_depth = res.get("derivation_depth")
        depth_ok = pred_depth in gt["depth"]

        corr_ok = True
        if has_corr:
            pred_corr = turkish_lower(res.get("correction"))
            exp_corr = turkish_lower(gt["correction"])
            corr_ok = pred_corr == exp_corr
            if corr_ok:
                correct_corr += 1

        if lemma_ok:
            correct_lemma += 1
        if pos_ok:
            correct_pos += 1
        if attrs_ok:
            correct_attrs += 1
        if depth_ok:
            correct_depth += 1

        status = "PASS" if (lemma_ok and pos_ok and attrs_ok and corr_ok) else "FAIL"
        detail = f"  [{status}] {word:<26}"
        if not lemma_ok:
            detail += f" | lemma: '{res.get('lemma')}' (exp {gt['lemma']})"
        if not pos_ok:
            detail += f" | pos: '{pred_pos}' (exp {gt_pos})"
        if not attrs_ok:
            detail += f" | attrs: {res.get('attributes')} (exp {gt['attrs']})"
        if not depth_ok:
            detail += f" | depth: {pred_depth} (exp {gt['depth']})"
        if has_corr and not corr_ok:
            detail += f" | corr: '{res.get('correction')}' (exp '{gt['correction']}')"
        details.append(detail)

    return {
        "total": total,
        "lemma_acc": correct_lemma / total * 100 if total > 0 else 0,
        "pos_acc": correct_pos / total * 100 if total > 0 else 0,
        "attrs_acc": correct_attrs / total * 100 if total > 0 else 0,
        "depth_acc": correct_depth / total * 100 if total > 0 else 0,
        "corr_acc": correct_corr / total_corr * 100 if total_corr > 0 else 0,
        "corr_correct": correct_corr,
        "corr_total": total_corr,
        "perfect": sum(1 for d in details if "[PASS]" in d),
        "details": details,
    }


def _run_vllm_inference(model_id: str, batches: list[list[str]], is_qwen4: bool = False) -> dict:
    """Shared vLLM batched inference helper for Qwen3.6 and Qwen4 evaluation."""
    import torch
    from vllm import LLM, SamplingParams

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    total_words = sum(len(b) for b in batches)
    print(f"[*] Loading {model_id} with vLLM on {gpu_name} ({vram:.0f} GB VRAM) for {total_words} words ({len(batches)} batches)...")

    load_start = time.time()
    llm_kwargs = {
        "model": model_id,
        "max_model_len": 8192,
        "gpu_memory_utilization": 0.90,
        "trust_remote_code": True,
        "enforce_eager": True,
    }
    if is_qwen4:
        llm_kwargs["language_model_only"] = True
        llm_kwargs["enable_prefix_caching"] = True
    elif "Qwen3.5" in model_id or "Qwen3.6" in model_id:
        llm_kwargs["language_model_only"] = True

    while True:
        try:
            llm = LLM(**llm_kwargs)
            break
        except TypeError as exc:
            err = str(exc)
            dropped = False
            for opt in ("language_model_only", "enable_prefix_caching"):
                if opt in llm_kwargs and opt in err:
                    print(f"  [WARN] Retrying LLM init without unsupported kwarg '{opt}'")
                    llm_kwargs.pop(opt)
                    dropped = True
                    break
            if not dropped:
                raise

    load_time = time.time() - load_start
    print(f"  [{model_id}] Loaded in {load_time:.1f}s")

    all_conversations = [
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": f"Input: {json.dumps(batch, ensure_ascii=False)}"},
        ]
        for batch in batches
    ]

    sampling_params = SamplingParams(
        temperature=0.0,
        max_tokens=3072,
    )

    gen_start = time.time()
    try:
        outputs = llm.chat(
            messages=all_conversations,
            sampling_params=sampling_params,
            chat_template_kwargs={"enable_thinking": False},
        )
    except TypeError:
        outputs = llm.chat(
            messages=all_conversations,
            sampling_params=sampling_params,
        )
    gen_time = time.time() - gen_start

    parsed_all = []
    raw_outputs = []
    for batch_idx, out in enumerate(outputs, 1):
        resp = out.outputs[0].text
        raw_outputs.append(resp[:1500])
        parsed = extract_json_array(resp)
        if parsed and isinstance(parsed, list):
            parsed_all.extend(item for item in parsed if isinstance(item, dict) and item.get("word"))
        else:
            print(f"  [{model_id}] Warning: Batch {batch_idx} could not be parsed as JSON.")

    wps = round(total_words / gen_time, 2) if gen_time > 0 else 0.0
    print(f"  [{model_id}] Generated in {gen_time:.2f}s ({len(parsed_all)}/{total_words} items, {wps} words/s)")

    return {
        "model_id": model_id,
        "gpu": gpu_name,
        "vram_gb": round(vram, 1),
        "load_time_s": round(load_time, 1),
        "gen_time_s": round(gen_time, 2),
        "words_per_sec": wps,
        "raw_outputs": raw_outputs,
        "parsed": parsed_all,
    }


@app.function(
    image=vllm_image,
    gpu="H100",
    cpu=4.0,
    memory=32768,
    timeout=1800,
    volumes={"/cache": cache_volume},
)
def run_vllm_model_test(model_id: str, batches: list[list[str]]) -> dict:
    """Runs high-speed FP8 / MoE inference on Modal H100 GPU using vLLM."""
    return _run_vllm_inference(model_id, batches, is_qwen4=False)


@app.function(
    image=qwen4_image,
    gpu="H100",
    cpu=4.0,
    memory=65536,
    timeout=1800,
    volumes={"/cache": cache_volume},
)
def run_qwen4_model_test(model_id: str, batches: list[list[str]]) -> dict:
    """Runs Qwen4 FP8 inference on Modal H100 (64 GiB host RAM for PLE offload)."""
    return _run_vllm_inference(model_id, batches, is_qwen4=True)


@app.local_entrypoint()
def main():
    batches = [TEST_WORDS[i : i + 25] for i in range(0, len(TEST_WORDS), 25)]

    print("=" * 96)
    print(f"TURKSPELL MODAL GPU MODEL COMPARISON ({len(TEST_WORDS)} Hard Words across {len(batches)} Batches)")
    print("=" * 96)

    handles = [
        ("Qwen/Qwen3.6-35B-A3B-FP8", run_vllm_model_test.spawn("Qwen/Qwen3.6-35B-A3B-FP8", batches)),
        ("Qwen/Qwen4-35B-A3B-FP8", run_qwen4_model_test.spawn("Qwen/Qwen4-35B-A3B-FP8", batches)),
    ]
    for model_id, _ in handles:
        print(f"  Launched on H100: {model_id}")

    all_results = []
    output_path = Path("raw_data/model_comparison_results.json")

    for model_id, handle in handles:
        try:
            result = handle.get()
            all_results.append(result)
        except Exception as e:
            print(f"  [ERROR] {model_id} failed: {e}")

    print("\n" + "=" * 96)
    print("DETAILED EVALUATION RESULTS")
    print("=" * 96)

    summary_rows_25 = []
    summary_rows_75 = []
    for result in all_results:
        model_short = result["model_id"].split("/")[-1]
        parsed = result.get("parsed", [])
        scores_25 = score_results(parsed, ORIGINAL_25_TRUTH)
        scores_75 = score_results(parsed, GROUND_TRUTH)

        print(f"\n--- {model_short} (load {result['load_time_s']}s | gen {result['gen_time_s']}s | {result.get('words_per_sec', 0)} w/s) ---")
        print(f"  [Orig-25] Lemma {scores_25['lemma_acc']:.1f}% | POS {scores_25['pos_acc']:.1f}% | Attrs {scores_25['attrs_acc']:.1f}% | Depth {scores_25['depth_acc']:.1f}% | Corr {scores_25['corr_acc']:.1f}% | Perfect {scores_25['perfect']}/{scores_25['total']}")
        print(f"  [Full-75] Lemma {scores_75['lemma_acc']:.1f}% | POS {scores_75['pos_acc']:.1f}% | Attrs {scores_75['attrs_acc']:.1f}% | Depth {scores_75['depth_acc']:.1f}% | Corr {scores_75['corr_acc']:.1f}% ({scores_75['corr_correct']}/{scores_75['corr_total']}) | Perfect {scores_75['perfect']}/{scores_75['total']}")
        for d in scores_75["details"]:
            if "[FAIL]" in d or "[MISS]" in d:
                print(d)

        for target_list, sc in [(summary_rows_25, scores_25), (summary_rows_75, scores_75)]:
            target_list.append({
                "model": model_short,
                "lemma": f"{sc['lemma_acc']:.1f}%",
                "pos": f"{sc['pos_acc']:.1f}%",
                "attrs": f"{sc['attrs_acc']:.1f}%",
                "depth": f"{sc['depth_acc']:.1f}%",
                "corr": f"{sc['corr_acc']:.1f}%",
                "perfect": f"{sc['perfect']}/{sc['total']}",
                "load_s": f"{result['load_time_s']}s",
                "gen_s": f"{result['gen_time_s']}s",
                "wps": f"{result.get('words_per_sec', 0)}/s",
            })

    for label, rows in [("SUMMARY TABLE — ORIG-25", summary_rows_25), ("SUMMARY TABLE — FULL-75", summary_rows_75)]:
        print("\n" + "=" * 96)
        print(label)
        print("=" * 96)
        print(f"{'Model':<24} {'Lemma':>7} {'POS':>7} {'Attrs':>7} {'Depth':>7} {'Corr':>7} {'Perfect':>9} {'Load':>7} {'Gen':>7} {'Rate':>7}")
        print("-" * 96)
        for row in rows:
            print(
                f"{row['model']:<24} {row['lemma']:>7} {row['pos']:>7} "
                f"{row['attrs']:>7} {row['depth']:>7} {row['corr']:>7} "
                f"{row['perfect']:>9} {row['load_s']:>7} {row['gen_s']:>7} {row['wps']:>7}"
            )
    print("=" * 96)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\nFull results saved to {output_path}")
