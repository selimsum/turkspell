import os
import sys
import re
import shutil
import json
from pathlib import Path

TURKSPELL_DIR = Path(__file__).resolve().parent.parent
# Optional sibling checkout of https://github.com/selimsum/turkspell-benchmarks
BASE_DIR = TURKSPELL_DIR.parent / "turkspell-benchmarks"
DIST_DIR = TURKSPELL_DIR / "dist"
RAW_DIR = TURKSPELL_DIR / "raw_data"

TDK_PATH = TURKSPELL_DIR / "raw_data" / "tdk_words.txt"
DD_PATH = TURKSPELL_DIR / "raw_data" / "dil_dernegi_words.txt"
CUSTOM_ABBREV_PATH = TURKSPELL_DIR / "lexicons" / "custom_abbreviations.json"
CUSTOM_NAMES_PATH = TURKSPELL_DIR / "lexicons" / "custom_names.json"
BILIM_SANAT_PATH = TURKSPELL_DIR / "lexicons" / "bilim_sanat_lexicon.json"
MODERN_LEXICON_PATH = TURKSPELL_DIR / "lexicons" / "modern_turkish_lexicon.json"

AFF_SRC = TURKSPELL_DIR / "tr.aff"
DIC_SRC = TURKSPELL_DIR / "tr.dic"

def get_base_dic_lines(compile_base=False):
    root_dic = TURKSPELL_DIR / "tr.dic"
    universal_dic = TURKSPELL_DIR / "dist" / "turkspell-universal" / "tr.dic"
    candidates = [root_dic, universal_dic] if compile_base else [universal_dic, root_dic]
    for dic_path in candidates:
        if dic_path.exists():
            with open(dic_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) > 50000:
                print(f"  Base dictionary source: {dic_path.relative_to(TURKSPELL_DIR)}")
                return lines
    return []

sys.path.insert(0, str(TURKSPELL_DIR / "build"))
from build_common import (
    COMPOUND_SET,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_FLAG_MAP,
    VIRTUAL_STEMS,
    load_build_wordlists,
    noun_chain,
    tr_lower,
    tr_title,
)
from utf8_flag_mapping import UTF8_TO_LONG, LONG_TO_UTF8, remap_flag_string, STAGE2_VERB_FLAGS

vowels = "AEIOUaeiouÂÎÖÛÜâîöûüİı"
consonant_cond = "[^AEIOUaeiouÂÎÖÛÜâîöûüİı]"

DEAD_FLAG_CHARS = {LONG_TO_UTF8[f] for f in ['G2', 'NX', 'Vb', 'Vf', 'VL'] if f in LONG_TO_UTF8}
STAGE2_VERB_CHARS = {LONG_TO_UTF8[f] for f in STAGE2_VERB_FLAGS if f in LONG_TO_UTF8}
PROPER_SUB_UTF8 = {k for k, v in UTF8_TO_LONG.items() if v[0] in ("p", "a") and len(v) == 3}
KC_FLAG = LONG_TO_UTF8.get("KC", "")

# Pure undotted clones of dotted Turkish abbreviations (excluding SI/metric units and real TDK words)
UNDOTTED_ABBREV_PURGE = {
    "Alb", "Alm", "Apt", "Asb", "Atğm", "Bl", "Bn", "Bnb", "Bulg", "Bçvş", "Böl", "Bşk",
    "Cad", "Doç", "Dr", "Ecz", "Ens", "Erm", "Fak", "Gnkur", "Hv", "Hz", "Jap",
    "Kora", "Korg", "Kuv", "Lat", "Mac", "Mah", "Md", "Mim", "Müh", "Mür", "Nö",
    "Okt", "Onb", "Opr", "Ord", "Ort", "Osm", "Port", "Prof", "Sb", "Sn", "Sok", "Srp",
    "Uzm", "Çvş", "Öğr", "İsp", "İt", "Şb",
    "vb", "vs", "bk", "bkz", "age", "agm", "agy", "anat", "astr", "astrol", "biy",
    "bl", "bs", "coğ", "doğ", "drl", "dzl", "ed", "ekon", "fel", "fiz", "fizy",
    "geom", "gn", "hek", "hlk", "huk", "jeol", "koor", "mec", "müz", "psikol",
    "sa", "sf", "snt", "sp", "çev", "TC",
    "dk", "sn", "kr", "krş", "Or",
}

NON_DERIVED_PROPER_EXCEPTIONS = {
    "Arnavutluk", "Denizli", "Ahmetli", "Kırklareli", "Tunceli", "Kocaeli", "Rumeli",
    "Nazilli", "Polatlı", "Şişli", "Gelibolu", "İnebolu", "Safranbolu", "Tirebolu",
    "Bolu", "Çorlu", "Düzce", "Çatalca", "Yarımca", "Derince", "Yenice", "Çamlıca",
    "Bozca", "Ilıca", "Sarıca", "Karaca", "Tuzluca", "Ayvalık", "Gemlik", "Susurluk",
    "Çiftlik", "Bilecik", "Gölcük", "Karabük", "Şanlıurfa", "Karamanlı", "Kumlu",
    "Tuzlu", "Pazarcık", "Elmalı", "Keçiborlu", "Uluborlu", "Çayeli", "Görele",
    "Fatsa", "Ünye", "Alanya", "Antalya", "İtalya", "Fransa", "Almanya", "Bursa",
    "Konya", "Adana", "Ankara", "Asya", "Avrupa", "Afrika", "Amerika", "Osmaniye",
    "Mali", "Şili", "Bali", "Fiji", "Haiti", "Cibuti", "Somali", "Malavi", "Burundi",
    "Erzincan", "Van", "Kars", "Hakkâri", "Hakkari", "Bingöl", "Iğdır",
    "Alacahöyük", "Acemhöyük", "Arapgir", "Sivaslı", "Yerköy", "Şarkışla", "Kiğılı",
}

DERIVED_PROPER_SUFFIXES = (
    "lılık", "lilik", "luluk", "lülük",
    "cılık", "cilik", "culuk", "cülük",
    "çılık", "çilik", "çuluk", "çülük",
    "lı", "li", "lu", "lü",
    "lık", "lik", "luk", "lük",
    "ca", "ce", "ça", "çe",
    "cı", "ci", "cu", "cü",
    "çı", "çi", "çu", "çü",
)

# Case and possessive flags that MUST NEVER be attached to proper nouns without apostrophe
COMMON_CASE_CHARS = {
    LONG_TO_UTF8[f] for f in [
        'DE', 'DL', 'DT', 'L1', 'L2', 'R1', 'R2',
        'a1', 'a2', 'a3', 'a4', 'i1', 'i2', 'i3', 'i4', 'n1', 'n2', 'n3', 'n4', 'y1', 'y2', 'y3', 'y4',
        'A1', 'A2', 'A3', 'A4', 'I1', 'I2', 'I3', 'I4', 'Y1', 'Y2', 'Y3', 'Y4', 'N1', 'N2', 'N3', 'N4',
        'B1', 'B2', 'B3', 'B4', 'F1', 'F2', 'F3', 'F4', 'V1', 'V2', 'V3', 'V4', 'D1', 'D2', 'D3', 'D4', 'C1', 'C2', 'C3', 'C4', 'G1', 'G2', 'G3', 'G4',
        'P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9', 'PB', 'PM', 'PN', 'PS', 'PO', 'PR', 'PT', 'PU', 'PV', 'PW', 'PX', 'PZ', 'PQ', 'PF', 'PP',
        'Q1', 'Q2', 'Q3', 'CL', 'CP', 'CV', 'cl', 'CK', 'vc', 'VC',
        'uA', 'uE', 'uO', 'uU', 'cA', 'cE', 'cI', 'cU', 'vA', 'vE', 'sA', 'sE',
        'pA', 'pE', 'pO', 'pU', 'qA', 'qE', 'qO', 'qU'
    ] if f in LONG_TO_UTF8
}

# Structured build wordlists, morphological overrides, and virtual stems loaded from lexicons/build_wordlists.json
_BUILD_WORDLISTS = load_build_wordlists(TURKSPELL_DIR)

PURE_PROPER_NOUNS = set(_BUILD_WORDLISTS["pure_proper_nouns"])
NON_DERIVED_PROPER_EXCEPTIONS |= set(_BUILD_WORDLISTS.get("step23_non_derived_proper_exceptions", []))

RE_OCR_FRAGMENT = re.compile(r'^[rlmny][b-df-hj-np-tv-z]')
RE_REPEATED_CHARS = re.compile(r'(.)\1\1')
RE_CONSONANT_CLUSTER = re.compile(r'^[b-df-hj-np-tv-z]{4,}')

# Extra REP rules loaded from structured JSON in lexicons/
_extra_rep_path = TURKSPELL_DIR / "lexicons" / "extra_rep_rules.json"
if _extra_rep_path.exists():
    with open(_extra_rep_path, "r", encoding="utf-8") as f:
        EXTRA_REP_RULES = json.load(f)
else:
    EXTRA_REP_RULES = []

MANDATORY_HATTED_WORDS = dict(_BUILD_WORDLISTS["mandatory_hatted_words"])
COMPOUND_PROPER_TERMS = list(_BUILD_WORDLISTS["compound_proper_terms"])
LEGITIMATE_MISSED_WORDS = list(_BUILD_WORDLISTS["legitimate_missed_words"])

# Standard regular non-voicing inflection flags (including VC/vc for 1sg/1pl vowel-initial copulas on [pçtk] stems)
BACK_UNVOICED_FLAGS = remap_flag_string("A1 B1 CI CK CL I1 L1 LI LK N1 P1 P5 PB PM PN PS Q1 R1 SL SZ Y1 VC".replace(" ", ""))
FRONT_UNVOICED_FLAGS = remap_flag_string("A3 CI CK DE F1 I2 L2 LI LK N3 P3 P7 PF PP PU PW Q2 R2 SL SZ Y2 cl vc".replace(" ", ""))
BACK_ROUNDED_UNVOICED_FLAGS = remap_flag_string("A2 B2 CI CK CL I1 L1 LI LK N2 P2 P6 PB PO PR PT Q1 R1 SL SZ Y1 VC".replace(" ", ""))
FRONT_ROUNDED_UNVOICED_FLAGS = remap_flag_string("A4 CI CK DE DL DT F2 I2 L2 LI LK N4 P4 P8 PF PQ PV PZ Q2 R2 SL SZ Y2 cl vc".replace(" ", ""))

B3_VOWEL_FLAGS = remap_flag_string("B3 a1 y1 L1 R1 n1 i1 Q1 PB PS P1 P5 PM PN CL LI LK SZ CI CK SL DL DT DE".replace(" ", ""))
B4_VOWEL_FLAGS = remap_flag_string("B4 a2 y1 L1 R1 n2 i1 Q1 PB PT P2 P6 PO PR CL LI LK SZ CI CK SL DL DT DE".replace(" ", ""))
F3_VOWEL_FLAGS = remap_flag_string("F3 a3 y2 L2 R2 n3 i2 Q2 PF PU P3 P7 PP PW cl LI LK SZ CI CK SL DL DT DE".replace(" ", ""))
F4_VOWEL_FLAGS = remap_flag_string("F4 a4 y2 L2 R2 n4 i2 Q2 PF PV P4 P8 PQ PZ cl LI LK SZ CI CK SL DL DT DE".replace(" ", ""))

COMPOUND_P3SG_FLAGS = {
    "ı": remap_flag_string(noun_chain("C1")),
    "u": remap_flag_string(noun_chain("C2")),
    "i": remap_flag_string(noun_chain("C3")),
    "ü": remap_flag_string(noun_chain("C4")),
}

# Verified dual-use compounds (both CompoundP3sg -ları/-nda and regular lexicalized -lar/-da/-sı)
DUAL_COMPOUND_P3SG_WORDS = ("elebaşı", "yılbaşı", "denizaltı", "ustabaşı", "çeribaşı")

_VERB_FLAG_CHARS = set(remap_flag_string("VB VE VF VG VH VK VL VM VN VR VS VY Vb".replace(" ", "")))
_V3_CHAR = LONG_TO_UTF8["V3"]
_ING_FRONT_FLAGS = remap_flag_string("F1 A3 Y2 L2 R2 N3 I2 Q2 PF PU P3 P7 PP PW cl LI LK SZ CI CK SL".replace(" ", ""))
_D2_CHAR = LONG_TO_UTF8["D2"]
_CK_CHAR = LONG_TO_UTF8["CK"]
_SPECIAL_EXTRA_CHARS = {LONG_TO_UTF8[f] for f in ("NE", "KC", "NS", "FB") if f in LONG_TO_UTF8}
NS_FLAG = LONG_TO_UTF8.get("NS", "")
FB_FLAG = LONG_TO_UTF8.get("FB", "")
_DERIV_STRIP_ON_DOTTED = {
    LONG_TO_UTF8[f]
    for f in ("LI", "LF", "LK", "LFK", "CI", "LCI", "SZ", "LSZ", "DL", "DT", "DE", "CK", "SL", "VC", "vc")
    if f in LONG_TO_UTF8
}

DOTTED_ABBREV_FLAGS = {
    k: remap_flag_string(v.replace(" ", ""))
    for k, v in _BUILD_WORDLISTS.get("dotted_abbrev_flags", {}).items()
}

HEAD_FLAG_OVERRIDES = dict(_BUILD_WORDLISTS["base_head_flag_overrides"])
PROPER_HARMONY_OVERRIDES = dict(_BUILD_WORDLISTS.get("proper_harmony_overrides", {}))
ABBREV_HARMONY_OVERRIDES = dict(_BUILD_WORDLISTS.get("abbrev_harmony_overrides", {}))
BACK_NOVOICING_STEMS = list(_BUILD_WORDLISTS["back_novoicing_stems"])
BACK_ROUNDED_NOVOICING_STEMS = list(_BUILD_WORDLISTS["back_rounded_novoicing_stems"])
FRONT_NOVOICING_STEMS = list(_BUILD_WORDLISTS["front_novoicing_stems"])

