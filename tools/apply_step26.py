"""
tools/apply_step26.py
=====================
Step 26 (Options 1 + 2A + 2B, $0 Modal):
Idempotently applies:
  1. lexicons/custom_abbreviations.json:
     - Removes pure undotted abbreviation leaks {"dk", "sn", "kr", "krş", "Or"}.
     - Unlocks NoSuggest on "TÜVTÜRK" (stored in custom_abbreviations.json).
  2. lexicons/custom_names.json:
     - Unlocks NoSuggest on zero-collision proper nouns:
       {"Citroen", "Wagner", "Acıbadem", "Abdüsselam", "Çerkesya"} (plus "TÜVTÜRK" if present).
  3. lexicons/extra_rep_rules.json:
     - A. Fixes 14 wrong-target / broken legacy exact REP rules in-place.
     - B. Promotes 12 shadowed exact REP rules immediately before "REP ıcak$ acak".
     - C. Appends 5 bare -> dotted Rank-1 REPs (^dk$, ^sn$, ^kr$, ^krş$, ^Or$).

Usage:
  python tools/apply_step26.py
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
EXTRA_REP_PATH = ROOT / "lexicons" / "extra_rep_rules.json"
CUSTOM_ABBREV_PATH = ROOT / "lexicons" / "custom_abbreviations.json"
CUSTOM_NAMES_PATH = ROOT / "lexicons" / "custom_names.json"

REMOVE_UNDOTTED_ABBREVS: set[str] = {"dk", "sn", "kr", "krş", "Or"}

UNLOCK_NOSUGGEST_PROPER: set[str] = {
    "TÜVTÜRK",
    "Citroen",
    "Wagner",
    "Acıbadem",
    "Abdüsselam",
    "Çerkesya",
}

IN_PLACE_FIXES: dict[str, str] = {
    "REP ^gorusmek$ görmek": "REP ^gorusmek$ görüşmek",
    "REP ^geliyon$ geliyor": "REP ^geliyon$ geliyorsun",
    "REP ^bayılıyom$ bayılıyor": "REP ^bayılıyom$ bayılıyorum",
    "REP ^olsalarda$ olsa_da": "REP ^olsalarda$ olsalar_da",
    "REP ^biliyon$ milyon": "REP ^biliyon$ biliyorsun",
    "REP ^herşeyimi$ her_şeyim": "REP ^herşeyimi$ her_şeyimi",
    "REP ^istiyon$ istiyor": "REP ^istiyon$ istiyorsun",
    "REP ^aşagıda$ aşağı_da": "REP ^aşagıda$ aşağıda",
    "REP ^diyoz$ diyorlar": "REP ^diyoz$ diyoruz",
    "REP ^bahcede$ bahçe_de": "REP ^bahcede$ bahçede",
    "REP ^bitenekadar$ bitmesine_kadar": "REP ^bitenekadar$ bitene_kadar",
    "REP ^ınsanların$ İnsanların": "REP ^ınsanların$ insanların",
    "REP ^ınsallah$ İnşallah": "REP ^ınsallah$ inşallah",
    "REP ^bulûğ$ buluğ": "REP ^bulûğ$ büluğ",
}

PROMOTE_BEFORE_ICAK: list[str] = [
    "REP ^devami$ devamı",
    "REP ^ıkili$ ikili",
    "REP ^ıkisi$ ikisi",
    "REP ^arasin$ arasın",
    "REP ^yaslarinda$ yaşlarında",
    "REP ^yasamadim$ yaşamadım",
    "REP ^haslanmis$ haşlanmış",
    "REP ^yasiyor$ yaşıyor",
    "REP ^yasiyorum$ yaşıyorum",
    "REP ^kisminin$ kısmının",
    "REP ^cokta$ çok_da",
    "REP ^nasilda$ nasıl_da",
]

APPEND_DOTTED_REPS: list[str] = [
    "REP ^dk$ dk.",
    "REP ^sn$ sn.",
    "REP ^kr$ kr.",
    "REP ^krş$ krş.",
    "REP ^Or$ Or.",
]


def main() -> None:
    # ── 1. lexicons/custom_abbreviations.json ──────────────────────────────
    abbrevs: list[dict] = json.loads(CUSTOM_ABBREV_PATH.read_text(encoding="utf-8"))
    orig_ab_cnt = len(abbrevs)
    removed_ab: list[str] = []
    unlocked_ab: list[str] = []
    new_abbrevs: list[dict] = []
    for entry in abbrevs:
        lemma = entry.get("lemma")
        if lemma in REMOVE_UNDOTTED_ABBREVS:
            removed_ab.append(lemma)
            continue
        if lemma in UNLOCK_NOSUGGEST_PROPER and "NoSuggest" in entry.get("attributes", []):
            entry = {**entry, "attributes": [a for a in entry["attributes"] if a != "NoSuggest"]}
            unlocked_ab.append(lemma)
        new_abbrevs.append(entry)
    if removed_ab or unlocked_ab:
        CUSTOM_ABBREV_PATH.write_text(
            json.dumps(new_abbrevs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"[custom_abbreviations.json] {orig_ab_cnt} -> {len(new_abbrevs)}")
    print(f"  Removed undotted: {len(removed_ab)} ({sorted(removed_ab)})")
    print(f"  Unlocked NoSuggest: {len(unlocked_ab)} ({sorted(unlocked_ab)})")

    # ── 2. lexicons/custom_names.json ──────────────────────────────────────
    names: list[dict] = json.loads(CUSTOM_NAMES_PATH.read_text(encoding="utf-8"))
    unlocked_nm: list[str] = []
    for entry in names:
        lemma = entry.get("lemma")
        if lemma in UNLOCK_NOSUGGEST_PROPER and "NoSuggest" in entry.get("attributes", []):
            entry["attributes"] = [a for a in entry["attributes"] if a != "NoSuggest"]
            unlocked_nm.append(lemma)
    if unlocked_nm:
        CUSTOM_NAMES_PATH.write_text(
            json.dumps(names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"[custom_names.json] ({len(names)} entries) unlocked NoSuggest: {len(unlocked_nm)} ({sorted(unlocked_nm)})")

    # ── 3. lexicons/extra_rep_rules.json ───────────────────────────────────
    reps: list[str] = json.loads(EXTRA_REP_PATH.read_text(encoding="utf-8"))
    orig_rep_cnt = len(reps)

    fixed: dict[str, int] = {}
    new_reps: list[str] = []
    for r in reps:
        if r in IN_PLACE_FIXES:
            fixed[r] = fixed.get(r, 0) + 1
            new_reps.append(IN_PLACE_FIXES[r])
        else:
            new_reps.append(r)

    # Promote shadowed exact REPs immediately before 'REP ıcak$ acak'
    promote_set = set(PROMOTE_BEFORE_ICAK)
    new_reps = [r for r in new_reps if r not in promote_set]
    try:
        icak_idx = new_reps.index("REP ıcak$ acak")
    except ValueError as exc:
        raise RuntimeError("Could not locate anchor 'REP ıcak$ acak' in extra_rep_rules.json") from exc
    new_reps[icak_idx:icak_idx] = PROMOTE_BEFORE_ICAK

    # Append bare -> dotted REPs (dedup)
    existing = set(new_reps)
    appended: list[str] = []
    for r in APPEND_DOTTED_REPS:
        if r not in existing:
            new_reps.append(r)
            existing.add(r)
            appended.append(r)

    EXTRA_REP_PATH.write_text(
        json.dumps(new_reps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"[extra_rep_rules.json] {orig_rep_cnt} -> {len(new_reps)} rules")
    print(f"  In-place fixes applied: {len(fixed)}/{len(IN_PLACE_FIXES)}")
    missing_fixes = set(IN_PLACE_FIXES) - set(fixed)
    if missing_fixes:
        print(f"    (not matched — already fixed or absent: {sorted(missing_fixes)})")
    print(f"  Promoted before ıcak$:  {len(PROMOTE_BEFORE_ICAK)} ({PROMOTE_BEFORE_ICAK})")
    print(f"  Appended dotted REPs:   {len(appended)} ({appended})")


if __name__ == "__main__":
    main()
