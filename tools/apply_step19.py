"""
tools/apply_step19.py
=====================
Applies Step 19 Phase 19B (Option 1 — safety-filtered Combined Track 1 + Track 2):
  1. Removes shadowed Title-case duplicate 'Bl.' from custom_abbreviations.json
     and build_wordlists.json::dotted_abbrev_flags, and strips 'KC' from the 33
     lowercase dotted abbreviations (including 'bl.') so both lowercase and
     Title-case forms work cleanly while ALL-CAPS forms can be forbidden.
  2. Appends 941 safe Step 19 REPs to lexicons/extra_rep_rules.json (idempotent):
       - 96 lowercase Track 2B dotted-abbrev REPs
       - 787 lowercase dotless Track 2C multi-dot acronym REPs
       - 58 exact-case missing-dot Track 2B dotted-abbrev REPs
     (skipping TDK-excluded forms and common 2-letter collisions).
  3. Stores in lexicons/build_wordlists.json:
       - tdk_circumflex_rep (8 prioritized TDK-only anchored circumflex REPs, no leading "REP ")
       - step19_forbidden_allcaps_dotted (32 verified-effective ALL-CAPS dotted forms)
       - step19_forbidden_unhatted_both (5 illicit unhatted forms valid as hatted in both TDK & DD)
       - step19_forbidden_unhatted_tdk (20 TDK-only illicit unhatted forms; 81 homographs untouched)
       - step19_strip_kc_lower_dotted (33 lowercase dotted forms with KC stripped)

Idempotent: safe to re-run (produces zero diff once applied).
Usage:
  python tools/apply_step19.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


# Clean, non-proper, TDK-only anchored circumflex REPs (build.py prepends "REP " and puts them first)
TDK_CIRCUMFLEX_REPS = [
    "^halsizlik$ hâlsizlik",
    "^dahiliye$ dâhiliye",
    "^halet$ hâlet",
    "^rükua$ rükûya",
    "^babagan$ Babagân",
    "^hayalilik$ hayalîlik",
    "^pişekarlık$ Pişekârlık",
    "^türkkari$ Türkkâri",
]

# 32 verified-effective ALL-CAPS forms blocked via FORBIDDENWORD (the other 22 pass via dot-stripping fallback)
EFFECTIVE_ALLCAPS_DOTTED = [
    "ARK.", "BAK.", "BAS.", "BAĞ.", "BOT.", "BÖL.", "CAL.", "DAK.",
    "DOĞ.", "EKON.", "FOLK.", "FOTO.", "FİL.", "GR.", "GÖN.", "HAZ.",
    "KR.", "KRŞ.", "KİM.", "MAT.", "MEY.", "MİM.", "MİN.", "OTO.",
    "PED.", "SN.", "SÜT.", "TAR.", "TEL.", "ÖL.", "ÖR.", "ÖZ.",
]

# 32 lowercase counterparts + 'bl.' with KC stripped so Title-case is accepted
STRIP_KC_LOWER_DOTTED = [
    "ark.", "bak.", "bas.", "bağ.", "bot.", "böl.", "cal.", "dak.",
    "doğ.", "ekon.", "fil.", "folk.", "foto.", "gr.", "gön.", "haz.",
    "kim.", "kr.", "krş.", "mat.", "mey.", "mim.", "min.", "oto.",
    "ped.", "sn.", "süt.", "tar.", "tel.", "öl.", "ör.", "öz.",
    "bl.",
]

# Strictly non-homograph unhatted errors whose hatted stems exist in BOTH TDK and DD
FORBIDDEN_UNHATTED_BOTH = [
    "alimce",
    "karsızca",
    "manicilik",
    "tabiinden",
    "vakıflık",
]

# TDK-only illicit unhatted forms (DD omits millî/metîn and uses unhatted fanilik/halen/millilik)
FORBIDDEN_UNHATTED_TDK = [
    "daimi",
    "ebedi",
    "ezeli",
    "fanilik",
    "halen",
    "halende",
    "haliyle",
    "hayalı",
    "mahallileşmek",
    "mahallilik",
    "metinlik",
    "millici",
    "millicilik",
    "millileşme",
    "millileşmek",
    "millileştirilme",
    "millileştirilmek",
    "millileştirme",
    "millileştirmek",
    "millilik",
]

# Track 2B lowercase probes skipped due to common Turkish word collisions
SKIP_T2B_LOWER_PROBES = {"bl", "no"}

# Track 2C dotless lowercase probes skipped (TDK-excluded or colliding with common 2-letter words)
SKIP_T2C_LOWER_PROBES = {"t.c", "m.ö", "m.s", "a.ş", "v.b", "v.s", "v.d", "y.y", "d.r"}

# 58 exact-case missing-dot Track 2B probes (Hunspell checks exact-case REP when query has no '.')
EXACT_CASE_T2B_PROBES = [
    "Adr", "Ank", "Asb", "Ass", "Atgm", "Atğm", "Bld", "Blv", "Bn", "Bulg",
    "Bşk", "Dipl", "Dışiş", "Ecz", "Emn", "Ens", "Fels", "Gmr", "Hst", "Hv",
    "Jap", "Kuv", "Müd", "Mür", "Nö", "Nöb", "Odt", "Okt", "Onb", "Opr",
    "Ord", "Plt", "Rekt", "Sl", "Srp", "Tbp", "Telg", "Tic", "Tlf", "Tug",
    "Tüma", "Tümh", "Uzm", "Vet", "Yard", "Yd", "Yrb", "Zool", "Çvş", "Öğr",
    "Üni", "İbr", "İmp", "İtal", "İzm", "İşl", "Şb", "Şrt",
]


def _strip_kc(flags: str) -> str:
    return " ".join(tok for tok in flags.split() if tok != "KC")


def main() -> None:
    findings = json.loads((ROOT / "raw_data" / "step19_findings.json").read_text(encoding="utf-8"))

    # 1. Remove shadowed Title-case duplicate 'Bl.' from custom_abbreviations.json
    p_ca = ROOT / "lexicons" / "custom_abbreviations.json"
    ca = json.loads(p_ca.read_text(encoding="utf-8"))
    new_ca = [e for e in ca if e.get("lemma") != "Bl."]
    if len(new_ca) != len(ca):
        with p_ca.open("w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(new_ca, ensure_ascii=False, indent=2) + "\n")
        print(f"custom_abbreviations.json: removed 'Bl.' ({len(ca)} -> {len(new_ca)})")
    else:
        print(f"custom_abbreviations.json: unchanged ({len(ca)})")

    # 2. Append safe Track 2B (lowercase), Track 2C (lowercase dotless), and Track 2B (exact-case missing-dot) REPs
    p_rep = ROOT / "lexicons" / "extra_rep_rules.json"
    reps = json.loads(p_rep.read_text(encoding="utf-8"))
    seen_rep = set(reps)

    add_2b_lower = []
    for x in findings["t2b_safe"]:
        probe = tr_lower(x["probe"]).rstrip(".")
        if probe in SKIP_T2B_LOWER_PROBES:
            continue
        add_2b_lower.append(f"REP ^{probe}$ {x['target']}")

    add_2c_lower = []
    for x in findings["t2c_multidot_reps"]:
        probe = tr_lower(x["probe"]).rstrip(".")
        if probe in SKIP_T2C_LOWER_PROBES:
            continue
        add_2c_lower.append(f"REP ^{probe}$ {x['target']}")

    exact_set = set(EXACT_CASE_T2B_PROBES)
    add_2b_exact = [
        f"REP ^{x['probe']}$ {x['target']}"
        for x in findings["t2b_safe"]
        if x["probe"] in exact_set
    ]

    counts = {}
    for label, batch in (("2B_lower", add_2b_lower), ("2C_lower", add_2c_lower), ("2B_exact", add_2b_exact)):
        added = 0
        for r in batch:
            if r not in seen_rep:
                reps.append(r)
                seen_rep.add(r)
                added += 1
        counts[label] = added

    if any(counts.values()):
        with p_rep.open("w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(reps, ensure_ascii=False, indent=2) + "\n")
    print(
        f"extra_rep_rules.json: +{counts['2B_lower']} (2B_lower) "
        f"+{counts['2C_lower']} (2C_lower) +{counts['2B_exact']} (2B_exact) -> total={len(reps)}"
    )

    # 3. Update lexicons/build_wordlists.json
    p_bw = ROOT / "lexicons" / "build_wordlists.json"
    raw_bw = p_bw.read_text(encoding="utf-8")
    bw = json.loads(raw_bw)

    bw["dotted_abbrev_flags"].pop("Bl.", None)
    for k in STRIP_KC_LOWER_DOTTED:
        if k in bw["dotted_abbrev_flags"]:
            bw["dotted_abbrev_flags"][k] = _strip_kc(bw["dotted_abbrev_flags"][k])

    bw["tdk_circumflex_rep"] = TDK_CIRCUMFLEX_REPS
    bw["step19_forbidden_allcaps_dotted"] = EFFECTIVE_ALLCAPS_DOTTED
    bw["step19_forbidden_unhatted_both"] = FORBIDDEN_UNHATTED_BOTH
    bw["step19_forbidden_unhatted_tdk"] = FORBIDDEN_UNHATTED_TDK
    bw["step19_strip_kc_lower_dotted"] = STRIP_KC_LOWER_DOTTED

    new_raw_bw = json.dumps(bw, ensure_ascii=False, indent=2) + "\n"
    if new_raw_bw != raw_bw:
        with p_bw.open("w", encoding="utf-8", newline="\n") as f:
            f.write(new_raw_bw)
        print("build_wordlists.json: updated")
    else:
        print("build_wordlists.json: unchanged")


if __name__ == "__main__":
    main()