for _w in BACK_NOVOICING_STEMS:
    HEAD_FLAG_OVERRIDES.setdefault(_w, BACK_UNVOICED_FLAGS)
for _w in BACK_ROUNDED_NOVOICING_STEMS:
    HEAD_FLAG_OVERRIDES.setdefault(_w, BACK_ROUNDED_UNVOICED_FLAGS)
for _w in FRONT_NOVOICING_STEMS:
    if _w not in HEAD_FLAG_OVERRIDES:
        _lv_nv = "e"
        for _ch_nv in reversed(_w):
            if _ch_nv in "aeıioöuüâîû":
                _lv_nv = _ch_nv
                break
        HEAD_FLAG_OVERRIDES[_w] = FRONT_ROUNDED_UNVOICED_FLAGS if _lv_nv in "öü" else FRONT_UNVOICED_FLAGS
DUAL_VOICING_BACK_ROUNDED = list(_BUILD_WORDLISTS["dual_voicing_back_rounded"])
DUAL_VOICING_BACK_UNROUNDED = list(_BUILD_WORDLISTS["dual_voicing_back_unrounded"])
DUAL_VOICING_G_BACK_ROUNDED = list(_BUILD_WORDLISTS["dual_voicing_g_back_rounded"])
NON_VERB_MAK_NOUNS = list(_BUILD_WORDLISTS["non_verb_mak_nouns"])

VOWEL_DROP_D1_HEADS = set(_BUILD_WORDLISTS["vowel_drop_d1_heads"])
VOWEL_DROP_D2_HEADS = set(_BUILD_WORDLISTS["vowel_drop_d2_heads"])
VOWEL_DROP_D3_HEADS = set(_BUILD_WORDLISTS["vowel_drop_d3_heads"])
VOWEL_DROP_D4_HEADS = set(_BUILD_WORDLISTS["vowel_drop_d4_heads"])

_voicing_table = {"p": "b", "ç": "c", "t": "d", "k": "ğ", "g": "ğ"}
PURGE_VIRTUAL_STEMS = {"felaked", "stoğ", "yahudiliğ", "ferahnağ"}
for _w in BACK_NOVOICING_STEMS + BACK_ROUNDED_NOVOICING_STEMS + FRONT_NOVOICING_STEMS:
    if _w and _w[-1] in _voicing_table:
        PURGE_VIRTUAL_STEMS.add(_w[:-1] + _voicing_table[_w[-1]])

PALATAL_L_HEADS = set(_BUILD_WORDLISTS["base_palatal_l_heads"])
PALATAL_L_FLAGS = "".join(LONG_TO_UTF8[f] for f in "A4 N4 P4 PV P8 Y2 L2 R2 I2 PQ PZ CK cl LF LSZ LFK LCI PF".split())

# Load completed POS & morphological attributes for the 45,273 previously unannotated TDK/DD lemmas
_COMPLETED_POS_PATH = TURKSPELL_DIR / "lexicons" / "authority_pos_completed.json"
if _COMPLETED_POS_PATH.exists():
    with open(_COMPLETED_POS_PATH, encoding="utf-8") as _cpf:
        for _item in json.load(_cpf):
            _lem = _item.get("lemma", "")
            _pos = _item.get("pos", "Noun")
            _attrs = _item.get("attributes", [])
            if _lem in HEAD_FLAG_OVERRIDES or _lem in PALATAL_L_HEADS:
                continue
            if "CompoundP3sg" in _attrs and _lem and _lem[-1] in COMPOUND_P3SG_FLAGS:
                HEAD_FLAG_OVERRIDES[_lem] = COMPOUND_P3SG_FLAGS[_lem[-1]]
            elif "InverseHarmony" in _attrs:
                if _lem.endswith(("ol", "ul")):
                    PALATAL_L_HEADS.add(_lem)
                elif _lem.endswith(("al", "at")):
                    HEAD_FLAG_OVERRIDES[_lem] = FRONT_UNVOICED_FLAGS
            elif _pos in ("Interjection", "Conjunction"):
                HEAD_FLAG_OVERRIDES[_lem] = ""

for _dcw in DUAL_COMPOUND_P3SG_WORDS:
    HEAD_FLAG_OVERRIDES[_dcw] = "".join(sorted(set(COMPOUND_P3SG_FLAGS["ı"] + B3_VOWEL_FLAGS)))
HEAD_FLAG_OVERRIDES.setdefault("buzullararası", COMPOUND_P3SG_FLAGS["ı"])
HEAD_FLAG_OVERRIDES.setdefault("yeraltı", COMPOUND_P3SG_FLAGS["ı"])

# Load Step 5 curated modern Turkish lexicon morphological overrides
if MODERN_LEXICON_PATH.exists():
    with open(MODERN_LEXICON_PATH, encoding="utf-8") as _mf:
        for _item in json.load(_mf):
            _lem = tr_lower(_item.get("lemma", "").strip())
            _pos = _item.get("pos", "Noun")
            _attrs = _item.get("attributes", [])
            if not _lem or _pos == "Verb":
                continue
            if "InverseHarmony" in _attrs:
                if _lem.endswith(("ol", "ul")):
                    PALATAL_L_HEADS.add(_lem)
                elif _lem.endswith(("al", "at")):
                    HEAD_FLAG_OVERRIDES[_lem] = FRONT_UNVOICED_FLAGS
            elif "NoVoicing" in _attrs and _lem not in HEAD_FLAG_OVERRIDES:
                _lv_nv = "a"
                for _ch_nv in reversed(_lem):
                    if _ch_nv in "aeıioöuüâîû":
                        _lv_nv = _ch_nv
                        break
                if _lv_nv in "aıâ":
                    HEAD_FLAG_OVERRIDES[_lem] = BACK_UNVOICED_FLAGS
                elif _lv_nv in "ouû":
                    HEAD_FLAG_OVERRIDES[_lem] = BACK_ROUNDED_UNVOICED_FLAGS
                elif _lv_nv in "eiî":
                    HEAD_FLAG_OVERRIDES[_lem] = FRONT_UNVOICED_FLAGS
                else:
                    HEAD_FLAG_OVERRIDES[_lem] = FRONT_ROUNDED_UNVOICED_FLAGS
                if _lem[-1] in _voicing_table:
                    PURGE_VIRTUAL_STEMS.add(_lem[:-1] + _voicing_table[_lem[-1]])

# Step 6 Phase 6B: Restrict uninflectable function words, adverbs, determiners, and inflected pronouns
_UNINFLECTABLE_FUNCTION_WORDS = (
    "ancak", "henüz", "hâlâ", "sadece", "yalnızca", "tamamen", "kısmen",
    "mutlaka", "galiba", "neredeyse", "oldukça", "gayet", "her", "niçin",
    "oysa", "meğer", "daha", "onu", "bunu", "şunu", "hatta",
    "yoksa", "zaten", "şayet", "eğer", "madem", "mademki", "halbuki",
    "sanki", "keşke", "bari", "lakin", "fakat", "çünkü", "zira", "yahut",
    "veyahut", "bile", "acaba", "hani",
)
for _fw in _UNINFLECTABLE_FUNCTION_WORDS:
    HEAD_FLAG_OVERRIDES[_fw] = ""
for _dem_w in ("bu", "şu"):
    HEAD_FLAG_OVERRIDES[_dem_w] = LONG_TO_UTF8["CL"]
for _man_w in ("böyle", "şöyle", "öyle"):
    HEAD_FLAG_OVERRIDES[_man_w] = LONG_TO_UTF8["cl"] + LONG_TO_UTF8["PU"]

EXTRA_AUTHORITY_HEADWORDS = list(_BUILD_WORDLISTS["extra_authority_headwords"])

def load_lexicons():
    print("Loading authority sets & custom lexicons...")
    tdk_words = set()
    tdk_raw = set()
    with open(TDK_PATH, encoding="utf-8") as f:
        for line in f:
            raw_w = line.strip().split("/")[0].split(" (")[0]
            if raw_w:
                tdk_raw.add(raw_w)
                w = tr_lower(raw_w)
                if w: tdk_words.add(w)
            
    dd_words = set()
    dd_raw = set()
    with open(DD_PATH, encoding="utf-8") as f:
        for line in f:
            raw_w = line.strip().split("/")[0].split(" (")[0]
            if raw_w:
                dd_raw.add(raw_w)
                w = tr_lower(raw_w)
                if w: dd_words.add(w)
            
    custom_abbrevs = set()
    custom_abbrevs_orig = set()
    nosuggest_heads = set()
    if CUSTOM_ABBREV_PATH.exists():
        with open(CUSTOM_ABBREV_PATH, encoding="utf-8") as f:
            for item in json.load(f):
                lem = item.get("lemma", "").strip()
                if lem:
                    # Do NOT lowercase abbreviations: preserve exact casing
                    custom_abbrevs_orig.add(lem)
                    if lem.islower():
                        custom_abbrevs.add(lem)
                    if "NoSuggest" in item.get("attributes", []):
                        nosuggest_heads.add(lem)
                    
    custom_names = set()
    custom_names_orig = set()
    if CUSTOM_NAMES_PATH.exists():
        with open(CUSTOM_NAMES_PATH, encoding="utf-8") as f:
            for item in json.load(f):
                lem = item.get("lemma", "").strip()
                if lem:
                    custom_names_orig.add(lem)
                    if lem.islower():
                        custom_names.add(lem)
                    if "NoSuggest" in item.get("attributes", []):
                        nosuggest_heads.add(lem)
    nosuggest_heads.update(_BUILD_WORDLISTS.get("step14_nosuggest_stems", []))
    nosuggest_heads.update(_BUILD_WORDLISTS.get("step18_nosuggest_stems", []))
    globals()["NOSUGGEST_EXACT_HEADS"] = nosuggest_heads

    modern_lexicon = []
    modern_words_all = set()
    modern_words_tdk = set()
    modern_lower = set()
    if MODERN_LEXICON_PATH.exists():
        with open(MODERN_LEXICON_PATH, encoding="utf-8") as f:
            modern_lexicon = json.load(f)
            for item in modern_lexicon:
                lem = tr_lower(item.get("lemma", "").strip())
                if not lem:
                    continue
                modern_words_all.add(lem)
                if item.get("tdk_compatible", True):
                    modern_words_tdk.add(lem)
                if item.get("nosuggest") or "NoSuggest" in item.get("attributes", []):
                    nosuggest_heads.add(lem)
                if lem.islower():
                    modern_lower.add(lem)

    bilim_sanat_lexicon = []
    bilim_sanat_words = set()
    bs_lower = set()
    if BILIM_SANAT_PATH.exists():
        with open(BILIM_SANAT_PATH, encoding="utf-8") as f:
            bilim_sanat_lexicon = json.load(f)
            for item in bilim_sanat_lexicon:
                lem = item.get("lemma", "").strip()
                if lem:
                    bilim_sanat_words.add(tr_lower(lem))
                    if lem.islower():
                        bs_lower.add(lem)

    lower_common_authority = {w for w in (tdk_raw | dd_raw) if w.islower()} | bs_lower | modern_lower
    upper_only_authority = {}
    for w in sorted(tdk_raw | dd_raw):
        if w and w[0].isupper() and " " not in w and "." not in w:
            wl = tr_lower(w)
            if wl not in lower_common_authority and wl not in upper_only_authority:
                upper_only_authority[wl] = w

    print(f"  TDK: {len(tdk_words):,}, DD: {len(dd_words):,}, Bilim-Sanat: {len(bilim_sanat_words):,}, Modern: {len(modern_words_all):,}, Abbrevs: {len(custom_abbrevs_orig):,}, Names: {len(custom_names_orig):,}")
    return (
        tdk_words, dd_words, bilim_sanat_lexicon, bilim_sanat_words,
        modern_lexicon, modern_words_all, modern_words_tdk,
        custom_abbrevs, custom_abbrevs_orig, custom_names, custom_names_orig,
        lower_common_authority, upper_only_authority,
    )

