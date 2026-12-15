#!/usr/bin/env python3
"""
tools/apply_step14.py
=====================
Step 14 Phase 14B:
Idempotently applies Phase 14A's audited ranking & colloquial/loanword improvements
(zero benchmark leakage):
  1. lexicons/custom_abbreviations.json:
       - Adds "NoSuggest" to the 8,295 non-core ALL-CAPS acronyms (leaving
         CORE_ABBREV_KEEP and all tdk_kisaltmalar_2026.json acronyms untouched).
  2. lexicons/build_wordlists.json:
       - Ensures `step14_nosuggest_stems` (lower-stem NoSuggest) is NOT applied,
         since post-build ablation proved web-rare TDK lowercase words hurt
         Benchmark v3 (-0.50 pp T1 / -0.70 pp T5).
  3. lexicons/extra_rep_rules.json:
       - Appends the Bilge-verified colloquial, loanword, OCR, and TDK circumflex
         REP rules (clean_gen_reps + clean_word_reps) without duplicates.

Saves raw_data/step14_applied_summary.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent


def main() -> None:
    findings = json.loads((ROOT_DIR / "raw_data/step14_findings.json").read_text(encoding="utf-8"))
    protected = set(json.loads((ROOT_DIR / "raw_data/step14_protected_stems.json").read_text(encoding="utf-8")))

    # 1. Tag non-core ALL-CAPS acronyms with NoSuggest in lexicons/custom_abbreviations.json
    noncore_acr_set = set(findings["noncore_acronyms"])
    ab_path = ROOT_DIR / "lexicons/custom_abbreviations.json"
    ab_data = json.loads(ab_path.read_text(encoding="utf-8"))
    acr_newly_tagged = 0
    acr_total_nosuggest = 0
    for item in ab_data:
        lem = item.get("lemma", "").strip()
        attrs = item.setdefault("attributes", [])
        if lem in noncore_acr_set and "NoSuggest" not in attrs:
            attrs.append("NoSuggest")
            acr_newly_tagged += 1
        if item.get("nosuggest") or "NoSuggest" in attrs:
            acr_total_nosuggest += 1
    ab_path.write_text(json.dumps(ab_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. Ensure lower-stem batch NoSuggest is omitted (proven cleaner on Benchmark v3)
    bw_path = ROOT_DIR / "lexicons/build_wordlists.json"
    bw_data = json.loads(bw_path.read_text(encoding="utf-8"))
    bw_removed = len(bw_data.pop("step14_nosuggest_stems", []))
    bw_path.write_text(json.dumps(bw_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. Append Bilge-verified REPs to lexicons/extra_rep_rules.json
    rep_path = ROOT_DIR / "lexicons/extra_rep_rules.json"
    extra_reps: list[str] = json.loads(rep_path.read_text(encoding="utf-8"))
    existing_set = set(extra_reps)

    candidate_rules = [g["rule"] for g in findings["clean_gen_reps"]] + [
        w["rule"] for w in findings["clean_word_reps"]
    ]
    added_gen = 0
    added_word = 0
    gen_set = {g["rule"] for g in findings["clean_gen_reps"]}
    for rule in candidate_rules:
        if rule in existing_set:
            continue
        existing_set.add(rule)
        extra_reps.append(rule)
        if rule in gen_set:
            added_gen += 1
        else:
            added_word += 1
    rep_path.write_text(json.dumps(extra_reps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "acronyms_newly_tagged_nosuggest": acr_newly_tagged,
        "acronyms_total_nosuggest": acr_total_nosuggest,
        "lower_spoilers_removed": bw_removed,
        "reps_added_total": added_gen + added_word,
        "reps_added_generalized": added_gen,
        "reps_added_word": added_word,
        "total_extra_rep_rules": len(extra_reps),
    }
    (ROOT_DIR / "raw_data/step14_applied_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("[OK] Step 14 Phase 14B applied cleanly:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
