"""
tools/analyze_step23_audit.py
=============================
Step 23 Phase 23A — Step 4 (Review-Only, Zero Benchmark Leakage):
Cross-tabulates Track 1 (deterministic grammar bugs), Track 2 (Qwen4 + Bilge
apos_delta on derived vs root proper nouns), Track 3 (proper-only lowercase
leaks vs genuine TDK common nouns), and Track 4 (Bilge + Qwen4 harmony consensus
+ silent-e stems + audit of existing 280 overrides).

Saves:
  - raw_data/step23_findings.json
  - reports/step23_proper_nouns_harmony_audit_report.md

Usage:
  python tools/analyze_step23_audit.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "raw_data" / "step23_queue.json"
BILGE_PATH = ROOT / "raw_data" / "step23_bilge_audit.json"
QWEN_PATH = ROOT / "raw_data" / "step23_qwen4_audit.json"
FINDINGS_PATH = ROOT / "raw_data" / "step23_findings.json"
REPORT_PATH = ROOT / "reports" / "step23_proper_nouns_harmony_audit_report.md"

PRIOR_CUMULATIVE_USD = 10.16


def main() -> None:
    q = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    bilge = json.loads(BILGE_PATH.read_text(encoding="utf-8"))
    qwen = json.loads(QWEN_PATH.read_text(encoding="utf-8"))

    t2_bm = bilge["track2_metrics"]
    t4_bm = bilge["track4_metrics"]
    qmap = {r["id"]: r for r in qwen["results"]}

    bilge_cost = float(bilge["meta"]["est_cost_usd"])
    qwen_cost = float(qwen["meta"]["est_cost_usd"])
    step23a_cost = round(bilge_cost + qwen_cost, 4)
    cum_cost = round(PRIOR_CUMULATIVE_USD + step23a_cost, 2)
    rem_usd = round(30.00 - cum_cost, 2)

    # ── Track 2: derived_proper_audit ────────────────────────────────────────
    t2_counts = Counter()
    t2_root_needs_apos = []
    t2_true_derived = []
    t2_common = []
    for it in q["track2_derived_proper"]:
        w = it["token"]
        rec = qmap.get(it["id"], {})
        v = rec.get("verdict", "MISSING")
        t2_counts[v] += 1
        bm = t2_bm.get(w, {})
        row = {
            "lemma": w,
            "verdict": v,
            "cap_freq": it["context"]["cap_freq"],
            "lower_freq": it["context"]["lower_freq"],
            "has_lower_twin": it["context"]["has_lower_twin"],
            "in_tdk_words": it["context"]["in_tdk_words"],
            "in_exc": it["context"]["in_non_derived_exceptions"],
            "bilge_apos_delta": bm.get("apos_delta"),
            "suffix": bm.get("suffix"),
            "note": rec.get("note", ""),
        }
        if v == "root_proper_needs_apos":
            t2_root_needs_apos.append(row)
        elif v == "true_derived_no_apos":
            t2_true_derived.append(row)
        elif v == "common_noun_keep":
            t2_common.append(row)

    t2_root_consensus = [r for r in t2_root_needs_apos if (r["bilge_apos_delta"] or -99) > 0]
    t2_root_disagree = [r for r in t2_root_needs_apos if (r["bilge_apos_delta"] or -99) <= 0]

    # ── Track 3: dual_case_proper_leaks ──────────────────────────────────────
    t3_counts = Counter()
    t3_direct_purge = []
    t3_twin_purge = []
    t3_twin_keep = []
    t3_twin_archaic = []
    for it in q["track3_dual_case_leaks"]:
        rec = qmap.get(it["id"], {})
        v = rec.get("verdict", "MISSING")
        sub = it["context"]["subtype"]
        t3_counts[(sub, v)] += 1
        row = {
            "lemma": it["token"],
            "lower": it["context"]["lower"],
            "subtype": sub,
            "verdict": v,
            "in_tdk_words": it["context"]["in_tdk_words"],
            "in_dd_words": it["context"]["in_dd_words"],
            "cap_freq": it["context"]["cap_freq"],
            "lower_freq": it["context"]["lower_freq"],
            "ratio": it["context"]["ratio"],
            "note": rec.get("note", ""),
        }
        if sub == "direct_dual_flag_cap" and v == "proper_only_purge_lower":
            t3_direct_purge.append(row)
        elif sub == "proper_dominant_lower_twin":
            if v == "proper_only_purge_lower":
                t3_twin_purge.append(row)
            elif v == "genuine_common_noun_keep_lower":
                t3_twin_keep.append(row)
            elif v == "archaic_or_rare_common_nosuggest":
                t3_twin_archaic.append(row)

    # ── Track 4: proper_harmony_audit ────────────────────────────────────────
    t4_counts = Counter()
    t4_new_overrides = []
    t4_revise_existing = []
    t4_keep_existing = []
    t4_brand_verdicts = []
    t4_silent_e_yes = []
    t4_silent_e_no = []
    t4_qwen_bilge_disagree = []

    for it in q["track4_harmony_audit"]:
        w = it["token"]
        rec = qmap.get(it["id"])
        bm = t4_bm.get(w, {})
        if not rec:
            continue
        v = rec.get("verdict", "MISSING")
        qh = rec.get("harmony", "")
        bh = bm.get("best_harmony", "")
        se = bool(rec.get("silent_e", False))
        ov = it["existing_override"]
        cur = it["current_harmony"]
        t4_counts[v] += 1
        row = {
            "lemma": w,
            "current": cur,
            "existing_override": ov,
            "bilge_best": bh,
            "bilge_margin": bm.get("margin"),
            "bilge_mode": bm.get("mode"),
            "silent_e_delta": bm.get("silent_e_delta"),
            "qwen_verdict": v,
            "qwen_harmony": qh,
            "qwen_silent_e": se,
            "cap_freq": it["cap_freq"],
            "reasons": it["reasons"],
            "note": rec.get("note", ""),
        }
        if "brand_flag_map" in it["reasons"]:
            t4_brand_verdicts.append(row)
        if se:
            t4_silent_e_yes.append(row)
        elif it["is_silent_e_cand"]:
            t4_silent_e_no.append(row)

        if ov:
            if qh and qh != ov and bh == qh and v == "confirm_harmony":
                t4_revise_existing.append(row)
            else:
                t4_keep_existing.append(row)
        elif cur != qh and qh in ("B", "O", "F", "U"):
            if bh == qh and v == "confirm_harmony":
                t4_new_overrides.append(row)
            elif bh != qh:
                t4_qwen_bilge_disagree.append(row)

    findings = {
        "meta": {
            "bilge": bilge["meta"],
            "qwen4": qwen["meta"],
            "step23a_cost_usd": step23a_cost,
            "cumulative_cost_usd": cum_cost,
            "remaining_credits_usd": rem_usd,
            "zero_benchmark_leakage": True,
        },
        "grammar_aff_audit": q["grammar_aff_audit"],
        "track2_summary": {
            "verdicts": dict(t2_counts),
            "root_needs_apos_total": len(t2_root_needs_apos),
            "root_needs_apos_bilge_pos": len(t2_root_consensus),
            "root_needs_apos_bilge_nonpos": len(t2_root_disagree),
        },
        "track2_root_consensus": t2_root_consensus,
        "track2_root_disagree": t2_root_disagree,
        "track2_common": t2_common,
        "track3_summary": {f"{k[0]}|{k[1]}": v for k, v in sorted(t3_counts.items())},
        "track3_direct_purge": t3_direct_purge,
        "track3_twin_purge": t3_twin_purge,
        "track3_twin_archaic": t3_twin_archaic,
        "track4_summary": {
            "qwen_evaluated": len([it for it in q["track4_harmony_audit"] if it["id"] in qmap]),
            "verdicts": dict(t4_counts),
            "new_consensus_overrides": len(t4_new_overrides),
            "revise_existing_overrides": len(t4_revise_existing),
            "qwen_bilge_disagree": len(t4_qwen_bilge_disagree),
            "silent_e_true": len(t4_silent_e_yes),
            "silent_e_false_among_cands": len(t4_silent_e_no),
        },
        "track4_brand_verdicts": t4_brand_verdicts,
        "track4_new_overrides": t4_new_overrides,
        "track4_revise_existing": t4_revise_existing,
        "track4_keep_existing_disagree": t4_keep_existing,
        "track4_silent_e_yes": t4_silent_e_yes,
        "track4_qwen_bilge_disagree": t4_qwen_bilge_disagree,
    }
    FINDINGS_PATH.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ── Write Markdown Report ────────────────────────────────────────────────
    ga = q["grammar_aff_audit"]
    lines = [
        "# Step 23A — Proper-Noun Grammar, Flag-Leak & Harmony Audit (Review-Only)",
        "",
        "> **Zero benchmark leakage.** Review-only audit over `dist/turkspell-tdk`, `dist/turkspell-universal`, `lexicons/`, `build/generate_grammar_rules.py`, and FineWeb-2 frequencies. No tracked files modified.",
        "",
        "## Modal Compute Summary",
        f"- **Bilge-9B-base (L4 pure log-prob):** `{bilge['meta']['scored']:,}/{bilge['meta']['total_sentences']:,}` sentences in `{bilge['meta']['score_s']}s` (wall `{bilge['meta']['wall_s']}s`), **\\${bilge_cost:.4f}**",
        f"- **Qwen4-35B-A3B-FP8 (H100):** `{qwen['meta']['returned']:,}/{qwen['meta']['total_items']:,}` items (`init_partial={qwen['meta']['init_partial']}`, `retry_fail={qwen['meta']['retry_fail']}`), wall `{qwen['meta']['wall_s']}s`, **\\${qwen_cost:.4f}**",
        f"- **Step 23A Total:** **\\${step23a_cost:.4f}** | Cumulative Steps 0–23A: **~\\${cum_cost:.2f} / \\$30.00** (**~\\${rem_usd:.2f}** remaining)",
        "",
        "---",
        "",
        "## Track 1 — Deterministic Grammar & `BRAND_FLAG_MAP` Bugs",
        f"1. **`pF*` wildcard-dot harmony & hiatus bug (`build/generate_grammar_rules.py`):**",
        f"   - Affects **`{ga['pf_affected_heads_tdk']:,}` TDK / `{ga['pf_affected_heads_univ']:,}` Universal** front-harmony proper nouns (allows `*Ahmet'a`, `*Ahmet'ı`, `*Ahmet'ın`, `*İzmir'a`, `*Türkiye'e`, `*Ali'i`).",
        f"   - Rules: `pFN` ({len(ga['pf_wildcard_dot_rules']['pFN'])}), `pFY` ({len(ga['pf_wildcard_dot_rules']['pFY'])}), `pFA` ({len(ga['pf_wildcard_dot_rules']['pFA'])}).",
        f"2. **`pB*` / `pO*` `[eıiEİ]` hiatus bug:**",
        f"   - Affects **`{ga['pbo_i_final_heads_tdk']:,}` `ı/i`-final TDK proper nouns** (allows `*Ağrı'a`, `*Polatlı'a`, etc.). Sample: `{', '.join(ga['pbo_i_final_sample'][:12])}`.",
        f"3. **`COPULAS_PROP` unconditional `'dI`/`'tI`/`'dIr`/`'tIr` voicing bug:**",
        f"   - Allows `*Ahmet'di` and `*Ali'ti` across all 4 harmony families (`pBC={ga['copula_unconditional_dt_bugs']['pBC']['count']}`, `pOC={ga['copula_unconditional_dt_bugs']['pOC']['count']}`, `pFC={ga['copula_unconditional_dt_bugs']['pFC']['count']}`, `pUC={ga['copula_unconditional_dt_bugs']['pUC']['count']}`).",
        f"4. **`BRAND_FLAG_MAP` `L1`/`L2` plain-locative leak (`tools/build.py`):**",
        f"   - Entries with `L1`/`L2`: `{', '.join(k for k, v in ga['brand_flag_map_audit'].items() if v['has_L1'] or v['has_L2'])}` (accepts `*Googleda`, `*Appleda`, `*Twitterda`, `*YouTubeda`, `*iPhoneda`, `*iPadde`).",
        "",
        "---",
        "",
        "## Track 2 — Capitalized Plain-Case Heads Without Proper Apostrophe Flags (`760`)",
        f"- Verdict breakdown: `{dict(t2_counts)}`",
        f"- **`root_proper_needs_apos` (Qwen4):** `{len(t2_root_needs_apos)}` (`Bilge apos_delta > 0` consensus: **`{len(t2_root_consensus)}`**, `Bilge <= 0`: `{len(t2_root_disagree)}`)",
        "",
        "Top 35 `root_proper_needs_apos` (Bilge `apos_delta > 0` consensus):",
        "| Lemma | `cap_freq` | `lower_freq` | `in_tdk_words` | `Bilge Δ` | Note |",
        "| :--- | ---: | ---: | :---: | ---: | :--- |",
    ]
    for r in t2_root_consensus[:35]:
        lines.append(f"| `{r['lemma']}` | {r['cap_freq']:,} | {r['lower_freq']:,} | {r['in_tdk_words']} | {r['bilge_apos_delta']:+.2f} | {r['note']} |")

    lines.extend([
        "",
        "Top 15 `root_proper_needs_apos` where Bilge `<= 0` (needs manual check):",
        "| Lemma | `cap_freq` | `in_tdk_words` | `Bilge Δ` | Note |",
        "| :--- | ---: | :---: | ---: | :--- |",
    ])
    for r in t2_root_disagree[:15]:
        lines.append(f"| `{r['lemma']}` | {r['cap_freq']:,} | {r['in_tdk_words']} | {r['bilge_apos_delta']:+.2f} | {r['note']} |")

    lines.extend([
        "",
        "---",
        "",
        "## Track 3 — Dual-Case Proper-Noun Leaks (`481`: `48` direct dual-flag + `433` proper-dominant lowercase twins)",
        f"- Breakdown: `{dict(sorted((f'{k[0]}|{k[1]}', v) for k, v in t3_counts.items()))}`",
        f"- Direct dual-flag `proper_only_purge_lower`: **`{len(t3_direct_purge)}`**",
        f"- Lowercase twin `proper_only_purge_lower`: **`{len(t3_twin_purge)}`** (`in_tdk_words=False`: `{sum(1 for r in t3_twin_purge if not r['in_tdk_words'])}`, `in_tdk_words=True`: `{sum(1 for r in t3_twin_purge if r['in_tdk_words'])}`)",
        f"- Lowercase twin `archaic_or_rare_common_nosuggest`: `{len(t3_twin_archaic)}`",
        "",
        "Direct dual-flag `proper_only_purge_lower` (all):",
        "| Lemma | `cap_freq` | `lower_freq` | `in_tdk_words` | Note |",
        "| :--- | ---: | ---: | :---: | :--- |",
    ])
    for r in t3_direct_purge:
        lines.append(f"| `{r['lemma']}` | {r['cap_freq']:,} | {r['lower_freq']:,} | {r['in_tdk_words']} | {r['note']} |")

    lines.extend([
        "",
        "Top 40 lowercase twin `proper_only_purge_lower`:",
        "| Cap / Lower | `cap_freq` | `lower_freq` | `in_tdk_words` | `in_dd_words` | Note |",
        "| :--- | ---: | ---: | :---: | :---: | :--- |",
    ])
    for r in t3_twin_purge[:40]:
        lines.append(f"| `{r['lemma']}` / `{r['lower']}` | {r['cap_freq']:,} | {r['lower_freq']:,} | {r['in_tdk_words']} | {r['in_dd_words']} | {r['note']} |")

    lines.extend([
        "",
        "---",
        "",
        "## Track 4 — Proper-Noun Harmony & Silent-`e` Audit (`2,500` Bilge-scored → Qwen4 cross-check)",
        f"- Qwen4 evaluated: `{findings['track4_summary']['qwen_evaluated']}` | Verdicts: `{dict(t4_counts)}`",
        f"- **New Bilge+Qwen4 consensus overrides:** **`{len(t4_new_overrides)}`**",
        f"- **Existing override revision candidates (Bilge+Qwen4 both disagree with existing):** **`{len(t4_revise_existing)}`**",
        f"- Silent-`e` confirmed (`silent_e=true`): `{len(t4_silent_e_yes)}` | Non-silent (`false` among cands): `{len(t4_silent_e_no)}`",
        "",
        "`BRAND_FLAG_MAP` entries:",
        "| Brand | Current | Existing Override | Bilge Best (Δ) | Qwen4 Verdict / Harmony | `silent_e` | Note |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])
    for r in t4_brand_verdicts:
        lines.append(f"| `{r['lemma']}` | `{r['current']}` | `{r['existing_override']}` | `{r['bilge_best']}` ({r['bilge_margin']:.2f}) | `{r['qwen_verdict']}` / `{r['qwen_harmony']}` | `{r['qwen_silent_e']}` | {r['note']} |")

    lines.extend([
        "",
        "Top 40 New Consensus Harmony Overrides (Bilge == Qwen4 != Current):",
        "| Lemma | Current | New Harmony | `Bilge Δ` | `silent_e` | `cap_freq` | Note |",
        "| :--- | :---: | :---: | ---: | :---: | ---: | :--- |",
    ])
    for r in sorted(t4_new_overrides, key=lambda x: -x["cap_freq"])[:40]:
        lines.append(f"| `{r['lemma']}` | `{r['current']}` | **`{r['qwen_harmony']}`** | {r['bilge_margin']:.2f} | `{r['qwen_silent_e']}` | {r['cap_freq']:,} | {r['note']} |")

    lines.extend([
        "",
        "Existing Override Revision Candidates (all):",
        "| Lemma | Existing | Bilge Best (Δ) | Qwen4 Harmony | `silent_e` | `cap_freq` | Note |",
        "| :--- | :---: | :---: | :---: | :---: | ---: | :--- |",
    ])
    for r in t4_revise_existing:
        lines.append(f"| `{r['lemma']}` | `{r['existing_override']}` | `{r['bilge_best']}` ({r['bilge_margin']:.2f}) | **`{r['qwen_harmony']}`** | `{r['qwen_silent_e']}` | {r['cap_freq']:,} | {r['note']} |")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[+] Saved {FINDINGS_PATH}")
    print(f"[+] Saved {REPORT_PATH}")
    print(f"[+] Track 2 root_needs_apos={len(t2_root_needs_apos)} (Bilge+ consensus={len(t2_root_consensus)})")
    print(f"[+] Track 3 direct_purge={len(t3_direct_purge)}, twin_purge={len(t3_twin_purge)}")
    print(f"[+] Track 4 new_overrides={len(t4_new_overrides)}, revise_existing={len(t4_revise_existing)}, silent_e_yes={len(t4_silent_e_yes)}")
    print(f"[+] Step 23A cost=${step23a_cost:.4f} | cumulative=${cum_cost:.2f} | remaining=${rem_usd:.2f}")


if __name__ == "__main__":
    main()