def build_hardened_aff(profile="tdk"):
    print(f"Building hardened .aff file for profile [{profile}]...")
    with open(AFF_SRC, "r", encoding="utf-8") as f:
        lines = f.readlines()
        
    hardened_lines = []
    fixed_wildcards = 0
    
    # 1. Parse into header and SFX/PFX blocks to drop dead flags and duplicates
    header_lines = []
    sfx_blocks = {}
    curr_flag = None
    
    for line in lines:
        line_s = line.strip()
        parts = line_s.split()
        
        # Check if starting an SFX/PFX block
        if len(parts) >= 4 and parts[0] in ('SFX', 'PFX') and parts[2] in ('Y', 'N'):
            curr_flag = parts[1]
            if curr_flag not in sfx_blocks:
                sfx_blocks[curr_flag] = []
            sfx_blocks[curr_flag].append(line)
        elif curr_flag is not None and len(parts) >= 2 and parts[0] in ('SFX', 'PFX') and parts[1] == curr_flag:
            if len(parts) >= 4 and "/" in parts[3]:
                clean_add, flags = parts[3].split("/", 1)
                if clean_add.endswith("ğ") and "X" not in flags:
                    parts[3] = f"{clean_add}/X{flags}"
                    line = " ".join(parts) + "\n"
                # Overgeneration hardening: prevent chained derivations on derived suffixes & 2-hop NEEDAFFIX -ğ leaks
                _lk_flags = {LONG_TO_UTF8[f] for f in ("LK", "LFK") if f in LONG_TO_UTF8}
                _ci_flags = {LONG_TO_UTF8[f] for f in ("CI", "LCI") if f in LONG_TO_UTF8}
                _li_sz_flags = {LONG_TO_UTF8[f] for f in ("LI", "LF", "SZ", "LSZ") if f in LONG_TO_UTF8}
                _strip_on_lk = {LONG_TO_UTF8[f] for f in ("DT", "DL", "DE", "CI", "LCI", "LK", "LFK", "LI", "LF", "SZ", "LSZ") if f in LONG_TO_UTF8}
                _strip_on_ci = {LONG_TO_UTF8[f] for f in ("CI", "LCI", "LI", "LF", "SZ", "LSZ", "LK", "LFK", "SL", "CK", "DL", "DT", "DE") if f in LONG_TO_UTF8}
                _strip_on_li_sz = {LONG_TO_UTF8[f] for f in ("CI", "LCI", "LI", "LF", "SZ", "LSZ", "LK", "LFK", "SL", "CK") if f in LONG_TO_UTF8}
                _all_deriv_flags = {LONG_TO_UTF8[f] for f in ("LI", "LF", "SZ", "LSZ", "CK", "SL", "DT", "DL", "DE", "CI", "LCI", "LK", "LFK") if f in LONG_TO_UTF8}
                if curr_flag in _lk_flags or clean_add.endswith(("lık", "lik", "luk", "lük")):
                    flags = "".join(c for c in flags if c not in _strip_on_lk)
                elif curr_flag in _ci_flags:
                    flags = "".join(c for c in flags if c not in _strip_on_ci)
                elif curr_flag in _li_sz_flags:
                    flags = "".join(c for c in flags if c not in _strip_on_li_sz)
                if clean_add.endswith((
                    "cılık", "cilik", "culuk", "cülük",
                    "çılık", "çilik", "çuluk", "çülük",
                    "sızlık", "sizlik", "suzluk", "süzlük",
                    "lılık", "lilik", "luluk", "lülük",
                    "sallık", "sellik"
                )):
                    flags = "".join(c for c in flags if c not in _all_deriv_flags)
                parts[3] = f"{clean_add}/{flags}" if flags else clean_add
                line = " ".join(parts) + "\n"
            if curr_flag not in STAGE2_VERB_CHARS and len(parts) >= 5:
                clean_add = parts[3].split("/")[0]
                if parts[2] in ("mak", "mek"):
                    if clean_add.startswith(("ıl", "il", "ul", "ül")):
                        parts[4] = f"[^lAEIOUaeiouÂÎÖÛÜâîöûüİı]{parts[2]}"
                        line = " ".join(parts) + "\n"
                        fixed_wildcards += 1
                    elif parts[4] in (".", consonant_cond) and clean_add and clean_add[0] in vowels:
                        parts[4] = f"[^AEIOUaeiouÂÎÖÛÜâîöûüİı]{parts[2]}"
                        line = " ".join(parts) + "\n"
                        fixed_wildcards += 1
                elif parts[4] == "." and clean_add and clean_add[0] in vowels:
                    parts[4] = consonant_cond
                    line = " ".join(parts) + "\n"
                    fixed_wildcards += 1
            sfx_blocks[curr_flag].append(line)
        elif curr_flag is not None and (not line_s or line_s.startswith('#')):
            curr_flag = None
            header_lines.append(line)
        elif curr_flag is not None:
            sfx_blocks[curr_flag].append(line)
        else:
            header_lines.append(line)
            
    print(f"  Fixed {fixed_wildcards} wildcard rules in .aff")
    
    # 2. Prune dead flag blocks and deduplicate identical rules per block
    pruned_flags = 0
    dropped_rules = 0
    clean_sfx_blocks = {}
    acro_split_prefixes = (
        "'lar", "'ler", "'lık", "'lik", "'luk", "'lük",
        "'lı", "'li", "'lu", "'lü", "'sız", "'siz", "'suz", "'süz",
        "'ca", "'ce", "'ça", "'çe",
    )
    acro_extra_rules = {"aBC": [], "aOC": [], "aFC": [], "aUC": []}

    for flag, block in sfx_blocks.items():
        if flag in DEAD_FLAG_CHARS:
            pruned_flags += 1
            dropped_rules += len(block) - 1
            continue
            
        header, rules = block[0], block[1:]
        seen = set()
        kept = []
        flag_long = UTF8_TO_LONG.get(flag, flag)
        for r in rules:
            r_strip = r.strip()
            if r_strip in seen:
                dropped_rules += 1
                continue
            parts_r = r_strip.split()
            if len(parts_r) >= 5:
                cond = parts_r[4]
                clean_add_r = parts_r[3].split("/")[0]
                if flag_long in ("pBC", "pOC", "pFC", "pUC"):
                    if clean_add_r.startswith(("ları'", "leri'", "spor'lu")):
                        dropped_rules += 1
                        continue
                    if clean_add_r.startswith(acro_split_prefixes):
                        acro_long = "a" + flag_long[1:]
                        acro_char = LONG_TO_UTF8[acro_long]
                        acro_rule = f"SFX {acro_char} {parts_r[2]} {parts_r[3]} {cond}\n"
                        acro_extra_rules[acro_long].append(acro_rule)
                        dropped_rules += 1
                        continue
                if cond == 'X' or clean_add_r in ('mesü', 'memüz', 'menüz', 'masu', 'mamuz', 'manuz', 'eceğüm', 'yeceğüm', 'deceğüm', 'acağum', 'yacağum'):
                    dropped_rules += 1
                    continue
                if flag_long == 'VH' and cond == 'imek':
                    dropped_rules += 1
                    continue
                elif flag_long == 'VS' and cond == 'ımak':
                    dropped_rules += 1
                    continue
                if any(bad_s in clean_add_r for bad_s in ('laryla', 'leryle', 'kilar')):
                    parts_r[3] = parts_r[3].replace('laryla', 'larıyla').replace('leryle', 'leriyle').replace('kilar', 'kiler')
                # Fix verb continuation vowel harmony mismatches
                if '/' in parts_r[3]:
                    if clean_add_r in ('emez', 'ülmez', 'ülemez', 'yemez', 'der', 'demez', 'dülmez', 'dülemez'):
                        parts_r[3] = parts_r[3].replace('/' + LONG_TO_UTF8['cI'], '/' + LONG_TO_UTF8['cE'])
                    elif clean_add_r in ('amaz', 'ulmaz', 'ulamaz', 'yamaz'):
                        parts_r[3] = parts_r[3].replace('/' + LONG_TO_UTF8['cU'], '/' + LONG_TO_UTF8['cA'])
                    elif clean_add_r == 'dükleri':
                        parts_r[3] = parts_r[3].replace('/' + LONG_TO_UTF8['pU'], '/' + LONG_TO_UTF8['pE'])
                    elif clean_add_r == 'dukları':
                        parts_r[3] = parts_r[3].replace('/' + LONG_TO_UTF8['pO'], '/' + LONG_TO_UTF8['pA'])
                    elif clean_add_r.endswith('abileceği'):
                        parts_r[3] = parts_r[3].replace('/' + LONG_TO_UTF8['pA'], '/' + LONG_TO_UTF8['pE'])
                    elif flag_long in ('pBR', 'pBI', 'pBP', 'pOR', 'pOI', 'pOP'):
                        parts_r[3] = parts_r[3].replace('/' + LONG_TO_UTF8['cl'], '/' + LONG_TO_UTF8['CL'])
                        if flag_long == 'pOP':
                            parts_r[3] = parts_r[3].replace("'ıyla/", "'uyla/").replace("'sıyla/", "'suyla/")
                    elif flag_long == 'pUP':
                        parts_r[3] = parts_r[3].replace("'iyle/", "'üyle/").replace("'siyle/", "'süyle/")
                if flag_long == 'CK' and '/' in parts_r[3] and clean_add_r in ('cık', 'cuk', 'cik', 'cük', 'çık', 'çuk', 'çik', 'çük'):
                    from utf8_flag_mapping import remap_flag_string
                    ck_chains = {
                        'cık': ('cığ', remap_flag_string('L1R1I1Q1PBCLLILKSZCICKSLDLDTDE'), remap_flag_string('A1Y1N1PSP1P5PMPNVCNE')),
                        'çık': ('çığ', remap_flag_string('L1R1I1Q1PBCLLILKSZCICKSLDLDTDE'), remap_flag_string('A1Y1N1PSP1P5PMPNVCNE')),
                        'cuk': ('cuğ', remap_flag_string('L1R1I1Q1PBCLLILKSZCICKSLDLDTDE'), remap_flag_string('A2Y1N2PTP2P6POPRVCNE')),
                        'çuk': ('çuğ', remap_flag_string('L1R1I1Q1PBCLLILKSZCICKSLDLDTDE'), remap_flag_string('A2Y1N2PTP2P6POPRVCNE')),
                        'cik': ('ciğ', remap_flag_string('L2R2I2Q2PFclLILKSZCICKSLDLDTDE'), remap_flag_string('A3Y2N3PUP3P7PPPWvcNE')),
                        'çik': ('çiğ', remap_flag_string('L2R2I2Q2PFclLILKSZCICKSLDLDTDE'), remap_flag_string('A3Y2N3PUP3P7PPPWvcNE')),
                        'cük': ('cüğ', remap_flag_string('L2R2I2Q2PFclLILKSZCICKSLDLDTDE'), remap_flag_string('A4Y2N4PVP4P8PQPZvcNE')),
                        'çük': ('çüğ', remap_flag_string('L2R2I2Q2PFclLILKSZCICKSLDLDTDE'), remap_flag_string('A4Y2N4PVP4P8PQPZvcNE')),
                    }
                    suf_v, cons_c, vow_c = ck_chains[clean_add_r]
                    r1_s = f"SFX {flag} 0 {clean_add_r}/{cons_c} {cond}"
                    r2_s = f"SFX {flag} 0 {suf_v}/{vow_c} {cond}"
                    for rx_s in (r1_s, r2_s):
                        if rx_s not in seen:
                            seen.add(rx_s)
                            kept.append(rx_s + '\n')
                    continue
                r_strip = ' '.join(parts_r)
                r = r_strip + '\n'
            if r_strip in seen:
                dropped_rules += 1
                continue
            seen.add(r_strip)
            kept.append(r)

        if flag_long == 'VR':
            for opt_suf in ('ayım', 'asın', 'alım'):
                opt_rule = f"SFX {flag} mak {opt_suf} [^AEIOUaeiouÂÎÖÛÜâîöûüİı]mak"
                if opt_rule not in seen:
                    seen.add(opt_rule)
                    kept.append(opt_rule + "\n")
        elif flag_long == 'VG':
            for opt_suf in ('eyim', 'esin', 'elim'):
                opt_rule = f"SFX {flag} mek {opt_suf} [^AEIOUaeiouÂÎÖÛÜâîöûüİı]mek"
                if opt_rule not in seen:
                    seen.add(opt_rule)
                    kept.append(opt_rule + "\n")
        elif flag_long in ('wi', 'wj', 'wu', 'wh'):
            _aor_lk_specs = {
                'wi': ('mak', 'ı', 'a', LONG_TO_UTF8['pA']),
                'wj': ('mek', 'i', 'e', LONG_TO_UTF8['pE']),
                'wu': ('mak', 'u', 'a', LONG_TO_UTF8['pO']),
                'wh': ('mek', 'ü', 'e', LONG_TO_UTF8['pU']),
            }
            _st, _vh, _vl, _p3 = _aor_lk_specs[flag_long]
            for _lk_s in (
                f"{_vh}rl{_vh}k", f"{_vh}rl{_vh}kt{_vh}r",
                f"{_vh}rl{_vh}ğ{_vh}/{_p3}", f"{_vh}rl{_vh}ğ{_vh}",
                f"{_vh}rl{_vh}ğ{_vl}", f"{_vh}rl{_vh}ğ{_vh}n",
                f"{_vh}rl{_vh}ğ{_vh}n{_vl}", f"{_vh}rl{_vh}ğ{_vh}nd{_vl}", f"{_vh}rl{_vh}ğ{_vh}nd{_vl}n",
                f"{_vh}rl{_vh}ğ{_vh}n{_vh}", f"{_vh}rl{_vh}ğ{_vh}n{_vh}n",
            ):
                _r_lk = f"SFX {flag} {_st} {_lk_s} [nl]{_st}"
                if _r_lk not in seen:
                    seen.add(_r_lk)
                    kept.append(_r_lk + "\n")
            _is_b = flag_long in ('wa', 'wi', 'wr', 'wu')
            _st = 'mak' if _is_b else 'mek'
            _vl = 'a' if _is_b else 'e'
            _vuh = 'ı' if _is_b else 'i'
            for _part_s in (
                f"m{_vl}z{_vuh}d{_vuh}r",
                f"m{_vl}zl{_vl}r{_vuh}",
                f"m{_vl}zl{_vl}r{_vuh}n{_vl}",
                f"m{_vl}zl{_vl}r{_vuh}nd{_vl}",
                f"m{_vl}zl{_vl}r{_vuh}nd{_vl}n",
                f"m{_vl}zl{_vl}r{_vuh}nd{_vl}nd{_vuh}r",
                f"m{_vl}zl{_vl}r{_vuh}n",
                f"m{_vl}zl{_vl}r{_vuh}n{_vuh}",
                f"m{_vl}zl{_vl}r{_vuh}n{_vuh}n",
                f"m{_vl}zd{_vl}nd{_vuh}r",
            ):
                _r_part = f"SFX {flag} {_st} {_part_s} {_st}"
                if _r_part not in seen:
                    seen.add(_r_part)
                    kept.append(_r_part + "\n")
        if flag_long in ('VA', 'VB', 'VE', 'VF', 'VG', 'VH', 'VK', 'VM', 'VN', 'VR', 'VS', 'VY'):
            _pot_extra = []
            for _r_existing in kept:
                _pr = _r_existing.strip().split()
                if len(_pr) >= 5 and _pr[3].endswith('bilirlik'):
                    _base_b = _pr[3][:-3]  # '...bilir'
                    for _ex_s in (f"{_base_b}liktir", f"{_base_b}liğine", f"{_base_b}liğin"):
                        _pot_extra.append(f"SFX {flag} {_pr[2]} {_ex_s} {_pr[4]}")
            for _rx in _pot_extra:
                if _rx not in seen:
                    seen.add(_rx)
                    kept.append(_rx + "\n")
            
        parts = header.split()
        if len(parts) >= 4 and parts[2] in ('Y', 'N'):
            parts[3] = str(len(kept))
            header = " ".join(parts) + "\n"
            
        # Consolidate VY (demek + yemek) duplicate rules
        if flag_long == 'VY':
            demek_map = {}
            yemek_map = {}
            other_vy = []
            for r in kept:
                parts_r = r.strip().split()
                if len(parts_r) >= 5:
                    strip, add, cond = parts_r[2], parts_r[3], parts_r[4]
                    if cond == 'demek': demek_map[(strip, add)] = r
                    elif cond == 'yemek': yemek_map[(strip, add)] = r
                    else: other_vy.append(r)
                else: other_vy.append(r)
            common_keys = set(demek_map.keys()) & set(yemek_map.keys())
            consolidated_vy = []
            for k in sorted(common_keys):
                strip, add = k
                consolidated_vy.append(f"SFX {flag} {strip} {add} [dy]emek\n")
            for k, r in demek_map.items():
                if k not in common_keys: consolidated_vy.append(r)
            for k, r in yemek_map.items():
                if k not in common_keys: consolidated_vy.append(r)
            consolidated_vy.extend(other_vy)
            parts = header.split()
            parts[3] = str(len(consolidated_vy))
            header = " ".join(parts) + "\n"
            dropped_rules += len(common_keys)
            kept = consolidated_vy

        clean_sfx_blocks[flag] = [header] + kept

    for acro_long, split_rules in acro_extra_rules.items():
        acro_char = LONG_TO_UTF8[acro_long]
        existing_rules = clean_sfx_blocks[acro_char][1:] if acro_char in clean_sfx_blocks else []
        merged_acro = []
        seen_acro = set()
        for r in existing_rules + split_rules:
            rs = r.strip()
            if rs and rs not in seen_acro:
                seen_acro.add(rs)
                merged_acro.append(rs + "\n")
        if merged_acro:
            clean_sfx_blocks[acro_char] = [f"SFX {acro_char} Y {len(merged_acro)}\n"] + merged_acro

    print(f"  Pruned {pruned_flags} dead flag blocks, {dropped_rules:,} total duplicate/dead rules.")
    
    # Reassemble aff content
    aff_text = "".join(header_lines).rstrip() + "\n\n"
    for flag in sorted(clean_sfx_blocks.keys()):
        aff_text += "".join(clean_sfx_blocks[flag]) + "\n"

    # FineWeb-2 1.12B-token frequency-ordered TRY string (includes y/Y)
    aff_text = re.sub(
        r'^TRY .*$',
        "TRY aeinrlıkdtmsyuobüzşgvhçcğpöfjâîû'’AEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ",
        aff_text,
        count=1,
        flags=re.MULTILINE,
    )
        
    # Focused Disjoint Diacritics & Apostrophe MAP Matrix (8 groups)
    new_map = """MAP 8
MAP aâAÂ
MAP uüûUÜÛ
MAP iıîİIÎ
MAP oöOÖ
MAP cçCÇ
MAP gğGĞ
MAP sşSŞ
MAP '’‘"""
    aff_text = re.sub(r'MAP \d+\n(?:MAP [^\n]+\n)+', new_map + '\n', aff_text, count=1)
    
    # Extra REP rules: clean any leading "REP " prefixes
    clean_extra = []
    for r in EXTRA_REP_RULES:
        rule_str = " ".join(r) if isinstance(r, list) else str(r).strip()
        while rule_str.startswith("REP "):
            rule_str = rule_str[4:].strip()
        if rule_str:
            clean_extra.append(rule_str)

    if profile == "tdk":
        clean_extra.extend([
            "resmi resmî",
            "milli millî",
            "dini dinî",
            "askeri askerî",
            "tarihi tarihî",
            "ahlaki ahlâkî",
            "dahili dâhilî",
            "ilmi ilmî",
            "edebi edebî",
            "ebedi ebedî",
            "insani insanî",
            "ruhi ruhî",
            "siyasi siyasî",
            "hukuki hukukî",
            "iktisadi iktisadî",
            "felsefi felsefî",
            "zihni zihnî",
            "hayali hayalî",
            "manevi manevî",
            "maddi maddî",
            "harbi harbî",
            "kısmi kısmî",
            "şahsi şahsî",
            "vicdani vicdanî",
            "dahiliye dâhiliye",
            "dahil dâhil",
            "bekar bekâr",
            "ruzgar rüzgâr",
            "hikaye hikâye",
            "kagıt kâğıt",
            "kagit kâğıt",
            "dukkan dükkân",
            "tezgah tezgâh",
            "mekan mekân",
            "imkan imkân",
            "mahkum mahkûm",
            "sukun sükûn",
            "sukut sükût",
            "batini bâtıni",
            "teleskopu teleskobu",
            "bergamotu bergamodu",
            "baçı bacı",
            "bilim$ _bilimi",
            "^hayalilik$ hayalîlik",
            "^haki$ hâkî",
            "heralde herhâlde"
        ])
        # Load all TDK-open compound suggestions (where joined is used in Dil Derneği)
        clean_extra.extend(_BUILD_WORDLISTS.get("tdk_open_compound_rep", []))
        clean_extra = list(_BUILD_WORDLISTS.get("tdk_circumflex_rep", [])) + clean_extra
    elif profile == "dd":
        clean_extra.extend([
            "dâhilî dahili",
            "hâkî haki",
            "î i",
            "resmî resmi",
            "askerî askeri",
            "dinî dini",
            "millî milli",
            "misakımilli Misakımilli",
            "misakımillî Misakımilli",
            "Misakımillî Misakımilli"
        ])
        # Load all DD-open compound suggestions (where joined is used in TDK)
        clean_extra.extend(_BUILD_WORDLISTS.get("dd_open_compound_rep", []))
        
    # Extract only genuine replacement pairs from base aff, ignoring digit counts like "1265"
    base_rep = []
    for m in re.findall(r'^REP\s+(.+)$', aff_text, re.MULTILINE):
        rule_str = m.strip()
        while rule_str.startswith("REP "):
            rule_str = rule_str[4:].strip()
        parts = rule_str.split()
        if len(parts) >= 2 and not (len(parts) == 1 and parts[0].isdigit()):
            base_rep.append(rule_str)

    all_rep = [r for r in dict.fromkeys(clean_extra + base_rep) if len(r.split()) >= 2 and r.split()[0] != r.split()[1]]
    rep_block = f"REP {len(all_rep)}\n" + "\n".join(f"REP {r}" for r in all_rep) + "\n"

    # Remove all existing REP lines and replace cleanly after MAXNGRAMSUGS
    aff_text = re.sub(r'^REP.*$\n?', '', aff_text, flags=re.MULTILINE)
    aff_text = re.sub(
        r'(MAXNGRAMSUGS \d+)\n+',
        lambda m: f"{m.group(1)}\n\n{rep_block}\n",
        aff_text,
        count=1,
    )
    
    return aff_text

