#!/usr/bin/env python3
"""Curate and apply clean Step 5 modern Turkish lemmas and proper nouns.

Reads raw_data/step5_proposed_lexicon.json and produces:
  - lexicons/modern_turkish_lexicon.json (hand-audited TDK-compatible + universal-only lemmas)
  - updates lexicons/custom_names.json with audited Step 5 proper nouns (tagged NoSuggest)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TURKSPELL_DIR = Path(__file__).resolve().parent.parent


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


# Hand-audited TDK-compatible common/scientific/medical/modern lemmas (Step 5 Phase 5B)
TDK_COMMON_ALLOWLIST = [
    "bonus", "mod", "kovid", "pilates", "metabolik", "vegan", "aloe", "ikonik",
    "botoks", "parsiyel", "vajinismus", "biyometrik", "epoksi", "inflamatuar",
    "inflamatuvar", "pelvik", "serotonin", "kanvas", "amoled", "bipolar",
    "numeroloji", "anabolik", "proaktif", "provokatif", "vinil", "argan",
    "badminton", "magnet", "mezoterapi", "fetal", "romatoid", "peluş",
    "polikistik", "volatilite", "ketojenik", "pnömatik", "vasküler", "servo",
    "teflon", "krupiyer", "kreatin", "reiki", "renal", "melatonin", "folikül",
    "rinoplasti", "rekonstrüktif", "oksidatif", "önyükleme", "pleksi",
    "pnömoni", "melanin", "kraft", "kortikosteroid", "varikosel", "marksizm",
    "biotin", "endometriozis", "sebum", "abdominal", "teleskopik",
    "osteoartrit", "jinekomasti", "adrenal", "multidisipliner", "progresif",
    "doppler", "erektil", "istihbari", "lupus", "nefroloji", "salmonella",
    "mikrobiyal", "atopik", "numerolojik", "veteran", "pürülan", "prolaktin",
    "karpal", "eşanjör", "atrofi", "astral", "spontan", "konjonktürel",
    "vital", "oksitosin", "defekt", "enfeksiyöz", "difüzör", "radyal",
    "prebiyotik", "polifenol", "flavonoid", "psikoterapist", "tromboflebit",
    "antihistaminik", "ventrikül", "obstrüktif", "hipotiroidi", "toksisite",
    "empatik", "sistolik", "makaron", "botulinum", "galaktik", "glutatyon",
    "kreatinin", "dejeneratif", "retinol", "distopik", "periodontal",
    "seboreik", "vitiligo", "pelet", "foliküler", "atriyal", "kolorektal",
    "turunçgil", "kontinental", "moringa", "polikarbonat", "aerosol",
    "fraksiyonel", "anoreksiya", "aspir", "itirazen", "parasetamol",
    "peptit", "ibuprofen", "modal", "flan", "holokost", "psikotik",
    "refleksoloji", "ventriküler", "kovalent", "lamina", "makula", "antişok",
    "bonsai", "distal", "hipoalerjenik", "işgören", "kiosk", "multivitamin",
    "elastan", "hegemonik", "fiks", "ankilozan", "distopya", "minimalizm",
    "propilen", "angina", "nöropati", "atomizer", "kegel", "hipertiroidi",
    "gastronomik", "spondilit", "aktüatör", "epidermis", "homofobik",
    "triptofan", "volatil", "komünal", "vajen", "riboflavin", "hibiskus",
    "sıbyan", "realistik", "hipertrofi", "kromozomal", "immünoterapi",
    "amniyosentez", "hiperplazi", "fokal", "gestasyonel", "fenolik", "hanif",
    "fahrenheit", "politeknik", "pnömokok", "künt", "koaksiyel", "orbital",
    "resepsiyonist", "makrofaj", "enduro", "kavitasyon", "postoperatif",
    "homeopati", "karakterizasyon", "sitokin", "artroskopi", "agar",
    "emprenye", "terminatör", "hipertansif", "broker", "askorbik",
    "finansör", "spektral", "koenzim", "apartheid", "biyoteknolojik",
    "pesto", "stalinist", "risalet", "antisosyal", "flanş", "preeklampsi",
    "tonsillit", "papilloma", "interkom", "episkopos", "emülatör",
    "keratokonus", "hidroksi", "kapasitör", "margarita", "prekast",
    "deformite", "monomer", "proksimal", "lutein", "parenteral", "nebula",
    "otomatize", "sukuk", "platelet", "statin", "invertör", "psikodinamik",
    "ginkgo", "otozomal", "estetisyen", "flakon", "polio", "taurin",
    "amniyotik", "hemorajik", "neopren", "trigeminal", "rejeneratif",
    "mektubat", "brutal", "lambda", "padel", "entegratör", "stenoz", "viola",
    "bronşiyal", "mantra", "aşura", "nautilus", "spirulina", "trizomi",
    "brokerlik", "radius", "diyastolik", "antistatik", "retinopati",
    "fibröz", "operatif", "transeksüel", "obstetrik", "perkütan",
    "hiperglisemi", "konektör", "dron", "valgus", "glutamat", "agave",
    "dharma", "fenilketonüri", "epilatör", "siesta", "biyoyakıt",
    "mastektomi", "histogram", "seksiyonel", "plevral", "monokrom",
    "vejetatif", "intestinal", "kontraseptif", "hipnoterapi", "aspartam",
    "kolposkopi", "ultrasonografi", "illüstratör", "stoma", "admiral",
]

BILGE_GEMS_ALLOWLIST = [
    "resveratrol", "pantenol", "stanozolol", "oksipital", "sakral",
    "ürogenital", "geriatrik", "şamanik", "fekal", "nazolabial",
    "parietal", "vertikal", "endotrakeal", "osmotik", "gastroözofageal",
    "inguinal", "epistemik", "apikal", "fobik", "linolenik", "ventral",
    "multifokal", "kranial", "transfobik", "duktal", "miyokardiyal",
    "nefrotik",
]

RESCUED_NON_COMPOUNDS_ALLOWLIST = [
    "formula", "mental", "dental", "stokastik", "paraben", "mentorluk",
    "herpes", "mobilite", "konjenital", "ekstremite", "radyofrekans",
    "bilirubin", "hamster", "silika", "başkomiser", "sepsis", "editöryal",
    "toraks", "kontür", "kompresyon", "paramedik", "postür",
    "kriptografik", "karnitin", "termostatik", "ekoturizm", "biletleme",
    "lenfödem", "kundalini", "heparin", "gazbeton", "milyonuncu",
    "hezarfen", "asidoz", "fraktal", "narsistik", "linoleik", "laktat",
    "lipoprotein", "prototipleme", "kapiller", "retinal", "holter", "bulimi",
]

VERBS_TDK_ALLOWLIST = [
    "filtrelemek", "fiyatlamak", "kargolamak", "kombinlemek", "netlemek",
    "sağlıklaştırmak", "betonlamak", "maliyetlemek", "tadımlamak",
]

UNIVERSAL_ONLY_ALLOWLIST = [
    "ultra", "mega", "blog", "retro", "kardiyo", "tekno", "karaoke",
    "bonuslu", "bitcoin", "zumba", "altcoin", "token", "keto", "hidro",
    "modlu", "barista", "termo", "gif", "ponzi", "supra", "tetris",
    "dermapen", "kuir", "pofuduk", "agro", "bluray", "minibar",
    "duşakabin", "burger", "avatar", "botnet", "hacklemek", "editlemek",
]

ADJECTIVE_POS_OVERRIDES = {
    "emprenye": "Adjective",
    "otomatize": "Adjective",
    "detoksifiye": "Adjective",
    "kolonize": "Adjective",
    "ekstrakte": "Adjective",
}

TRUE_NOVOICING_STEMS = {
    "magnet", "kraft", "osteoartrit", "defekt", "tromboflebit",
    "polikarbonat", "peptit", "holokost", "kiosk", "spondilit", "pnömokok",
    "resepsiyonist", "stalinist", "tonsillit", "prekast", "platelet",
    "glutamat", "biyoyakıt", "laktat", "botnet", "antişok", "künt",
    "preeklampsi",  # consonant check below handles non-[pçtk] safely anyway
}

VERIFIED_INVERSE_HARMONY_OL_UL = {
    "parasetamol", "resveratrol", "pantenol", "polifenol", "retinol",
    "aerosol", "stanozolol",
}
VERIFIED_INVERSE_HARMONY_AL = {
    "fetal", "abdominal", "adrenal", "mikrobiyal", "vital", "atriyal",
    "kolorektal", "komünal", "antisosyal", "proksimal", "otozomal",
    "brutal", "bronşiyal", "intestinal", "admiral", "oksipital", "sakral",
    "ürogenital", "fekal", "nazolabial", "parietal", "vertikal",
    "endotrakeal", "gastroözofageal", "inguinal", "apikal", "ventral",
    "multifokal", "kranial", "duktal", "miyokardiyal",
}
VERIFIED_INVERSE_HARMONY = VERIFIED_INVERSE_HARMONY_OL_UL | VERIFIED_INVERSE_HARMONY_AL

# Capitalized Turkish/historical proper names rescued from clean_lemmas / splittable_compounds_audit
RESCUED_PROPER_NAMES = [
    "Namık", "Zuhal", "Figen", "Vehbi", "Necla", "Nazif", "Avşa", "Raif",
    "Emevi", "Eyfel", "Somer", "Levant", "Hasip", "Vasip", "Cezmi", "Aksel",
    "Ötüken", "Aztek", "Melahat", "Viking", "Kelt", "Bensu", "Bengal", "Saros",
    "Etem", "Ravza", "Tendürek", "Memlük", "Preveze", "Ziver", "Madra",
    "Hülagü", "Üstünel", "Lidyalı", "Boğaç", "Köstendil", "Hevsel", "İskit",
    "Sünnî", "Hanefî", "Şafiî", "Şiî", "Ezidi", "İslamiyet", "Çerkes",
    "Kadriye", "Gülhane", "Dedeman", "Ruhsar", "Kırdar", "Kamalak", "Kezban",
    "Kaçkar", "Kayacan", "Burgaz", "Pakize", "Abuzer", "Taşucu", "Bilfen",
    "Esenyalı", "Felahiye", "Balmumcu", "Devrekani", "Hasdal",
]

EXCLUDED_HATTED_NAMES = {
    "Ebû", "Cevât", "Nûr", "Kemâl", "Celâl", "Sâlih", "Saîd", "Fâtih",
    "Alâeddin", "Hâlid", "İbrâhim", "Şâfiî", "Dâvud", "Yûnus", "Sâbit",
    "İsrâ", "Mahmûd",
}
EXCLUDED_ARCHAIC_VOICED_NAMES = {
    "Seyyid", "Bayezid", "Habib", "Fuad", "Regaib", "İttihad", "Cevad",
    "Zahid", "Samed", "Raşid", "Reşid", "Vahid", "Abdulhamid", "Reşad",
    "Ferid", "Tayyib", "Galib", "Eyyub", "Musab", "Tüfad", "Kodfab",
}
EXCLUDED_NOISE_PROPER_NAMES = {
    "OCA", "DAEŞ", "TÜBİTAK", "ABD", "HaberTürk",
    "Sekabet", "Paygiga", "Tamambet", "Rivalo",
    "Abdül", "İbni", "Ekber", "Resulullah", "Fetullah",
    "Atas", "Husiler", "Ezidiler", "Hepa",
}
RE_SPAM_PROPER = re.compile(r"(bet|casino|slot|bahis|giga|vip)$", re.IGNORECASE)
TURKISH_TITLE_RE = re.compile(
    r"^[ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZÂÎÛ][abcçdefgğhıijklmnoöprsştuüvyzâîû]{2,}$"
)


def load_source_existing_lower() -> set[str]:
    """Return lowercase lemmas present in pre-Step-5 source lexicons (idempotent across rebuilds)."""
    existing = set()
    for rel in (
        "raw_data/tdk_words.txt",
        "raw_data/dil_dernegi_words.txt",
    ):
        p = TURKSPELL_DIR / rel
        if p.exists():
            with open(p, encoding="utf-8") as f:
                for line in f:
                    w = line.strip().split("/")[0].split(" (")[0]
                    if w:
                        existing.add(tr_lower(w))
    for rel in (
        "lexicons/custom_entries.json",
        "lexicons/bilim_sanat_lexicon.json",
    ):
        p = TURKSPELL_DIR / rel
        if p.exists():
            with open(p, encoding="utf-8") as f:
                for item in json.load(f):
                    lem = item.get("lemma", "").strip()
                    if lem:
                        existing.add(tr_lower(lem))
    abbr_p = TURKSPELL_DIR / "lexicons" / "custom_abbreviations.json"
    if abbr_p.exists():
        with open(abbr_p, encoding="utf-8") as f:
            for item in json.load(f):
                lem = item.get("lemma", "").strip()
                if lem and lem.islower():
                    existing.add(tr_lower(lem))
    zem_p = TURKSPELL_DIR / "lexicons" / "zemberek_lexicon.json"
    if zem_p.exists():
        with open(zem_p, encoding="utf-8") as f:
            for item in json.load(f):
                lem = item.get("lemma", "").strip()
                if lem and tr_lower(lem) in existing:
                    existing.add(tr_lower(lem))
    # Also exclude entries already covered in legitimate_missed_words / extra_authority_headwords
    wl_p = TURKSPELL_DIR / "lexicons" / "build_wordlists.json"
    if wl_p.exists():
        with open(wl_p, encoding="utf-8") as f:
            wl = json.load(f)
        for key in ("legitimate_missed_words", "extra_authority_headwords"):
            for w in wl.get(key, []):
                existing.add(tr_lower(w.split("/")[0]))
    return existing


def load_authority_sets() -> set[str]:
    auth = set()
    for fn in ("tdk_words.txt", "dil_dernegi_words.txt"):
        p = TURKSPELL_DIR / "raw_data" / fn
        if p.exists():
            with open(p, encoding="utf-8") as f:
                for line in f:
                    w = line.strip().split("/")[0].split(" (")[0]
                    if w:
                        auth.add(tr_lower(w))
    return auth


def main() -> None:
    src_path = TURKSPELL_DIR / "raw_data" / "step5_proposed_lexicon.json"
    with open(src_path, encoding="utf-8") as f:
        proposed = json.load(f)

    with open(TURKSPELL_DIR / "lexicons" / "bad_stems.json", encoding="utf-8") as f:
        bad_stems = {tr_lower(w) for w in json.load(f)}

    existing_dic_lower = load_source_existing_lower()
    authority_lower = load_authority_sets()

    # Lookup map for proposed candidates (to retrieve pos, attributes, freq)
    cand_map: dict[str, dict] = {}
    for x in proposed.get("clean_lemmas", []):
        lem = tr_lower(x["lemma"])
        cand_map[lem] = {
            "lemma": lem,
            "pos": x.get("pos", "Noun"),
            "attributes": list(x.get("attributes", [])),
            "freq": int(x.get("total_freq", 0)),
        }
    for x in proposed.get("splittable_compounds_audit", []):
        lem = tr_lower(x["lemma"])
        if lem not in cand_map:
            cand_map[lem] = {
                "lemma": lem,
                "pos": x.get("pos", "Noun"),
                "attributes": list(x.get("attributes", [])),
                "freq": int(x.get("freq", x.get("total_freq", 0))),
            }
    for x in proposed.get("bilge_attribute_corrections", []):
        lem = tr_lower(x["lemma"])
        if lem in cand_map:
            t = x.get("type", "")
            if "InverseHarmony" in t and "InverseHarmony" not in cand_map[lem]["attributes"]:
                cand_map[lem]["attributes"].append("InverseHarmony")

    # Also inspect raw step5_qwen4_lexicon for freq/attrs of any bilge gems not in clean_lemmas
    qwen_path = TURKSPELL_DIR / "raw_data" / "step5_qwen4_lexicon.json"
    if qwen_path.exists():
        with open(qwen_path, encoding="utf-8") as f:
            qwen_raw = json.load(f)
        entries_raw = qwen_raw.values() if isinstance(qwen_raw, dict) else qwen_raw
        for x in entries_raw:
            if not isinstance(x, dict):
                continue
            lem = tr_lower(x.get("lemma", ""))
            if not lem or lem in cand_map:
                continue
            if x.get("category") == "valid_turkish_lemma":
                cand_map[lem] = {
                    "lemma": lem,
                    "pos": x.get("pos", "Noun"),
                    "attributes": list(x.get("attributes", [])),
                    "freq": int(x.get("total_freq", x.get("freq", 400))),
                }

    ordered_specs: list[tuple[str, bool, str | None]] = []
    for w in TDK_COMMON_ALLOWLIST:
        ordered_specs.append((w, True, None))
    for w in BILGE_GEMS_ALLOWLIST:
        ordered_specs.append((w, True, None))
    for w in RESCUED_NON_COMPOUNDS_ALLOWLIST:
        ordered_specs.append((w, True, None))
    for w in VERBS_TDK_ALLOWLIST:
        ordered_specs.append((w, True, "Verb"))
    for w, p in ADJECTIVE_POS_OVERRIDES.items():
        if w not in {s[0] for s in ordered_specs}:
            ordered_specs.append((w, True, p))
    for w in UNIVERSAL_ONLY_ALLOWLIST:
        forced_p = "Verb" if w in ("hacklemek", "editlemek") else None
        ordered_specs.append((w, False, forced_p))

    seen_modern = set()
    modern_entries = []
    skipped_existing = []

    for raw_w, tdk_compat, forced_pos in ordered_specs:
        lem = tr_lower(raw_w.strip())
        if not lem or lem in seen_modern:
            continue
        seen_modern.add(lem)

        if lem in bad_stems or lem in existing_dic_lower:
            skipped_existing.append(lem)
            continue

        info = cand_map.get(lem, {})
        freq = int(info.get("freq", 500))
        pos = forced_pos or ADJECTIVE_POS_OVERRIDES.get(lem) or info.get("pos", "Noun")
        if lem.endswith(("mak", "mek")) and pos != "Verb" and forced_pos == "Verb":
            pos = "Verb"

        raw_attrs = list(info.get("attributes", []))
        clean_attrs: list[str] = []

        # 1-2. Strip bogus CompoundP3sg on non-[ıiuü] stems, and Doubling on non-geminating stems
        if "CompoundP3sg" in raw_attrs and lem[-1] in "ıiuü":
            clean_attrs.append("CompoundP3sg")

        # 3-4. NoVoicing strictly for genuinely non-voicing [pçtk]-final loanwords
        if pos != "Verb" and lem in TRUE_NOVOICING_STEMS and lem[-1] in "pçtk":
            clean_attrs.append("NoVoicing")
        elif pos != "Verb" and lem[-1] == "k" and "NoVoicing" not in clean_attrs:
            # Explicit Voicing for polysyllabic -ik/-ak loanwords unless excluded
            pass  # compile_hunspell defaults polysyllabic [pçtk] to Voicing unless NoVoicing

        # 5. Verified InverseHarmony
        if pos != "Verb" and lem in VERIFIED_INVERSE_HARMONY:
            clean_attrs.append("InverseHarmony")

        # 6. NoSuggest for lower-frequency entries so Top-1 suggestions stay crisp
        nosuggest = (freq < 2000) or ((not tdk_compat) and freq < 5000)
        if nosuggest:
            clean_attrs.append("NoSuggest")

        modern_entries.append({
            "lemma": lem,
            "pos": pos,
            "attributes": clean_attrs,
            "tdk_compatible": tdk_compat,
            "nosuggest": nosuggest,
            "freq": freq,
        })

    modern_out = TURKSPELL_DIR / "lexicons" / "modern_turkish_lexicon.json"
    with open(modern_out, "w", encoding="utf-8") as f:
        json.dump(modern_entries, f, ensure_ascii=False, indent=2)

    # --- 2. Curate and append Step 5 proper nouns to lexicons/custom_names.json ---
    names_path = TURKSPELL_DIR / "lexicons" / "custom_names.json"
    with open(names_path, encoding="utf-8") as f:
        custom_names = json.load(f)

    existing_names_lower = {tr_lower(x.get("lemma", "").strip()) for x in custom_names if x.get("lemma")}

    new_proper_names: list[str] = []
    seen_new_names_lower = set(existing_names_lower)

    # First, rescued proper names from clean_lemmas/splittable
    for name in RESCUED_PROPER_NAMES:
        nl = tr_lower(name)
        if nl in seen_new_names_lower or nl in bad_stems or nl in authority_lower:
            continue
        seen_new_names_lower.add(nl)
        new_proper_names.append(name)

    # Second, audited proper_nouns with freq >= 500
    rejected_proper = []
    for item in proposed.get("proper_nouns", []):
        if int(item.get("total_freq", 0)) < 500:
            continue
        name = item["lemma"].strip()
        nl = tr_lower(name)
        if (
            name in EXCLUDED_HATTED_NAMES
            or name in EXCLUDED_ARCHAIC_VOICED_NAMES
            or name in EXCLUDED_NOISE_PROPER_NAMES
            or RE_SPAM_PROPER.search(name)
            or not TURKISH_TITLE_RE.match(name)
        ):
            rejected_proper.append(name)
            continue
        if nl in seen_new_names_lower or nl in bad_stems or nl in existing_dic_lower:
            continue
        # Preserve exact-case rule: if an uppercase-only form already exists in authority_lower only as lowercase, skip
        if nl in authority_lower:
            continue
        seen_new_names_lower.add(nl)
        custom_names_entry = name
        new_proper_names.append(custom_names_entry)

    # Add Step 5 proper nouns matching exact Step 4 custom_names.json schema
    added_proper_objs = []
    for name in new_proper_names:
        obj = {"lemma": name, "pos": "ProperNoun", "attributes": ["NoSuggest"]}
        custom_names.append(obj)
        added_proper_objs.append(obj)

    with open(names_path, "w", encoding="utf-8") as f:
        json.dump(custom_names, f, ensure_ascii=False, indent=2)

    tdk_n = sum(1 for x in modern_entries if x["tdk_compatible"])
    uni_n = sum(1 for x in modern_entries if not x["tdk_compatible"])
    ns_n = sum(1 for x in modern_entries if x["nosuggest"])
    print(f"Wrote {len(modern_entries)} entries to lexicons/modern_turkish_lexicon.json "
          f"(tdk_compatible={tdk_n}, universal_only={uni_n}, nosuggest={ns_n}, skipped_existing={len(skipped_existing)})")
    if skipped_existing:
        print(f"  Skipped already-in-dic/bad_stems: {skipped_existing}")
    print(f"Appended {len(added_proper_objs)} Step 5 proper nouns to lexicons/custom_names.json "
          f"(total={len(custom_names)}, filtered_noise={len(rejected_proper)})")


if __name__ == "__main__":
    main()
