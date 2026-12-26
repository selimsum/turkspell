#!/usr/bin/env python3
"""Apply Step 22 — Phase 22B high-precision updates idempotently.

Reads raw_data/step22_findings.json and updates:
  1. lexicons/custom_names.json (Track 1A missing proper nouns, excluding all
     TDK-hatted collisions, English common words, archaic/spam/junk items)
  2. lexicons/build_wordlists.json:
     - proper_harmony_overrides (verified non-default harmony overrides)
     - step22_un_nosuggest_acronyms (Bilge-positive high-freq acronyms)
  3. lexicons/modern_turkish_lexicon.json (Track 1B Universal-only
     scientific/medical/modern lemmas with tdk_compatible=False; drops ALL
     398 tdk_modern_adds)
  4. lexicons/extra_rep_rules.json (fixes 2 legacy bugs + appends strictly
     vetted Track 2C archaic-hat REPs including ^islâm$ -> İslam)
"""

import json
import pathlib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
FINDINGS_PATH = ROOT / "raw_data" / "step22_findings.json"
CUSTOM_NAMES_PATH = ROOT / "lexicons" / "custom_names.json"
BUILD_WORDLISTS_PATH = ROOT / "lexicons" / "build_wordlists.json"
MODERN_LEXICON_PATH = ROOT / "lexicons" / "modern_turkish_lexicon.json"
EXTRA_REP_PATH = ROOT / "lexicons" / "extra_rep_rules.json"
UNIV_DIC_PATH = ROOT / "dist" / "turkspell-universal" / "tr.dic"
TDK_DIC_PATH = ROOT / "dist" / "turkspell-tdk" / "tr.dic"
ENG_PATH = ROOT / "raw_data" / "english_words_large.txt"

NS_FLAG = "∰"

PROPER_COMMON_HAT_EXCLUDE = {"Kahya", "Hünkar", "Kargir", "Agah"}
PROPER_DENYLIST = {
    "İslâm", "Mehmed", "Fetullahçı", "Fethullahçı",
    "Ayetel", "Beyt", "Hizb", "Kuvay", "Deyr", "Feragatname", "Arus",
    "Tıme", "Mccarthy", "OHSAS", "İmeak", "Tüfad", "Türofed", "Türob",
    "Askon", "Kalder", "Mersis", "Uzmantv", "Bankas", "Posay", "Çoşkun",
    "Tanış", "Pasgol", "Starburst", "Tingo", "Ecocard", "Koop", "Aype",
    "Garan", "Hibya", "Hepa", "Markt", "Nord", "Deutsch", "Motorsport",
    "Adblock", "Spyhunter", "Akismet", "Bravofly", "Kodfab", "Boveda",
    "Aave", "Zcash", "Cale", "Lomo", "Nava", "Ayka", "Desa", "Dera",
    "Perpa", "Jojo", "Abhi", "Manu", "Dalel", "Brien", "Kato", "Sundance",
    "Bretton", "Rhode", "Beled", "Sebe",
    # Archaic Ottoman voiced-final -d/-b variants (modern TDK -t/-p canonical)
    "Murad", "Mahmud", "Davud", "Fuad", "Cevad", "Abdülmecid", "Receb",
    "Yakub", "Samed", "Hamid", "Mesud", "Kürşad", "Raşid", "Reşid",
    "Zahid", "Vahid", "Talib", "Habib", "Abdulhamid", "Mevlid", "Regaib",
}

NEW_HARMONY_OVERRIDES = {
    "Kamil": "F",
    "Enfal": "F",
    "Feryal": "F",
    "Nikol": "U",
    "CarPlay": "F",
    "OneNote": "O",
}

