#!/usr/bin/env python3
"""
tools/apply_step15.py
=====================
Step 15 Phase 15B:
Idempotently appends the guarded joined-compound split REP rules from
raw_data/step15_option_a_reps.json into lexicons/extra_rep_rules.json.

Saves raw_data/step15_applied_summary.json.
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
    reps_data = json.loads(
        (ROOT_DIR / "raw_data/step15_option_a_reps.json").read_text(encoding="utf-8")
    )
    rep_path = ROOT_DIR / "lexicons/extra_rep_rules.json"
    extra_reps: list[str] = json.loads(rep_path.read_text(encoding="utf-8"))
    existing_set = set(extra_reps)

    added = 0
    for item in reps_data["rules"]:
        rule = item["rule"]
        if rule in existing_set:
            continue
        existing_set.add(rule)
        extra_reps.append(rule)
        added += 1

    rep_path.write_text(
        json.dumps(extra_reps, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    summary = {
        "reps_added": added,
        "total_extra_rep_rules": len(extra_reps),
        "source_candidates": reps_data["kept_count"],
    }
    (ROOT_DIR / "raw_data/step15_applied_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("[OK] Step 15 Phase 15B REPs applied cleanly:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