PROPER_B = remap_flag_string("pBN pBL pBR pBY pBA pBI pBP pBC".replace(" ", ""))
PROPER_O = remap_flag_string("pON pOL pOR pOY pOA pOI pOP pOC".replace(" ", ""))
PROPER_F = remap_flag_string("pFN pFL pFR pFY pFA pFI pFP pFC".replace(" ", ""))
PROPER_U = remap_flag_string("pUN pUL pUR pUY pUA pUI pUP pUC".replace(" ", ""))

ACRO_B = PROPER_B + LONG_TO_UTF8["aBC"]
ACRO_O = PROPER_O + LONG_TO_UTF8["aOC"]
ACRO_F = PROPER_F + LONG_TO_UTF8["aFC"]
ACRO_U = PROPER_U + LONG_TO_UTF8["aUC"]

_PROPER_FRONT_CHARS = set(PROPER_F) | set(PROPER_U)
_CI_CHAR = LONG_TO_UTF8["CI"]
_SL_CHAR = LONG_TO_UTF8["SL"]
_PB_CHAR = LONG_TO_UTF8["PB"]
_PF_CHAR = LONG_TO_UTF8["PF"]

UNIT_FLAG_MAP = {
    "cm": ACRO_F, "mm": ACRO_F, "km": ACRO_F, "dm": ACRO_F, "nm": ACRO_F,
    "ml": ACRO_F, "mL": ACRO_F, "cl": ACRO_F, "dl": ACRO_F, "hl": ACRO_F,
    "lt": ACRO_F, "sn": ACRO_F, "atm": ACRO_F,
    "kg": ACRO_B, "gr": ACRO_B, "mg": ACRO_B, "dg": ACRO_B, "cg": ACRO_B,
    "dk": ACRO_B, "yy": ACRO_B,
    "kr": ACRO_O, "krş": ACRO_O,
}

KEEPCASE_UNIT_HEADS = frozenset({
    "kHz", "MHz", "kbps", "kW", "kPa", "keV", "MeV",
    "kg", "mH", "dm", "dl", "dB", "kbit",
})

BRAND_FLAG_MAP = {
    "iPhone": (KC_FLAG or "") + PROPER_O,
    "iPad": (KC_FLAG or "") + PROPER_F + PROPER_B,
    "YouTube": (KC_FLAG or "") + PROPER_O,
    "Google": (KC_FLAG or "") + PROPER_B,
    "Apple": (KC_FLAG or "") + PROPER_B,
    "Twitter": (KC_FLAG or "") + PROPER_B,
    "VMware": (KC_FLAG or "") + PROPER_F,
    "A101": PROPER_F,
}


def _resolve_dotted_or_superscript_flags(head: str, head_lower: str, flags: str) -> tuple[bool, str]:
    """Return (handled, flags) enforcing TDK apostrophe-less rules on dotted and superscript stems."""
    if head.endswith("."):
        if head in DOTTED_ABBREV_FLAGS:
            return True, DOTTED_ABBREV_FLAGS[head]
        if head_lower in DOTTED_ABBREV_FLAGS and head.islower():
            return True, DOTTED_ABBREV_FLAGS[head_lower]
        kc = KC_FLAG if head.endswith(".") else ""
        if " " in head or len(head) <= 2:
            return True, kc
        cleaned = "".join(
            c for c in flags
            if c not in PROPER_SUB_UTF8 and c not in COMMON_CASE_CHARS and c not in _DERIV_STRIP_ON_DOTTED
        )
        if kc and kc not in cleaned:
            cleaned = kc + cleaned
        last_v = "e"
        for ch in reversed(head_lower[:-1]):
            if ch in "aıâouûeiîöü":
                last_v = ch
                break
        n_code = "N9" if last_v in "aıâouû" else "N6"
        n_char = LONG_TO_UTF8.get(n_code, "")
        if n_char and n_char not in cleaned:
            cleaned += n_char
        return True, cleaned
    if head and head[-1] in SUPERSCRIPT_DIGITS:
        fc = SUPERSCRIPT_FLAG_MAP[head[-1]]
        return True, LONG_TO_UTF8.get(fc, "")
    return False, flags


def get_abbrev_flags(w: str) -> str:
    if not w or w.endswith(".") or any(c in w for c in ". '/") or any(c in SUPERSCRIPT_DIGITS for c in w):
        return ""
    if len(w) == 1:
        if w.isupper() and w.isalpha():
            if w in "AI":
                fl = ACRO_B
            elif w in "OU":
                fl = ACRO_O
            elif w in "ÖÜ":
                fl = ACRO_U
            elif w in "KH":
                fl = ACRO_F + ACRO_B
            else:
                fl = ACRO_F
            return "".join(sorted(set((KC_FLAG or "") + fl)))
        return ""
    if w in UNIT_FLAG_MAP:
        return UNIT_FLAG_MAP[w]
    if w in BRAND_FLAG_MAP:
        return BRAND_FLAG_MAP[w]
    wl = tr_lower(w)
    if wl in ("usb", "hdmi", "hdmı"):
        return HEAD_FLAG_OVERRIDES[wl]
    if w in ABBREV_HARMONY_OVERRIDES:
        _acro_map = {"B": ACRO_B, "O": ACRO_O, "F": ACRO_F, "U": ACRO_U}
        fl = "".join(_acro_map[ch] for ch in ABBREV_HARMONY_OVERRIDES[w] if ch in _acro_map)
        if fl:
            return "".join(sorted(set(fl)))
    if w.isupper() and w.isalpha() and len(w) >= 2:
        if w[-1] in "AIÂ":
            fl = ACRO_B
        elif w[-1] in "OUÛ":
            fl = ACRO_O
        elif w[-1] in "EİÎ":
            fl = ACRO_F
        elif w[-1] in "ÖÜ":
            fl = ACRO_U
        else:
            if w[-1] == "Q":
                fl = ACRO_U
            elif w[-1] == "W":
                fl = ACRO_O + ACRO_F
            else:
                fl = ACRO_F
            if w[-1] in "KH" or w in ("TL", "GB", "MB", "TB", "KB", "PB"):
                fl += ACRO_B
            for ch in reversed(w):
                if ch in "AIÂOUÛEİÎÖÜ":
                    if ch in "AIÂ":
                        fl += ACRO_B
                    elif ch in "OUÛ":
                        fl += ACRO_O
                    elif ch in "EİÎ":
                        fl += ACRO_F
                    elif ch in "ÖÜ":
                        fl += ACRO_U
                    break
        return "".join(sorted(set(fl)))
    if w.isalpha() and len(w) >= 2:
        lv = "e"
        for ch in reversed(w):
            if ch in "aıâouûeiîöüAIÂOUÛEİÎÖÜ":
                lv = tr_lower(ch)
                break
        if lv in "aıâ":
            fl = ACRO_B
        elif lv in "ouû":
            fl = ACRO_O
        elif lv in "eiî":
            fl = ACRO_F
        else:
            fl = ACRO_U
        if w[-1].isupper() and w[-1] not in "AIÂOUÛEİÎÖÜ":
            fl += ACRO_F
            if w[-1] in "KH":
                fl += ACRO_B
        return "".join(sorted(set(fl)))
    return ""


