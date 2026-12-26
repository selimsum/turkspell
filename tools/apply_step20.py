"""
tools/apply_step20.py
=====================
Applies Step 20 Phase 20B (Option 1 — High-Precision Combined):
  1. Adds lexicons/build_wordlists.json::step20_proper_only_strip_plain (10
     genuine non-homograph proper nouns that leaked plain common-noun case flags).
  2. Appends precision-filtered Step 20 REPs to lexicons/extra_rep_rules.json
     (idempotent, preserving existing REP order — NO global reordering):
       - Track 1B gen_stem_reps: ~72 generalized stem-prefix REPs (excluding
         circumflex strippers and bare suffix fragments ^ecegi / ^acagi).
       - Track 1B fw2_typos (Tier 1 exact ASCII/diacritic/casing/space fold +
         Tier 2 single-char omission/insertion typos with Bilge delta >= 4.0,
         hard-banning circumflex stripping and vetted false positives).
       - Track 2C missing_apostrophe ONLY (dropping all false_apostrophe false
         positives and ambiguous names).

Idempotent: safe to re-run (produces zero diff once applied).
Usage:
  python tools/apply_step20.py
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
HATS = set("âîûÂÎÛ")

PROPER_ONLY_STRIP_PLAIN = [
    "Karaçi",
    "Kolombiya",
    "Misakımilli",
    "Misakımillî",
    "Paraguay",
    "Peru",
    "Urumçi",
    "Uruguay",
    "Venezuela",
    "Şili",
]

GEN_SKIP_PREFIXES = {"^ecegi", "^acagi"}
WORD_TIER1_SKIP = {"birmebzul", "câhil"}
WORD_TIER2_SKIP = {
    "varantlarda", "burdada", "serviksin", "kresel", "vakite",
    "haydutu", "bieten", "terfii", "yapılm", "yerede",
    "rmekte", "ktörün", "ehediye", "kyapılması", "meyili",
    "câhil",
}
APOS_SKIP = {"Sinanın", "Michela", "Abdula", "Bille"}

_FOLD_MAP = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _fold(s: str) -> str:
    return (
        s.replace("İ", "i")
        .replace("I", "ı")
        .lower()
        .replace("'", "")
        .replace("_", "")
        .replace(" ", "")
        .translate(_FOLD_MAP)
    )


def _ed(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if ca == cb else 1))
        prev = cur
    return prev[-1]


def _tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def _strips_hat(src: str, dst: str) -> bool:
    return any(c in HATS for c in src) and not any(c in HATS for c in dst)


def main() -> None:
    findings = json.loads((ROOT / "raw_data" / "step20_findings.json").read_text(encoding="utf-8"))

    # 1. Build precision-filtered Step 20 REPs
    gen_rules = []
    for g in findings["t1b_gen_safe"]:
        pref, tgt = g["prefix"], g["target"]
        if pref in GEN_SKIP_PREFIXES or _strips_hat(pref, tgt):
            continue
        gen_rules.append(f"REP {pref} {tgt}")

    tier1_rules = []
    tier2_rules = []
    for r in findings["t1b_word_med"]:
        if r["prev_top1"].replace(" ", "_") == r["target"]:
            continue
        p, t = r["probe"], r["target"]
        if _strips_hat(p, t):
            continue
        fp, ft = _fold(p), _fold(t)
        if fp == ft:
            if p in WORD_TIER1_SKIP:
                continue
            tier1_rules.append(f"REP ^{p}$ {t}")
        elif (
            len(p) >= 6
            and abs(len(p) - len(t)) == 1
            and _ed(fp, ft) == 1
            and r["bilge_delta"] >= 4.0
            and p not in WORD_TIER2_SKIP
        ):
            tier2_rules.append(f"REP ^{p}$ {t}")

    apos_rules = []
    un_ns_stems = set()
    for r in findings["t2c_apos_safe"]:
        if r["kind"] != "missing_apostrophe":
            continue
        p, t = r["probe"], r["target"]
        if p in APOS_SKIP:
            continue
        stem = t.split("'")[0]
        if len(stem) < 5:
            continue
        un_ns_stems.add(stem)
        apos_rules.append(f"REP ^{_tr_lower(p)}$ {t}")

    un_ns_list = sorted(un_ns_stems)

    # 2. Update lexicons/build_wordlists.json
    p_bw = ROOT / "lexicons" / "build_wordlists.json"
    raw_bw = p_bw.read_text(encoding="utf-8")
    bw = json.loads(raw_bw)
    bw["step20_proper_only_strip_plain"] = PROPER_ONLY_STRIP_PLAIN
    bw["step20_un_nosuggest_proper_stems"] = un_ns_list
    new_raw_bw = json.dumps(bw, ensure_ascii=False, indent=2) + "\n"
    if new_raw_bw != raw_bw:
        with p_bw.open("w", encoding="utf-8", newline="\n") as f:
            f.write(new_raw_bw)
        print(
            f"build_wordlists.json: step20_proper_only_strip_plain={len(PROPER_ONLY_STRIP_PLAIN)}, "
            f"step20_un_nosuggest_proper_stems={len(un_ns_list)}"
        )
    else:
        print("build_wordlists.json: unchanged")

    # 3. Append deduplicated to lexicons/extra_rep_rules.json (preserving existing order)
    p_rep = ROOT / "lexicons" / "extra_rep_rules.json"
    reps = json.loads(p_rep.read_text(encoding="utf-8"))
    seen = set(reps)
    counts = {}
    for label, batch in (
        ("1B_gen", sorted(set(gen_rules))),
        ("1B_t1", sorted(set(tier1_rules))),
        ("1B_t2", sorted(set(tier2_rules))),
        ("2C_apos", sorted(set(apos_rules))),
    ):
        added = 0
        for rule in batch:
            if rule not in seen:
                reps.append(rule)
                seen.add(rule)
                added += 1
        counts[label] = added

    if any(counts.values()):
        with p_rep.open("w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(reps, ensure_ascii=False, indent=2) + "\n")
    print(
        f"extra_rep_rules.json: +{counts['1B_gen']} (1B_gen) +{counts['1B_t1']} (1B_t1) "
        f"+{counts['1B_t2']} (1B_t2) +{counts['2C_apos']} (2C_apos) -> total={len(reps)}"
    )


if __name__ == "__main__":
    main()
