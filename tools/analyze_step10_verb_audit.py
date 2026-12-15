#!/usr/bin/env python3
"""Step 10 Phase 10A: Cross-analyze Bilge-9B-base verb scores, Zemberek/TDK, FineWeb-2 & Hunspell -m.

Review-only — does NOT modify lexicons/, build/, tools/build.py, or tr.*.

Outputs:
  - raw_data/step10_verb_findings.json
  - reports/step10_verb_morphology_audit_report.md

Usage:
  python tools/analyze_step10_verb_audit.py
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
QUEUE_PATH = ROOT_DIR / "raw_data" / "step10_verb_queue.json"
SCORES_PATH = ROOT_DIR / "raw_data" / "step10_bilge_verb_scores.json"
FINDINGS_PATH = ROOT_DIR / "raw_data" / "step10_verb_findings.json"
REPORT_PATH = ROOT_DIR / "reports" / "step10_verb_morphology_audit_report.md"


def infer_gt_label(cat: str, item: dict) -> tuple[str | None, str]:
    """Return (ground_truth_label, source_tag) from Zemberek + TDK 2026 hints."""
    z_attrs = set(item.get("z_info", {}).get("verb_attrs", []))
    tdk_e = item.get("tdk_e", [])

    if cat == "aorist":
        tdk_lbl = None
        if tdk_e:
            lbls = set()
            for tok in tdk_e:
                if tok.endswith(("ar", "er")):
                    lbls.add("aorist_a")
                elif tok.endswith(("ır", "ir", "ur", "ür")):
                    lbls.add("aorist_i")
            if len(lbls) == 1:
                tdk_lbl = next(iter(lbls))

        z_a = "Aorist_A" in z_attrs
        z_i = "Aorist_I" in z_attrs
        z_lbl = "aorist_a" if (z_a and not z_i) else ("aorist_i" if (z_i and not z_a) else None)

        if tdk_lbl and z_lbl:
            return (tdk_lbl, "Z+TDK") if tdk_lbl == z_lbl else (None, "CONFLICT")
        if tdk_lbl:
            return tdk_lbl, "TDK"
        if z_lbl:
            return z_lbl, "Zemberek"
        return None, ""

    elif cat == "verb_voicing":
        tdk_lbl = None
        if tdk_e:
            lbls = set()
            for tok in tdk_e:
                if tok.startswith("d"):
                    lbls.add("voiced")
                elif tok.startswith("t"):
                    lbls.add("unvoiced")
            if len(lbls) == 1:
                tdk_lbl = next(iter(lbls))

        z_poses = set(item.get("z_info", {}).get("poses", []))
        z_lbl = None
        if "Verb" in z_poses:
            z_lbl = "voiced" if "Voicing" in z_attrs else "unvoiced"

        if tdk_lbl and z_lbl:
            return (tdk_lbl, "Z+TDK") if tdk_lbl == z_lbl else (None, "CONFLICT")
        if tdk_lbl:
            return tdk_lbl, "TDK"
        if z_lbl:
            return z_lbl, "Zemberek"
        return None, ""

    elif cat == "non_verb_mak":
        tdk_nom = item.get("signals", {}).get("tdk_nom", False)
        z_nonv = item.get("signals", {}).get("z_nonv", False)
        if tdk_nom and z_nonv:
            return "nominal", "Z+TDK"
        if tdk_nom:
            return "nominal", "TDK"
        if z_nonv:
            return "nominal", "Zemberek"
        return None, ""

    return None, ""


def main() -> None:
    t0 = time.time()
    print("[1/3] Loading Step 10 verb queue and Bilge-9B scores...")
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    scores_doc = json.loads(SCORES_PATH.read_text(encoding="utf-8"))
    sent_score = scores_doc["sentence_scores"]
    items = queue["items"]
    print(f"  Loaded {len(items):,} items and {len(sent_score):,} scored sentences.")

    cal = defaultdict(
        lambda: {
            "total": 0,
            "bilge_agree": 0,
            "bilge_strong_total": 0,
            "bilge_strong_agree": 0,
            "nonsa_strong_total": 0,
            "nonsa_strong_agree": 0,
            "fw10_strong_total": 0,
            "fw10_strong_agree": 0,
            "hunspell_exact": 0,
            "hunspell_dual": 0,
            "hunspell_missing": 0,
            "hunspell_wrong": 0,
            "disagreements": [],
        }
    )
    buckets: dict[str, list[dict]] = defaultdict(list)

    pair_keys = {
        "aorist": ("aorist_a", "aorist_i"),
        "verb_voicing": ("unvoiced", "voiced"),
        "non_verb_mak": ("verbal", "nominal"),
        "passive_ln": ("passive_l", "passive_n"),
        "prog_raising": ("unraised", "raised"),
    }

    print("[2/3] Cross-analyzing Hunspell -m, Bilge-9B deltas, FineWeb-2, Zemberek & TDK 2026...")
    for item in items:
        cat = item["cat"]
        w = item["lemma"]
        cands = item["candidates"]
        base_k, alt_k = pair_keys[cat]
        has_bilge = all(f in sent_score for cinfo in cands.values() for f in cinfo["frames"])

        cand_stats = {}
        for cname, cinfo in cands.items():
            s0 = sent_score.get(cinfo["frames"][0], 0.0)
            s1 = sent_score.get(cinfo["frames"][1], 0.0)
            ok_self0, ok_self1 = cinfo["from_self"]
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

        b = cand_stats[base_k]
        a = cand_stats[alt_k]
        d0 = a["s"][0] - b["s"][0]
        d1 = a["s"][1] - b["s"][1]
        d_tot = d0 + d1

        if d0 > 0 and d1 > 0:
            win_k = alt_k
            bilge_consistent = True
        elif d0 < 0 and d1 < 0:
            win_k = base_k
            bilge_consistent = True
        else:
            win_k = alt_k if d_tot > 0 else base_k
            bilge_consistent = False

        lose_k = base_k if win_k == alt_k else alt_k
        w_stat = cand_stats[win_k]
        l_stat = cand_stats[lose_k]
        abs_dtot = abs(d_tot)
        min_frame_margin = min(abs(d0), abs(d1)) if bilge_consistent else 0.0

        wf = w_stat["fw2_tot"]
        lf = l_stat["fw2_tot"]
        # Note: for aorist, forms[0]==forms[1] so fw2_tot is double single freq; use max(w_stat["fw2"]) for threshold clarity
        w_max = max(w_stat["fw2"])
        l_max = max(l_stat["fw2"])
        fw2_confirms = (w_max >= 5 and w_max >= max(1, l_max) * 4)
        fw2_contradicts = (l_max >= 10 and l_max > max(1, w_max) * 2)

        non_sa_pair = not (a["standalone_any"] or b["standalone_any"])

        gt_lbl, gt_src = infer_gt_label(cat, item)
        if gt_lbl is not None:
            dcal = cal[cat]
            dcal["total"] += 1
            if has_bilge:
                if win_k == gt_lbl:
                    dcal["bilge_agree"] += 1
                if bilge_consistent and abs_dtot >= 3.0:
                    dcal["bilge_strong_total"] += 1
                    if win_k == gt_lbl:
                        dcal["bilge_strong_agree"] += 1
                    if non_sa_pair:
                        dcal["nonsa_strong_total"] += 1
                        if win_k == gt_lbl:
                            dcal["nonsa_strong_agree"] += 1
                    if item["fw2_lemma"] >= 10:
                        dcal["fw10_strong_total"] += 1
                        if win_k == gt_lbl:
                            dcal["fw10_strong_agree"] += 1

            opp_lbl = alt_k if gt_lbl == base_k else base_k
            h_tgt = cand_stats[gt_lbl]["self_any"]
            h_opp = cand_stats[opp_lbl]["self_any"]
            if h_tgt and not h_opp:
                dcal["hunspell_exact"] += 1
            elif h_tgt and h_opp:
                dcal["hunspell_dual"] += 1
                dcal["disagreements"].append({
                    "lemma": w, "type": "dual_overgen", "gt": gt_lbl, "gt_src": gt_src,
                    "bilge": win_k, "dtot": round(d_tot, 2), "fw2_tgt": max(cand_stats[gt_lbl]["fw2"]),
                    "fw2_opp": max(cand_stats[opp_lbl]["fw2"]), "forms": [cand_stats[gt_lbl]["forms"][0], cand_stats[opp_lbl]["forms"][0]],
                })
            elif not h_tgt and h_opp:
                dcal["hunspell_wrong"] += 1
                dcal["disagreements"].append({
                    "lemma": w, "type": "wrong", "gt": gt_lbl, "gt_src": gt_src,
                    "bilge": win_k, "dtot": round(d_tot, 2), "fw2_tgt": max(cand_stats[gt_lbl]["fw2"]),
                    "fw2_opp": max(cand_stats[opp_lbl]["fw2"]), "forms": [cand_stats[gt_lbl]["forms"][0], cand_stats[opp_lbl]["forms"][0]],
                })
            else:
                dcal["hunspell_missing"] += 1
                dcal["disagreements"].append({
                    "lemma": w, "type": "missing_both", "gt": gt_lbl, "gt_src": gt_src,
                    "bilge": win_k, "dtot": round(d_tot, 2), "fw2_tgt": max(cand_stats[gt_lbl]["fw2"]),
                    "fw2_opp": max(cand_stats[opp_lbl]["fw2"]), "forms": [cand_stats[gt_lbl]["forms"][0], cand_stats[opp_lbl]["forms"][0]],
                })

        if not has_bilge:
            continue

        # Special guard on non_verb_mak:
        # True dual noun+verb words (ekmek, yemek, çakmak, kaymak, oymak, artmak, azmak, ...)
        # legitimately exist as both Noun and Verb. Only flag non_verb_mak when nominal wins strongly OR
        # verbal is unattested/absent from Zemberek Verb while Hunspell conjugates it.
        if cat == "non_verb_mak":
            if win_k == "verbal":
                continue
            z_poses = set(item.get("z_info", {}).get("poses", []))
            if "Verb" in z_poses:
                # Dual noun+verb unless TDK/Bilge shows verbal forms have 0 FW2 & Bilge favors nominal massively
                if l_max >= 5:
                    continue

        winner_missing_self = not w_stat["self_any"]
        # Suppress loser_overgen_self when loser form is a valid standalone lemma or analyzed from another stem
        loser_overgen_self = l_stat["self_both"] and not l_stat["standalone_any"]
        if cat == "non_verb_mak":
            # Here verbal is `lose_k` when `win_k == nominal`: check `l_stat["self_any"]`
            loser_overgen_self = l_stat["self_any"]
            winner_missing_self = not w_stat["self_any"]

        if not (winner_missing_self or loser_overgen_self):
            continue

        gt_confirms = (gt_lbl == win_k)
        if cat == "non_verb_mak":
            tier = (
                "Tier1_Gold"
                if (bilge_consistent and abs_dtot >= 3.0 and (gt_confirms or fw2_confirms))
                else ("Tier2_BilgeStrong" if (bilge_consistent and abs_dtot >= 5.0 and not fw2_contradicts) else None)
            )
        elif bilge_consistent and abs_dtot >= 3.0 and (fw2_confirms or gt_confirms):
            tier = "Tier1_Gold"
        elif bilge_consistent and abs_dtot >= 5.0 and min_frame_margin >= 1.5 and not fw2_contradicts:
            tier = "Tier2_BilgeStrong"
        elif gt_lbl is not None and gt_confirms and (winner_missing_self or loser_overgen_self):
            tier = "GT_Only_Conflict"
        else:
            continue

        if tier is None:
            continue

        if cat == "aorist":
            if w_stat["self_any"] and loser_overgen_self:
                bname = "Aorist_Overgen_Dual"
            elif win_k == "aorist_i" and loser_overgen_self and winner_missing_self:
                bname = "Aorist_Swapped_A_ShouldBe_I"
            elif win_k == "aorist_a" and loser_overgen_self and winner_missing_self:
                bname = "Aorist_Swapped_I_ShouldBe_A"
            elif win_k == "aorist_i":
                bname = "Aorist_Wrong_Or_Missing_I"
            else:
                bname = "Aorist_Wrong_Or_Missing_A"
        elif cat == "verb_voicing":
            if win_k == "voiced" and winner_missing_self:
                bname = "VerbVoicing_Missing_ShouldVoice"
            elif win_k == "unvoiced" and loser_overgen_self:
                bname = "VerbVoicing_Overgen_ShouldNotVoice"
            else:
                bname = "VerbVoicing_Missing_Unvoiced"
        elif cat == "non_verb_mak":
            bname = "NonVerbMak_Overgen_Conjugated"
        elif cat == "passive_ln":
            bname = "PassiveLN_Overgen_Or_Missing"
        elif cat == "prog_raising":
            bname = "ProgRaising_Overgen_Or_Missing"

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
            "d_frames": [round(d0 if win_k == alt_k else -d0, 2), round(d1 if win_k == alt_k else -d1, 2)],
            "d_tot": round(abs_dtot, 2),
            "fw2_lemma": item["fw2_lemma"],
            "fw2_winner": w_max,
            "fw2_loser": l_max,
            "tdk_e": item["tdk_e"],
            "gt_lbl": gt_lbl,
            "gt_src": gt_src,
            "z_poses": item.get("z_info", {}).get("poses", []),
            "z_attrs": item.get("z_info", {}).get("verb_attrs", []),
        })

    tier_rank = {"Tier1_Gold": 0, "Tier2_BilgeStrong": 1, "GT_Only_Conflict": 2}
    summary_counts = {}
    for bname, arr in buckets.items():
        arr.sort(key=lambda r: (tier_rank[r["tier"]], -r["fw2_winner"], -r["fw2_lemma"], -r["d_tot"]))
        c = Counter(r["tier"] for r in arr)
        summary_counts[bname] = {"total": len(arr), **dict(c)}

    cal_summary = {}
    for cat in ("aorist", "verb_voicing", "non_verb_mak"):
        d = cal[cat]
        tot = d["total"]
        stot = d["bilge_strong_total"]
        fwtot = d["fw10_strong_total"]
        nsatot = d["nonsa_strong_total"]
        d["disagreements"].sort(key=lambda x: -max(x["fw2_tgt"], x["fw2_opp"]))
        cal_summary[cat] = {
            "gt_labeled_total": tot,
            "bilge_all_acc_pct": round(d["bilge_agree"] / tot * 100, 2) if tot else 0.0,
            "bilge_strong_n": stot,
            "bilge_strong_acc_pct": round(d["bilge_strong_agree"] / stot * 100, 2) if stot else 0.0,
            "nonsa_strong_n": nsatot,
            "nonsa_strong_acc_pct": round(d["nonsa_strong_agree"] / nsatot * 100, 2) if nsatot else 0.0,
            "fw10_strong_n": fwtot,
            "fw10_strong_acc_pct": round(d["fw10_strong_agree"] / fwtot * 100, 2) if fwtot else 0.0,
            "hunspell_exact_n": d["hunspell_exact"],
            "hunspell_exact_pct": round(d["hunspell_exact"] / tot * 100, 2) if tot else 0.0,
            "hunspell_dual_n": d["hunspell_dual"],
            "hunspell_wrong_n": d["hunspell_wrong"],
            "hunspell_missing_n": d["hunspell_missing"],
            "top_disagreements": d["disagreements"][:50],
        }

    findings = {
        "meta": {
            "queue_meta": queue["meta"],
            "modal_meta": scores_doc["meta"],
            "elapsed_analysis_s": round(time.time() - t0, 1),
        },
        "calibration": cal_summary,
        "bucket_counts": summary_counts,
        "findings": dict(buckets),
    }

    print("[3/3] Writing raw_data/step10_verb_findings.json and reports/step10_verb_morphology_audit_report.md...")
    FINDINGS_PATH.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    mm = scores_doc["meta"]
    qm = queue["meta"]
    l4_cost = round((mm.get("load_time_s", 0.0) + mm.get("score_time_s", 0.0)) / 3600.0 * 0.80, 4)

    md = [
        "# Turkspell Step 10 Phase 10A Report: Complete Verb Morphology Audit (`BILGEM-AI/Bilge-9B-base`)",
        "",
        "> **Status**: Phase 10A Audit Complete (review-only; `lexicons/`, `build/`, `tools/build.py`, and `tr.*` NOT modified yet).",
        "",
        "## 1. Execution & Scoring Summary",
        f"- **Authority Scope**: All `{qm['total_mak_mek_lemmas']:,}` TDK ∪ Dil Derneği lowercase single-word `-mak`/`-mek` lemmas.",
        f"- **Audited Items (`{qm['total_items']:,}` total across 5 verb sub-audits)**:",
        f"  - `aorist`: `{qm['category_stem_counts']['aorist']:,}` consonant-ending stems (`-ar/-er` vs `-ır/-ir/-ur/-ür`)",
        f"  - `verb_voicing`: `{qm['category_stem_counts']['verb_voicing']:,}` `-tmak`/`-tmek` stems (`t` vs `d` in `-ıyor/-ecek`)",
        f"  - `non_verb_mak`: `{qm['category_stem_counts']['non_verb_mak']:,}` suspect `-mak`/`-mek` nouns currently conjugated as verbs",
        f"  - `passive_ln`: `{qm['category_stem_counts']['passive_ln']:,}` vowel/`-l` stems (`-n` vs `-l` passive leaks / missing passives)",
        f"  - `prog_raising`: `{qm['category_stem_counts']['prog_raising']:,}` `-a/-e` stems (`-ıyor` raising vs unraised leaks)",
        f"- **Modal L4 Run (`{mm['model_id']}`)**: `{mm['unique_sentences']:,}` unique sentences scored on `{mm['gpu']}` (`load={mm['load_time_s']}s`, `score={mm['score_time_s']}s`, `wall={mm['wall_time_s']}s`; pure log-prob in `bfloat16`, L4 compute cost ~`\\${l4_cost:.3f}`).",
        "",
        "## 2. Zemberek & TDK 2026 Ground-Truth Calibration",
        "| Category | GT Labeled | Bilge All | Bilge Strong (`|Δ|>=3`, 2/2) | Strong Non-Homograph | Strong + FW2>=10 | Hunspell Exact Match | Hunspell Dual | Hunspell Wrong | Hunspell Missing |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for cat in ("aorist", "verb_voicing", "non_verb_mak"):
        c = cal_summary[cat]
        md.append(
            f"| `{cat}` | {c['gt_labeled_total']:,} | {c['bilge_all_acc_pct']:.2f}% | **{c['bilge_strong_acc_pct']:.2f}%** (`n={c['bilge_strong_n']:,}`) | **{c['nonsa_strong_acc_pct']:.2f}%** (`n={c['nonsa_strong_n']:,}`) | **{c['fw10_strong_acc_pct']:.2f}%** (`n={c['fw10_strong_n']:,}`) | {c['hunspell_exact_pct']:.2f}% ({c['hunspell_exact_n']:,}/{c['gt_labeled_total']:,}) | {c['hunspell_dual_n']:,} | {c['hunspell_wrong_n']:,} | {c['hunspell_missing_n']:,} |"
        )

    md.extend([
        "",
        "## 3. Actionable Verb Discrepancies vs. Current Turkspell (`tr`)",
        "| Discrepancy Bucket | Total | Tier 1 Gold (Bilge + FW2/GT) | Tier 2 Bilge-Strong (`|Δ|>=5`) | GT-Only Conflict |",
        "|---|---:|---:|---:|---:|",
    ])
    for bname in sorted(summary_counts.keys()):
        sc = summary_counts[bname]
        md.append(
            f"| `{bname}` | **{sc['total']:,}** | {sc.get('Tier1_Gold', 0):,} | {sc.get('Tier2_BilgeStrong', 0):,} | {sc.get('GT_Only_Conflict', 0):,} |"
        )

    md.extend(["", "## 4. Top 25 Examples per Discrepancy Bucket"])
    for bname in sorted(buckets.keys()):
        arr = buckets[bname]
        md.append(f"\n### `{bname}` ({len(arr):,} total)")
        md.append("| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |")
        md.append("|---|---|---|---|---|---:|---:|---|---|")
        for r in arr[:25]:
            gt_s = f"{r['gt_lbl']} ({r['gt_src']})" if r["gt_lbl"] else "-"
            h_s = f"win={r['winner_self']} lose={r['loser_self']}"
            md.append(
                f"| `{r['lemma']}` | {r['source']} | {r['tier']} | `{r['winner_forms'][0]}` | `{r['loser_forms'][0]}` | `+{r['d_tot']:.2f}` {r['d_frames']} | {r['fw2_winner']:,} / {r['fw2_loser']:,} | `{gt_s}` | `{h_s}` |"
            )

    REPORT_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n=== GROUND-TRUTH CALIBRATION ===")
    print(json.dumps(cal_summary, ensure_ascii=False, indent=2))
    print("\n=== DISCREPANCY BUCKETS ===")
    print(json.dumps(summary_counts, ensure_ascii=False, indent=2))
    print(f"\nSaved {FINDINGS_PATH} and {REPORT_PATH} in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