def _is_derived_proper_noun(head: str, root_proper_set: set[str]) -> bool:
    """Return True for derived proper nouns (-lI, -lIk, -cA, -cI) that take no apostrophe per TDK."""
    if not head or not head[0].isupper() or " " in head or "." in head or head in NON_DERIVED_PROPER_EXCEPTIONS:
        return False
    hl = tr_lower(head)
    if hl.endswith(("mak", "mek")):
        return False
    for suf in DERIVED_PROPER_SUFFIXES:
        if hl.endswith(suf) and len(head) - len(suf) >= 3:
            base = head[:-len(suf)]
            if base in root_proper_set or (base + "a") in root_proper_set or (base + "e") in root_proper_set:
                return True
    return False


def _derived_proper_flags(head: str, head_lower: str) -> str:
    """Return un-apostrophed noun inflection flags + KEEPCASE for derived proper nouns."""
    lv = "a"
    for ch in reversed(head_lower):
        if ch in "aeıioöuüâîû":
            lv = ch
            break
    if head_lower and head_lower[-1] in "aeıioöuüâîû":
        if lv in "aıâ":
            fl = B3_VOWEL_FLAGS
        elif lv in "ouû":
            fl = B4_VOWEL_FLAGS
        elif lv in "eiî":
            fl = F3_VOWEL_FLAGS
        else:
            fl = F4_VOWEL_FLAGS
    else:
        has_k = head_lower.endswith("k")
        if lv in "aıâ":
            fl = BACK_UNVOICED_FLAGS + (LONG_TO_UTF8["V1"] if has_k else "")
        elif lv in "ouû":
            fl = BACK_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V2"] if has_k else "")
        elif lv in "eiî":
            fl = FRONT_UNVOICED_FLAGS + (LONG_TO_UTF8["V3"] if has_k else "")
        else:
            fl = FRONT_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V4"] if has_k else "")
    fl_set = set(fl) - {_CI_CHAR, _SL_CHAR}
    if KC_FLAG:
        fl_set.add(KC_FLAG)
    return "".join(sorted(fl_set))


def _root_proper_flags(head: str, existing_flags: str) -> str:
    """Return KEEPCASE + proper-noun apostrophe flags + un-apostrophed plural (PB/PF) for root proper nouns."""
    _proper_map = {"B": PROPER_B, "O": PROPER_O, "F": PROPER_F, "U": PROPER_U}
    ovr_let = PROPER_HARMONY_OVERRIDES.get(head)
    clean_fl = "".join(
        c for c in existing_flags
        if c not in COMMON_CASE_CHARS and c not in (_CI_CHAR, _SL_CHAR)
        and (not ovr_let or c not in PROPER_SUB_UTF8)
    )
    if KC_FLAG and KC_FLAG not in clean_fl:
        clean_fl = KC_FLAG + clean_fl
    if ovr_let in _proper_map:
        clean_fl += _proper_map[ovr_let]
    elif not any(c in PROPER_SUB_UTF8 for c in clean_fl):
        last_v = ""
        for ch in reversed(head):
            if ch in "aıâouûeiîöüAIÂOUÛEİÎÖÜ":
                last_v = tr_lower(ch)
                break
        if last_v in "aıâ":
            clean_fl += PROPER_B
        elif last_v in "ouû":
            clean_fl += PROPER_O
        elif last_v in "eiî":
            clean_fl += PROPER_F
        elif last_v in "öü":
            clean_fl += PROPER_U
    pl_flag = _PF_CHAR if any(c in _PROPER_FRONT_CHARS for c in clean_fl) else _PB_CHAR
    if pl_flag not in clean_fl:
        clean_fl += pl_flag
    return clean_fl


