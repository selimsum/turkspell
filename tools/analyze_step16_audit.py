"""
tools/analyze_step16_audit.py
=============================
Step 16 Phase 16A — Step 4:
Combines raw_data/step16_suffix_queue.json, raw_data/step16_qwen4_morph.json,
and raw_data/step16_bilge_morph.json to classify Track A paradigm families and
Track B open-discovered suffix clusters into:
  - TIER 1: Approve for Phase 16B .aff rule
  - TIER 2: Review / Scoped lexical or narrow flag rule
  - REJECTED: Non-TDK / colloquial / archaic / typo / proper / noise

Saves raw_data/step16_findings.json.
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    queue = json.loads((ROOT / "raw_data/step16_suffix_queue.json").read_text(encoding="utf-8"))
    qwen = json.loads((ROOT / "raw_data/step16_qwen4_morph.json").read_text(encoding="utf-8"))
    bilge = json.loads((ROOT / "raw_data/step16_bilge_morph.json").read_text(encoding="utf-8"))

    q_map = {r["word"]: r for r in qwen["results"]}
    s_scores = bilge["sentence_scores"]

    # Map bilge deltas per family
    fam_deltas: dict[str, list[float]] = defaultdict(list)
    word_deltas: dict[str, float] = {}
    for bp in queue["bilge_pairs"]:
        cs = s_scores.get(bp["cand_sent"])
        fs = s_scores.get(bp["foil_sent"])
        if cs is None or fs is None:
            continue
        delta = round(cs - fs, 4)
        fam_deltas[bp["family"]].append(delta)
        word_deltas[bp["word"]] = delta

    # Group qwen items by family
    fam_items: dict[str, list[dict]] = defaultdict(list)
    for it in queue["qwen_items"]:
        fam_items[it["family"]].append(it)

    # Track A summaries + Track B cluster metadata
    tb_meta = {
        c["family"]: c
        for c in (queue["track_b_verb_clusters"] + queue["track_b_noun_clusters"])
    }
    ta_meta = queue["track_a_summary"]

    def eval_family(fam: str, is_track_a: bool) -> dict:
        items = fam_items.get(fam, [])
        cats = Counter()
        safe_cnt = 0
        valid_tdk_cnt = 0
        scored_cnt = 0
        sample_notes = []

        for it in items:
            qr = q_map.get(it["word"])
            if not qr:
                continue
            scored_cnt += 1
            cat = qr.get("category", "unknown")
            cats[cat] += 1
            if cat == "valid_tdk_morphology":
                valid_tdk_cnt += 1
            if qr.get("tdk_rule_safe") is True:
                safe_cnt += 1
            if len(sample_notes) < 5:
                sample_notes.append({
                    "word": it["word"],
                    "fw2": it["fw2"],
                    "cat": cat,
                    "safe": bool(qr.get("tdk_rule_safe")),
                    "delta": word_deltas.get(it["word"]),
                    "note": qr.get("note", ""),
                })

        q_valid_pct = round(valid_tdk_cnt / scored_cnt * 100, 1) if scored_cnt else 0.0
        q_safe_pct = round(safe_cnt / scored_cnt * 100, 1) if scored_cnt else 0.0
        deltas = fam_deltas.get(fam, [])
        b_med = round(statistics.median(deltas), 3) if deltas else None
        b_pos = round(sum(1 for d in deltas if d > 0) / len(deltas) * 100, 1) if deltas else None

        meta = ta_meta[fam] if is_track_a else tb_meta[fam]
        is_ctrl = bool(meta.get("is_ctrl", False))

        if q_valid_pct >= 80.0 and q_safe_pct >= 75.0 and (b_pos is not None and b_pos >= 70.0 and b_med is not None and b_med > 0):
            tier = "TIER_1"
        elif q_valid_pct >= 50.0 or cats.get("valid_lexical_not_rule", 0) >= max(3, int(scored_cnt * 0.4)):
            tier = "TIER_2"
        elif not is_track_a and b_pos is None and q_valid_pct >= 80.0 and q_safe_pct >= 75.0:
            tier = "TIER_2"  # unscored by Bilge, review manually
        else:
            tier = "REJECTED"

        return {
            "family": fam,
            "track": "A" if is_track_a else "B",
            "is_ctrl": is_ctrl,
            "suffix": None if is_track_a else meta["suffix"],
            "stem_type": meta["kind"] if is_track_a else meta["stem_type"],
            "distinct_stems": meta["distinct_stems"],
            "total_fw2": meta["total_fw2"],
            "qwen_scored": scored_cnt,
            "qwen_valid_tdk_pct": q_valid_pct,
            "qwen_rule_safe_pct": q_safe_pct,
            "bilge_n": len(deltas),
            "bilge_median_delta": b_med,
            "bilge_pos_rate": b_pos,
            "categories": dict(cats),
            "tier": tier,
            "samples": sample_notes,
        }

    track_a_results = [eval_family(fam, True) for fam in ta_meta]
    track_b_results = [eval_family(fam, False) for fam in tb_meta]
    track_b_results.sort(key=lambda r: (
        {"TIER_1": 0, "TIER_2": 1, "REJECTED": 2}[r["tier"]],
        -r["qwen_rule_safe_pct"],
        -r["total_fw2"],
    ))

    q_cost = qwen.get("est_cost_usd", 0.0)
    b_cost = bilge["meta"].get("est_cost_usd", 0.0)
    findings = {
        "modal_spend": {
            "qwen4_h100_usd": q_cost,
            "bilge_l4_usd": b_cost,
            "step16a_total_usd": round(q_cost + b_cost, 4),
            "qwen4_wall_s": qwen.get("wall_time_s"),
            "bilge_wall_s": bilge["meta"].get("wall_time_s"),
        },
        "track_a": track_a_results,
        "track_b_tier1": [r for r in track_b_results if r["tier"] == "TIER_1"],
        "track_b_tier2": [r for r in track_b_results if r["tier"] == "TIER_2"],
        "track_b_rejected_count": sum(1 for r in track_b_results if r["tier"] == "REJECTED"),
        "track_b_all": track_b_results,
    }
    out_path = ROOT / "raw_data/step16_findings.json"
    out_path.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"=== MODAL SPEND: Qwen4=${q_cost:.4f} ({qwen.get('wall_time_s')}s) + Bilge=${b_cost:.4f} ({bilge['meta'].get('wall_time_s')}s) = ${q_cost+b_cost:.4f} ===")
    print("\n=== TRACK A PARADIGM FAMILIES & CONTROLS ===")
    for r in track_a_results:
        tag = "[CTRL]" if r["is_ctrl"] else "[FAM ]"
        bstr = f"med={r['bilge_median_delta']:+.2f} pos={r['bilge_pos_rate']:.0f}%" if r["bilge_n"] else "n=0"
        print(f"  {tag} {r['tier']:8s} | {r['family']:20s} | st={r['distinct_stems']:3d} fw2={r['total_fw2']:6,d} | Q_tdk={r['qwen_valid_tdk_pct']:5.1f}% Q_safe={r['qwen_rule_safe_pct']:5.1f}% | B: {bstr}")

    print(f"\n=== TRACK B TIER 1 ({len(findings['track_b_tier1'])}) ===")
    for r in findings["track_b_tier1"]:
        print(f"  [T1] -{r['suffix']:16s} ({r['stem_type']:4s}) | st={r['distinct_stems']:3d} fw2={r['total_fw2']:6,d} | Q_tdk={r['qwen_valid_tdk_pct']:5.1f}% Q_safe={r['qwen_rule_safe_pct']:5.1f}% | B: med={r['bilge_median_delta']:+.2f} pos={r['bilge_pos_rate']:.0f}% | {[x['word'] for x in r['samples'][:4]]}")

    print(f"\n=== TRACK B TIER 2 TOP 35 (of {len(findings['track_b_tier2'])}) ===")
    for r in findings["track_b_tier2"][:35]:
        bstr = f"med={r['bilge_median_delta']:+.2f} pos={r['bilge_pos_rate']:.0f}%" if r["bilge_n"] else "n=0"
        print(f"  [T2] -{r['suffix']:16s} ({r['stem_type']:4s}) | st={r['distinct_stems']:3d} fw2={r['total_fw2']:6,d} | Q_tdk={r['qwen_valid_tdk_pct']:5.1f}% Q_safe={r['qwen_rule_safe_pct']:5.1f}% lex={r['categories'].get('valid_lexical_not_rule',0)} | B: {bstr} | {[x['word'] for x in r['samples'][:4]]}")

    print(f"\n[DONE] Saved {out_path} (Track B rejected: {findings['track_b_rejected_count']})")


if __name__ == "__main__":
    main()
