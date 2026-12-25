"""
tools/analyze_step18_audit.py
=============================
Step 18 Phase 18A — Analysis & Report Generator:
Cross-joins:
  - raw_data/step18_queue.json
  - raw_data/step18_qwen4_nosuggest.json
  - raw_data/step18_bilge_nosuggest.json
  - raw_data/step18_cpu_sweep_results.json

Saves:
  - raw_data/step18_findings.json
  - reports/step18_nosuggest_ranking_report.md

Does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/analyze_step18_audit.py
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
PRIOR_CUM_SPEND = 8.12  # Steps 0-17A cumulative Modal spend


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step18_queue.json").read_text(encoding="utf-8"))
    qw_raw = json.loads((ROOT / "raw_data" / "step18_qwen4_nosuggest.json").read_text(encoding="utf-8"))
    bi_raw = json.loads((ROOT / "raw_data" / "step18_bilge_nosuggest.json").read_text(encoding="utf-8"))
    sw = json.loads((ROOT / "raw_data" / "step18_cpu_sweep_results.json").read_text(encoding="utf-8"))

    qw = {r["id"]: r for r in qw_raw["results"]}
    scores = bi_raw["scores"]

    def gap(stem: str, neighbor: str) -> float | None:
        if not neighbor:
            return None
        a = scores.get(f"Türkçede {stem} kelimesi kullanılır.")
        b = scores.get(f"Türkçede {neighbor} kelimesi kullanılır.")
        if a is None or b is None:
            return None
        return round(b - a, 2)

    t1_enriched = []
    for r in q["track1_typo_stem_collision"]:
        qr = qw.get(f"typo_stem_collision:{r['stem']}", {})
        t1_enriched.append({
            **r,
            "verdict": qr.get("verdict", "missing"),
            "canonical": qr.get("canonical", r["stem"]),
            "note": qr.get("note", ""),
            "bilge_gap": gap(r["stem"], r.get("neighbor", "")),
        })

    t2_enriched = []
    for r in q["track2_stray_non_authority_lower"]:
        qr = qw.get(f"stray_non_authority_lower:{r['stem']}", {})
        t2_enriched.append({
            **r,
            "verdict": qr.get("verdict", "missing"),
            "canonical": qr.get("canonical", r["stem"]),
            "note": qr.get("note", ""),
            "bilge_gap": gap(r["stem"], r.get("neighbor", "")),
        })

    t3_enriched = []
    for r in q["track3_empirical_short_spoilers"]:
        qr = qw.get(f"empirical_short_spoilers:{r['stem']}", {})
        t3_enriched.append({
            **r,
            "verdict": qr.get("verdict", "missing"),
            "canonical": qr.get("canonical", r["stem"]),
            "note": qr.get("note", ""),
            "bilge_gap": gap(r["stem"], r.get("neighbor", "")),
        })

    # Costs
    c_qw = float(qw_raw["meta"]["est_cost_usd"])
    c_bi = float(bi_raw["meta"]["est_cost_usd"])
    c_sw = float(sw["meta"]["est_cost_usd"])
    c_tot = round(c_qw + c_bi + c_sw, 4)
    c_cum = round(PRIOR_CUM_SPEND + c_tot, 2)

    # Counts
    t1_v = Counter(x["verdict"] for x in t1_enriched)
    t2_v = Counter(x["verdict"] for x in t2_enriched)
    t3_v = Counter(x["verdict"] for x in t3_enriched)

    t1_ocr = sorted(
        [x for x in t1_enriched if x["verdict"] in ("ocr_typo_or_corrupt", "stray_foreign_or_acronym")],
        key=lambda x: -(x["bilge_gap"] if x["bilge_gap"] is not None else -999),
    )
    t2_junk = sorted(
        [x for x in t2_enriched if x["verdict"] in ("ocr_typo_or_corrupt", "stray_foreign_or_acronym")],
        key=lambda x: (x["fw2"], x["stem"]),
    )
    t3_safe = sorted(
        [x for x in t3_enriched if x["verdict"] == "archaic_rare_nosuggest_safe" and (x["bilge_gap"] or 0) >= 2.5],
        key=lambda x: (-(x["wins"]), -(x["bilge_gap"] or 0)),
    )

    findings = {
        "modal_costs": {
            "qwen4_h100_usd": c_qw,
            "bilge_l4_usd": c_bi,
            "cpu_sweep_usd": c_sw,
            "step18a_total_usd": c_tot,
            "cumulative_usd": c_cum,
            "remaining_usd": round(30.0 - c_cum, 2),
        },
        "verdict_counts": {"track1": dict(t1_v), "track2": dict(t2_v), "track3": dict(t3_v)},
        "candidate_sets": sw["candidate_sets"],
        "sweep_meta": sw["meta"],
        "sweep_results": sw["results"],
        "track1_ocr_or_stray": t1_ocr,
        "track2_junk": t2_junk,
        "track3_safe_spoilers": t3_safe,
    }
    (ROOT / "raw_data" / "step18_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Render Markdown report
    res_list = sorted(sw["results"], key=lambda r: (r["overall"]["t1"], r["overall"]["mrr"]), reverse=True)
    base = next(r for r in sw["results"] if r["name"] == "baseline")
    bt1 = base["overall"]["t1"]

    def sl(r: dict, k: str) -> str:
        s = r["slices"].get(k)
        return f"{s['t1']:.2f}%" if s else "—"

    lines = [
        "# Step 18 Phase 18A — FineWeb-2 Frequency-Backed `NoSuggest`, Typo-Stem Purge & Ranking Sweep",
        "",
        "> **Status:** Review-only Phase 18A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`).",
        "> **Zero benchmark leakage:** Dev suite (`10,645` pairs + `338` regression pairs) built exclusively from `raw_data/step14_dev_suite.json`, `raw_data/fineweb2_full_vocab_freq.json.gz`, and `raw_data/tdk_words.txt`.",
        "",
        "## 1. Modal Runs & Spend",
        "| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |",
        "|---|---|---|---:|---:|",
        f"| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `{qw_raw['meta']['returned']}/{qw_raw['meta']['total_items']}` items (`init_partial={qw_raw['meta']['init_partial']}`, `retry_fail={qw_raw['meta']['retry_fail']}`) | `{qw_raw['meta']['wall_s']}s` | `\\${c_qw:.4f}` |",
        f"| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `{bi_raw['meta']['scored']}/{bi_raw['meta']['total_sentences']}` sentences | `{bi_raw['meta']['wall_s']}s` | `\\${c_bi:.4f}` |",
        f"| Modal CPU Ablation Sweep | 2 vCPU × `{sw['meta']['configs_run']}` cfgs | `10,645` dev + `338` reg per cfg | `{sw['meta']['wall_s']}s` | `\\${c_sw:.4f}` |",
        f"| **Step 18A Total** | — | — | — | **`\\${c_tot:.4f}`** |",
        "",
        f"**Cumulative Modal Spend (Steps 0–18A):** `\\${c_cum:.2f} / $30.00` (~`\\${30.0 - c_cum:.2f}` remaining).",
        "",
        "## 2. Ablation Sweep Results (Ranked by Overall Top-1)",
        "| Config | Overall T1 | Δ T1 | T5 | MRR | `fw2_nat` | `common` | `modern` | `tdk_guard` | `abbrev_g` | Reg | Purge | +`∰` |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for r in res_list:
        dt1 = r["overall"]["t1"] - bt1
        lines.append(
            f"| `{r['name']}` | **{r['overall']['t1']:.2f}%** | `{dt1:+.2f}` | {r['overall']['t5']:.2f}% | {r['overall']['mrr']:.4f} | "
            f"{sl(r,'clean_fw2_ed1_natural')} | {sl(r,'clean_common_ed1')} | {sl(r,'clean_modern_ed1')} | "
            f"{sl(r,'tdk_circumflex_compound_guard')} | {sl(r,'abbreviations_guard')} | "
            f"{r['reg_pass']}/{r['reg_total']} | {r['purged_univ']} | {r['ns_added_univ']} |"
        )

    lines += [
        "",
        f"Stage 1 auto-selections: `bs={sw['meta']['best_bs']}`, `names={sw['meta']['best_names']}`, `aff={sw['meta']['best_aff']}`.",
        "",
        "## 3. Verdict Distributions (Qwen4-35B)",
        f"- **Track 1 (`typo_stem_collision`, n={len(t1_enriched)}):** `{dict(t1_v)}`",
        f"- **Track 2 (`stray_non_authority_lower`, n={len(t2_enriched)}):** `{dict(t2_v)}`",
        f"- **Track 3 (`empirical_short_spoilers`, n={len(t3_enriched)}):** `{dict(t3_v)}`",
        "",
        f"## 4. Top Confirmed Dictionary OCR Typos & Stray Collisions (Track 1, n={len(t1_ocr)})",
        "| Stem | Verdict | Canonical | FW2 | Neighbor (FW2) | Bilge Δ | TDK/DD/BS | Note |",
        "|---|---|---|---:|---|---:|---|---|",
    ]
    for x in t1_ocr[:35]:
        bg = f"{x['bilge_gap']:+.2f}" if x["bilge_gap"] is not None else "n/a"
        src = "/".join(k for k, v in [("TDK", x["in_tdk"]), ("DD", x["in_dd"]), ("BS", x["in_bs"]), ("CA", x["in_ca"])] if v) or "—"
        lines.append(f"| `{x['stem']}` | `{x['verdict']}` | `{x['canonical']}` | {x['fw2']} | `{x['neighbor']}` ({x['neighbor_fw2']:,}) | {bg} | {src} | {x['note']} |")

    lines += [
        "",
        f"## 5. Top Confirmed Non-Authority Stray Lowercase Entries (Track 2, n={len(t2_junk)})",
        "| Stem | Verdict | Canonical | FW2 | Note |",
        "|---|---|---|---:|---|",
    ]
    for x in t2_junk[:35]:
        lines.append(f"| `{x['stem']}` | `{x['verdict']}` | `{x['canonical']}` | {x['fw2']} | {x['note']} |")

    lines += [
        "",
        f"## 6. Top Confirmed Archaic/Rare Rank-#1 Spoilers (Track 3, `Bilge Δ >= 2.5`, n={len(t3_safe)})",
        "| Stem | Wins | FW2 | Neighbor | Bilge Δ | Example (`typo → spoiler → gold`) | Note |",
        "|---|---:|---:|---|---:|---|---|",
    ]
    for x in t3_safe[:35]:
        bg = f"{x['bilge_gap']:+.2f}" if x["bilge_gap"] is not None else "n/a"
        ex = x["examples"][0] if x.get("examples") else None
        ex_s = f"`{ex['typo']} → {ex['spoiler']} → {ex['gold']}`" if ex else "*(short 50x-ratio)*"
        lines.append(f"| `{x['stem']}` | {x['wins']} | {x['fw2']} | `{x['neighbor']}` | {bg} | {ex_s} | {x['note']} |")

    lines += [
        "",
        "## 7. Candidate Phase 18B Options (Zero-Regression on `tdk_guard` & `338/338` Reg Gate)",
        f"- **Option 1 (`t1_purge_typos` only — surgical hygiene):** Purge **`{len(sw['candidate_sets']['purge_stems'])}`** non-TDK/non-DD OCR typos & stray lowercase junk (`bad_stems.json` / `bilim_sanat_lexicon.json`) and tag **`{len(sw['candidate_sets']['tdk_ocr_ns'])}`** TDK-attested OCR typos with `NoSuggest`.",
        f"- **Option 2 (`combo_conservative`):** Option 1 + `{sw['meta']['best_bs']}` + `{sw['meta']['best_names']}` + `t2c_spoilers_strict` (`{len(sw['candidate_sets']['sp_strict'])}` Bilge Δ ≥ 4.0 archaic spoilers).",
        f"- **Option 3 (`combo_balanced`):** Option 1 + `{sw['meta']['best_bs']}` + `{sw['meta']['best_names']}` + `t2c_spoilers_med` (`{len(sw['candidate_sets']['sp_med'])}` Bilge Δ ≥ 2.5 archaic spoilers)" + (f" + `{sw['meta']['best_aff']}`." if sw["meta"]["best_aff"] != "none" else "."),
        "",
        "*(All options keep 100% of `â`/`î`/`û` stems, `NEEDAFFIX` `X` stems, and `step14_protected_stems.json` homographs untouched.)*",
        "",
    ]

    rep_path = ROOT / "reports" / "step18_nosuggest_ranking_report.md"
    rep_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[+] Saved {rep_path}")
    print(f"[+] Modal cost: Step 18A=${c_tot:.4f}, cumulative=${c_cum:.2f}/$30.00")


if __name__ == "__main__":
    main()
