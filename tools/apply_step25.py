"""
tools/apply_step25.py
=====================
Step 25 — Phase 25B (Option 1):
Idempotently applies surgical high-confidence fixes across Tracks 1, 3, and 4:
  1. lexicons/extra_rep_rules.json:
     - A. Fixes 27 confirmed wrong/invalid REP rules in-place.
     - B. Removes 9 broken / dead / wrong-duplicate REP rules.
     - C. Promotes 2 shadowed exact REPs (^kavrami$, ^beenim$) + 4 high-impact
          Track 4 REPs (^türkiyenin$, ^türk$, ^türkçe$, ^iphone$) immediately
          before 'REP ıcak$ acak'.
     - D. Appends 12 vetted Track 3 bare -> dotted Rank-1 REPs.
  2. lexicons/custom_abbreviations.json: removes bare undotted 'Ltd'
     (leaves 'Ltd.', 'Sb', 'Yb', 'Kora', 'Tuğa', 'bl.' untouched).
  3. lexicons/custom_names.json: removes bare undotted 'Korg'
     (so existing 'REP ^Korg$ Korg.' fires #1).
  4. lexicons/modern_turkish_lexicon.json: appends Universal-only
     'premium' and 'admin' (tdk_compatible: False — zero TDK/DD leaks).

Usage:
  python tools/apply_step25.py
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
MODERN_LEX_PATH = ROOT / "lexicons" / "modern_turkish_lexicon.json"

IN_PLACE_FIXES: dict[str, str] = {
    "REP ^temelkuran$ temel_kuran": "REP ^temelkuran$ temel_kural",
    "REP ^emeklı$ Emekli": "REP ^emeklı$ emekli",
    "REP ^şemşipaşa$ Şemsi_paşa": "REP ^şemşipaşa$ Şemsi_Paşa",
    "REP ^tiktokta$ Tiktok'ta": "REP ^tiktokta$ TikTok'ta",
    "REP ^tiktoktan$ Tiktok'tan": "REP ^tiktoktan$ TikTok'tan",
    "REP ^insuflasyon$ insüflasyon": "REP ^insuflasyon$ enflasyon",
    "REP ^düşünüyom$ düşünüyor": "REP ^düşünüyom$ düşünüyorum",
    "REP ^gidiyon$ gidiyor": "REP ^gidiyon$ gidiyorsun",
    "REP ^oyuzden$ yüzünden": "REP ^oyuzden$ o_yüzden",
    "REP ^ayçicek$ açacak": "REP ^ayçicek$ ayçiçeği",
    "REP ^bitenekadar$ bite_kadar": "REP ^bitenekadar$ bitmesine_kadar",
    "REP ^cikaracak$ çıkacak": "REP ^cikaracak$ çıkaracak",
    "REP ^Atgm$ Atgm.": "REP ^Atgm$ Atğm.",
    "REP ^istesende$ istese_de": "REP ^istesende$ istesen_de",
    "REP ^avrupasında$ Avrupası'nda": "REP ^avrupasında$ Avrupa'sında",
    "REP ^hükumetimiz$ hükümetimiz": "REP ^hükumetimiz$ hükûmetimiz",
    "REP ^gökcek$ göcek": "REP ^gökcek$ Göcek",
    "REP ^gocek$ göcek": "REP ^gocek$ Göcek",
    "REP ^A.g.y$ a.g.y.": "REP ^A.g.y$ agy.",
    "REP ^a.g.y$ a.g.y.": "REP ^a.g.y$ agy.",
    "REP ^isbirligi$ işbirliği": "REP ^isbirligi$ iş_birliği",
    "REP ^altyazi$ altyazı": "REP ^altyazi$ alt_yazı",
    "REP ^dogalgaz$ doğalgaz": "REP ^dogalgaz$ doğal_gaz",
    "REP ^disisleri$ dışişleri": "REP ^disisleri$ dış_işleri",
    "REP ^grantın$ Grant'ın": "REP ^grantın$ Grant'in",
    "REP ^henrynin$ Henry'nin": "REP ^henrynin$ Henry'in",
    "REP ^Bl$ Bl.": "REP ^Bl$ bl.",
}

REMOVE_RULES: set[str] = {
    "REP ^biyotıp$ biyotip",
    "REP micem$ bileceğim",
    "REP haftaiçinde hafta_içi",
    "REP ^agy$ a.g.y.",
    "REP ^telg$ Telg.",
    "REP ^tic$ Tic.",
    "REP ^zool$ Zool.",
    "REP ^işl$ İşl.",
    "REP ^konuşulacağa$ konuşulacağına",
    "REP ^yıldıztabya$ yıldız_tabya",
    "REP ^yıldıztabya$ Yıldız_Tabya",
}

PROMOTE_BEFORE_ICAK: list[str] = [
    "REP ^kavrami$ kavramı",
    "REP ^beenim$ benim",
    "REP ^türkiyenin$ Türkiye'nin",
    "REP ^türk$ Türk",
    "REP ^türkçe$ Türkçe",
    "REP ^iphone$ iPhone",
]

APPEND_DOTTED_REPS: list[str] = [
    "REP ^Ltd$ Ltd.",
    "REP ^Bl$ bl.",
    "REP ^bl$ bl.",
    "REP ^Ort$ Ort.",
    "REP ^Yd$ Yd.",
    "REP ^Kd$ Kd.",
    "REP ^astrol$ astrol.",
    "REP ^huk$ huk.",
    "REP ^mec$ mec.",
    "REP ^fel$ fel.",
    "REP ^hek$ hek.",
    "REP ^fiz$ fiz.",
]

UNIVERSAL_MODERN_ADDITIONS: list[dict] = [
    {"lemma": "premium", "pos": "Noun", "attributes": [], "tdk_compatible": False, "nosuggest": False, "freq": 25159},
    {"lemma": "admin", "pos": "Noun", "attributes": [], "tdk_compatible": False, "nosuggest": False, "freq": 20233},
]


def main() -> None:
    # ── 1. lexicons/extra_rep_rules.json ────────────────────────────────────
    reps: list[str] = json.loads(EXTRA_REP_PATH.read_text(encoding="utf-8"))
    orig_rep_cnt = len(reps)

    fixed: dict[str, int] = {}
    removed: dict[str, int] = {}
    new_reps: list[str] = []
    for r in reps:
        if r in REMOVE_RULES:
            removed[r] = removed.get(r, 0) + 1
            continue
        if r in IN_PLACE_FIXES:
            fixed[r] = fixed.get(r, 0) + 1
            new_reps.append(IN_PLACE_FIXES[r])
        else:
            new_reps.append(r)

    # C. Promote/place high-impact exact rules immediately before 'REP ıcak$ acak'
    promote_set = set(PROMOTE_BEFORE_ICAK)
    new_reps = [r for r in new_reps if r not in promote_set]
    try:
        icak_idx = new_reps.index("REP ıcak$ acak")
    except ValueError as exc:
        raise RuntimeError("Could not locate anchor 'REP ıcak$ acak' in extra_rep_rules.json") from exc
    new_reps[icak_idx:icak_idx] = PROMOTE_BEFORE_ICAK

    # D. Append vetted bare -> dotted Rank-1 REPs
    existing = set(new_reps)
    appended: list[str] = []
    for r in APPEND_DOTTED_REPS:
        if r not in existing:
            new_reps.append(r)
            existing.add(r)
            appended.append(r)

    EXTRA_REP_PATH.write_text(json.dumps(new_reps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[extra_rep_rules.json] {orig_rep_cnt} -> {len(new_reps)} rules")
    print(f"  In-place fixes applied: {len(fixed)}/{len(IN_PLACE_FIXES)}")
    missing_fixes = set(IN_PLACE_FIXES) - set(fixed)
    if missing_fixes:
        print(f"    (not matched — already fixed or absent: {sorted(missing_fixes)})")
    print(f"  Removed rules:          {len(removed)}/{len(REMOVE_RULES)} ({sorted(removed)})")
    print(f"  Promoted before ıcak$:  {len(PROMOTE_BEFORE_ICAK)} ({PROMOTE_BEFORE_ICAK})")
    print(f"  Appended dotted REPs:   {len(appended)} ({appended})")

    # ── 2. lexicons/custom_abbreviations.json (remove bare 'Ltd') ───────────
    abbrevs: list[dict] = json.loads(CUSTOM_ABBREV_PATH.read_text(encoding="utf-8"))
    new_abbrevs = [x for x in abbrevs if x.get("lemma") != "Ltd"]
    rem_ab = len(abbrevs) - len(new_abbrevs)
    if rem_ab:
        CUSTOM_ABBREV_PATH.write_text(json.dumps(new_abbrevs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[custom_abbreviations.json] removed bare 'Ltd': {rem_ab} ({len(abbrevs)} -> {len(new_abbrevs)})")

    # ── 3. lexicons/custom_names.json (remove bare 'Korg', add 'Şemsi', unlock 'Göcek') ─
    names: list[dict] = json.loads(CUSTOM_NAMES_PATH.read_text(encoding="utf-8"))
    new_names = [x for x in names if x.get("lemma") != "Korg"]
    rem_nm = len(names) - len(new_names)
    added_semsi = False
    unlocked_gocek = False
    has_semsi = any(x.get("lemma") == "Şemsi" for x in new_names)
    if not has_semsi:
        new_names.append({"lemma": "Şemsi", "pos": "ProperNoun", "attributes": []})
        added_semsi = True
    for x in new_names:
        if x.get("lemma") == "Göcek" and "NoSuggest" in x.get("attributes", []):
            x["attributes"] = [a for a in x["attributes"] if a != "NoSuggest"]
            unlocked_gocek = True
    if rem_nm or added_semsi or unlocked_gocek:
        CUSTOM_NAMES_PATH.write_text(json.dumps(new_names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[custom_names.json] removed bare 'Korg': {rem_nm} | added 'Şemsi': {added_semsi} | unlocked 'Göcek': {unlocked_gocek} ({len(names)} -> {len(new_names)})")

    # ── 4. lexicons/modern_turkish_lexicon.json (Universal-only modern) ─────
    modern: list[dict] = json.loads(MODERN_LEX_PATH.read_text(encoding="utf-8"))
    mod_lemmas = {x.get("lemma") for x in modern}
    added_mod: list[str] = []
    for entry in UNIVERSAL_MODERN_ADDITIONS:
        if entry["lemma"] not in mod_lemmas:
            modern.append(entry)
            mod_lemmas.add(entry["lemma"])
            added_mod.append(entry["lemma"])
    if added_mod:
        MODERN_LEX_PATH.write_text(json.dumps(modern, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[modern_turkish_lexicon.json] added Universal-only: {len(added_mod)} ({added_mod})")


if __name__ == "__main__":
    main()