def build_sanitized_dic(tdk_words, dd_words, custom_abbrevs, custom_abbrevs_orig, custom_names, custom_names_orig, bilim_sanat_lexicon=None, bilim_sanat_words=None, modern_lexicon=None, modern_words_all=None, modern_words_tdk=None, lower_common_authority=None, upper_only_authority=None, profile="tdk", raw_lines=None, aff_content=None, prune_multiword=False):
    print(f"Sanitizing .dic file for profile [{profile}]...")
    lower_common_authority = lower_common_authority or set()
    upper_only_authority = upper_only_authority or {}
    modern_words_all = modern_words_all or set()
    modern_words_tdk = modern_words_tdk or set()

    abbrev_exact_set = set(custom_abbrevs_orig)
    exempt_lower_set = (
        {w.split("/")[0] for w in EXTRA_AUTHORITY_HEADWORDS + LEGITIMATE_MISSED_WORDS}
        | {w for w in abbrev_exact_set if w.islower()}
        | set(UNIT_FLAG_MAP.keys())
    )
    auto_pure_proper_lower = (
        set(upper_only_authority.keys())
        | {tr_lower(n) for n in custom_names_orig if n and n[0].isupper() and " " not in n and "." not in n}
        | {tr_lower(a) for a in custom_abbrevs_orig if a and a.isupper() and a.isalpha() and len(a) >= 2}
    ) - lower_common_authority - exempt_lower_set

    root_proper_set = set(upper_only_authority.values()) | {
        n for n in custom_names_orig if n and n[0].isupper() and " " not in n and "." not in n
    } | {
        "Türk", "Alman", "İngiliz", "Fransız", "İspanyol", "İtalyan", "Japon", "Arap", "Rus", "Çin",
        "Fars", "Yunan", "Portekiz", "Macar", "Kore", "Hint", "Ermeni", "Gürcü", "Arnavut", "Bulgar",
        "Sırp", "Hırvat", "İsveç", "Norveç", "Latin", "Osman", "Selçuk", "Atatürk", "Müslüman",
        "Hristiyan", "Alevi", "Yahudi", "Ankara", "İstanbul", "İzmir", "Adana", "Antalya", "Alanya",
        "Bursa", "Konya", "Trabzon", "Londra", "Avrupa", "Asya", "Afrika", "Amerika", "Almanya", "Türkiye",
    }
    missing_upper_from_purge = set()
    
    unhatted_to_purge = {tr_lower(v) for v in MANDATORY_HATTED_WORDS.values()}
    unhat_map = str.maketrans('âîûÂÎÛ', 'aiuAIU')
    _hat_scan_words = (
        tdk_words
        | dd_words
        | (bilim_sanat_words if bilim_sanat_words else set())
        | {tr_lower(w.split("/")[0]) for w in LEGITIMATE_MISSED_WORDS + EXTRA_AUTHORITY_HEADWORDS}
    )
    for h in _hat_scan_words:
        if any(c in h for c in 'âîû'):
            u = h.translate(unhat_map)
            if profile == "tdk":
                if u not in tdk_words:
                    unhatted_to_purge.add(tr_lower(u))
            else:
                if u not in dd_words and u not in tdk_words:
                    unhatted_to_purge.add(tr_lower(u))
    print(f"  Unhatted clones targeted for purge: {len(unhatted_to_purge)}")

    active_modern_words = modern_words_all if profile == "universal" else modern_words_tdk
    universal_only_modern = set()
    if profile != "universal":
        _raw_u_only = (modern_words_all - modern_words_tdk) - tdk_words - dd_words
        universal_only_modern = set(_raw_u_only)
        for _uw in _raw_u_only:
            if _uw and _uw[-1] in _voicing_table:
                universal_only_modern.add(_uw[:-1] + _voicing_table[_uw[-1]])
    authority_all = tdk_words | dd_words | active_modern_words
    if profile in ("universal", "bilim-sanat", "tdk") and bilim_sanat_words:
        authority_all = authority_all | bilim_sanat_words
    dd_words_to_purge = set()
    bilim_sanat_only_to_purge = set()
    if profile == "tdk":
        _tdk_protected_forms = (
            {tr_lower(w.split("/")[0]) for w in VIRTUAL_STEMS}
            | {
                "fakr", "mahv", "nakz", "hıfz", "rızk", "ritm",
                "cebrinefs", "kifafınefs", "çakırkeyf", "yoğ", "yarlığ", "ıklığ", "tuyuğ",
            }
            | set(_UNINFLECTABLE_FUNCTION_WORDS)
        )
        all_ref = tdk_words | active_modern_words | (bilim_sanat_words if bilim_sanat_words else set()) | _tdk_protected_forms
        dd_words_to_purge = (dd_words - all_ref) - custom_names - custom_abbrevs - {tr_lower(c) for c in COMPOUND_SET}
        print(f"  Dil Derneği-only words targeted for purge: {len(dd_words_to_purge)}")
    elif profile == "dd":
        all_ref = dd_words | active_modern_words
        if bilim_sanat_words:
            _legit_heads = {tr_lower(w.split("/")[0]) for w in LEGITIMATE_MISSED_WORDS + EXTRA_AUTHORITY_HEADWORDS}
            _bs_only = (bilim_sanat_words - dd_words - tdk_words) - custom_names - custom_abbrevs - {tr_lower(c) for c in COMPOUND_SET} - _legit_heads
            bilim_sanat_only_to_purge = _bs_only | {w.replace("î", "i") for w in _bs_only}
    else:
        all_ref = authority_all
    whitelist = (all_ref - unhatted_to_purge) | custom_abbrevs | custom_names | {tr_lower(c) for c in COMPOUND_SET}
    
    _bad_stems_path = TURKSPELL_DIR / "lexicons" / "bad_stems.json"
    if _bad_stems_path.exists():
        with open(_bad_stems_path, "r", encoding="utf-8") as f:
            BAD_STEMS = set(json.load(f))
    else:
        BAD_STEMS = set()
    if profile == "tdk":
        BAD_STEMS.update({"fata", "çe"})

    _B12_CHARS = {LONG_TO_UTF8["B1"], LONG_TO_UTF8["B2"]}
    _F12_CHARS = {LONG_TO_UTF8["F1"], LONG_TO_UTF8["F2"]}
    _VC_CHAR = LONG_TO_UTF8["VC"]
    _vc_CHAR = LONG_TO_UTF8["vc"]
    
    if raw_lines is None:
        raw_lines = get_base_dic_lines()
    if raw_lines and raw_lines[0].strip().isdigit():
        raw_lines = raw_lines[1:]
        
    clean_entries = []
    seen_heads = set()
    seen_head_words = set()
    overridden_heads = set()
    
    removed_permutations = 0
    removed_crawler_spam = 0
    removed_unhatted_dups = 0
    removed_bad_stems = 0
    removed_dd_words = 0
    removed_redundant_upper = 0
    cleaned_common_noun_flags = 0
    
    # Single-pass parse and pre-scan lowercase heads
    existing_lower_heads = set()
    parsed_lines = []
    for line in raw_lines:
        line_clean = line.strip()
        if not line_clean:
            continue
        idx = line_clean.find("/")
        if idx != -1:
            head = line_clean[:idx]
            flags = line_clean[idx+1:]
        else:
            head = line_clean
            flags = ""
        parsed_lines.append((head, flags))
        if head.islower():
            existing_lower_heads.add(head)

    virtual_stem_heads = {w.split("/")[0] for w in VIRTUAL_STEMS}
    for head, flags in parsed_lines:
        if FB_FLAG and FB_FLAG in flags:
            continue
        head_lower = tr_lower(head)
        if head in virtual_stem_heads or " (" in head:
            continue
        if head in UNDOTTED_ABBREV_PURGE:
            removed_bad_stems += 1
            continue
        
        # 1. Purge known bad stems and bogus voiced virtual stems
        if head_lower in PURGE_VIRTUAL_STEMS or head_lower in ("felaked", "stoğ"):
            removed_bad_stems += 1
            continue
        if head in BAD_STEMS or (
            head_lower in BAD_STEMS
            and (
                head.islower()
                or head_lower in {
                    "ademci", "topyekun", "alemşümul", "alemşümullük",
                    "misakımilli", "misakımillî", "yahudi", "yahudice",
                    "yahudilik", "yahudiliğ", "yahudibaklası", "fata", "çe",
                    "müslüman", "müslümanca", "müslümanlık", "müslümanlığ",
                    "hristiyan", "hristiyanca", "hristiyanlık", "hristiyanlığ",
                    "hıristiyan", "hıristiyanlık", "hıristiyanlığ"
                }
            )
        ):
            removed_bad_stems += 1
            continue

        # 1b. In TDK profile, purge words unique to Dil Derneği; purge universal-only modern terms from TDK/DD
        if profile != "universal" and head_lower in universal_only_modern:
            continue
        if profile == "tdk" and head_lower in dd_words_to_purge and head not in custom_names_orig:
            removed_dd_words += 1
            continue
        if profile == "dd" and head_lower in bilim_sanat_only_to_purge:
            continue
            
        # 2. Purge unhatted duplicates for mandatory hatted words
        if head in unhatted_to_purge or head_lower in unhatted_to_purge:
            removed_unhatted_dups += 1
            continue
            
        # 3. Whitelist check (protects all custom abbreviations, custom names, compound terms, TDK/DD, modern lexicon)
        is_whitelisted = head_lower in whitelist or head in custom_abbrevs_orig or head in custom_names_orig or (head_lower in authority_all if profile != "tdk" else head_lower in (tdk_words | active_modern_words))
        
        if not is_whitelisted:
            # 1-3 letter permutation noise not in whitelist (preserve X NEEDAFFIX virtual stems like güc/X, tac/X, and/X)
            if len(head) <= 3 and head.isalpha() and "X" not in flags:
                removed_permutations += 1
                continue
            # Chopped OCR fragments
            if head.isalpha() and RE_OCR_FRAGMENT.match(head_lower):
                removed_crawler_spam += 1
                continue
            # Crawler spam / repeated clusters
            if RE_REPEATED_CHARS.search(head) or RE_CONSONANT_CLUSTER.search(head_lower):
                removed_crawler_spam += 1
                continue
            if head.islower() and len(head) >= 4:
                if head_lower.startswith("aa") or head_lower.startswith("bb"):
                    removed_crawler_spam += 1
                    continue
                    
        # 4. Common noun vs proper noun compound separation
        is_compound_term = head_lower in COMPOUND_SET

        # Fast path: only partition flags if any PROPER_SUB_UTF8 flag character is present
        if any(c in PROPER_SUB_UTF8 for c in flags):
            proper_flags = "".join(c for c in flags if c in PROPER_SUB_UTF8)
            common_flags = "".join(c for c in flags if c not in PROPER_SUB_UTF8)
        else:
            proper_flags = ""
            common_flags = flags
        
        if head[0].isupper():
            # Check if this capitalized entry is legitimate:
            # - A custom name (e.g. Arc, AMD, HP, LG, Ahmet, İstanbul)
            # - A custom abbreviation (e.g. AA, ABD, ABS)
            # - A compound term (e.g. Dağ, Göl, Vadi, Ova, Köprü, Saray)
            # - Has KEEPCASE (KC) or proper noun flags
            is_legit_upper = (
                head in custom_names_orig
                or head_lower in custom_names
                or head in custom_abbrevs_orig
                or head_lower in custom_abbrevs
                or is_compound_term
                or (KC_FLAG and KC_FLAG in flags)
                or len(head) <= 4
                or bool(proper_flags)
            )
            # If it's merely a capitalized clone of a common noun (e.g. Abajur when abajur exists) with no proper flags -> Drop!
            if not is_legit_upper and head_lower in existing_lower_heads:
                removed_redundant_upper += 1
                continue

            is_derived_proper = (
                _is_derived_proper_noun(head, root_proper_set)
                and not is_compound_term
                and head not in BRAND_FLAG_MAP
                and head not in custom_abbrevs_orig
                and not (len(head) >= 2 and head.isupper() and head.isalpha())
            )
            is_proper = (
                (
                    bool(proper_flags)
                    or head in custom_names_orig
                    or head_lower in custom_names
                    or head_lower in PURE_PROPER_NOUNS
                    or head_lower in auto_pure_proper_lower
                )
                and not head.endswith(".")
                and not any(c in SUPERSCRIPT_DIGITS for c in head)
            )
            if is_derived_proper:
                flags = _derived_proper_flags(head, head_lower)
                overridden_heads.add(head)
            elif head == "Aliler":
                flags = (KC_FLAG or "") + remap_flag_string("A3Y2L2R2N3I2")
                overridden_heads.add(head)
            elif is_proper and not is_compound_term and head not in BRAND_FLAG_MAP:
                flags = _root_proper_flags(head, flags)
        else:
            # Lowercase entry:
            if (head_lower in PURE_PROPER_NOUNS or head_lower in auto_pure_proper_lower) and head not in UNIT_FLAG_MAP and not head.endswith(".") and "X" not in flags:
                # Pure proper nouns must NEVER exist in lowercase!
                removed_bad_stems += 1
                if head_lower in upper_only_authority:
                    missing_upper_from_purge.add(upper_only_authority[head_lower])
                continue
            if is_compound_term:
                # Lowercase compound term (dağ, vadi, ova): gets ONLY common flags (no apostrophes!)
                flags = common_flags
                # Also ensure the Capitalized compound head exists with proper flags!
                cap_head = tr_title(head)
                if proper_flags and (cap_head, proper_flags) not in seen_heads:
                    seen_heads.add((cap_head, proper_flags))
                    seen_head_words.add(cap_head)
                    clean_entries.append(f"{cap_head}/{proper_flags}")
            elif head in UNIT_FLAG_MAP:
                flags = UNIT_FLAG_MAP[head]
            elif head in custom_abbrevs_orig or head_lower in custom_abbrevs:
                # Keep abbreviation as-is
                pass
            elif head in custom_names_orig or head_lower in custom_names:
                # Keep name as-is
                pass
            else:
                # Ordinary common noun (elma, tornavida): strip all proper noun flags!
                if proper_flags:
                    cleaned_common_noun_flags += 1
                    flags = common_flags
                    
        # Morphological flag overrides for core stems:
        _handled_special, _special_flags = _resolve_dotted_or_superscript_flags(head, head_lower, flags)
        if _handled_special:
            flags = _special_flags
            overridden_heads.add(head)
        elif head in UNIT_FLAG_MAP:
            flags = UNIT_FLAG_MAP[head]
            overridden_heads.add(head)
        elif head in BRAND_FLAG_MAP:
            flags = BRAND_FLAG_MAP[head]
            overridden_heads.add(head)
        elif head.isupper() and head.isalpha():
            flags = get_abbrev_flags(head)
        elif head in custom_abbrevs_orig and not head.islower():
            flags = "".join(sorted(set(flags + get_abbrev_flags(head))))
        elif head_lower in HEAD_FLAG_OVERRIDES and head.islower():
            flags = HEAD_FLAG_OVERRIDES[head_lower]
            overridden_heads.add(head)
            overridden_heads.add(head_lower)
        elif head_lower in PALATAL_L_HEADS and (head.islower() or head not in custom_names_orig):
            flags = PALATAL_L_FLAGS
        elif head_lower.endswith((" etmek", " gitmek")) or head_lower in ("kayetmek", "kayyetmek"):
            flags = LONG_TO_UTF8["VM"]
        elif head_lower.endswith(" tatmak"):
            flags = LONG_TO_UTF8["VK"]
        elif head_lower.endswith(" gütmek"):
            flags = LONG_TO_UTF8["VN"]
        elif not head_lower.endswith(("mak", "mek")) and "X" not in flags and any(c in _VERB_FLAG_CHARS for c in flags):
            # Rescue non-mak/mek nouns/adjectives that erroneously received verb flags
            if head_lower in {
                "aktı", "bakarak", "bakındı", "defol", "evlensek", "gebere", "görsün",
                "görürsün", "haçan", "hisset", "kıstı", "niceleyin", "ol", "sencileyin",
                "sevsinler", "seyret", "seç", "siktir", "sizcileyin", "sus", "sıyırdım",
                "yürü", "üçürdüm"
            }:
                flags = ""
            else:
                _lv = "a"
                for _ch in reversed(head_lower):
                    if _ch in "aeıioöuüâîû":
                        _lv = _ch
                        break
                if head_lower[-1] in "aeıioöuüâîû":
                    if _lv in "aıâ":
                        flags = B3_VOWEL_FLAGS
                    elif _lv in "ouû":
                        flags = B4_VOWEL_FLAGS
                    elif _lv in "eiî":
                        flags = F3_VOWEL_FLAGS
                    else:
                        flags = F4_VOWEL_FLAGS
                else:
                    if _lv in "aıâ":
                        flags = BACK_UNVOICED_FLAGS + (LONG_TO_UTF8["V1"] if head_lower.endswith("k") else "")
                    elif _lv in "ouû":
                        flags = BACK_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V2"] if head_lower.endswith("k") else "")
                    elif _lv in "eiî":
                        flags = FRONT_UNVOICED_FLAGS + (LONG_TO_UTF8["V3"] if head_lower.endswith("k") else "")
                    else:
                        flags = FRONT_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V4"] if head_lower.endswith("k") else "")
        
        # Inject vowel drop flags (D1, D2, D3, D4)
        if head_lower in VOWEL_DROP_D1_HEADS:
            d_flag = LONG_TO_UTF8.get("D1", "")
            if d_flag and d_flag not in flags:
                flags += d_flag
        elif head_lower in VOWEL_DROP_D2_HEADS:
            d_flag = LONG_TO_UTF8.get("D2", "")
            if d_flag and d_flag not in flags:
                flags += d_flag
        elif head_lower in VOWEL_DROP_D3_HEADS:
            d_flag = LONG_TO_UTF8.get("D3", "")
            if d_flag and d_flag not in flags:
                flags += d_flag
        elif head_lower in VOWEL_DROP_D4_HEADS:
            d_flag = LONG_TO_UTF8.get("D4", "")
            if d_flag and d_flag not in flags:
                flags += d_flag

        # Temporal relative -ki for sezon (sezonki, sezonkinin, sezonkiler)
        if head_lower == "sezon":
            k1_flag = LONG_TO_UTF8.get("K1", "")
            if k1_flag and k1_flag not in flags:
                flags += k1_flag

        # Loanwords ending in 'ing' must take front-vowel noun suffixes
        if head_lower.endswith("ing") and (_V3_CHAR in flags or not flags):
            flags = flags.replace(_V3_CHAR, "") + _ING_FRONT_FLAGS + (PROPER_F if not head.islower() else "")
            
        # For TDK profile: dual voicing stems (teleskop, bergamot, baç) take only consonant suffixes
        if profile == "tdk" and head_lower in (DUAL_VOICING_BACK_ROUNDED + DUAL_VOICING_BACK_UNROUNDED):
            consonant_flags = remap_flag_string("CI CK CL L1 LI LK PB Q1 R1 SL SZ".replace(" ", ""))
            flags = "".join(sorted(set(c for c in flags if c in consonant_flags)))
        elif profile == "tdk" and head_lower in DUAL_VOICING_G_BACK_ROUNDED:
            consonant_v2_flags = remap_flag_string("V2 CI CK CL L1 LI LK PB Q1 R1 SL SZ".replace(" ", ""))
            flags = "".join(sorted(set(c for c in flags if c in consonant_v2_flags)))
            
        if profile == "dd" and "î" in head:
            head_dd = head.replace("î", "i")
            if head_dd in BAD_STEMS:
                continue
            head = head_dd
            
        if profile == "universal" and "î" in head:
            head_unhatted = head.replace("î", "i")
            if head_unhatted not in BAD_STEMS:
                entry_unhatted = (head_unhatted, flags)
                if entry_unhatted not in seen_heads:
                    seen_heads.add(entry_unhatted)
                    clean_entries.append(f"{head_unhatted}/{flags}" if flags else head_unhatted)

        # Dil Derneği accepts unhatted forms for certain words like batıni, batıniye
        if head_lower in ("bâtıni", "bâtıniye"):
            head_unhatted = head.replace("â", "a")
            if profile == "dd":
                head = head_unhatted
            elif profile == "universal":
                entry_unhatted = (head_unhatted, flags)
                if entry_unhatted not in seen_heads:
                    seen_heads.add(entry_unhatted)
                    seen_head_words.add(head_unhatted)
                    clean_entries.append(f"{head_unhatted}/{flags}" if flags else head_unhatted)
                
        if len(head) == 1 and not (head.isupper() and head.isalpha()):
            flags = ""
        elif head_lower.endswith(("p", "ç", "t", "k")) and head not in overridden_heads:
            if any(c in _B12_CHARS for c in flags) and _VC_CHAR not in flags:
                flags += _VC_CHAR
            if any(c in _F12_CHARS for c in flags) and _vc_CHAR not in flags:
                flags += _vc_CHAR
            
        if head == "boyn":
            flags = flags.replace(_VC_CHAR, "")
        elif head == "boyun":
            flags = flags.replace(_D2_CHAR, "")

        # Overgeneration hardening: prevent recursive chained pseudo-word derivations
        _strip_lik_flags = {LONG_TO_UTF8[f] for f in ("CI", "LCI", "LK", "LFK", "DL", "DT", "DE") if f in LONG_TO_UTF8}
        _strip_double_flags = {LONG_TO_UTF8[f] for f in ("LI", "LF", "SZ", "LSZ", "CK", "SL") if f in LONG_TO_UTF8}
        if head_lower.endswith(("lık", "lik", "luk", "lük")):
            flags = "".join(c for c in flags if c not in _strip_lik_flags)
            if head_lower.endswith((
                "cılık", "cilik", "culuk", "cülük",
                "çılık", "çilik", "çuluk", "çülük",
                "sızlık", "sizlik", "suzluk", "süzlük",
                "lılık", "lilik", "luluk", "lülük",
                "sallık", "sellik"
            )):
                flags = "".join(c for c in flags if c not in _strip_double_flags)
        elif head_lower.endswith(("lıklı", "likli", "luklu", "lüklü")):
            flags = "".join(c for c in flags if c not in _strip_lik_flags)
        elif len(head_lower) >= 5 and head_lower.endswith(("sız", "siz", "suz", "süz")):
            _strip_on_siz_head = {LONG_TO_UTF8[f] for f in ("CI", "LCI", "LI", "LF", "SZ", "LSZ", "SL") if f in LONG_TO_UTF8}
            flags = "".join(c for c in flags if c not in _strip_on_siz_head)
            
        if NS_FLAG and head in globals().get("NOSUGGEST_EXACT_HEADS", set()) and NS_FLAG not in flags:
            flags += NS_FLAG
        _BOUND_X_VOWEL_ONLY_STEMS = {
            "fakr", "mahv", "nakz", "hıfz", "rızk", "ritm", "cebrinefs", "kifafınefs",
            "çakırkeyf", "yoğ", "yarlığ", "ıklığ", "tuyuğ", "ms", "ns", "cr", "sm",
        }
        _BAD_ON_BOUND_X = {
            LONG_TO_UTF8[f]
            for f in (
                "CI", "LCI", "CK", "CL", "cl", "DE", "DL", "DT",
                "LI", "LF", "LK", "LFK", "SZ", "LSZ", "SL", "PB", "PF", "L1", "L2", "R1", "R2",
            )
            if f in LONG_TO_UTF8
        }
        if "X" in flags and head_lower in _BOUND_X_VOWEL_ONLY_STEMS:
            flags = "".join(c for c in flags if c not in _BAD_ON_BOUND_X)
        entry_key = (head, flags)
        if entry_key in seen_heads:
            continue
        seen_heads.add(entry_key)
        seen_head_words.add(head)
        clean_entries.append(f"{head}/{flags}" if flags else head)
        
    print(f"  Removed: {removed_permutations} permutation noises, {removed_crawler_spam} crawler spam, {removed_unhatted_dups} unhatted dups, {removed_bad_stems} bad stems.")
    print(f"  Pruned {removed_redundant_upper:,} redundant capitalized duplicates.")
    print(f"  Cleaned proper-noun apostrophe flags from {cleaned_common_noun_flags:,} ordinary common nouns.")
    
    # 5. Inject legitimate missed words & virtual stems & extra authority headwords
    added_legit = 0
    for w in LEGITIMATE_MISSED_WORDS:
        if profile == "dd" and "î" in w:
            w = w.replace("î", "i")
        head_w = w.split("/")[0]
        head_lower = tr_lower(head_w)
        if (head_w in unhatted_to_purge or head_lower in unhatted_to_purge) and not (head_w == "Misakımilli" and profile in ("universal", "dd")):
            continue
        if head_w in overridden_heads:
            continue
        fl_w = w.split("/")[1] if "/" in w else ""
        if head_lower in HEAD_FLAG_OVERRIDES and not fl_w:
            fl_w = HEAD_FLAG_OVERRIDES[head_lower]
        entry_w = f"{head_w}/{fl_w}" if fl_w else head_w
        if "/" in w or (head_w not in seen_head_words and head_lower not in seen_head_words):
            clean_entries.append(entry_w)
            seen_head_words.add(head_w)
            added_legit += 1
            
    for w in VIRTUAL_STEMS + EXTRA_AUTHORITY_HEADWORDS:
        head_w = w.split("/")[0]
        head_lower = tr_lower(head_w)
        if (head_w in unhatted_to_purge or head_lower in unhatted_to_purge) and not (head_w == "Misakımilli" and profile in ("universal", "dd")):
            continue
        if profile == "dd" and "î" in head_w:
            continue
        if head_w in overridden_heads:
            continue
        if "/" not in w and head_w in seen_head_words:
            continue
        if "/" not in w and head_lower in HEAD_FLAG_OVERRIDES:
            clean_entries.append(f"{w}/{HEAD_FLAG_OVERRIDES[head_lower]}")
        else:
            clean_entries.append(w)
        seen_head_words.add(head_w)
        added_legit += 1
            
    # 5b. Inject Bilim ve Sanat Terimleri
    added_terimler = 0
    if profile in ("universal", "bilim-sanat", "tdk") and bilim_sanat_lexicon:
        for t_item in bilim_sanat_lexicon:
            w = t_item["lemma"]
            head_lower = tr_lower(w)
            if w in unhatted_to_purge or head_lower in unhatted_to_purge:
                continue
            if w in seen_head_words or head_lower in seen_head_words:
                continue
            attrs = t_item.get("attributes", [])
            pos = t_item.get("pos", "Noun")
            if head_lower in HEAD_FLAG_OVERRIDES:
                fl = HEAD_FLAG_OVERRIDES[head_lower]
            elif head_lower in PALATAL_L_HEADS or "InverseHarmony" in attrs:
                fl = PALATAL_L_FLAGS
            elif "CompoundP3sg" in attrs:
                fl = COMPOUND_P3SG_FLAGS.get(head_lower[-1], "") if head_lower else ""
            elif pos == "Verb" and head_lower.endswith(("mak", "mek")):
                fl = ""
            else:
                _lv = "a"
                for _ch in reversed(head_lower):
                    if _ch in "aeıioöuüâîû":
                        _lv = _ch
                        break
                if head_lower[-1] in "aeıioöuüâîû":
                    if _lv in "aıâ": fl = B3_VOWEL_FLAGS
                    elif _lv in "ouû": fl = B4_VOWEL_FLAGS
                    elif _lv in "eiî": fl = F3_VOWEL_FLAGS
                    else: fl = F4_VOWEL_FLAGS
                else:
                    has_voicing = "Voicing" in attrs or head_lower.endswith("k")
                    if _lv in "aıâ":
                        fl = BACK_UNVOICED_FLAGS + (LONG_TO_UTF8["V1"] if has_voicing else "")
                    elif _lv in "ouû":
                        fl = BACK_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V2"] if has_voicing else "")
                    elif _lv in "eiî":
                        fl = FRONT_UNVOICED_FLAGS + (LONG_TO_UTF8["V3"] if has_voicing else "")
                    else:
                        fl = FRONT_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V4"] if has_voicing else "")
            
            clean_entries.append(f"{w}/{fl}" if fl else w)
            seen_head_words.add(w)
            added_terimler += 1
        print(f"  Injected: {added_terimler:,} Bilim ve Sanat Terimleri lemmas into profile [{profile}].")

    # 5c. Safety injection pass for Step 5 curated modern Turkish lexicon
    added_modern = 0
    if modern_lexicon:
        for m_item in modern_lexicon:
            if profile != "universal" and not m_item.get("tdk_compatible", True):
                continue
            w = tr_lower(m_item.get("lemma", "").strip())
            if not w or w in unhatted_to_purge or w in seen_head_words:
                continue
            attrs = m_item.get("attributes", [])
            pos = m_item.get("pos", "Noun")
            if w in HEAD_FLAG_OVERRIDES:
                fl = HEAD_FLAG_OVERRIDES[w]
            elif w in PALATAL_L_HEADS or ("InverseHarmony" in attrs and w.endswith(("ol", "ul"))):
                fl = PALATAL_L_FLAGS
            elif "InverseHarmony" in attrs:
                fl = FRONT_UNVOICED_FLAGS
            elif "CompoundP3sg" in attrs and w[-1] in COMPOUND_P3SG_FLAGS:
                fl = COMPOUND_P3SG_FLAGS[w[-1]]
            elif pos == "Verb" and w.endswith(("mak", "mek")):
                fl = ""
            else:
                _lv = "a"
                for _ch in reversed(w):
                    if _ch in "aeıioöuüâîû":
                        _lv = _ch
                        break
                if w[-1] in "aeıioöuüâîû":
                    if _lv in "aıâ": fl = B3_VOWEL_FLAGS
                    elif _lv in "ouû": fl = B4_VOWEL_FLAGS
                    elif _lv in "eiî": fl = F3_VOWEL_FLAGS
                    else: fl = F4_VOWEL_FLAGS
                else:
                    has_voicing = ("Voicing" in attrs or len(w) > 0 and w[-1] == "k") and ("NoVoicing" not in attrs)
                    if _lv in "aıâ":
                        fl = BACK_UNVOICED_FLAGS + (LONG_TO_UTF8["V1"] if has_voicing else "")
                    elif _lv in "ouû":
                        fl = BACK_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V2"] if has_voicing else "")
                    elif _lv in "eiî":
                        fl = FRONT_UNVOICED_FLAGS + (LONG_TO_UTF8["V3"] if has_voicing else "")
                    else:
                        fl = FRONT_ROUNDED_UNVOICED_FLAGS + (LONG_TO_UTF8["V4"] if has_voicing else "")
            if NS_FLAG and (m_item.get("nosuggest") or "NoSuggest" in attrs) and NS_FLAG not in fl:
                fl += NS_FLAG
            clean_entries.append(f"{w}/{fl}" if fl else w)
            seen_head_words.add(w)
            added_modern += 1
    if added_modern:
        print(f"  Injected: {added_modern:,} missing modern Turkish lexicon lemmas into profile [{profile}].")

    # 6. Inject all missing custom abbreviations and names from lexicons
    added_abbrevs = 0
    for a in custom_abbrevs_orig:
        a_lower = tr_lower(a)
        if a in overridden_heads or (a.islower() and a_lower in overridden_heads):
            continue
        if a not in seen_head_words and (a_lower not in seen_head_words or a != a_lower):
            _handled_a, fl_a = _resolve_dotted_or_superscript_flags(a, a_lower, "")
            if not _handled_a:
                fl_a = get_abbrev_flags(a)
                if not fl_a and a_lower in HEAD_FLAG_OVERRIDES:
                    fl_a = HEAD_FLAG_OVERRIDES[a_lower]
            if NS_FLAG and a in globals().get("NOSUGGEST_EXACT_HEADS", set()) and NS_FLAG not in fl_a:
                fl_a += NS_FLAG
            clean_entries.append(f"{a}/{fl_a}" if fl_a else a)
            seen_head_words.add(a)
            added_abbrevs += 1
            
    lower_to_flags = {}
    for h, fl in parsed_lines:
        if h.islower() and h not in virtual_stem_heads and "X" not in fl:
            lower_to_flags[h] = fl

    added_names = 0
    names_to_inject = sorted(custom_names_orig | missing_upper_from_purge)
    for n in names_to_inject:
        n_lower = tr_lower(n)
        if profile == "tdk" and n in ("Elazığ", "Hakkari"):
            continue
        if (n in unhatted_to_purge or n_lower in unhatted_to_purge) and not any(c in n for c in "âîû"):
            if not (profile != "tdk" and n in ("Elazığ", "Hakkari")) and n not in ("Erkan", "Kamil", "Şemsi"):
                continue
        if profile == "tdk" and n not in custom_names_orig and n_lower in dd_words_to_purge:
            continue
        if n in overridden_heads or (n.islower() and n_lower in overridden_heads):
            continue
        if n not in seen_head_words and (n_lower not in seen_head_words or (n and (n[0].isupper() or any(c.isupper() for c in n)))):
            base_fl = lower_to_flags.get(n_lower, "")
            # Assign harmonic proper noun apostrophe inflection flags for capitalized proper names
            if n.endswith(".") or any(c in SUPERSCRIPT_DIGITS for c in n):
                _, sp_fl = _resolve_dotted_or_superscript_flags(n, n_lower, "")
                entry_n = f"{n}/{sp_fl}" if sp_fl else n
            elif n in BRAND_FLAG_MAP:
                entry_n = f"{n}/{BRAND_FLAG_MAP[n]}"
            elif len(n) >= 2 and n.isupper() and n.isalpha():
                fl_n = get_abbrev_flags(n)
                entry_n = f"{n}/{fl_n}" if fl_n else n
            elif n.islower() and n_lower in HEAD_FLAG_OVERRIDES:
                entry_n = f"{n}/{HEAD_FLAG_OVERRIDES[n_lower]}"
            elif n == "Aliler":
                fl_al = (KC_FLAG or "") + remap_flag_string("A3Y2L2R2N3I2")
                entry_n = f"{n}/{fl_al}"
            elif _is_derived_proper_noun(n, root_proper_set) and n not in custom_abbrevs_orig:
                entry_n = f"{n}/{_derived_proper_flags(n, n_lower)}"
            elif n and (n[0].isupper() or any(c.isupper() for c in n)) and not any(c in n for c in "0123456789.'"):
                _p_ovr = PROPER_HARMONY_OVERRIDES.get(n)
                if _p_ovr == "B":
                    proper_flags = remap_flag_string("CK CL pBN pBL pBR pBY pBA pBI pBP pBC".replace(" ", ""))
                elif _p_ovr == "O":
                    proper_flags = remap_flag_string("CK CL pON pOL pOR pOY pOA pOI pOP pOC".replace(" ", ""))
                elif _p_ovr == "F":
                    proper_flags = remap_flag_string("CK cl pFN pFL pFR pFY pFA pFI pFP pFC".replace(" ", ""))
                elif _p_ovr == "U":
                    proper_flags = remap_flag_string("CK cl pUN pUL pUR pUY pUA pUI pUP pUC".replace(" ", ""))
                else:
                    last_vowel = ""
                    for ch in reversed(n):
                        if ch in "aıâouûeiîöüAIÂOUÛEİÎÖÜ":
                            last_vowel = tr_lower(ch)
                            break
                    if last_vowel in "aıâ":
                        proper_flags = remap_flag_string("CK CL pBN pBL pBR pBY pBA pBI pBP pBC".replace(" ", ""))
                    elif last_vowel in "ouû":
                        proper_flags = remap_flag_string("CK CL pON pOL pOR pOY pOA pOI pOP pOC".replace(" ", ""))
                    elif last_vowel in "eiî":
                        proper_flags = remap_flag_string("CK cl pFN pFL pFR pFY pFA pFI pFP pFC".replace(" ", ""))
                    elif last_vowel in "öü":
                        proper_flags = remap_flag_string("CK cl pUN pUL pUR pUY pUA pUI pUP pUC".replace(" ", ""))
                    else:
                        proper_flags = ""
                base_fl_clean = _root_proper_flags(n, base_fl + proper_flags)
                entry_n = f"{n}/{base_fl_clean}" if base_fl_clean else n
            else:
                base_fl_clean = "".join(c for c in base_fl if c not in COMMON_CASE_CHARS)
                combined_fl = "".join(sorted(set(base_fl_clean + (KC_FLAG or ""))))
                entry_n = f"{n}/{combined_fl}" if combined_fl else n
            if NS_FLAG and n in globals().get("NOSUGGEST_EXACT_HEADS", set()):
                if "/" in entry_n:
                    if NS_FLAG not in entry_n.split("/", 1)[1]:
                        entry_n += NS_FLAG
                else:
                    entry_n = f"{entry_n}/{NS_FLAG}"
            clean_entries.append(entry_n)
            seen_head_words.add(n)
            added_names += 1

    # 6b. Ensure capitalized compound proper headwords (e.g. Bölgesi, İlçesi, Bayramı) accept proper apostrophes
    added_compound_caps = 0
    for _term in COMPOUND_PROPER_TERMS:
        if not _term or not _term.isalpha():
            continue
        _cap = tr_title(_term)
        if _cap in seen_head_words:
            continue
        _lv = ""
        for _ch in reversed(_term):
            if _ch in "aıâouûeiîöü":
                _lv = _ch
                break
        if _lv in "aıâ":
            _pfl = PROPER_B
        elif _lv in "ouû":
            _pfl = PROPER_O
        elif _lv in "öü":
            _pfl = PROPER_U
        else:
            _pfl = PROPER_F
        _c_fl = (KC_FLAG or "") + (NS_FLAG or "") + _pfl
        clean_entries.append(f"{_cap}/{_c_fl}")
        seen_head_words.add(_cap)
        added_compound_caps += 1
            
    if FB_FLAG:
        for _fb_word in ("BKZ.", "ÇEV.", "ÖRN.", "SF.", "NO."):
            if _fb_word not in seen_head_words:
                clean_entries.append(f"{_fb_word}/{FB_FLAG}")
                seen_head_words.add(_fb_word)

    print(f"  Injected: {added_legit} legitimate missed words, {added_abbrevs} missing abbrevs, {added_names} missing names, {added_compound_caps} compound proper heads.")
    
    # 7. Deduplicate multi-line heads in .dic
    merged_heads = {}
    for entry in clean_entries:
        idx = entry.find("/")
        if idx != -1:
            h = entry[:idx]
            fl = entry[idx+1:]
        else:
            h = entry
            fl = ""
        if h not in merged_heads:
            merged_heads[h] = set(fl)
        else:
            merged_heads[h].update(fl)

    if FB_FLAG:
        _fb_step19 = list(_BUILD_WORDLISTS.get("step19_forbidden_allcaps_dotted", []))
        _fb_step19.extend(_BUILD_WORDLISTS.get("step19_forbidden_unhatted_both", []))
        if profile == "tdk":
            _fb_step19.extend(_BUILD_WORDLISTS.get("step19_forbidden_unhatted_tdk", []))
        for _fb_w in _fb_step19:
            merged_heads[_fb_w] = {FB_FLAG}

    _s20_proper_only = _BUILD_WORDLISTS.get("step20_proper_only_strip_plain", [])
    _s20_deriv_back = set(LONG_TO_UTF8[k] for k in ("LI", "LK", "PB", "SZ") if k in LONG_TO_UTF8)
    _s20_deriv_front = set(LONG_TO_UTF8[k] for k in ("LI", "LK", "PF", "SZ") if k in LONG_TO_UTF8)
    for _pw in _s20_proper_only:
        if _pw not in merged_heads:
            continue
        _old_fl = merged_heads[_pw]
        _lv = ""
        for _ch in reversed(tr_lower(_pw)):
            if _ch in "aıâouûeiîöü":
                _lv = _ch
                break
        if _lv in "aıâ":
            _pfl = set(PROPER_B) | _s20_deriv_back
        elif _lv in "ouû":
            _pfl = set(PROPER_O) | _s20_deriv_back
        elif _lv in "öü":
            _pfl = set(PROPER_U) | _s20_deriv_front
        else:
            _pfl = set(PROPER_F) | _s20_deriv_front
        if KC_FLAG:
            _pfl.add(KC_FLAG)
        if NS_FLAG and NS_FLAG in _old_fl:
            _pfl.add(NS_FLAG)
        merged_heads[_pw] = _pfl

    # Strip derivational flags from 2-letter surname 'Şi' so *Şilide (Şi+li+de) is rejected
    if "Şi" in merged_heads:
        for _dfk in ("LI", "LF", "SZ", "LK"):
            if _dfk in LONG_TO_UTF8:
                merged_heads["Şi"].discard(LONG_TO_UTF8[_dfk])

    # Step 23B: purge vetted non-TDK lowercase proper-only twins & strip plain case flags from 'Hdmi'
    for _lw in _BUILD_WORDLISTS.get("step23_purge_lowercase_proper_only", []):
        merged_heads.pop(_lw, None)
    if "Hdmi" in merged_heads:
        merged_heads["Hdmi"] -= COMMON_CASE_CHARS

    _s20_un_ns = (
        set(_BUILD_WORDLISTS.get("step20_un_nosuggest_proper_stems", []))
        | set(_BUILD_WORDLISTS.get("step21_un_nosuggest_proper_stems", []))
        | set(_BUILD_WORDLISTS.get("step22_un_nosuggest_acronyms", []))
    )

    valid_dic_flags = (set(UTF8_TO_LONG.keys()) - DEAD_FLAG_CHARS - {
        LONG_TO_UTF8[f] for f in ('u1', 'u2', 'u3', 'u4', 'uC', 'uI', 'uL', 'uN', 'uP', 'uQ', 'uR', 'uY') if f in LONG_TO_UTF8
    }) | _SPECIAL_EXTRA_CHARS

    rep_keep_multi = set()
    custom_multi_exact = set()
    custom_multi_folded = set()
    if prune_multiword:
        rep_multi_targets = {
            rhs.replace("_", " ")
            for rhs in re.findall(r'^REP\s+\S+\s+(\S+)\s*$', aff_content or "", re.MULTILINE)
            if "_" in rhs
        }
        single_heads = {h for h in merged_heads if " " not in h}
        rep_keep_multi = {
            h for h in rep_multi_targets
            if h in merged_heads and any(t not in single_heads for t in h.split())
        }
        custom_multi_exact = {w for w in (custom_names_orig | custom_abbrevs_orig) if " " in w}
        custom_multi_folded = {tr_lower(w) for w in custom_multi_exact}

    pruned_multiword = 0
    kept_custom_multi = 0
    kept_rep_multi = 0
    deduped_entries = []
    for h in sorted(merged_heads.keys()):
        fl_set = merged_heads[h] & valid_dic_flags
        if prune_multiword and " " in h:
            if h in rep_keep_multi:
                kept_rep_multi += 1
            elif h in custom_multi_exact or tr_lower(h) in custom_multi_folded:
                kept_custom_multi += 1
                if NS_FLAG and "X" not in fl_set:
                    fl_set.add(NS_FLAG)
            else:
                pruned_multiword += 1
                continue
        if h in ("co", "Co"):
            fl_set.discard(_CK_CHAR)
        if h in KEEPCASE_UNIT_HEADS and KC_FLAG:
            fl_set.add(KC_FLAG)
        if NS_FLAG and h in globals().get("NOSUGGEST_EXACT_HEADS", set()) and h not in rep_keep_multi and h not in _s20_un_ns and "X" not in fl_set:
            fl_set.add(NS_FLAG)
        if NS_FLAG and h in _s20_un_ns:
            fl_set.discard(NS_FLAG)
        fl_combined = "".join(sorted(fl_set))
        deduped_entries.append(f"{h}/{fl_combined}" if fl_combined else h)

    if prune_multiword:
        print(f"  Pruned {pruned_multiword:,} compositional/non-custom multi-word entries (kept {kept_custom_multi:,} custom [NoSuggest] + {kept_rep_multi:,} REP-backing).")
    print(f"  Clean entries before dedup: {len(clean_entries):,} -> after dedup: {len(deduped_entries):,}")
    return deduped_entries

