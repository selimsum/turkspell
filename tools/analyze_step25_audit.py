"""
tools/analyze_step25_audit.py
==============================
Step 25 — Phase 25A (Review-Only, Zero Benchmark Leakage):
Aggregates:
  - raw_data/step25_queue.json
  - raw_data/step25_qwen4_audit.json
  - raw_data/step25_bilge_audit.json

Produces:
  - raw_data/step25_findings.json
  - reports/step25_comprehensive_4track_audit_report.md

Does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/analyze_step25_audit.py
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


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step25_queue.json").read_text(encoding="utf-8"))
    qw = json.loads((ROOT / "raw_data" / "step25_qwen4_audit.json").read_text(encoding="utf-8"))
    bg = json.loads((ROOT / "raw_data" / "step25_bilge_audit.json").read_text(encoding="utf-8"))

    # ── Spend calculation ───────────────────────────────────────────────────
    prior_spend = 10.37 + 0.6920  # Steps 0-23A (~$10.37) + Step 24A upper bound (<= $0.6920)
    qwen_cost = float(qw["meta"].get("est_cost_usd", 0.0))
    bilge_cost = float(bg["meta"].get("est_cost_usd", 0.0))
    s25a_cost = round(qwen_cost + bilge_cost, 4)
    remaining = round(30.0 - prior_spend - s25a_cost, 2)

    # ── Track 1: extra_rep_rules.json ───────────────────────────────────────
    rep_items = q["track1_rep_items"]
    rep_by_id = {it["id"]: it for it in rep_items}
    rep_deltas = bg.get("rep_deltas", {})
    rep_fix_deltas = bg.get("rep_fix_deltas", {})

    t1_verdicts = Counter()
    wrong_target_fixes = []
    harmful_removes = []
    uncertain_reps = []
    neg_bilge_keep = []

    for rec in qw.get("rep_results", []):
        rid = rec.get("id", "")
        it = rep_by_id.get(rid)
        if not it:
            continue
        v = rec.get("verdict", "")
        t1_verdicts[v] += 1
        d = rep_deltas.get(rid)
        fd = rep_fix_deltas.get(rid)
        row = {
            "id": rid,
            "index": it["index"],
            "kind": it["kind"],
            "lhs": it["lhs"],
            "rhs": it["rhs"],
            "corrected_rhs": (rec.get("corrected_rhs") or "").strip(),
            "note": (rec.get("note") or "").strip(),
            "bilge_delta_rhs_minus_lhs": d,
            "bilge_delta_fix_minus_rhs": fd,
            "shadowed_u": it["shadowed_u"],
            "shadowed_t": it["shadowed_t"],
            "cur_top3_t": it["cur_top3_t"],
            "target_valid_u": it["target_valid_u"],
            "target_valid_t": it["target_valid_t"],
        }
        if v == "wrong_target_fix":
            wrong_target_fixes.append(row)
        elif v == "harmful_or_bogus_remove":
            harmful_removes.append(row)
        elif v == "uncertain_review":
            uncertain_reps.append(row)
        elif v == "valid_keep" and d is not None and d <= -3.0:
            neg_bilge_keep.append(row)

    wrong_target_fixes.sort(key=lambda x: (-(x["bilge_delta_fix_minus_rhs"] or -999), x["index"]))
    harmful_removes.sort(key=lambda x: ((x["bilge_delta_rhs_minus_lhs"] if x["bilge_delta_rhs_minus_lhs"] is not None else 0), x["index"]))
    neg_bilge_keep.sort(key=lambda x: x["bilge_delta_rhs_minus_lhs"])

    invalid_tgt_u = [it for it in rep_items if it["target_valid_u"] is False]
    invalid_tgt_t = [it for it in rep_items if it["target_valid_t"] is False]
    valid_src_both = [it for it in rep_items if it["source_valid_u"] is True and it["source_valid_t"] is True]
    shadowed_u = [it for it in rep_items if it["shadowed_u"]]
    shadowed_t = [it for it in rep_items if it["shadowed_t"]]

    # ── Tracks 2B + 3 + 4 ───────────────────────────────────────────────────
    multi_by_id = {
        it["id"]: it
        for it in (
            q["track2"]["suspicious_common_case"]
            + q["track3"]["undotted_accepted_items"]
            + q["track4_oov_items"]
        )
    }
    t4_deltas = bg.get("track4_deltas", {})

    t2_verdicts = Counter()
    t2_strip = []
    t2_keep = []
    t3_verdicts = Counter()
    t3_forbid = []
    t3_keep = []
    t4_verdicts = Counter()
    t4_valid = []
    t4_proper = []
    t4_typo = []

    for rec in qw.get("multi_results", []):
        rid = rec.get("id", "")
        it = multi_by_id.get(rid)
        if not it:
            continue
        track = it["track"]
        v = rec.get("verdict", "")
        canon = (rec.get("canonical") or "").strip()
        note = (rec.get("note") or "").strip()
        if track == "track2_proper":
            t2_verdicts[v] += 1
            row = {**it, "verdict": v, "note": note}
            if v == "proper_only_strip_plain":
                t2_strip.append(row)
            else:
                t2_keep.append(row)
        elif track == "track3_undotted_abbrev":
            t3_verdicts[v] += 1
            row = {**it, "verdict": v, "note": note}
            if v == "forbidden_undotted_abbrev":
                t3_forbid.append(row)
            else:
                t3_keep.append(row)
        elif track == "track4_oov":
            t4_verdicts[v] += 1
            bd = t4_deltas.get(rid, {})
            row = {**it, "verdict": v, "canonical": canon, "note": note, **bd}
            if v == "valid_missing_turkish_word":
                t4_valid.append(row)
            elif v == "proper_noun_needs_cap":
                t4_proper.append(row)
            elif v == "typo_needs_rep":
                t4_typo.append(row)

    t2_strip.sort(key=lambda x: -x["freq"])
    t3_forbid.sort(key=lambda x: -x["freq"])
    t4_valid.sort(key=lambda x: -x["freq"])
    t4_proper.sort(key=lambda x: -x["freq"])
    t4_typo.sort(key=lambda x: -x["freq"])

    findings = {
        "meta": {
            "step": "25A",
            "zero_benchmark_leakage": True,
            "spend": {
                "prior_cumulative_upper_usd": round(prior_spend, 4),
                "qwen4_h100_usd": qwen_cost,
                "bilge_l4_usd": bilge_cost,
                "step25a_usd": s25a_cost,
                "remaining_budget_conservative_usd": remaining,
            },
            "qwen4_meta": qw["meta"],
            "bilge_meta": bg["meta"],
            "queue_counts": q["meta"]["counts"],
        },
        "track1": {
            "verdict_counts": dict(sorted(t1_verdicts.items())),
            "dup_lhs": q["track1_dup_lhs"],
            "invalid_target_u": invalid_tgt_u,
            "invalid_target_t": invalid_tgt_t,
            "valid_source_both": valid_src_both,
            "shadowed_u_count": len(shadowed_u),
            "shadowed_t_count": len(shadowed_t),
            "shadowed_t_sample": shadowed_t[:100],
            "wrong_target_fixes": wrong_target_fixes,
            "harmful_removes": harmful_removes,
            "uncertain_reps": uncertain_reps,
            "neg_bilge_keep": neg_bilge_keep,
        },
        "track2": {
            "u_only_flag_counts": q["track2"]["u_only_flag_counts"],
            "t_only_flag_counts": q["track2"]["t_only_flag_counts"],
            "univ_only_cap_count": len(q["track2"]["univ_only_cap"]),
            "voicing_diffs": q["track2"]["voicing_diffs"],
            "derived_common_case_count": q["track2"]["derived_common_case_count"],
            "verdict_counts": dict(sorted(t2_verdicts.items())),
            "proper_only_strip_plain": t2_strip,
            "proper_keep": t2_keep,
            "missing_apos_leaks_count": len(q["track2"]["missing_apos_leaks"]),
            "missing_apos_leaks_top": sorted(q["track2"]["missing_apos_leaks"], key=lambda x: -x["lower_freq"])[:100],
        },
        "track3": {
            "missing_dotted_tdk": q["track3"]["missing_dotted_tdk"],
            "missing_custom_dotted_tdk": q["track3"]["missing_custom_dotted_tdk"],
            "zero_affix_dotted_tdk": q["track3"]["zero_affix_dotted_tdk"],
            "verdict_counts": dict(sorted(t3_verdicts.items())),
            "forbidden_undotted_abbrev": t3_forbid,
            "keep_real_word_or_unit": t3_keep,
            "missing_bare_to_dotted_rep": q["track3"]["missing_bare_to_dotted_rep"],
            "dotted_apos_leaks": q["track3"]["dotted_apos_leaks"],
        },
        "track4": {
            "verdict_counts": dict(sorted(t4_verdicts.items())),
            "valid_missing_turkish_word": t4_valid,
            "proper_noun_needs_cap": t4_proper,
            "typo_needs_rep": t4_typo,
        },
    }

    findings_path = ROOT / "raw_data" / "step25_findings.json"
    findings_path.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ── Render Markdown Report ──────────────────────────────────────────────
    L: list[str] = []
    L.append("# Step 25 — Phase 25A Comprehensive 4-Track Audit Report (Review-Only)")
    L.append("")
    L.append("> **Scope:** Review-only analysis. Zero changes were made to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`. Zero benchmark files (`turkspell-benchmarks`) were accessed.")
    L.append("")

    L.append("## 1. Modal Compute Spend")
    L.append("")
    L.append("| Run | Hardware | Wall Time | Est. Cost |")
    L.append("| --- | --- | ---: | ---: |")
    L.append(f"| Prior cumulative (Steps 0–24A, conservative upper bound) | — | — | ${prior_spend:.2f} |")
    L.append(f"| Step 25A Qwen4-35B (Pass 1A: {qw['meta']['pass1a_rep']['returned']}/{qw['meta']['pass1a_rep']['total']}, Pass 1B: {qw['meta']['pass1b_multi']['returned']}/{qw['meta']['pass1b_multi']['total']}) | H100 | {qw['meta']['wall_s']}s | ${qwen_cost:.4f} |")
    L.append(f"| Step 25A Bilge-9B-base log-prob ({bg['meta']['scored']:,} sentences) | L4 | {bg['meta']['wall_s']}s | ${bilge_cost:.4f} |")
    L.append(f"| **Step 25A total** | — | — | **${s25a_cost:.4f}** |")
    L.append(f"| **Estimated remaining budget (of $30.00)** | — | — | **~${remaining:.2f}** |")
    L.append("")

    # Track 1
    L.append("## 2. Track 1 — Complete `extra_rep_rules.json` Audit (7,848 Rules)")
    L.append("")
    L.append(f"- **Duplicate LHS keys:** **{len(q['track1_dup_lhs'])}**")
    L.append(f"- **Invalid targets:** Universal = **{len(invalid_tgt_u)}** | TDK = **{len(invalid_tgt_t)}**")
    L.append(f"- **Valid-source dead no-ops (both Univ & TDK accept LHS):** **{len(valid_src_both)}**")
    L.append(f"- **Shadowed exact `^word$` rules (target not Rank 1):** Universal = **{len(shadowed_u)}** | TDK = **{len(shadowed_t)}**")
    L.append("- **Qwen4 semantic verdicts:**")
    for k, v in sorted(t1_verdicts.items()):
        L.append(f"  - `{k}`: **{v:,}**")
    L.append(f"- **`valid_keep` with strongly negative Bilge Δ (`≤ -3.0`):** **{len(neg_bilge_keep)}**")
    L.append("")

    if q["track1_dup_lhs"]:
        L.append("### Duplicate LHS Keys")
        L.append(", ".join(f"`{k}` (×{v})" for k, v in q["track1_dup_lhs"][:30]))
        L.append("")

    L.append("### Invalid Targets (Universal)")
    L.append("| Idx | Rule | Valid Univ | Valid TDK |")
    L.append("| ---: | --- | :---: | :---: |")
    for it in invalid_tgt_u[:30]:
        L.append(f"| {it['index']} | `{it['rule']}` | {it['target_valid_u']} | {it['target_valid_t']} |")
    L.append("")

    L.append(f"### Qwen4 `wrong_target_fix` ({len(wrong_target_fixes)} total, showing top 50)")
    L.append("| Idx | Kind | Rule | Corrected `rhs` | Bilge Δ (`fix-rhs`) | Bilge Δ (`rhs-lhs`) | Note |")
    L.append("| ---: | --- | --- | --- | ---: | ---: | --- |")
    for x in wrong_target_fixes[:50]:
        fd = f"{x['bilge_delta_fix_minus_rhs']:+.2f}" if x["bilge_delta_fix_minus_rhs"] is not None else "n/a"
        dd = f"{x['bilge_delta_rhs_minus_lhs']:+.2f}" if x["bilge_delta_rhs_minus_lhs"] is not None else "n/a"
        L.append(f"| {x['index']} | `{x['kind']}` | `{x['lhs']} → {x['rhs']}` | `{x['corrected_rhs']}` | `{fd}` | `{dd}` | {x['note']} |")
    L.append("")

    L.append(f"### Qwen4 `harmful_or_bogus_remove` ({len(harmful_removes)} total, showing top 50)")
    L.append("| Idx | Kind | Rule | Bilge Δ (`rhs-lhs`) | Note |")
    L.append("| ---: | --- | --- | ---: | --- |")
    for x in harmful_removes[:50]:
        dd = f"{x['bilge_delta_rhs_minus_lhs']:+.2f}" if x["bilge_delta_rhs_minus_lhs"] is not None else "n/a"
        L.append(f"| {x['index']} | `{x['kind']}` | `{x['lhs']} → {x['rhs']}` | `{dd}` | {x['note']} |")
    L.append("")

    L.append(f"### Shadowed Exact Rules in TDK ({len(shadowed_t)} total, showing first 35)")
    L.append("| Idx | Rule | Rank (TDK) | Actual Top-3 (TDK) |")
    L.append("| ---: | --- | ---: | --- |")
    for it in shadowed_t[:35]:
        L.append(f"| {it['index']} | `{it['rule']}` | {it['rank_t']} | `{', '.join(it['cur_top3_t'][:3])}` |")
    L.append("")

    L.append(f"### `valid_keep` with Strongly Negative Bilge Δ (`≤ -3.0`, {len(neg_bilge_keep)} total, showing worst 25)")
    L.append("| Idx | Rule | Bilge Δ (`rhs-lhs`) | Note |")
    L.append("| ---: | --- | ---: | --- |")
    for x in neg_bilge_keep[:25]:
        L.append(f"| {x['index']} | `{x['lhs']} → {x['rhs']}` | `{x['bilge_delta_rhs_minus_lhs']:+.2f}` | {x['note']} |")
    L.append("")

    # Track 2
    L.append("## 3. Track 2 — Proper Nouns, Missing Apostrophes & TDK Parity")
    L.append("")
    L.append(f"- **Univ-only capitalized entries:** **{len(q['track2']['univ_only_cap'])}**")
    L.append(f"- **Shared capitalized entries with flag diffs (Univ vs TDK):** **{len(q['track2']['flag_diffs'])}**")
    L.append(f"  - Univ-only flags: `{q['track2']['u_only_flag_counts']}`")
    L.append(f"  - TDK-only flags: `{q['track2']['t_only_flag_counts']}`")
    L.append(f"- **`p/ç/t/k` proper-noun voicing divergences (Univ vs TDK):** **{len(q['track2']['voicing_diffs'])}**")
    if q["track2"]["voicing_diffs"]:
        for v in q["track2"]["voicing_diffs"][:30]:
            L.append(f"  - `{v['name']}` → `{v['form']}` ({v['kind']}): Univ={v['acc_u']}, TDK={v['acc_t']}")
    L.append(f"- **`custom_names` with plain `COMMON_CASE_CHARS`:** derived={q['track2']['derived_common_case_count']}, non-derived/suspicious={len(q['track2']['suspicious_common_case'])}")
    L.append(f"  - Qwen4 verdicts on suspicious: `{dict(sorted(t2_verdicts.items()))}`")
    L.append(f"- **Missing-apostrophe forms accepted in TDK (top 2,000 names × 8 suffixes):** **{len(q['track2']['missing_apos_leaks'])}**")
    L.append("")

    if t2_strip:
        L.append(f"### Qwen4 `proper_only_strip_plain` ({len(t2_strip)} total, showing top 40)")
        L.append("| Name | Freq | Leaked Flags | Lower in TDK | Note |")
        L.append("| --- | ---: | --- | :---: | --- |")
        for x in t2_strip[:40]:
            L.append(f"| `{x['token']}` | {x['freq']:,} | `{','.join(x['leaked_flags'])}` | {x['lower_in_tdk']} | {x['note']} |")
        L.append("")

    if q["track2"]["missing_apos_leaks"]:
        L.append("### Top Missing-Apostrophe Leaks Accepted in TDK (by lowercase freq)")
        L.append("| Name | Form | Lower Freq | Has Common Case | Lower in TDK |")
        L.append("| --- | --- | ---: | :---: | :---: |")
        seen = set()
        shown = 0
        for x in sorted(q["track2"]["missing_apos_leaks"], key=lambda r: (-r["lower_freq"], r["name"])):
            if x["name"] in seen:
                continue
            seen.add(x["name"])
            L.append(f"| `{x['name']}` | `{x['form']}` | {x['lower_freq']:,} | {x['has_common_case_in_t']} | {x['lower_in_t']} |")
            shown += 1
            if shown >= 35:
                break
        L.append("")

    # Track 3
    L.append("## 4. Track 3 — Dotted Abbreviations (TDK 2026 + `custom_abbreviations.json`)")
    L.append("")
    L.append(f"- **Missing TDK 2026 single-dotted:** `{q['track3']['missing_dotted_tdk']}`")
    L.append(f"- **Missing `custom_abbreviations.json` dotted (in TDK):** `{q['track3']['missing_custom_dotted_tdk'][:40]}` (total={len(q['track3']['missing_custom_dotted_tdk'])})")
    L.append(f"- **Zero-affix dotted entries in TDK:** `{q['track3']['zero_affix_dotted_tdk']}`")
    L.append(f"- **Dotted + apostrophe (`'leri`/`'da`/`'a`/...) leaks in TDK:** **{len(q['track3']['dotted_apos_leaks'])}** -> `{q['track3']['dotted_apos_leaks'][:25]}`")
    L.append(f"- **Bare undotted forms accepted in TDK:** **{len(q['track3']['undotted_accepted_items'])}** | Qwen4: `{dict(sorted(t3_verdicts.items()))}`")
    L.append(f"- **Rejected bare undotted forms NOT suggesting dotted at Rank 1:** **{len(q['track3']['missing_bare_to_dotted_rep'])}**")
    L.append("")

    if t3_forbid:
        L.append(f"### Qwen4 `forbidden_undotted_abbrev` ({len(t3_forbid)} total)")
        L.append("| Bare | Dotted | TDK Meaning | Freq | Lower in TDK | Note |")
        L.append("| --- | --- | --- | ---: | :---: | --- |")
        for x in t3_forbid:
            L.append(f"| `{x['token']}` | `{','.join(x['dotted'])}` | {x['tdk_meaning']} | {x['freq']:,} | {x['in_tdk_as_lower']} | {x['note']} |")
        L.append("")

    if q["track3"]["missing_bare_to_dotted_rep"]:
        L.append(f"### Missing Bare → Dotted Rank-1 REPs ({len(q['track3']['missing_bare_to_dotted_rep'])} total, showing top 40)")
        L.append("| Bare | Expected Dotted | Current Top-3 | Freq | Meaning |")
        L.append("| --- | --- | --- | ---: | --- |")
        for x in sorted(q["track3"]["missing_bare_to_dotted_rep"], key=lambda r: -r["freq"])[:40]:
            L.append(f"| `{x['bare']}` | `{x['expected']}` | `{', '.join(x['cur_top3'])}` | {x['freq']:,} | {x['tdk_meaning']} |")
        L.append("")

    # Track 4
    L.append("## 5. Track 4 — FineWeb-2 Top 500 Real-World OOV Lowercase Words")
    L.append("")
    L.append("- **Qwen4 verdicts:**")
    for k, v in sorted(t4_verdicts.items()):
        L.append(f"  - `{k}`: **{v}**")
    L.append("")

    L.append(f"### Valid Missing Turkish Words ({len(t4_valid)} total, showing top 40)")
    L.append("| Token | Canonical | Freq | Cur Top-3 | Bilge Δ (`tok-top1`) | Note |")
    L.append("| --- | --- | ---: | --- | ---: | --- |")
    for x in t4_valid[:40]:
        dt = f"{x['delta_token_minus_top1']:+.2f}" if x.get("delta_token_minus_top1") is not None else "n/a"
        L.append(f"| `{x['token']}` | `{x['canonical']}` | {x['freq']:,} | `{', '.join(x['cur_top3'])}` | `{dt}` | {x['note']} |")
    L.append("")

    L.append(f"### High-Frequency Typos Needing `REP` ({len(t4_typo)} total, showing top 35)")
    L.append("| Token | Canonical | Freq | Cur Top-3 | Bilge Δ (`canon-tok`) | Note |")
    L.append("| --- | --- | ---: | --- | ---: | --- |")
    for x in t4_typo[:35]:
        dc = f"{x['delta_canon_minus_token']:+.2f}" if x.get("delta_canon_minus_token") is not None else "n/a"
        L.append(f"| `{x['token']}` | `{x['canonical']}` | {x['freq']:,} | `{', '.join(x['cur_top3'])}` | `{dc}` | {x['note']} |")
    L.append("")

    L.append(f"### Proper Nouns Needing Capitalization ({len(t4_proper)} total, showing top 30)")
    L.append("| Token | Canonical | Freq | Cur Top-3 | Note |")
    L.append("| --- | --- | ---: | --- | --- |")
    for x in t4_proper[:30]:
        L.append(f"| `{x['token']}` | `{x['canonical']}` | {x['freq']:,} | `{', '.join(x['cur_top3'])}` | {x['note']} |")
    L.append("")

    report_path = ROOT / "reports" / "step25_comprehensive_4track_audit_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(L) + "\n", encoding="utf-8")

    print(f"[+] Saved {findings_path}")
    print(f"[+] Saved {report_path}")
    print(f"    Track 1 Qwen4: {dict(t1_verdicts)} | neg_bilge_keep={len(neg_bilge_keep)}")
    print(f"    Track 2 Qwen4: {dict(t2_verdicts)} | voicing_diffs={len(q['track2']['voicing_diffs'])} | missing_apos_leaks={len(q['track2']['missing_apos_leaks'])}")
    print(f"    Track 3 Qwen4: {dict(t3_verdicts)} | missing_bare_rep={len(q['track3']['missing_bare_to_dotted_rep'])} | dotted_apos_leaks={len(q['track3']['dotted_apos_leaks'])}")
    print(f"    Track 4 Qwen4: {dict(t4_verdicts)}")
    print(f"    Step 25A est cost: ${s25a_cost:.4f} | remaining ~${remaining:.2f}")


if __name__ == "__main__":
    main()
