"""
tools/analyze_step24_audit.py
==============================
Step 24 Phase 24A — Step 4 (Review-Only, Zero Benchmark Leakage):
Aggregates:
  - raw_data/step24_queue.json
  - raw_data/step24_cpu_sweep_results.json
  - raw_data/step24_qwen4_audit.json
  - raw_data/step24_bilge_audit.json

Produces:
  - raw_data/step24_findings.json
  - reports/step24_top1_nosuggest_colloquial_report.md

Does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/analyze_step24_audit.py
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent


def _fmt_delta(val: float, base: float, digits: int = 2) -> str:
    d = val - base
    sign = "+" if d > 0 else ""
    return f"{sign}{d:.{digits}f}"


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step24_queue.json").read_text(encoding="utf-8"))
    sweep = json.loads((ROOT / "raw_data" / "step24_cpu_sweep_results.json").read_text(encoding="utf-8"))
    qwen = json.loads((ROOT / "raw_data" / "step24_qwen4_audit.json").read_text(encoding="utf-8"))
    bilge = json.loads((ROOT / "raw_data" / "step24_bilge_audit.json").read_text(encoding="utf-8"))

    results = sweep["results"]
    base = next(r for r in results if r["name"] == "baseline")
    bt_gen = base["tdk_gen"]
    bu_gen = base["univ_gen"]
    bt_rare = base["tdk_rare"]
    bu_rare = base["univ_rare"]
    bt_sp = base["tdk_spoken"]
    bu_sp = base["univ_spoken"]

    # ── Track 1: Bilge sanity check on top 1,000 dead-stem ED<=1 spoilers ────
    sp_deltas = bilge.get("spoiler_deltas", [])
    delta_vals = [x["delta_neighbor_minus_dead"] for x in sp_deltas]
    pos_cnt = sum(1 for d in delta_vals if d > 0)
    neg_items = sorted([x for x in sp_deltas if x["delta_neighbor_minus_dead"] <= 0], key=lambda x: x["delta_neighbor_minus_dead"])
    top_pos = sorted(sp_deltas, key=lambda x: (-x["neighbor_freq"], -x["delta_neighbor_minus_dead"]))[:30]
    med_delta = round(statistics.median(delta_vals), 4) if delta_vals else 0.0
    mean_delta = round(statistics.mean(delta_vals), 4) if delta_vals else 0.0
    pos_pct = round(100.0 * pos_cnt / len(delta_vals), 2) if delta_vals else 0.0

    spoiler_summary = {
        "total_scored": len(sp_deltas),
        "positive_count": pos_cnt,
        "positive_pct": pos_pct,
        "non_positive_count": len(neg_items),
        "median_delta_neighbor_minus_dead": med_delta,
        "mean_delta_neighbor_minus_dead": mean_delta,
        "top_positive_examples": top_pos,
        "most_negative_outliers": neg_items[:40],
    }

    # ── Track 2: Combine Qwen4 + Bilge on spoken contractions & fused compounds ─
    q_items_by_id = {it["id"]: it for it in q["colloquial_and_compound_reps"]}
    rep_deltas = bilge.get("rep_deltas", {})
    verdict_counts = Counter()

    spoken_approved_pos = []
    spoken_approved_nonpos = []
    compound_approved_pos = []
    compound_approved_nonpos = []
    skipped_examples = {"spoken_contraction": [], "fused_open_compound": []}

    for rec in qwen.get("results", []):
        rid = rec.get("id", "")
        it = q_items_by_id.get(rid)
        if not it:
            continue
        track = it["track"]
        verdict = rec.get("verdict", "")
        canon = (rec.get("canonical") or "").strip()
        note = (rec.get("note") or "").strip()
        verdict_counts[f"{track}:{verdict}"] += 1

        entry = {
            "id": rid,
            "track": track,
            "token": it["token"],
            "canonical": canon,
            "freq": it["freq"],
            "cur_top3": it.get("cur_top3", []),
            "verdict": verdict,
            "note": note,
            "bilge_delta": rep_deltas.get(rid),
        }

        if verdict == "safe_spoken_rep" and canon and canon != it["token"]:
            if entry["bilge_delta"] is not None and entry["bilge_delta"] > 0:
                spoken_approved_pos.append(entry)
            else:
                spoken_approved_nonpos.append(entry)
        elif verdict == "safe_open_compound_rep" and canon and canon != it["token"] and " " in canon:
            if entry["bilge_delta"] is not None and entry["bilge_delta"] > 0:
                compound_approved_pos.append(entry)
            else:
                compound_approved_nonpos.append(entry)
        else:
            if len(skipped_examples[track]) < 20:
                skipped_examples[track].append(entry)

    spoken_approved_pos.sort(key=lambda x: -x["freq"])
    spoken_approved_nonpos.sort(key=lambda x: -x["freq"])
    compound_approved_pos.sort(key=lambda x: -x["freq"])
    compound_approved_nonpos.sort(key=lambda x: -x["freq"])

    # Also separate already-Top-1 vs actually-missing-Top-1 gains
    spoken_missing_top1 = [x for x in spoken_approved_pos if not (x["cur_top3"] and x["cur_top3"][0] == x["canonical"])]
    compound_missing_top1 = [x for x in compound_approved_pos if not (x["cur_top3"] and x["cur_top3"][0] == x["canonical"])]

    # ── Spend summary ───────────────────────────────────────────────────────
    cpu_cost = float(sweep["meta"].get("est_cost_usd", 0.0))
    qwen_cost = float(qwen["meta"].get("est_cost_usd", 0.0))
    bilge_cost = float(bilge["meta"].get("est_cost_usd", 0.0))
    prior_spend = 10.37  # Cumulative Steps 0-23A
    # Timed-out prior CPU sweep ap-yj42sqKc605Bmb6cwgWzDM: 11 containers * 2 vCPU * 900s * $0.0000131 (upper bound)
    timed_out_cpu_upper = round(11 * 2.0 * 900 * 0.0000131, 4)
    step24a_successful_cost = round(cpu_cost + qwen_cost + bilge_cost, 4)
    step24a_total_upper = round(step24a_successful_cost + timed_out_cpu_upper, 4)
    remaining_est = round(30.0 - prior_spend - step24a_total_upper, 2)

    # ── Build findings JSON ─────────────────────────────────────────────────
    findings = {
        "meta": {
            "step": "24A",
            "zero_benchmark_leakage": True,
            "cur_try": q["meta"]["cur_try"],
            "fw_try": q["meta"]["fw_try"],
            "spend": {
                "prior_cumulative_usd": prior_spend,
                "cpu_sweep_usd": cpu_cost,
                "qwen4_h100_usd": qwen_cost,
                "bilge_l4_usd": bilge_cost,
                "step24a_successful_usd": step24a_successful_cost,
                "timed_out_cpu_upper_usd": timed_out_cpu_upper,
                "step24a_total_upper_usd": step24a_total_upper,
                "remaining_budget_conservative_usd": remaining_est,
            },
            "qwen4_meta": qwen["meta"],
            "bilge_meta": bilge["meta"],
            "cpu_sweep_meta": sweep["meta"],
        },
        "cpu_sweep_results": results,
        "spoiler_bilge_sanity": spoiler_summary,
        "track2": {
            "missing_spoken_suffix_reps": q["missing_spoken_suffix_reps"],
            "verdict_counts": dict(sorted(verdict_counts.items())),
            "spoken_approved_pos": spoken_approved_pos,
            "spoken_approved_nonpos": spoken_approved_nonpos,
            "spoken_missing_top1_count": len(spoken_missing_top1),
            "compound_approved_pos": compound_approved_pos,
            "compound_approved_nonpos": compound_approved_nonpos,
            "compound_missing_top1_count": len(compound_missing_top1),
            "skipped_examples": skipped_examples,
        },
    }

    findings_path = ROOT / "raw_data" / "step24_findings.json"
    findings_path.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ── Render Markdown Report ──────────────────────────────────────────────
    lines: list[str] = []
    lines.append("# Step 24 — Phase 24A Audit Report (Review-Only, Zero Benchmark Leakage)")
    lines.append("")
    lines.append("> **Scope:** Review-only analysis. Zero changes were made to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`. Zero benchmark files (`turkspell-benchmarks`) were accessed.")
    lines.append("")
    lines.append("## 1. Modal Compute Spend")
    lines.append("")
    lines.append("| Run | Hardware | Wall Time | Est. Cost |")
    lines.append("| --- | --- | ---: | ---: |")
    lines.append(f"| Prior cumulative (Steps 0–23A) | — | — | ${prior_spend:.2f} |")
    lines.append(f"| Step 24A timed-out CPU sweep (`ap-yj42sqKc605Bmb6cwgWzDM`, upper bound) | 11× 2 vCPU | 900s cap | ≤${timed_out_cpu_upper:.4f} |")
    lines.append(f"| Step 24A parallel CPU sweep (11 configs) | 11× 4 vCPU | {sweep['meta']['wall_s']}s | ${cpu_cost:.4f} |")
    lines.append(f"| Step 24A Qwen4-35B audit ({qwen['meta']['returned']}/{qwen['meta']['total_items']} items) | H100 | {qwen['meta']['wall_s']}s | ${qwen_cost:.4f} |")
    lines.append(f"| Step 24A Bilge-9B-base log-prob ({bilge['meta']['scored']:,} sentences) | L4 | {bilge['meta']['wall_s']}s | ${bilge_cost:.4f} |")
    lines.append(f"| **Step 24A total (successful / incl. timed-out upper bound)** | — | — | **${step24a_successful_cost:.4f} / ≤${step24a_total_upper:.4f}** |")
    lines.append(f"| **Estimated remaining budget (of $30.00)** | — | — | **~${remaining_est:.2f}** |")
    lines.append("")

    lines.append("## 2. Track 1 — Dead-Stem `NoSuggest` (`∰`) & `TRY` String Pareto Sweep")
    lines.append("")
    lines.append(f"- **Current `TRY`:** `{q['meta']['cur_try']}`")
    lines.append(f"- **FineWeb-2 `TRY`:** `{q['meta']['fw_try']}`")
    lines.append("")
    lines.append("| Config | NS Added (TDK/Univ) | TDK Gen T1 (Δ) | TDK Gen T5 | TDK MRR (Δ) | Univ Gen T1 (Δ) | Univ MRR | Reg TDK/Univ (/{0}) | Rare Guard T1 (Δ) | Spoken Dev T1 (Δ) | Wall (s) |".format(base["reg_total"]))
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in results:
        tg, ug, tr, sp = r["tdk_gen"], r["univ_gen"], r["tdk_rare"], r["tdk_spoken"]
        lines.append(
            f"| `{r['name']}` | {r['added_ns_tdk']:,}/{r['added_ns_univ']:,} "
            f"| {tg['t1']:.2f}% ({_fmt_delta(tg['t1'], bt_gen['t1'])}) "
            f"| {tg['t5']:.2f}% "
            f"| {tg['mrr']:.4f} ({_fmt_delta(tg['mrr'], bt_gen['mrr'], 4)}) "
            f"| {ug['t1']:.2f}% ({_fmt_delta(ug['t1'], bu_gen['t1'])}) "
            f"| {ug['mrr']:.4f} "
            f"| {r['tdk_reg_pass']}/{r['univ_reg_pass']} "
            f"| {tr['t1']:.2f}% ({_fmt_delta(tr['t1'], bt_rare['t1'])}) "
            f"| {sp['t1']:.2f}% ({_fmt_delta(sp['t1'], bt_sp['t1'])}) "
            f"| {r['elapsed_s']} |"
        )
    lines.append("")

    # Per-slice breakdown for baseline vs top TDK T1 configs
    top_cfgs = sorted([r for r in results if r["name"] != "baseline"], key=lambda x: (-x["tdk_gen"]["t1"], -x["tdk_gen"]["mrr"]))[:3]
    lines.append("### Slice Breakdown (TDK `step18_dev_suite` T1%, Baseline vs Top 3 Configs)")
    lines.append("")
    header = "| Slice | n | `baseline` | " + " | ".join(f"`{c['name']}`" for c in top_cfgs) + " |"
    sep = "| --- | ---: | ---: | " + " | ".join("---:" for _ in top_cfgs) + " |"
    lines.append(header)
    lines.append(sep)
    for sl in sorted(base["tdk_gen_slices"].keys()):
        bs = base["tdk_gen_slices"][sl]
        vals = " | ".join(
            f"{c['tdk_gen_slices'][sl]['t1']:.2f}% ({_fmt_delta(c['tdk_gen_slices'][sl]['t1'], bs['t1'])})"
            for c in top_cfgs
        )
        lines.append(f"| `{sl}` | {bs['n']:,} | {bs['t1']:.2f}% | {vals} |")
    lines.append("")

    # Regression failures
    any_reg_fails = [r for r in results if r["tdk_reg_fails"] or r["univ_reg_fails"]]
    if any_reg_fails:
        lines.append("### Regression Guard Failures (338-item guard)")
        lines.append("")
        for r in any_reg_fails:
            lines.append(f"- **`{r['name']}`** (TDK {r['tdk_reg_pass']}/{r['reg_total']}, Univ {r['univ_reg_pass']}/{r['reg_total']}):")
            seen = set()
            for f in (r["tdk_reg_fails"] + r["univ_reg_fails"]):
                key = (f["typo"], f["target"])
                if key in seen:
                    continue
                seen.add(key)
                lines.append(f"  - `{f['typo']}` → expected `{f['target']}` (max_rank={f['max_rank']}), got `{f['got']}`")
        lines.append("")
    else:
        lines.append("### Regression Guard Failures\n\nAll 11 configs passed 338/338 on both TDK and Universal.\n")

    # ── Bilge sanity check on dead-stem spoilers ────────────────────────────
    lines.append("## 3. Bilge-9B-base Sanity Check (Top 1,000 Dead-Stem ED≤1 Spoilers)")
    lines.append("")
    lines.append(f"- **Scored:** {spoiler_summary['total_scored']:,} pairs (`family_freq == 0`, `len <= 8`, `ED <= 1`)")
    lines.append(f"- **Median `logp(neighbor) - logp(dead)`:** `{med_delta:+.4f}`")
    lines.append(f"- **Mean `logp(neighbor) - logp(dead)`:** `{mean_delta:+.4f}`")
    lines.append(f"- **Bilge prefers common neighbor (`delta > 0`):** **{pos_cnt:,} / {spoiler_summary['total_scored']:,} ({pos_pct:.2f}%)**")
    lines.append(f"- **Outliers (`delta <= 0`, Bilge prefers dead stem):** {len(neg_items):,}")
    lines.append("")
    lines.append("### High-Impact Dead-Stem Spoilers (by neighbor frequency)")
    lines.append("")
    lines.append("| Dead Stem | Common Neighbor | Neighbor Freq | Bilge Δ (`neighbor - dead`) |")
    lines.append("| --- | --- | ---: | ---: |")
    for x in top_pos[:20]:
        lines.append(f"| `{x['lemma']}` | `{x['neighbor']}` | {x['neighbor_freq']:,} | `{x['delta_neighbor_minus_dead']:+.4f}` |")
    lines.append("")
    if neg_items:
        lines.append("### Bilge Outliers (Dead Stem Preferred — Protect / Review Before `NoSuggest`)")
        lines.append("")
        lines.append("| Dead Stem | Common Neighbor | Neighbor Freq | Bilge Δ (`neighbor - dead`) |")
        lines.append("| --- | --- | ---: | ---: |")
        for x in neg_items[:25]:
            lines.append(f"| `{x['lemma']}` | `{x['neighbor']}` | {x['neighbor_freq']:,} | `{x['delta_neighbor_minus_dead']:+.4f}` |")
        lines.append("")

    # ── Track 2: Spoken suffix REPs & Qwen4/Bilge word-level audit ──────────
    lines.append("## 4. Track 2 — Spoken Contractions & Fused 2-Word Open Compounds")
    lines.append("")
    lines.append(f"### 4.1 Missing Spoken-Contraction Suffix `REP`s ({len(q['missing_spoken_suffix_reps'])} rules)")
    lines.append("")
    lines.append("```text")
    for p, r in q["missing_spoken_suffix_reps"]:
        lines.append(f"REP {p} {r}")
    lines.append("```")
    lines.append("")
    lines.append("### 4.2 Qwen4-35B + Bilge-9B-base Audit Summary")
    lines.append("")
    lines.append(f"- **Qwen4 returned:** {qwen['meta']['returned']} / {qwen['meta']['total_items']} (init_partial={qwen['meta']['init_partial']}, retry_fail={qwen['meta']['retry_fail']})")
    lines.append("- **Verdict breakdown:**")
    for k, v in sorted(verdict_counts.items()):
        lines.append(f"  - `{k}`: **{v}**")
    lines.append(f"- **Spoken contractions — Qwen4 `safe_spoken_rep` & Bilge `Δ > 0`:** **{len(spoken_approved_pos)}** ({len(spoken_missing_top1)} not already Top-1); non-positive Δ: {len(spoken_approved_nonpos)}")
    lines.append(f"- **Fused open compounds — Qwen4 `safe_open_compound_rep` & Bilge `Δ > 0`:** **{len(compound_approved_pos)}** ({len(compound_missing_top1)} not already Top-1); non-positive Δ: {len(compound_approved_nonpos)}")
    lines.append("")

    lines.append("### 4.3 Top Vetted Spoken-Contraction `REP`s (`safe_spoken_rep` & Bilge `Δ > 0`)")
    lines.append("")
    lines.append("| Token | Canonical | Freq | Current Top-3 | Bilge Δ | Note |")
    lines.append("| --- | --- | ---: | --- | ---: | --- |")
    for x in spoken_approved_pos[:35]:
        t3 = ", ".join(x["cur_top3"][:3]) if x["cur_top3"] else "—"
        lines.append(f"| `{x['token']}` | `{x['canonical']}` | {x['freq']:,} | `{t3}` | `{x['bilge_delta']:+.4f}` | {x['note']} |")
    lines.append("")

    lines.append("### 4.4 Top Vetted Fused 2-Word Open-Compound `REP`s (`safe_open_compound_rep` & Bilge `Δ > 0`)")
    lines.append("")
    lines.append("| Token | Canonical | Freq | Current Top-3 | Bilge Δ | Note |")
    lines.append("| --- | --- | ---: | --- | ---: | --- |")
    for x in compound_approved_pos[:45]:
        t3 = ", ".join(x["cur_top3"][:3]) if x["cur_top3"] else "—"
        lines.append(f"| `{x['token']}` | `{x['canonical']}` | {x['freq']:,} | `{t3}` | `{x['bilge_delta']:+.4f}` | {x['note']} |")
    lines.append("")

    if spoken_approved_nonpos or compound_approved_nonpos:
        lines.append("### 4.5 Qwen4-Approved But Bilge `Δ <= 0` (Review / Exclude)")
        lines.append("")
        lines.append("| Track | Token | Canonical | Freq | Bilge Δ | Note |")
        lines.append("| --- | --- | --- | ---: | ---: | --- |")
        for x in (spoken_approved_nonpos + compound_approved_nonpos)[:30]:
            dstr = f"{x['bilge_delta']:+.4f}" if x["bilge_delta"] is not None else "n/a"
            lines.append(f"| `{x['track']}` | `{x['token']}` | `{x['canonical']}` | {x['freq']:,} | `{dstr}` | {x['note']} |")
        lines.append("")

    report_path = ROOT / "reports" / "step24_top1_nosuggest_colloquial_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"[+] Saved {findings_path}")
    print(f"[+] Saved {report_path}")
    print(f"    Bilge spoiler sanity: {pos_cnt}/{len(delta_vals)} ({pos_pct:.2f}%) positive, median={med_delta:+.4f}, mean={mean_delta:+.4f}")
    print(f"    Track 2 approved+Bilge>0: spoken={len(spoken_approved_pos)} ({len(spoken_missing_top1)} missing T1), fused={len(compound_approved_pos)} ({len(compound_missing_top1)} missing T1)")
    print(f"    Step 24A est cost: ${step24a_successful_cost:.4f} (upper bound incl. timed-out CPU: <=${step24a_total_upper:.4f})")


if __name__ == "__main__":
    main()
