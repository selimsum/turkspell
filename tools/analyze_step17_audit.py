"""
tools/analyze_step17_audit.py
=============================
Step 17 Phase 17A — Step 4 (review-only):
Cross-checks raw_data/step17_queue.json, raw_data/step17_qwen4_proper_abbrev.json,
and raw_data/step17_bilge_proper_abbrev.json, and saves raw_data/step17_findings.json.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent


def main():
    q = json.loads((ROOT / "raw_data" / "step17_queue.json").read_text(encoding="utf-8"))
    qw = json.loads((ROOT / "raw_data" / "step17_qwen4_proper_abbrev.json").read_text(encoding="utf-8"))
    bg = json.loads((ROOT / "raw_data" / "step17_bilge_proper_abbrev.json").read_text(encoding="utf-8"))

    qw_map = {r["id"]: r for r in qw["results"]}
    sent_scores = bg["sentence_scores"]

    # Attach Bilge deltas to every pair
    bilge_by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for p in q["bilge_pairs"]:
        sc = sent_scores.get(p["s_cand"])
        sf = sent_scores.get(p["s_foil"])
        if sc is not None and sf is not None:
            delta = round(sc - sf, 4)
            rec = {**p, "cand_lp": sc, "foil_lp": sf, "delta": delta}
            bilge_by_key[(p["kind"], p["key"])].append(rec)

    # Track 2 summary (lowercase proper/acronym clones)
    t2_verdicts = Counter()
    t2_leaks = []
    t2_common = []
    for it in q["qwen_items"]:
        if it["track"] != "lowercase_collision":
            continue
        r = qw_map.get(it["id"])
        if not r:
            continue
        v = r.get("verdict", "missing")
        t2_verdicts[v] += 1
        rec = {
            "lc": it["token"],
            "kind": it["context"]["kind"],
            "upper_forms": it["context"]["upper_forms"],
            "name_forms": it["context"]["name_forms"],
            "in_tdk_exact_lc": it["context"]["in_tdk_exact_lc"],
            "in_dd_exact_lc": it["context"]["in_dd_exact_lc"],
            "fw2_lc": it["context"]["fw2_lc"],
            "fw2_entity_apos": it["context"]["fw2_entity_apos"],
            "hijacks": it["context"]["hijacks"],
            "verdict": v,
            "canonical": r.get("canonical"),
            "harmony": r.get("harmony"),
            "note": r.get("note"),
        }
        if v == "pure_proper_or_acronym_leak":
            t2_leaks.append(rec)
        elif v == "valid_common_noun_homonym":
            t2_common.append(rec)

    # Sort leaks: hijacks first, then acronym_collision, then entity_apos freq
    t2_leaks.sort(key=lambda x: (0 if x["hijacks"] else 1, 0 if x["kind"] == "acronym_collision" else 1, -x["fw2_entity_apos"], -x["fw2_lc"]))

    # Track 4d: dotted abbreviations
    t4d_verdicts = Counter()
    t4d_valid = []
    t4d_invalid = []
    for it in q["qwen_items"]:
        if it["track"] != "dotted_abbrev":
            continue
        r = qw_map.get(it["id"])
        if not r:
            continue
        v = r.get("verdict", "missing")
        t4d_verdicts[v] += 1
        bp = bilge_by_key.get(("dotted_harmony", it["token"]), [])
        rec = {
            "token": it["token"],
            "fw2": it["context"]["fw2"],
            "source": it["context"]["source"],
            "verdict": v,
            "harmony": r.get("harmony"),
            "canonical": r.get("canonical"),
            "note": r.get("note"),
            "bilge_pairs": [{"cand": b["cand"], "foil": b["foil"], "delta": b["delta"]} for b in bp],
        }
        if v in ("valid_tdk_dotted_abbrev", "valid_dotted_inflection"):
            t4d_valid.append(rec)
        else:
            t4d_invalid.append(rec)

    # Track 4a: acronym harmony cross-checked with Bilge
    t4a_verdicts = Counter()
    t4a_items = []
    t4a_disagree = []
    t4a_missing_uni = []
    h_vowels = {"B": ("a", "ı", "da", "ta", "dan", "tan", "ya", "a", "yı", "ı", "ın", "nın"),
                "O": ("o", "u", "da", "ta", "dan", "tan", "ya", "a", "yu", "u", "un", "nun"),
                "F": ("e", "i", "de", "te", "den", "ten", "ye", "e", "yi", "i", "in", "nin"),
                "U": ("ö", "ü", "de", "te", "den", "ten", "ye", "e", "yü", "ü", "ün", "nün")}
    for it in q["qwen_items"]:
        if it["track"] != "acronym_harmony":
            continue
        r = qw_map.get(it["id"])
        if not r:
            continue
        v = r.get("verdict", "missing")
        t4a_verdicts[v] += 1
        bp = bilge_by_key.get(("acronym_harmony", it["token"]), [])
        rec = {
            "token": it["token"],
            "fw2": it["context"]["fw2"],
            "in_uni": it["context"]["in_uni"],
            "current_override": it["context"]["current_override"],
            "observed_suffixes": it["context"]["observed_suffixes"],
            "verdict": v,
            "qwen_harmony": r.get("harmony"),
            "note": r.get("note"),
            "bilge_pairs": [{"cand": b["cand"], "foil": b["foil"], "delta": b["delta"]} for b in bp],
        }
        t4a_items.append(rec)
        if v == "valid_acronym" and not it["context"]["in_uni"]:
            t4a_missing_uni.append(rec)
        if v == "valid_acronym" and bp:
            # Check if Qwen harmony disagrees with Bilge-preferred suffix
            b0 = bp[0]
            best = b0["cand"] if b0["delta"] > 0 else b0["foil"]
            best_suf = best.split("'", 1)[1] if "'" in best else ""
            qh = r.get("harmony")
            if qh in h_vowels and best_suf and best_suf not in h_vowels[qh]:
                t4a_disagree.append({**rec, "bilge_preferred": best, "bilge_delta": b0["delta"]})

    # Track 5: missing proper nouns & acronyms
    t5_verdicts = Counter()
    t5_valid_proper = []
    t5_valid_acro = []
    t5_other = Counter()
    for it in q["qwen_items"]:
        if it["track"] != "missing_proper":
            continue
        r = qw_map.get(it["id"])
        if not r:
            continue
        v = r.get("verdict", "missing")
        t5_verdicts[v] += 1
        rec = {
            "token": it["token"],
            "fw2": it["context"]["fw2"],
            "is_upper": it["context"]["is_upper"],
            "observed_suffixes": it["context"]["observed_suffixes"],
            "verdict": v,
            "harmony": r.get("harmony"),
            "canonical": r.get("canonical"),
            "note": r.get("note"),
        }
        if v == "valid_proper_noun":
            t5_valid_proper.append(rec)
        elif v == "valid_acronym":
            t5_valid_acro.append(rec)
        else:
            t5_other[v] += 1

    # Dotted Bilge table
    dotted_bilge = [
        {"key": k, "cand": b["cand"], "foil": b["foil"], "delta": b["delta"]}
        for (kind, k), rows in sorted(bilge_by_key.items())
        if kind == "dotted_harmony"
        for b in rows
    ]

    findings = {
        "modal_spend": {
            "qwen4_h100_usd": qw["est_cost_usd"],
            "qwen4_wall_s": qw["wall_time_s"],
            "qwen4_adjudicated": qw["total_adjudicated"],
            "bilge_l4_usd": bg["meta"]["est_cost_usd"],
            "bilge_wall_s": bg["meta"]["wall_time_s"],
            "bilge_sentences": bg["meta"]["unique_sentences"],
            "step17a_total_usd": round(qw["est_cost_usd"] + bg["meta"]["est_cost_usd"], 4),
        },
        "track1": q["track1_apostrophe_lemmas"],
        "track2": {
            "summary": q["track2_lowercase_collisions"],
            "verdicts": dict(t2_verdicts),
            "confirmed_leaks_count": len(t2_leaks),
            "confirmed_leaks_with_hijack": sum(1 for x in t2_leaks if x["hijacks"]),
            "confirmed_leaks_in_tdk_lc": sum(1 for x in t2_leaks if x["in_tdk_exact_lc"]),
            "confirmed_leaks": t2_leaks,
            "valid_common_count": len(t2_common),
        },
        "track3": q["track3_diagnostic"],
        "track4": {
            "summary": q["track4_dotted_summary"],
            "dotted_verdicts": dict(t4d_verdicts),
            "dotted_valid": t4d_valid,
            "dotted_invalid_count": len(t4d_invalid),
            "dotted_bilge": dotted_bilge,
            "acro_verdicts": dict(t4a_verdicts),
            "acro_missing_uni": t4a_missing_uni,
            "acro_disagree_count": len(t4a_disagree),
            "acro_disagree_samples": sorted(t4a_disagree, key=lambda x: -x["fw2"])[:40],
        },
        "track5": {
            "verdicts": dict(t5_verdicts),
            "valid_proper_count": len(t5_valid_proper),
            "valid_acro_count": len(t5_valid_acro),
            "valid_proper_top": sorted(t5_valid_proper, key=lambda x: -x["fw2"])[:60],
            "valid_acro_top": sorted(t5_valid_acro, key=lambda x: -x["fw2"])[:40],
        },
    }

    out_path = ROOT / "raw_data" / "step17_findings.json"
    out_path.write_text(json.dumps(findings, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 80)
    print(f"STEP 17A FINDINGS SUMMARY -> {out_path}")
    print(f"Modal spend: Qwen4 H100 ${qw['est_cost_usd']:.4f} ({qw['wall_time_s']}s) + Bilge L4 ${bg['meta']['est_cost_usd']:.4f} ({bg['meta']['wall_time_s']}s) = ${findings['modal_spend']['step17a_total_usd']:.4f}")
    print(f"Track 2 verdicts: {dict(t2_verdicts)} | leaks={len(t2_leaks)} (hijacks={findings['track2']['confirmed_leaks_with_hijack']})")
    print("  Top 20 confirmed lowercase leaks:")
    for x in t2_leaks[:20]:
        print(f"    {x['lc']:14s} | {x['kind']:17s} | upper={x['upper_forms']} name={x['name_forms']} tdk_lc={x['in_tdk_exact_lc']} | hijack={x['hijacks'][:1]}")
    print(f"\nTrack 4d dotted verdicts: {dict(t4d_verdicts)} | valid={len(t4d_valid)} invalid={len(t4d_invalid)}")
    for x in t4d_valid[:25]:
        print(f"    {x['token']:12s} | {x['source']:22s} | {x['verdict']:24s} | H={x['harmony']} | note={x['note']}")
    print("\nTrack 4d Bilge dotted harmony:")
    for b in dotted_bilge:
        print(f"    {b['key']:6s}: {b['cand']:10s} vs {b['foil']:10s} -> delta={b['delta']:+.3f}")
    print(f"\nTrack 4a acronym verdicts: {dict(t4a_verdicts)} | missing_uni={len(t4a_missing_uni)} | qwen_vs_bilge_disagree={len(t4a_disagree)}")
    for x in t4a_disagree[:15]:
        print(f"    {x['token']:8s} fw2={x['fw2']:6d} cur_ov={str(x['current_override']):4s} Q_H={x['qwen_harmony']} vs Bilge={x['bilge_preferred']} ({x['bilge_delta']:+.2f}) | {x['note']}")
    print(f"\nTrack 5 verdicts: {dict(t5_verdicts)} | valid_proper={len(t5_valid_proper)} valid_acro={len(t5_valid_acro)}")
    print("  Top 20 missing valid proper nouns:")
    for x in findings["track5"]["valid_proper_top"][:20]:
        print(f"    {x['token']:18s} fw2={x['fw2']:6d} H={x['harmony']} | {x['note']}")
    print("  Top 15 missing valid acronyms:")
    for x in findings["track5"]["valid_acro_top"][:15]:
        print(f"    {x['token']:10s} fw2={x['fw2']:6d} H={x['harmony']} | {x['note']}")


if __name__ == "__main__":
    main()
