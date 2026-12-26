"""
tools/apply_step21.py
=====================
Applies Step 21 Phase 21B (Option 3 — cap500_len4_all):
  Stores all 2,914 Qwen4-verified `unlock_safe_proper` stems (cap_freq >= 500,
  len >= 4) in lexicons/build_wordlists.json::step21_un_nosuggest_proper_stems.

Idempotent: safe to re-run (produces zero diff once applied).
Usage:
  python tools/apply_step21.py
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


def main() -> None:
    findings = json.loads((ROOT / "raw_data" / "step21_findings.json").read_text(encoding="utf-8"))
    unlock = sorted({
        r["token"]
        for r in findings["safe_proper"]
        if r["cap_freq"] >= 500 and r["len"] >= 4
    })

    p_bw = ROOT / "lexicons" / "build_wordlists.json"
    raw_bw = p_bw.read_text(encoding="utf-8")
    bw = json.loads(raw_bw)
    bw["step21_un_nosuggest_proper_stems"] = unlock
    new_raw = json.dumps(bw, ensure_ascii=False, indent=2) + "\n"
    if new_raw != raw_bw:
        with p_bw.open("w", encoding="utf-8", newline="\n") as f:
            f.write(new_raw)
        print(f"build_wordlists.json: step21_un_nosuggest_proper_stems={len(unlock)}")
    else:
        print(f"build_wordlists.json: unchanged ({len(unlock)})")


if __name__ == "__main__":
    main()