def compile_v06(deploy_profile="universal", compile_base=False, skip_tests=False):
    if compile_base:
        print("\n=======================================================")
        print("Compiling base dictionary and grammar rules...")
        print("=======================================================")
        import compile_hunspell
        compile_hunspell.compile_dictionary()
    (
        tdk_words, dd_words, bilim_sanat_lexicon, bilim_sanat_words,
        modern_lexicon, modern_words_all, modern_words_tdk,
        custom_abbrevs, custom_abbrevs_orig, custom_names, custom_names_orig,
        lower_common_authority, upper_only_authority,
    ) = load_lexicons()
    base_lines = get_base_dic_lines(compile_base=compile_base)
    if compile_base:
        print("\nNormalizing base dictionary and affix rules through universal pipeline...")
        norm_aff = build_hardened_aff(profile="universal")
        with open(AFF_SRC, "w", encoding="utf-8") as f:
            f.write(norm_aff)
        base_lines = build_sanitized_dic(
            tdk_words, dd_words, custom_abbrevs, custom_abbrevs_orig, custom_names, custom_names_orig,
            bilim_sanat_lexicon=bilim_sanat_lexicon, bilim_sanat_words=bilim_sanat_words,
            modern_lexicon=modern_lexicon, modern_words_all=modern_words_all, modern_words_tdk=modern_words_tdk,
            lower_common_authority=lower_common_authority, upper_only_authority=upper_only_authority,
            profile="universal", raw_lines=base_lines
        )
    
    profiles = ["tdk", "dd", "universal"]
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    
    for prof in profiles:
        print(f"\n=======================================================")
        print(f"Compiling Turkspell - Profile: [{prof.upper()}]")
        print(f"=======================================================")
        
        prof_dir = DIST_DIR / f"turkspell-{prof}"
        prof_dir.mkdir(parents=True, exist_ok=True)
        
        # Build aff
        aff_content = build_hardened_aff(profile=prof)
        aff_out = prof_dir / "tr.aff"
        with open(aff_out, "w", encoding="utf-8") as f:
            f.write(aff_content)
            
        # Build dic
        dic_entries = build_sanitized_dic(
            tdk_words, dd_words, custom_abbrevs, custom_abbrevs_orig, custom_names, custom_names_orig,
            bilim_sanat_lexicon=bilim_sanat_lexicon, bilim_sanat_words=bilim_sanat_words,
            modern_lexicon=modern_lexicon, modern_words_all=modern_words_all, modern_words_tdk=modern_words_tdk,
            lower_common_authority=lower_common_authority, upper_only_authority=upper_only_authority,
            profile=prof, raw_lines=base_lines, aff_content=aff_content, prune_multiword=True
        )
        dic_out = prof_dir / "tr.dic"
        with open(dic_out, "w", encoding="utf-8") as f:
            f.write(f"{len(dic_entries)}\n")
            for entry in dic_entries:
                f.write(f"{entry}\n")
                
        print(f"Successfully compiled: {prof_dir / 'tr.aff'} and {prof_dir / 'tr.dic'}")
        
    def _copy_file(src, dst):
        import time
        tmp_dst = Path(str(dst) + ".tmp")
        for attempt in range(5):
            try:
                shutil.copy2(src, tmp_dst)
                os.replace(tmp_dst, dst)
                return
            except OSError:
                if tmp_dst.exists():
                    try:
                        tmp_dst.unlink()
                    except OSError:
                        pass
                if attempt == 4:
                    with open(src, "rb") as f_in, open(dst, "wb") as f_out:
                        shutil.copyfileobj(f_in, f_out)
                    return
                time.sleep(0.2)

    # Deploy selected profile to repository root
    print(f"\nDeploying Turkspell ({deploy_profile.upper()}) to repository root ({TURKSPELL_DIR / 'tr.*'})...")
    _copy_file(DIST_DIR / f"turkspell-{deploy_profile}" / "tr.aff", TURKSPELL_DIR / "tr.aff")
    _copy_file(DIST_DIR / f"turkspell-{deploy_profile}" / "tr.dic", TURKSPELL_DIR / "tr.dic")
    
    # Deploy to Firefox addon
    addon_dict_dir = TURKSPELL_DIR / "firefox-addon" / "dictionaries"
    if addon_dict_dir.exists():
        _copy_file(DIST_DIR / f"turkspell-{deploy_profile}" / "tr.aff", addon_dict_dir / "tr.aff")
        _copy_file(DIST_DIR / f"turkspell-{deploy_profile}" / "tr.dic", addon_dict_dir / "tr.dic")
        
    addon_tdk_dict_dir = TURKSPELL_DIR / "firefox-addon-tdk" / "dictionaries"
    if addon_tdk_dict_dir.exists():
        _copy_file(DIST_DIR / "turkspell-tdk" / "tr.aff", addon_tdk_dict_dir / "tr.aff")
        _copy_file(DIST_DIR / "turkspell-tdk" / "tr.dic", addon_tdk_dict_dir / "tr.dic")
        
    print("Deployment complete!")
    print("\nValidating all profile dictionaries and deployed root dictionary...")
    from validate_build import validate
    all_errors, all_warnings = [], []
    for prof in profiles:
        p_dic = str(DIST_DIR / f"turkspell-{prof}" / "tr.dic")
        p_aff = str(DIST_DIR / f"turkspell-{prof}" / "tr.aff")
        p_errs, p_warns = validate(p_dic, p_aff, verbose=False, run_tests=False)
        all_errors.extend(f"[{prof}] {e}" for e in p_errs)
        all_warnings.extend(f"[{prof}] {w}" for w in p_warns)
    errors, warnings = validate(
        str(TURKSPELL_DIR / "tr.dic"),
        str(TURKSPELL_DIR / "tr.aff"),
        run_tests=not skip_tests,
    )
    all_errors.extend(errors)
    all_warnings.extend(warnings)
    for w in all_warnings:
        print(f"  WARNING: {w}")
    for e in all_errors:
        print(f"  ERROR:   {e}")
    if all_errors:
        raise SystemExit(f"\nDictionary validation failed: {len(all_errors)} error(s).")
    print(f"Validation passed ({len(all_warnings)} warning(s)).")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Compile Turkspell Hunspell dictionaries")
    parser.add_argument(
        "--compile-base",
        action="store_true",
        help="Regenerate base tr.dic and tr.aff from source lexicons using build/compile_hunspell.py first"
    )
    parser.add_argument(
        "--deploy-profile",
        default=os.environ.get("TURKSPELL_PROFILE", "universal"),
        choices=["tdk", "universal", "dd"],
        help="Profile to deploy to repo root and firefox-addon (default: universal)"
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Skip running the full morphological regression test suite during post-build validation"
    )
    args = parser.parse_args()
    compile_v06(deploy_profile=args.deploy_profile, compile_base=args.compile_base, skip_tests=args.skip_tests)
