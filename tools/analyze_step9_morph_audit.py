#!/usr/bin/env python3
"""Step 9 Phase 9A: Cross-analyze Bilge-9B-base, TDK 2026 'e', FineWeb-2 & Hunspell -m.

Outputs (review-only; lexicons/, build/, and tr.* are NOT modified):
  - raw_data/step9_morph_findings.json
  - reports/step9_morphological_audit_report.md

Usage:
  python tools/analyze_step9_morph_audit.py
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT_DIR / "raw_data" / "step9_morph_queue.json"
SCORES_PATH = ROOT_DIR / "raw_data" / "step9_bilge_scores.json"
FINDINGS_PATH = ROOT_DIR / "raw_data" / "step9_morph_findings.json"
REPORT_PATH = ROOT_DIR / "reports" / "step9_morphological_audit_report.md"


def infer_tdk_label(cat: str, lemma: str, tdk_e: list[str]) -> str | None:
    """Parse unambiguous TDK 2026 'e' suffix hint into candidate label, or None if dual/unclear."""
    if not tdk_e:
        return None
    if cat == "voicing":
        labels = set()
        c_end = lemma[-1]
        expected_v = {"p": "b", "ç": "c", "t": "d", "k": ("g" if lemma.endswith("nk") else "ğ"), "g": "ğ"}[c_end]
        for tok in tdk_e:
            cons = "".join(ch for ch in tok if ch not in "aeıioöuüâîû")
            if not cons or len(cons) >= 2:
                # Skip vowel-drop clusters (czi/mzu) or consonant-doubling hints (kkı/ddi)
                continue
            last_c = cons[-1]
            if last_c == expected_v:
                labels.add("voiced")
            elif last_c == c_end:
                labels.add("unvoiced")
        return next(iter(labels)) if len(labels) == 1 else None

    elif cat == "inverse_harmony":
        labels = set()
        for tok in tdk_e:
            vows = [ch for ch in tok if ch in "aeıioöuü"]
            if not vows:
                continue
            v = vows[-1]
            if v in "eiü":
                labels.add("front")
            elif v in "aıu":
                labels.add("back")
        return next(iter(labels)) if len(labels) == 1 else None

    elif cat == "vowel_drop":
        labels = set()
        for tok in tdk_e:
            cons = "".join(ch for ch in tok if ch not in "aeıioöuüâîû")
            if len(cons) >= 2 and lemma[-3] == cons[0]:
                labels.add("dropped")
            elif len(cons) <= 1:
                labels.add("kept")
        return next(iter(labels)) if len(labels) == 1 else None

    elif cat == "doubling":
        labels = set()
        for tok in tdk_e:
            cons = "".join(ch for ch in tok if ch not in "aeıioöuüâîû")
            if len(cons) == 2 and cons[0] == cons[1]:
                labels.add("doubled")
            elif len(cons) <= 1:
                labels.add("single")
        return next(iter(labels)) if len(labels) == 1 else None

    return None


def main() -> None:
    t0 = time.time()
    print("[1/3] Loading queue and Bilge-9B scores...")
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    scores_doc = json.loads(SCORES_PATH.read_text(encoding="utf-8"))
    sent_score = scores_doc["sentence_scores"]
    items = queue["items"]
    print(f"  Loaded {len(items):,} items and {len(sent_score):,} scored sentences.")

    tdk_cal = defaultdict(
        lambda: {
            "total": 0,
            "bilge_agree": 0,
            "bilge_strong_total": 0,
            "bilge_strong_agree": 0,
            "fw20_strong_total": 0,
            "fw20_strong_agree": 0,
            "nonsa_strong_total": 0,
            "nonsa_strong_agree": 0,
            "hunspell_agree": 0,
            "hunspell_disagreements": [],
        }
    )
    buckets: dict[str, list[dict]] = defaultdict(list)

    print("[2/3] Cross-analyzing allomorph Hunspell -m, Bilge-9B deltas, FineWeb-2 & TDK 2026...")
    skipped_unscored = 0
    for item in items:
        cat = item["cat"]
        w = item["lemma"]
        cands = item["candidates"]
        has_bilge = all(
            f in sent_score
            for cinfo in cands.values()
            for f in cinfo["frames"]
        )
        if not has_bilge:
            skipped_unscored += 1

        cand_stats = {}
        for cname, cinfo in cands.items():
            s0 = sent_score.get(cinfo["frames"][0], 0.0)
            s1 = sent_score.get(cinfo["frames"][1], 0.0)
            ok_self0 = cinfo["from_self"][0]
            ok_self1 = cinfo["from_self"][1]
            cand_stats[cname] = {
                "forms": cinfo["forms"],
                "s": [s0, s1],
                "s_tot": s0 + s1,
                "ok": cinfo["ok"],
                "from_self": cinfo["from_self"],
                "stems": cinfo["stems"],
                "standalone": cinfo["standalone"],
                "fw2": cinfo["fw2"],
                "fw2_tot": cinfo["fw2"][0] + cinfo["fw2"][1],
                "self_both": ok_self0 and ok_self1,
                "self_any": ok_self0 or ok_self1,
                "ok_both": cinfo["ok"][0] and cinfo["ok"][1],
                "ok_any": cinfo["ok"][0] or cinfo["ok"][1],
                "standalone_any": any(cinfo["standalone"]),
            }

        if cat == "voicing":
            base_k, alt_k = "unvoiced", "voiced"
        elif cat == "inverse_harmony":
            base_k, alt_k = "back", "front"
        elif cat == "vowel_drop":
            kept_keys = [k for k in cand_stats if k.startswith("kept_")]
            drop_keys = [k for k in cand_stats if k.startswith("drop_")]
            base_k = max(kept_keys, key=lambda k: cand_stats[k]["s_tot"])
            alt_k = max(drop_keys, key=lambda k: cand_stats[k]["s_tot"])
        elif cat == "doubling":
            single_keys = [k for k in cand_stats if k.startswith("single_")]
            dbl_keys = [k for k in cand_stats if k.startswith("double_")]
            base_k = max(single_keys, key=lambda k: cand_stats[k]["s_tot"])
            alt_k = max(dbl_keys, key=lambda k: cand_stats[k]["s_tot"])
        else:
            continue

        b = cand_stats[base_k]
        a = cand_stats[alt_k]

        d0 = a["s"][0] - b["s"][0]
        d1 = a["s"][1] - b["s"][1]
        d_tot = d0 + d1

        if d0 > 0 and d1 > 0:
            bilge_pref = alt_k
            bilge_consistent = True
        elif d0 < 0 and d1 < 0:
            bilge_pref = base_k
            bilge_consistent = True
        else:
            bilge_pref = alt_k if d_tot > 0 else base_k
            bilge_consistent = False

        abs_dtot = abs(d_tot)
        min_frame_margin = min(abs(d0), abs(d1)) if bilge_consistent else 0.0

        win_k = bilge_pref
        lose_k = base_k if win_k == alt_k else alt_k
        w_stat = cand_stats[win_k]
        l_stat = cand_stats[lose_k]

        wf = w_stat["fw2_tot"]
        lf = l_stat["fw2_tot"]
        fw2_confirms = (wf >= 10 and wf >= max(1, lf) * 5)
        fw2_contradicts = (lf >= 10 and lf > max(1, wf) * 2)

        # Homograph detection for vowel_drop / doubling:
        # if alt (dropped / doubled) surface form is standalone lemma OR accepted solely from unrelated stem
        alt_homograph = (a["standalone_any"] or (a["ok_any"] and not a["self_any"])) if cat in ("vowel_drop", "doubling") else False
        base_homograph = (b["standalone_any"] or (b["ok_any"] and not b["self_any"])) if cat in ("vowel_drop", "doubling") else False
        non_sa_pair = not (alt_homograph or base_homograph or b["standalone_any"] or a["standalone_any"])

        # TDK 2026 'e' calibration
        tdk_lbl = infer_tdk_label(cat, w, item["tdk_e"])
        if tdk_lbl is not None:
            dcal = tdk_cal[cat]
            dcal["total"] += 1
            if cat == "vowel_drop":
                b_lbl = "dropped" if win_k.startswith("drop_") else "kept"
                h_ok_tgt = any(cand_stats[k]["self_any"] for k in drop_keys) if tdk_lbl == "dropped" else any(cand_stats[k]["self_any"] for k in kept_keys)
                h_ok_opp = any(cand_stats[k]["self_any"] for k in kept_keys) if tdk_lbl == "dropped" else any(cand_stats[k]["self_any"] for k in drop_keys)
            elif cat == "doubling":
                b_lbl = "doubled" if win_k.startswith("double_") else "single"
                h_ok_tgt = any(cand_stats[k]["self_any"] for k in dbl_keys) if tdk_lbl == "doubled" else any(cand_stats[k]["self_any"] for k in single_keys)
                h_ok_opp = any(cand_stats[k]["self_any"] for k in single_keys) if tdk_lbl == "doubled" else any(cand_stats[k]["self_any"] for k in dbl_keys)
            else:
                b_lbl = win_k
                h_ok_tgt = cand_stats[tdk_lbl]["self_any"]
                opp_lbl = alt_k if tdk_lbl == base_k else base_k
                h_ok_opp = cand_stats[opp_lbl]["self_any"]

            if has_bilge:
                if b_lbl == tdk_lbl:
                    dcal["bilge_agree"] += 1
                if bilge_consistent and abs_dtot >= 3.0:
                    dcal["bilge_strong_total"] += 1
                    if b_lbl == tdk_lbl:
                        dcal["bilge_strong_agree"] += 1
                    if non_sa_pair:
                        dcal["nonsa_strong_total"] += 1
                        if b_lbl == tdk_lbl:
                            dcal["nonsa_strong_agree"] += 1
                    if item["fw2_lemma"] >= 20:
                        dcal["fw20_strong_total"] += 1
                        if b_lbl == tdk_lbl:
                            dcal["fw20_strong_agree"] += 1

            if h_ok_tgt and not h_ok_opp:
                dcal["hunspell_agree"] += 1
            else:
                dcal["hunspell_disagreements"].append({
                    "lemma": w,
                    "tdk_e": item["tdk_e"],
                    "tdk_label": tdk_lbl,
                    "bilge_label": b_lbl,
                    "delta_tot": round(d_tot, 2),
                    "base_forms": b["forms"],
                    "base_self": b["from_self"],
                    "alt_forms": a["forms"],
                    "alt_self": a["from_self"],
                    "fw2_base": b["fw2_tot"],
                    "fw2_alt": a["fw2_tot"],
                })

        if not has_bilge:
            continue

        # Homograph suppression on actionable discrepancies for vowel_drop/doubling
        if cat in ("vowel_drop", "doubling") and win_k == alt_k and alt_homograph:
            continue
        if cat in ("vowel_drop", "doubling") and win_k == base_k and base_homograph:
            continue

        winner_missing_self = not w_stat["self_any"]
        loser_overgen_self = l_stat["self_both"] and not l_stat["standalone_any"]

        if not (winner_missing_self or loser_overgen_self):
            continue

        tdk_confirms = False
        if tdk_lbl is not None:
            w_tdk = ("dropped" if win_k.startswith("drop_") else ("doubled" if win_k.startswith("double_") else win_k))
            tdk_confirms = (w_tdk == tdk_lbl)

        if bilge_consistent and abs_dtot >= 3.0 and (fw2_confirms or tdk_confirms):
            tier = "Tier1_Gold"
        elif bilge_consistent and abs_dtot >= 5.0 and min_frame_margin >= 1.5 and not fw2_contradicts:
            tier = "Tier2_BilgeStrong"
        elif tdk_confirms and (winner_missing_self or loser_overgen_self):
            tier = "TDK_Only_Conflict"
        else:
            continue

        if cat == "voicing":
            if win_k == "unvoiced" and loser_overgen_self and winner_missing_self:
                bname = "Voicing_Swapped_Needs_NoVoicing"
            elif win_k == "unvoiced" and loser_overgen_self:
                bname = "Voicing_Overgen_ShouldNotVoice"
            elif win_k == "voiced" and winner_missing_self:
                bname = "Voicing_Missing_ShouldVoice"
            else:
                bname = "Voicing_Missing_Unvoiced"
        elif cat == "inverse_harmony":
            bname = "InvHarmony_Missing_Palatal" if win_k == "front" else "InvHarmony_Overgen_WrongPalatal"
        elif cat == "vowel_drop":
            bname = "VowelDrop_Missing" if win_k.startswith("drop_") else "VowelDrop_Overgen"
        elif cat == "doubling":
            bname = "Doubling_Missing" if win_k.startswith("double_") else "Doubling_Overgen"

        buckets[bname].append({
            "lemma": w,
            "source": item["source"],
            "tier": tier,
            "winner": win_k,
            "loser": lose_k,
            "winner_forms": w_stat["forms"],
            "loser_forms": l_stat["forms"],
            "winner_ok": w_stat["ok"],
            "winner_self": w_stat["from_self"],
            "loser_ok": l_stat["ok"],
            "loser_self": l_stat["from_self"],
            "loser_standalone": l_stat["standalone_any"],
            "winner_standalone": w_stat["standalone_any"],
            "d_frames": [round(d0 if win_k == alt_k else -d0, 2), round(d1 if win_k == alt_k else -d1, 2)],
            "d_tot": round(abs_dtot, 2),
            "fw2_lemma": item["fw2_lemma"],
            "fw2_winner": wf,
            "fw2_loser": lf,
            "tdk_e": item["tdk_e"],
            "tdk_confirms": tdk_confirms,
            "fw2_confirms": fw2_confirms,
        })

    tier_rank = {"Tier1_Gold": 0, "Tier2_BilgeStrong": 1, "TDK_Only_Conflict": 2}
    summary_counts = {}
    for bname, arr in buckets.items():
        arr.sort(key=lambda r: (tier_rank[r["tier"]], -r["fw2_winner"], -r["fw2_lemma"], -r["d_tot"]))
        c = Counter(r["tier"] for r in arr)
        summary_counts[bname] = {"total": len(arr), **dict(c)}

    cal_summary = {}
    for cat in ("voicing", "inverse_harmony", "vowel_drop", "doubling"):
        d = tdk_cal[cat]
        tot = d["total"]
        stot = d["bilge_strong_total"]
        fwtot = d["fw20_strong_total"]
        nsatot = d["nonsa_strong_total"]
        d["hunspell_disagreements"].sort(key=lambda x: -max(x["fw2_base"], x["fw2_alt"]))
        cal_summary[cat] = {
            "tdk_labeled_total": tot,
            "bilge_all_acc_pct": round(d["bilge_agree"] / tot * 100, 2) if tot else 0.0,
            "bilge_strong_n": stot,
            "bilge_strong_acc_pct": round(d["bilge_strong_agree"] / stot * 100, 2) if stot else 0.0,
            "nonsa_strong_n": nsatot,
            "nonsa_strong_acc_pct": round(d["nonsa_strong_agree"] / nsatot * 100, 2) if nsatot else 0.0,
            "fw20_strong_n": fwtot,
            "fw20_strong_acc_pct": round(d["fw20_strong_agree"] / fwtot * 100, 2) if fwtot else 0.0,
            "hunspell_agree_n": d["hunspell_agree"],
            "hunspell_agree_pct": round(d["hunspell_agree"] / tot * 100, 2) if tot else 0.0,
            "hunspell_disagreements_count": len(d["hunspell_disagreements"]),
            "top_hunspell_disagreements": d["hunspell_disagreements"][:50],
        }

    findings = {
        "meta": {
            "queue_meta": queue["meta"],
            "modal_meta": scores_doc["meta"],
            "elapsed_analysis_s": round(time.time() - t0, 1),
        },
        "tdk_calibration": cal_summary,
        "bucket_counts": summary_counts,
        "findings": dict(buckets),
    }

    print("[3/3] Writing raw_data/step9_morph_findings.json and reports/step9_morphological_audit_report.md...")
    FINDINGS_PATH.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    mm = scores_doc["meta"]
    qm = queue["meta"]
    md = [
        "# Turkspell Step 9 Phase 9A Report: Core Morphological Attribute Audit (`BILGEM-AI/Bilge-9B-base`)",
        "",
        "> **Status**: Phase 9A Audit Complete (review-only; `lexicons/`, `build/`, `tools/build.py`, and `tr.*` NOT modified yet).",
        "",
        "## 1. Execution & Scoring Summary",
        f"- **Authority Scope**: All `{qm['total_authority_lemmas']:,}` TDK ∪ Dil Derneği lowercase single-word lemmas (`{qm['non_verb_lemmas']:,}` non-infinitives).",
        f"- **Audited Stems (`{qm['total_items']:,}` total across 4 categories)**:",
        f"  - `voicing`: `{qm['category_stem_counts']['voicing']:,}` stems (all eligible `p/ç/t/k/g` non-infinitives)",
        f"  - `inverse_harmony`: `{qm['category_stem_counts']['inverse_harmony']:,}` stems (all back-vowel `-l` + high-freq/suspect non-`-l` stems)",
        f"  - `vowel_drop`: `{qm['category_stem_counts']['vowel_drop']:,}` stems (`V+C+[ıiuü]+C`, FW2 >= 5, TDK `'e'`, or Hunspell dropped accepted)",
        f"  - `doubling`: `{qm['category_stem_counts']['doubling']:,}` stems (`len 2–5, V+C`, collision-free genitive/3sg-poss+dative frames)",
        f"- **Modal L4 Run (`{mm['model_id']}`)**: Cumulative `{mm['unique_sentences']:,}` active unique sentences scored on `{mm['gpu']}` (`score_time={mm['score_time_s']}s`, incl. `+{mm.get('incremental_scored', 0):,}` incremental in `{mm.get('incremental_score_time_s', 0)}s`; pure log-prob scoring, total cost ~`\\$0.14`).",
        "",
        "## 2. TDK 2026 Official Suffix (`'e'`) Ground-Truth Calibration (Allomorph-Aware)",
        "| Category | TDK `'e'` Labeled | Bilge All | Bilge Strong (`|Δ|>=3`, 2/2) | Strong Non-Homograph | Strong + FW2>=20 | Hunspell Exact Match |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cat in ("voicing", "inverse_harmony", "vowel_drop", "doubling"):
        c = cal_summary[cat]
        md.append(
            f"| `{cat}` | {c['tdk_labeled_total']:,} | {c['bilge_all_acc_pct']:.2f}% | **{c['bilge_strong_acc_pct']:.2f}%** (`n={c['bilge_strong_n']:,}`) | **{c['nonsa_strong_acc_pct']:.2f}%** (`n={c['nonsa_strong_n']:,}`) | **{c['fw20_strong_acc_pct']:.2f}%** (`n={c['fw20_strong_n']:,}`) | {c['hunspell_agree_pct']:.2f}% ({c['hunspell_agree_n']:,}/{c['tdk_labeled_total']:,}) |"
        )

    md.extend([
        "",
        "## 3. Actionable Morphological Discrepancies vs. Current Turkspell (`tr`)",
        "| Discrepancy Bucket | Total | Tier 1 Gold (Bilge + FW2/TDK) | Tier 2 Bilge-Strong (`|Δ|>=5`) | TDK-Only Conflict |",
        "|---|---:|---:|---:|---:|",
    ])
    for bname in sorted(summary_counts.keys()):
        sc = summary_counts[bname]
        md.append(
            f"| `{bname}` | **{sc['total']:,}** | {sc.get('Tier1_Gold', 0):,} | {sc.get('Tier2_BilgeStrong', 0):,} | {sc.get('TDK_Only_Conflict', 0):,} |"
        )

    md.extend(["", "## 4. Top 25 Examples per Discrepancy Bucket"])
    for bname in sorted(buckets.keys()):
        arr = buckets[bname]
        md.append(f"\n### `{bname}` ({len(arr):,} total)")
        md.append("| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |")
        md.append("|---|---|---|---|---|---:|---:|---|---|")
        for r in arr[:25]:
            tdk_s = ",".join(r["tdk_e"]) if r["tdk_e"] else "-"
            h_s = f"win={r['winner_self']} lose={r['loser_self']}"
            md.append(
                f"| `{r['lemma']}` | {r['source']} | {r['tier']} | `{r['winner_forms'][0]}` | `{r['loser_forms'][0]}` | `+{r['d_tot']:.2f}` {r['d_frames']} | {r['fw2_winner']:,} / {r['fw2_loser']:,} | `{tdk_s}` | `{h_s}` |"
            )

    REPORT_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n=== TDK 2026 CALIBRATION (ALLOMORPH-AWARE) ===")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "top_hunspell_disagreements"} for k, v in cal_summary.items()}, indent=2))
    print("\n=== DISCREPANCY BUCKETS ===")
    print(json.dumps(summary_counts, indent=2))
    print(f"\nSaved {FINDINGS_PATH} and {REPORT_PATH} in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
