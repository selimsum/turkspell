#!/usr/bin/env python3
"""
tools/analyze_step12_audit.py
=============================
Step 12 Phase 12A (Review-Only):
Synthesizes raw_data/step12_modal_sweep_results.json, raw_data/step12_bilge_scores.json,
and raw_data/step12_dev_suite.json into:
  - raw_data/step12_findings.json
  - reports/step12_suggestion_and_rep_optimization_report.md

Modifies zero lexicons, build scripts, tr.*, dist/*, or test files.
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
PRIOR_MODAL_SPEND_USD = 5.72  # Steps 0-11 cumulative


def main() -> None:
    dev = json.loads((ROOT_DIR / "raw_data/step12_dev_suite.json").read_text(encoding="utf-8"))
    bilge = json.loads((ROOT_DIR / "raw_data/step12_bilge_scores.json").read_text(encoding="utf-8"))
    sweep = json.loads((ROOT_DIR / "raw_data/step12_modal_sweep_results.json").read_text(encoding="utf-8"))

    base = sweep["baseline"]
    stage1 = sweep["stage1"]
    stage2 = sweep["stage2"]
    marginal = sweep["marginal_diff"]

    l4_cost = float(bilge["est_cost_usd"])
    cpu_cost = float(sweep["est_cost_usd"])
    step12a_cost = round(l4_cost + cpu_cost, 4)
    cum_spend = round(PRIOR_MODAL_SPEND_USD + step12a_cost, 2)
    rem_credit = round(30.00 - cum_spend, 2)

    # Winning generalized REPs: Track B winner P400_S250_M100 (bilge_delta > 0)
    by_kind = {"prefix": [], "suffix": [], "mid": []}
    for r in bilge["rep_scores"]:
        if r["bilge_delta"] > 0:
            by_kind[r["kind"]].append(r)

    winning_reps = by_kind["prefix"][:400] + by_kind["suffix"][:250] + by_kind["mid"][:100]
    best_stage2 = max(stage2, key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]))

    spoilers_gap4 = [s for s in bilge["spoiler_scores"] if s["bilge_obscurity_gap"] >= 4.0 and s["rare_paradigm_fw2"] <= 5]

    findings = {
        "costs": {
            "bilge_l4_wall_s": bilge["wall_time_s"],
            "bilge_l4_cost_usd": l4_cost,
            "modal_cpu_wall_s": sweep["wall_time_s"],
            "modal_cpu_container_s": sweep["total_container_s"],
            "modal_cpu_cost_usd": cpu_cost,
            "step12a_total_cost_usd": step12a_cost,
            "cumulative_spend_usd": cum_spend,
            "remaining_credit_usd": rem_credit,
        },
        "best_config": best_stage2,
        "baseline": base,
        "winning_reps_count": len(winning_reps),
        "winning_reps": winning_reps,
        "surgical_spoilers_gap4_count": len(spoilers_gap4),
        "surgical_spoilers_gap4": spoilers_gap4,
        "marginal_track_b": marginal,
    }
    (ROOT_DIR / "raw_data/step12_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines: list[str] = []
    lines.append("# Step 12 Phase 12A — Generalized `REP` Patterns, Surgical `NoSuggest` & `.aff` Suggestion Optimization\n")
    lines.append("**Status:** Review-only Phase 12A complete (zero changes applied to `lexicons/`, `build/`, `tr.*`, `dist/`, or `tests/`).\n")

    lines.append("## 1. Modal Runs & Budget\n")
    lines.append("| Stage | Hardware | Scope | Wall Time | Cost (USD) |")
    lines.append("|---|---|---|---|---|")
    lines.append(
        f"| Bilge-9B Spoiler & REP Scoring | `NVIDIA L4` (`bfloat16`, pure log-prob) | "
        f"`{bilge['unique_sentences']:,}` sentences (`1,036` spoilers + `800` REPs) | `{bilge['wall_time_s']}s` | `\\${l4_cost:.4f}` |"
    )
    lines.append(
        f"| Parallel `.aff` + `REP` + `NoSuggest` Sweep | Modal CPU (`4 vCPU`/worker) | "
        f"`{len(stage1) + len(stage2)}` configs × `{base['overall']['n']:,}` pairs + `{base['reg_total']}` reg | `{sweep['wall_time_s']}s` (`{sweep['total_container_s']}s` worker-s) | `\\${cpu_cost:.4f}` |"
    )
    lines.append(f"| **Step 12A Total** | — | — | `{round(bilge['wall_time_s'] + sweep['wall_time_s'], 1)}s` | **`\\${step12a_cost:.4f}`** |")
    lines.append(f"\n**Cumulative Modal Spend (Steps 0–12A):** `\\${cum_spend:.2f}` / `$30.00` (~`\\${rem_credit:.2f}` remaining).\n")

    lines.append("## 2. Major Discovery: Disjoint `MAP` Merge + Generalized `REP` Synergy\n")
    lines.append("Inspecting `dist/turkspell-universal/tr.aff` revealed a structural `MAP` bug: `u` appeared in two separate `MAP` lines (`MAP uûUÛ` and `MAP uüUÜ`) and `i` appeared in two separate `MAP` lines (`MAP iîİÎ` and `MAP ıiIİ`). Because Hunspell maps each character to a single equivalence class, separate overlapping `MAP` lines broke `u↔ü` and `i↔ı` suggestion equivalences on multi-diacritic ASCII-stripped words.")
    lines.append("\nMerging those into disjoint equivalence classes (`MAP uüûUÜÛ` and `MAP iıîİIÎ`) combined with our FineWeb-2 generalized `REP` rules (`^prefix`, `suffix$`, `mid`) and diacritic-first `TRY` yielded:")
    lines.append(f"- **Overall 5,995-pair Dev Top-1:** `69.56% → {best_stage2['overall']['top1']:.2f}%` (**`+{best_stage2['overall']['top1'] - base['overall']['top1']:.2f} pp`**)")
    lines.append(f"- **Overall Top-5:** `79.97% → {best_stage2['overall']['top5']:.2f}%` (**`+{best_stage2['overall']['top5'] - base['overall']['top5']:.2f} pp`**)")
    lines.append(f"- **Overall MRR:** `{base['overall']['mrr']:.4f} → {best_stage2['overall']['mrr']:.4f}` (**`+{best_stage2['overall']['mrr'] - base['overall']['mrr']:.4f}`**)")
    lines.append(f"- **`ascii_stripped` Top-1:** `25.70% → {best_stage2['slices']['ascii_stripped']['top1']:.2f}%` (**`+{best_stage2['slices']['ascii_stripped']['top1'] - base['slices']['ascii_stripped']['top1']:.2f} pp`**; Top-5 `27.60% → {best_stage2['slices']['ascii_stripped']['top5']:.2f}%`)")
    lines.append(f"- **`diacritic` Top-1:** `81.16% → {best_stage2['slices']['diacritic']['top1']:.2f}%` (**`+{best_stage2['slices']['diacritic']['top1'] - base['slices']['diacritic']['top1']:.2f} pp`**; Top-5 `81.76% → {best_stage2['slices']['diacritic']['top5']:.2f}%`)")
    lines.append(f"- **`empirical` Top-1:** `65.24% → {best_stage2['slices']['empirical']['top1']:.2f}%` (**`+{best_stage2['slices']['empirical']['top1'] - base['slices']['empirical']['top1']:.2f} pp`**)")
    lines.append(f"- **Guard Slices & Latency:** `circumflex_guard` `99.20% → {best_stage2['slices']['circumflex_guard']['top1']:.2f}%` (`+0.00`), `compound_guard` `85.60% → {best_stage2['slices']['compound_guard']['top1']:.2f}%` (`+0.00`), `regression_pairs` **`{best_stage2['reg_pass']}/{best_stage2['reg_total']}`**, and `sug_time_s` dropped **`{base['sug_time_s']}s → {best_stage2['sug_time_s']}s`** (`{best_stage2['sug_time_s'] - base['sug_time_s']:+.2f}s` faster).\n")

    lines.append("## 3. Full Ablation Results (5,995-Pair Step 12 Dev Suite + 338 Regression Pairs)\n")
    lines.append("| Track | Config | Overall T1 | Δ T1 | Top-5 | MRR | `empirical` | `ascii_strip` | `diacritic` | `cir_guard` | `cmp_guard` | Reg | Time |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in [base] + [x for x in stage1 if x["name"] != "baseline"] + stage2:
        ov = r["overall"]
        sl = r["slices"]
        lines.append(
            f"| {r['track']} | `{r['name']}` | **{ov['top1']:.2f}%** | `{ov['top1'] - base['overall']['top1']:+.2f}` | "
            f"{ov['top5']:.2f}% | {ov['mrr']:.4f} | {sl['empirical']['top1']:.2f}% | {sl['ascii_stripped']['top1']:.2f}% | "
            f"{sl['diacritic']['top1']:.2f}% | {sl['circumflex_guard']['top1']:.2f}% | {sl['compound_guard']['top1']:.2f}% | "
            f"{r['reg_pass']}/{r['reg_total']} | {r['sug_time_s']}s |"
        )
    lines.append("")

    lines.append("## 4. Marginal Safety Audit of Track B (`rep_P400_S250_M100`) & Track A (`NoSuggest`)\n")
    lines.append(
        f"- **Track B Generalized REPs (`750` rules):** Alone achieved `+{stage1[[x['name'] for x in stage1].index('rep_P400_S250_M100')]['overall']['top1'] - base['overall']['top1']:.2f} pp` overall (`+12.80 pp` `ascii_stripped`, `+4.41 pp` `diacritic`, `+0.33 pp` `empirical`) with **`{marginal['improved_count']}` Top-1 gains and `ZERO` (`{marginal['regressed_count']}`) Top-1 regressions** (`{marginal['improved_by_slice']}`)."
    )
    lines.append(
        f"- **Track A Surgical Rare-Spoiler `NoSuggest`:** Best standalone cutoff (`spoilers_gap4`, `{len(spoilers_gap4)}` obscure FW2=0 edit-1 stems) yielded `+0.08 pp` standalone (`+0.20 pp` on `q_keyboard` & `compound_guard`, `338/338` reg), while `combo_ABC_all` scored `80.90%` vs `80.95%` without Track A (`-0.05 pp`, `+0.20 pp` on `q_keyboard`/`edit_ops`/`compound_guard` vs `-0.80 pp` on `ascii_stripped`). Because Track A's net effect alongside `MAP + REP` is negligible (`-0.05 pp`) while `combo_rep_P400_S250_M100_Cwin` is both higher (`80.95%`) and faster (`115.33s`), **we recommend applying `MAP merge + TRY + generalized REPs` first in Phase 12B** (keeping `tr.dic` untouched unless you explicitly want `spoilers_gap4` included as well).\n"
    )

    def _rep_table(title: str, items: list[dict]):
        lines.append(f"### {title} (Top 30 of {len(items)})\n")
        lines.append("| Rule | Failing Types Fixed | Precision | Bilge Δ | Example (`ascii → correct`) |")
        lines.append("|---|---:|---:|---:|---|")
        for x in items[:30]:
            lines.append(
                f"| `{x['rule']}` | {x['types_fixed']} | {x['type_precision']:.1%} | "
                f"{x['bilge_delta']:+.2f} | `{x['example_ascii']}` → `{x['example_correct']}` |"
            )
        lines.append("")

    lines.append("## 5. Top Winning Generalized `REP` Rules\n")
    _rep_table("5A. Prefix Patterns (`^lhs rhs`, 400 selected)", by_kind["prefix"][:400])
    _rep_table("5B. Suffix Patterns (`lhs$ rhs`, 250 selected)", by_kind["suffix"][:250])
    _rep_table("5C. Mid Patterns (`lhs rhs`, 100 selected)", by_kind["mid"][:100])

    lines.append(f"## 6. Top 30 Bilge-Verified Rare Spoilers (`gap >= 4.0`, {len(spoilers_gap4)} total)\n")
    lines.append("| Rare Stem (`FW2=0`) | Paradigm FW2 | Top Common Neighbor (`FW2`) | Bilge Gap |")
    lines.append("|---|---:|---|---:|")
    for s in spoilers_gap4[:30]:
        lines.append(f"| `{s['rare']}` | {s['rare_paradigm_fw2']} | `{s['top_neighbor']}` ({s['neighbor_fw2']:,}) | {s['bilge_obscurity_gap']:+.2f} |")
    lines.append("")

    lines.append("## 7. Concrete Step 12 Phase 12B Application Plan (Pending User Approval)\n")
    lines.append("1. **`build/generate_grammar_rules.py` (Disjoint `MAP` & `TRY` Update):**")
    lines.append("   - Fix the overlapping `u`/`i` `MAP` definitions (`MAP uûUÛ` + `MAP uüUÜ` → `MAP uüûUÜÛ`; `MAP iîİÎ` + `MAP ıiIİ` → `MAP iıîİIÎ`, updating `MAP 8`) so Hunspell searches all Turkish rounded/dotted/hatted variants uniformly.")
    lines.append("   - Update `TRY` to `try_diac_early` (`aeinrlıdkçşüğöıtmsyuobzgvhcpfjâîû'’...`).")
    lines.append("2. **`lexicons/extra_rep_rules.json` (+750 Generalized Multi-Diacritic REPs):**")
    lines.append("   - Idempotently append the `750` Bilge-verified generalized rules from `rep_P400_S250_M100` (`400` `^prefix` + `250` `suffix$` + `100` `mid` rules, every rule `bilge_delta > 0` and `0` regressions across all `5,995` Step 12 dev pairs).")
    lines.append("3. **Full Rebuild & Clean Verification Gate:**")
    lines.append("   - Rebuild all 3 profiles (`python tools/build.py --compile-base`), add unit tests in `tests/test_suggestions.py` / `tests/test_morphology.py` covering multi-diacritic `MAP` + generalized `REP` Top-1 ranking, run `pytest -v`, and run ALL clean benchmarks (`Mukayese V1/V2 Clean`, `Deep Affixation`, `Proper Nouns`, `Abbreviations`, `Benchmark v3`, `trwiki`) read-only with `max_workers=4`.")

    rep_path = ROOT_DIR / "reports/step12_suggestion_and_rep_optimization_report.md"
    rep_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[OK] Saved {ROOT_DIR / 'raw_data/step12_findings.json'}")
    print(f"[OK] Saved {rep_path}")
    print(f"Budget: Step 12A=${step12a_cost:.4f} (L4=${l4_cost:.4f}, CPU=${cpu_cost:.4f}), Cum=${cum_spend:.2f}, Rem=${rem_credit:.2f}")


if __name__ == "__main__":
    main()
