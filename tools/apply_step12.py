#!/usr/bin/env python3
"""
tools/apply_step12.py
=====================
Step 12 Phase 12B:
Idempotently appends strictly non-redundant, subsumption-pruned, Bilge-verified
generalized multi-diacritic REP patterns (`^prefix`, `suffix$`, `mid`) from
raw_data/step12_findings.json into lexicons/extra_rep_rules.json.

Saves raw_data/step12_applied_summary.json.
Zero benchmark leakage: every rule originates strictly from FineWeb-2 Step 12A mining.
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


def prune_subsumed(items: list[dict], kind: str) -> tuple[list[dict], list[dict]]:
    """Drop any longer rule strictly subsumed by a shorter rule in the same family."""
    by_len = sorted(items, key=lambda x: (len(x["lhs"]), -x["types_fixed"]))
    kept: list[dict] = []
    dropped: list[dict] = []
    for it in by_len:
        lhs, rhs = it["lhs"], it["rhs"]
        subsumed = False
        for k in kept:
            kl, kr = k["lhs"], k["rhs"]
            if len(kl) < len(lhs):
                if kind == "prefix" and lhs.startswith(kl) and rhs.startswith(kr) and lhs[len(kl) :] == rhs[len(kr) :]:
                    subsumed = True
                    break
                if kind == "suffix" and lhs.endswith(kl) and rhs.endswith(kr) and lhs[: -len(kl)] == rhs[: -len(kr)]:
                    subsumed = True
                    break
                if kind == "mid" and kl in lhs:
                    idx = lhs.find(kl)
                    if rhs[:idx] == lhs[:idx] and rhs[idx : idx + len(kr)] == kr and rhs[idx + len(kr) :] == lhs[idx + len(kl) :]:
                        subsumed = True
                        break
        if subsumed:
            dropped.append(it)
        else:
            kept.append(it)
    kept.sort(key=lambda x: (-x["types_fixed"], -x["total_fail_freq"]))
    return kept, dropped


def main() -> None:
    findings = json.loads((ROOT_DIR / "raw_data/step12_findings.json").read_text(encoding="utf-8"))
    raw_reps = findings["winning_reps"]

    by_kind = {"prefix": [], "suffix": [], "mid": []}
    for r in raw_reps:
        by_kind[r["kind"]].append(r)

    pruned: list[dict] = []
    subsumed_counts = {}
    kept_counts = {}
    for kind in ("prefix", "suffix", "mid"):
        kp, dr = prune_subsumed(by_kind[kind], kind)
        pruned.extend(kp)
        kept_counts[kind] = len(kp)
        subsumed_counts[kind] = len(dr)

    rep_path = ROOT_DIR / "lexicons/extra_rep_rules.json"
    extra_reps: list[str] = json.loads(rep_path.read_text(encoding="utf-8"))
    existing_set = set(extra_reps)

    added_by_kind = {"prefix": 0, "suffix": 0, "mid": 0}
    added_rules: list[str] = []
    for it in pruned:
        rule = it["rule"]
        if rule in existing_set:
            continue
        existing_set.add(rule)
        extra_reps.append(rule)
        added_rules.append(rule)
        added_by_kind[it["kind"]] += 1

    rep_path.write_text(json.dumps(extra_reps, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "raw_winning_reps": len(raw_reps),
        "non_redundant_kept": kept_counts,
        "strictly_subsumed_dropped": subsumed_counts,
        "added_total": len(added_rules),
        "added_by_kind": added_by_kind,
        "total_extra_rep_rules": len(extra_reps),
    }
    (ROOT_DIR / "raw_data/step12_applied_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("[OK] Updated lexicons/extra_rep_rules.json!")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
