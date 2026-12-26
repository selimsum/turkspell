"""
tools/analyze_step21_audit.py
=============================
Step 21 Phase 21A — Step 4:
Synthesizes raw_data/step21_queue.json, step21_qwen4_audit.json, and
step21_cpu_sweep_results.json into:
  - raw_data/step21_findings.json
  - reports/step21_proper_nosuggest_audit_report.md

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/analyze_step21_audit.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
PRIOR_SPEND_USD = 9.49  # Cumulative Steps 0-20A


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step21_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((ROOT / "raw_data" / "step21_qwen4_audit.json").read_text(encoding="utf-8"))
    sweep = json.loads((ROOT / "raw_data" / "step21_cpu_sweep_results.json").read_text(encoding="utf-8"))

    v_counts = Counter()
    by_verdict: dict[str, list[dict]] = {}
    for rec in qwen["results"]:
        it = qmap.get(rec.get("id", ""))
        if not it:
            continue
        v = rec.get("verdict", "unknown")
        v_counts[v] += 1
        by_verdict.setdefault(v, []).append({
            "token": it["token"],
            "cap_freq": it["context"]["cap_freq"],
            "cap_ratio": it["context"]["cap_ratio"],
            "len": it["context"]["len"],
            "is_english": it["context"]["is_english"],
            "max_ed1_common_freq": it["context"]["max_ed1_common_freq"],
            "ed1_common_neighbors": it["context"]["ed1_common_neighbors"],
            "note": rec.get("note", ""),
        })
    for v in by_verdict:
        by_verdict[v].sort(key=lambda r: -r["cap_freq"])

    q_cost = float(qwen["meta"]["est_cost_usd"])
    s_cost = float(sweep["meta"]["est_cost_usd"])
    step21_cost = round(q_cost + s_cost, 4)
    cum_cost = round(PRIOR_SPEND_USD + step21_cost, 2)
    rem_cost = round(30.0 - cum_cost, 2)

    findings = {
        "meta": {
            "qwen4": qwen["meta"],
            "cpu_sweep": sweep["meta"],
            "step21a_cost_usd": step21_cost,
            "cumulative_cost_usd": cum_cost,
            "remaining_credits_usd": rem_cost,
        },
        "verdict_counts": dict(v_counts),
        "safe_proper": by_verdict.get("unlock_safe_proper", []),
        "keep_english_or_common": by_verdict.get("keep_ns_english_or_common_risk", []),
        "keep_misspelled": by_verdict.get("keep_ns_misspelled_or_variant", []),
        "keep_obscure": by_verdict.get("keep_ns_obscure_or_ambiguous", []),
        "sweep_results": sweep["results"],
    }
    (ROOT / "raw_data" / "step21_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    base = next((r for r in sweep["results"] if r["name"] == "baseline"), None)
    b_gen = base["general"]["t1"] if base else 0.0
    b_prop = base["proper"]["t1"] if base else 0.0

    lines = [
        "# Step 21 Phase 21A — High-Frequency Proper-Noun `NoSuggest` (`∰`) Unlocking Audit",
        "",
        "> **Status:** Review-only Phase 21A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, `tests/`, or `README.md`).",
        "> **Zero benchmark leakage:** Dev suites built exclusively from `fineweb2_full_vocab_freq.json.gz`, `step18_dev_suite.json`, `english_words_large.txt`, and `dist/turkspell-*/tr.{aff,dic}`.",
        "",
        "## 1. Modal Runs & Spend",
        "| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |",
        "|---|---|---|---:|---:|",
        f"| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `{qwen['meta']['returned']}/{qwen['meta']['total_items']}` items (`retry_fail={qwen['meta']['retry_fail']}`) | `{qwen['meta']['wall_s']}s` | `\\${q_cost:.4f}` |",
        f"| Modal CPU Pareto Sweep | 2 vCPU × `{sweep['meta']['configs']}` cfgs | `10,645` gen + `338` reg + proper dev | `{sweep['meta']['wall_s']}s` | `\\${s_cost:.4f}` |",
        f"| **Step 21A Total** | — | — | — | **`\\${step21_cost:.4f}`** |",
        "",
        f"**Cumulative Modal Spend (Steps 0–21A):** `\\${cum_cost:.2f} / \\$30.00` (~`\\${rem_cost:.2f}` remaining).",
        "",
        "## 2. Qwen4 Verdict Breakdown",
    ]
    for k, cnt in sorted(v_counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"- **`{k}`:** `{cnt:,}`")

    lines.extend([
        "",
        "## 3. Pareto Ablation Sweep (General Turkish vs. Proper-Noun Dev)",
        "| Config | Unlocked | Gen T1 (Δ) | Gen MRR | Reg | Prop T1 (Δ) | Prop T5 | Prop MRR | MissApos T1 | Lower T1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in sweep["results"]:
        g = r["general"]
        p = r["proper"]
        ma = r["proper_slices"].get("missing_apos_dev", {}).get("t1", 0.0)
        lo = r["proper_slices"].get("lowercase_proper_dev", {}).get("t1", 0.0)
        lines.append(
            f"| `{r['name']}` | {r['unlocked_univ']:,} | {g['t1']:.2f}% (`{g['t1']-b_gen:+.2f}`) | {g['mrr']:.4f} | "
            f"{r['reg_pass']}/{r['reg_total']} | **{p['t1']:.2f}%** (`{p['t1']-b_prop:+.2f}`) | {p['t5']:.2f}% | "
            f"{p['mrr']:.4f} | {ma:.2f}% | {lo:.2f}% |"
        )

    lines.extend([
        "",
        "## 4. Sample `unlock_safe_proper` (Top 25 by `cap_freq`)",
        ", ".join(f"`{r['token']}` ({r['cap_freq']:,})" for r in findings["safe_proper"][:25]),
        "",
        "## 5. Sample `keep_ns_english_or_common_risk` (Top 25 by `cap_freq`)",
        ", ".join(f"`{r['token']}` ({r['cap_freq']:,})" for r in findings["keep_english_or_common"][:25]),
        "",
        "## 6. Sample `keep_ns_misspelled_or_variant` (Top 25 by `cap_freq`)",
        ", ".join(f"`{r['token']}` ({r['cap_freq']:,})" for r in findings["keep_misspelled"][:25]),
    ])

    out_md = ROOT / "reports" / "step21_proper_nosuggest_audit_report.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[+] Wrote {out_md} & raw_data/step21_findings.json")
    print(f"    Costs: qwen=${q_cost:.4f} sweep=${s_cost:.4f} total=${step21_cost:.4f} cum=${cum_cost:.2f}")
    print(f"    Verdicts: {dict(v_counts)}")


if __name__ == "__main__":
    main()