UNIV_MODERN_DENYLIST = {
    # Protocols / raw code / English plurals / gambling / junk
    "HTML", "http", "https", "casino", "slot", "slotlar", "slotlardır",
    "jackpot", "holdem", "cd", "apps", "hilo", "stel", "pharetra",
    # Inflected forms / plurals / verbs
    "ledli", "karotenoidler", "dronelar", "displazisi", "laptopunuzla",
    "santralların", "adminler", "adminim", "dizilimine", "fitokimyasallar",
    "nükleotidler", "fibriller", "prokaryotlarda", "osteokondrozu",
    "tokenlarının", "gridde", "hacklenmek",
    # Prefix fragments / Latin epithets / brand / spelling variants
    "gastro", "fito", "etno", "oksi", "hipo", "adeno",
    "pigmentosa", "planus", "pektoris", "varroa",
    "pimaş", "carnitin", "mitokondrial", "polyamid", "bebekoloji",
    "ebook", "petshop", "jetlag", "postop", "roleplay", "testnet",
    "remarketing", "omnichannel",
}

CHEM_VOICING_IT = {"trioksit", "polipeptit", "nükleotit"}

MODERN_INVERSE_HARMONY = {
    "serebral", "fasiyal", "hemoroidal", "tümöral", "postmenopozal",
    "kollateral", "laringeal", "fitosterol", "epikardiyal", "transkraniyal",
    "bisabolol", "bifokal", "letrozol", "kadastral", "alüvyal",
    "paroksismal", "sinovyal", "aksiyal", "korneal", "intraepitelyal",
    "özofageal", "orofaringeal", "lipozomal", "nazofaringeal", "üreteral",
    "lizozomal", "antimalaryal", "premenopozal", "metoprolol",
}

LEGACY_BAD_REPS = {
    "REP ^ıslâm$ İslam",
    "REP resul resûl",
    "REP lakin lâkin",
    "REP ^Resûl$ Resul",
    "REP ^Lâkin$ Lakin",
    "REP ^Yâni$ Yani",
    "REP ^Yâ$ Ya",
    "REP ^Medenî$ Medeni",
}

STEP22_ARCHAIC_REPS = [
    "REP ^islâm$ İslam",
    "REP ^İslâm$ İslam",
    "REP ^resûl$ resul",
    "REP ^Resûl$ resul",
    "REP ^lâkin$ lakin",
    "REP ^Lâkin$ lakin",
    "REP ^yâni$ yani",
    "REP ^Yâni$ yani",
    "REP ^yâ$ ya",
    "REP ^Yâ$ ya",
    "REP ^medenî$ medeni",
    "REP ^Medenî$ medeni",
    "REP ^ilâhî$ ilahi",
    "REP ^İlâhî$ İlahi",
    "REP ^ilâhi$ ilahi",
    "REP ^İlâhi$ İlahi",
    "REP ^hanîfe$ Hanife",
]

# Optional I/İ case-folding fallback REPs appended only when empirically needed.
STEP22_ACRO_FALLBACK_REPS: list[str] = []


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def strip_hats(s: str) -> str:
    return s.translate(str.maketrans("âîûÂÎÛ", "aiuAIU"))


def load_dic_flags(path: pathlib.Path) -> dict[str, str]:
    d: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    for line in lines[1:]:
        if "/" in line:
            h, fl = line.split("/", 1)
        else:
            h, fl = line, ""
        d[h] = fl
    return d


def write_json_if_changed(path: pathlib.Path, data) -> bool:
    new_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    old_text = path.read_text(encoding="utf-8") if path.exists() else ""
    if new_text == old_text:
        return False
    path.write_text(new_text, encoding="utf-8")
    return True


def normalize_modern_attrs(lemma: str, raw_attrs: list[str]) -> list[str]:
    attrs: set[str] = set()
    # Voicing / NoVoicing
    if lemma in CHEM_VOICING_IT:
        attrs.add("Voicing")
    elif lemma.endswith(("at", "it", "et", "ot", "st", "kt", "nt", "pt", "ak", "ok", "nk", "op")):
        # Exclude polysyllabic -ik (already doesn't match above) and check CHEM_VOICING_IT above
        attrs.add("NoVoicing")
    # InverseHarmony strictly for verified palatal-l back-vowel loanwords
    if lemma in MODERN_INVERSE_HARMONY:
        attrs.add("InverseHarmony")
    return sorted(attrs)


def main() -> None:
    findings = json.loads(FINDINGS_PATH.read_text(encoding="utf-8"))
    univ_dic = load_dic_flags(UNIV_DIC_PATH)
    tdk_dic = load_dic_flags(TDK_DIC_PATH)
    univ_exact_lower = {h for h in univ_dic if h == tr_lower(h)}

    eng_words = set()
    if ENG_PATH.exists():
        eng_words = {
            w.strip().lower()
            for w in ENG_PATH.read_text(encoding="utf-8").splitlines()
            if w.strip()
        }

    # Dynamic capitalized TDK-hatted proper-noun collisions
    tdk_cap_hatted_stripped = {
        tr_lower(strip_hats(h))
        for h in tdk_dic
        if h and h[0].isupper() and any(c in h for c in "âîûÂÎÛ")
    }

    # ------------------------------------------------------------------
    # 2A. lexicons/custom_names.json
    # ------------------------------------------------------------------
    custom_names = json.loads(CUSTOM_NAMES_PATH.read_text(encoding="utf-8"))
    findings_proper_set = {item["lemma"] for item in findings["proper_adds"]}
    pruned_names = [
        item["lemma"] for item in custom_names
        if item["lemma"] in PROPER_DENYLIST and item["lemma"] in findings_proper_set
    ]
    if pruned_names:
        pruned_set = set(pruned_names)
        custom_names = [item for item in custom_names if item["lemma"] not in pruned_set]
    existing_names = {item["lemma"] for item in custom_names}

    added_names = []
    skipped_names = Counter()
    for item in findings["proper_adds"]:
        w = item["lemma"]
        cf = item["cap_freq"]
        wl = tr_lower(w)
        if w in existing_names:
            skipped_names["already_custom_names"] += 1
            continue
        if w in univ_dic:
            skipped_names["already_univ_dic"] += 1
            continue
        if wl in tdk_cap_hatted_stripped:
            skipped_names["tdk_cap_hat_collision"] += 1
            continue
        if w in PROPER_COMMON_HAT_EXCLUDE:
            skipped_names["common_hat_exclude"] += 1
            continue
        if w.lower() in eng_words:
            skipped_names["english_word"] += 1
            continue
        if w in PROPER_DENYLIST:
            skipped_names["denylist"] += 1
            continue
        attrs = [] if cf >= 1000 else ["NoSuggest"]
        entry = {"lemma": w, "pos": "ProperNoun", "attributes": attrs}
        custom_names.append(entry)
        existing_names.add(w)
        added_names.append((w, cf, attrs))

    custom_names.sort(key=lambda x: x["lemma"])
    cn_changed = write_json_if_changed(CUSTOM_NAMES_PATH, custom_names)
    print(f"[2A] custom_names.json: +{len(added_names)} / -{len(pruned_names)} {pruned_names if pruned_names else ''} (changed={cn_changed}, total={len(custom_names)})")
    print(f"     skipped={dict(skipped_names)}")
    if added_names:
        sug_cnt = sum(1 for _, _, a in added_names if not a)
        ns_cnt = len(added_names) - sug_cnt
        print(f"     breakdown: suggestable(>=1000)={sug_cnt}, NoSuggest(<1000)={ns_cnt}")

    # ------------------------------------------------------------------
    # 2A (harmony) & 2B. lexicons/build_wordlists.json
    # ------------------------------------------------------------------
    bw = json.loads(BUILD_WORDLISTS_PATH.read_text(encoding="utf-8"))
    pho = bw.setdefault("proper_harmony_overrides", {})
    added_pho = {}
    for k, v in NEW_HARMONY_OVERRIDES.items():
        if k not in pho:
            pho[k] = v
            added_pho[k] = v

    dotted_bases = {tr_lower(h[:-1]) for h in univ_dic if h.endswith(".") and len(h) >= 2}
    existing_acros = set(bw.get("step22_un_nosuggest_acronyms", []))
    selected_acros: set[str] = set()
    skipped_acros = Counter()
    for item in findings["acro_reps"]:
        tgt = item["target"]
        cf = item["cap_freq"]
        d = item["bilge_delta"]
        if d <= 0:
            skipped_acros["bilge_non_positive"] += 1
            continue
        if not (cf >= 2000 or (len(tgt) >= 4 and cf >= 1500)):
            skipped_acros["below_freq_threshold"] += 1
            continue
        if tgt == "BŞK":
            skipped_acros["bşk_dotted_preferred"] += 1
            continue
        if tr_lower(tgt) in dotted_bases:
            skipped_acros["dotted_abbrev_collision"] += 1
            continue
        if tr_lower(tgt) in univ_exact_lower:
            skipped_acros["lower_collision"] += 1
            continue
        if tgt not in univ_dic:
            skipped_acros["missing_in_univ"] += 1
            continue
        if NS_FLAG not in univ_dic[tgt] and tgt not in existing_acros:
            # Already non-NoSuggest (e.g. IMDb, TSİ)
            skipped_acros["already_non_ns"] += 1
            continue
        selected_acros.add(tgt)

    bw["step22_un_nosuggest_acronyms"] = sorted(selected_acros)
    bw_changed = write_json_if_changed(BUILD_WORDLISTS_PATH, bw)
    removed_acros = sorted(existing_acros - selected_acros)
    print(f"[2A] proper_harmony_overrides: +{len(added_pho)} -> {added_pho}")
    print(f"[2B] step22_un_nosuggest_acronyms: +{len(selected_acros - existing_acros)} / -{len(removed_acros)} {removed_acros if removed_acros else ''} (total={len(selected_acros)}, changed={bw_changed})")
    print(f"     skipped={dict(skipped_acros)}")

    # ------------------------------------------------------------------
    # 2C. lexicons/modern_turkish_lexicon.json (Universal-only)
    # ------------------------------------------------------------------
    modern = json.loads(MODERN_LEXICON_PATH.read_text(encoding="utf-8"))
    existing_modern = {item["lemma"] for item in modern}
    added_modern = []
    skipped_modern = Counter()
    seen_batch = set()

    for item in findings["univ_modern_adds"]:
        w = item["lemma"]
        if w in seen_batch:
            skipped_modern["duplicate_in_findings"] += 1
            continue
        seen_batch.add(w)
        if w in UNIV_MODERN_DENYLIST:
            skipped_modern["denylist"] += 1
            continue
        if w in existing_modern:
            skipped_modern["already_modern_lexicon"] += 1
            continue
        if w in univ_dic:
            skipped_modern["already_univ_dic"] += 1
            continue
        attrs = normalize_modern_attrs(w, item.get("attrs", []))
        entry = {
            "lemma": w,
            "pos": "Noun",
            "attributes": attrs,
            "tdk_compatible": False,
            "nosuggest": False,
            "freq": int(item.get("freq", 0)),
        }
        modern.append(entry)
        existing_modern.add(w)
        added_modern.append((w, attrs))

    modern_changed = write_json_if_changed(MODERN_LEXICON_PATH, modern)
    print(f"[2C] modern_turkish_lexicon.json: +{len(added_modern)} (changed={modern_changed}, total={len(modern)})")
    print(f"     skipped={dict(skipped_modern)}")
    if added_modern:
        nv = [w for w, a in added_modern if "NoVoicing" in a]
        ih = [w for w, a in added_modern if "InverseHarmony" in a]
        vo = [w for w, a in added_modern if "Voicing" in a]
        print(f"     attrs: Voicing={len(vo)} {vo}, NoVoicing={len(nv)}, InverseHarmony={len(ih)}")

    # ------------------------------------------------------------------
    # 2D. lexicons/extra_rep_rules.json
    # ------------------------------------------------------------------
    extra_reps = json.loads(EXTRA_REP_PATH.read_text(encoding="utf-8"))
    removed_reps = [r for r in extra_reps if r in LEGACY_BAD_REPS]
    extra_reps = [r for r in extra_reps if r not in LEGACY_BAD_REPS]
    existing_rep_set = set(extra_reps)
    added_reps = []
    for r in STEP22_ARCHAIC_REPS + STEP22_ACRO_FALLBACK_REPS:
        if r not in existing_rep_set:
            extra_reps.append(r)
            existing_rep_set.add(r)
            added_reps.append(r)

    rep_changed = write_json_if_changed(EXTRA_REP_PATH, extra_reps)
    print(f"[2D] extra_rep_rules.json: -{len(removed_reps)} {removed_reps}, +{len(added_reps)} {added_reps} (changed={rep_changed}, total={len(extra_reps)})")


if __name__ == "__main__":
    main()
