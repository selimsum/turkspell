#!/usr/bin/env python3
"""Step 6 Phase 6A: Morphological Attribution & Overgeneration Synthesis.

Joins raw_data/step6_fuzz_queue.json.gz with Bilge-9B-base scores
(raw_data/step6_bilge_fuzz_scores.json.gz), attributes every accepted form to
exact tr.dic stem(s) and tr.aff flag chain(s) via `hunspell -d tr -m`, and
writes:
  - raw_data/step6_overgen_findings.json
  - reports/step6_overgeneration_fuzzer_report.md

Review-only: does NOT modify tr.aff, tr.dic, lexicons/, build/, or tools/build.py.
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell
from utf8_flag_mapping import UTF8_TO_LONG

HUNSPELL_BIN = find_hunspell() or "hunspell"
DICT_BASE = str(ROOT_DIR / "tr")


def decode_flags(fl_str: str) -> list[str]:
    return [UTF8_TO_LONG.get(c, c) for c in fl_str if c]


def hunspell_morph_batch(words: list[str], chunk_size: int = 8000) -> dict[str, list[tuple[str, list[str]]]]:
    """Run `hunspell -d tr -m` in batch and return word -> list of (stem, [long_flags])."""
    uniq = sorted(set(words))
    analyses: dict[str, list[tuple[str, list[str]]]] = defaultdict(list)

    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", DICT_BASE, "-m"],
            input="\n".join(batch) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
        if p.returncode != 0:
            raise RuntimeError(f"hunspell -m failed: {p.stderr[:300]}")
        for raw_line in p.stdout.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) < 2:
                continue
            w, rest = parts[0], parts[1]
            stems = re.findall(r"\bst:(\S+)", rest)
            flags = [UTF8_TO_LONG.get(fl, fl) for fl in re.findall(r"\bfl:(\S+)", rest)]
            stem = stems[0] if stems else w
            entry = (stem, flags)
            if entry not in analyses[w]:
                analyses[w].append(entry)
    return dict(analyses)


def parse_dic_flags(dic_path: Path) -> dict[str, str]:
    stem_flags = {}
    for i, line in enumerate(dic_path.read_text(encoding="utf-8").splitlines()):
        if i == 0 and line.strip().isdigit():
            continue
        line = line.strip()
        if not line or " " in line:
            continue
        if "/" in line:
            h, fl = line.split("/", 1)
        else:
            h, fl = line, ""
        stem_flags[h] = fl
    return stem_flags


def main() -> None:
    t0 = time.time()
    print("[1/4] Loading queue, Bilge-9B scores, and tr.dic metadata...")
    with gzip.open(ROOT_DIR / "raw_data" / "step6_fuzz_queue.json.gz", "rt", encoding="utf-8") as f:
        q_data = json.load(f)
    with gzip.open(ROOT_DIR / "raw_data" / "step6_bilge_fuzz_scores.json.gz", "rt", encoding="utf-8") as f:
        b_data = json.load(f)

    items = q_data["items"]
    scores = b_data["scores"]
    rule_stats = {r["rule"]: r for r in q_data.get("rule_attestation_stats", [])}
    rule_sig_stats = {}
    for r in q_data.get("rule_attestation_stats", []):
        rule_sig_stats[f"{r['flag_long']}:{r['rule']}"] = r
    edge_stats = {}
    for e in q_data.get("edge_attestation_stats", []):
        edge_stats[f"{e['fl1']}->{e['fl2']}"] = e

    stem_dic_flags = parse_dic_flags(ROOT_DIR / "tr.dic")

    print("[2/4] Attributing forms to exact stems & flags via `hunspell -d tr -m`...")
    all_forms = [it["form"] for it in items]
    morph_map = hunspell_morph_batch(all_forms)
    attributed_count = sum(1 for f in set(all_forms) if f in morph_map)
    print(f"  Attributed {attributed_count:,}/{len(set(all_forms)):,} unique forms ({attributed_count/max(1,len(set(all_forms)))*100:.1f}%)")

    # Enrich every item with Bilge NLL deltas + hunspell -m attribution
    enriched: list[dict] = []
    for it in items:
        sf = scores.get(it["form"])
        sc = scores.get(it["control"])
        if not sf or not sc:
            continue
        d_sum = round(sf["tgt_nll_sum"] - sc["tgt_nll_sum"], 4)
        d_mean = round(sf["tgt_nll_mean"] - sc["tgt_nll_mean"], 4)
        s_mean_delta = round(sf["sent_nll_mean"] - sc["sent_nll_mean"], 4)

        morphs = morph_map.get(it["form"], [])
        if morphs:
            attr_stem, attr_flags = morphs[0]
        else:
            attr_stem = it["stem"] or "?"
            attr_flags = []

        rec = {
            **it,
            "form_tgt_mean": sf["tgt_nll_mean"],
            "form_tgt_sum": sf["tgt_nll_sum"],
            "ctrl_tgt_mean": sc["tgt_nll_mean"],
            "delta_sum_nll": d_sum,
            "delta_mean_nll": d_mean,
            "sent_delta_mean": s_mean_delta,
            "attr_stem": attr_stem,
            "attr_flags": attr_flags,
            "all_morphs": [{"stem": s, "flags": fl} for s, fl in morphs[:3]],
        }
        enriched.append(rec)

    # =========================================================================
    # SECTION 1: Worst Overgenerating SFX / PFX Flags & 2-Hop Edges (Stream A)
    # =========================================================================
    print("[3/4] Synthesizing diagnostic tables...")
    by_flag_path: dict[str, list[dict]] = defaultdict(list)
    by_rule_sig: dict[str, list[dict]] = defaultdict(list)
    for r in enriched:
        if r["stream"].startswith("A_"):
            by_flag_path[r["flag_path"]].append(r)
            by_rule_sig[r["rule_sig"]].append(r)

    worst_flag_paths = []
    for fp, lst in by_flag_path.items():
        if len(lst) < 5:
            continue
        est = edge_stats.get(fp)
        att_rate = est["att_rate"] if est else None
        if att_rate is not None and att_rate >= 0.05:
            continue
        mean_dm = sum(x["delta_mean_nll"] for x in lst) / len(lst)
        mean_ds = sum(x["delta_sum_nll"] for x in lst) / len(lst)
        pos_frac = sum(1 for x in lst if x["delta_mean_nll"] > 0) / len(lst)
        top_ex = sorted(lst, key=lambda x: -x["delta_mean_nll"])[:4]
        worst_flag_paths.append({
            "flag_path": fp,
            "n_items": len(lst),
            "n_stems": len({x["stem"] for x in lst}),
            "corpus_att_rate": att_rate,
            "corpus_att_counts": f"{est['attested']}/{est['total']}" if est else "-",
            "mean_delta_mean_nll": round(mean_dm, 3),
            "mean_delta_sum_nll": round(mean_ds, 3),
            "anomaly_frac": round(pos_frac, 3),
            "examples": [
                {"form": e["form"], "control": e["control"], "stem": e["stem"], "delta_mean": e["delta_mean_nll"]}
                for e in top_ex
            ],
        })
    worst_flag_paths.sort(key=lambda x: (-x["mean_delta_mean_nll"], -x["mean_delta_sum_nll"]))

    worst_1hop_rules = []
    for rsig, lst in by_rule_sig.items():
        if "->" in rsig and lst[0]["stream"] == "A_edge_2hop":
            continue
        if len(lst) < 5:
            continue
        rst = rule_sig_stats.get(rsig)
        att_rate = rst["att_rate"] if rst else None
        if att_rate is not None and att_rate >= 0.05:
            continue
        mean_dm = sum(x["delta_mean_nll"] for x in lst) / len(lst)
        mean_ds = sum(x["delta_sum_nll"] for x in lst) / len(lst)
        top_ex = sorted(lst, key=lambda x: -x["delta_mean_nll"])[:3]
        worst_1hop_rules.append({
            "rule_sig": rsig,
            "n_items": len(lst),
            "corpus_att_counts": f"{rst['attested']}/{rst['total']}" if rst else "-",
            "corpus_att_rate": att_rate,
            "mean_delta_mean_nll": round(mean_dm, 3),
            "mean_delta_sum_nll": round(mean_ds, 3),
            "examples": [
                {"form": e["form"], "control": e["control"], "stem": e["stem"], "delta_mean": e["delta_mean_nll"]}
                for e in top_ex
            ],
        })
    worst_1hop_rules.sort(key=lambda x: (-x["mean_delta_mean_nll"], -x["n_items"]))

    # =========================================================================
    # SECTION 2: Worst Overgenerating tr.dic Stems
    # =========================================================================
    stem_traps: dict[str, list[dict]] = defaultdict(list)
    for r in enriched:
        st = r["attr_stem"]
        if not st or st == "?":
            continue
        is_trap = (
            r["stream"].startswith("B_")
            or r["stream"].startswith("C_")
            or r["delta_mean_nll"] >= 1.5
        )
        if is_trap:
            stem_traps[st].append(r)

    worst_stems = []
    for st, lst in stem_traps.items():
        b_cnt = sum(1 for x in lst if x["stream"].startswith("B_"))
        c_cnt = sum(1 for x in lst if x["stream"].startswith("C_"))
        if len(lst) < 3 and c_cnt == 0:
            continue
        fl_raw = stem_dic_flags.get(st, "")
        fl_long = decode_flags(fl_raw)
        impact = sum(x["src_freq"] for x in lst if x["stream"].startswith("B_"))
        mean_dm = sum(x["delta_mean_nll"] for x in lst) / len(lst)
        top_traps = sorted(lst, key=lambda x: (-x["src_freq"], -x["delta_mean_nll"]))[:5]
        worst_stems.append({
            "stem": st,
            "len": len(st),
            "total_traps": len(lst),
            "stream_b_cnt": b_cnt,
            "stream_c_cnt": c_cnt,
            "b_freq_impact": impact,
            "mean_delta_mean_nll": round(mean_dm, 3),
            "dic_flags_count": len(fl_long),
            "dic_flags_sample": fl_long[:12],
            "top_traps": [
                {
                    "form": t["form"],
                    "control": t["control"],
                    "stream": t["stream"],
                    "src_freq": t["src_freq"],
                    "delta_mean": t["delta_mean_nll"],
                    "fl": "+".join(t["attr_flags"]),
                }
                for t in top_traps
            ],
        })
    worst_stems.sort(key=lambda x: (-x["stream_b_cnt"], -x["stream_c_cnt"], -x["mean_delta_mean_nll"]))

    # =========================================================================
    # SECTION 3: Top 100 High-Impact Edit-Distance-1 Real-Typo FN Traps
    # =========================================================================
    stream_b_recs = [r for r in enriched if r["stream"].startswith("B_")]
    stream_b_high = [r for r in stream_b_recs if r["delta_mean_nll"] > 0.5 and r["delta_sum_nll"] > 1.0]
    stream_b_high.sort(key=lambda x: (-x["src_freq"], -x["delta_mean_nll"]))

    # Breakdown by mutation type + flag
    b_type_counts = Counter(r["flag_path"] for r in stream_b_recs)
    b_flag_counts = Counter("+".join(r["attr_flags"]) or "(bare_stem)" for r in stream_b_recs)

    # =========================================================================
    # SECTION 4: Targeted Linguistic Stress Probe Leaks (Stream C)
    # =========================================================================
    stream_c_by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in enriched:
        if r["stream"].startswith("C_"):
            stream_c_by_cat[r["stream"]].append(r)

    stream_c_summary = {}
    for cat, lst in sorted(stream_c_by_cat.items(), key=lambda kv: -len(kv[1])):
        lst_sorted = sorted(lst, key=lambda x: (-x["delta_mean_nll"], -x["src_freq"]))
        mean_dm = sum(x["delta_mean_nll"] for x in lst) / len(lst)
        stream_c_summary[cat] = {
            "count": len(lst),
            "mean_delta_mean_nll": round(mean_dm, 3),
            "flagged_by_bilge_gt1": sum(1 for x in lst if x["delta_mean_nll"] >= 1.0),
            "top_examples": [
                {
                    "form": x["form"],
                    "control": x["control"],
                    "attr_stem": x["attr_stem"],
                    "attr_flags": "+".join(x["attr_flags"]),
                    "delta_mean": x["delta_mean_nll"],
                    "delta_sum": x["delta_sum_nll"],
                }
                for x in lst_sorted[:15]
            ],
        }

    # Global Bilge plausibility score distributions per stream
    stream_stats = {}
    for s_pref in ("A_", "B_", "C_"):
        sub = [r for r in enriched if r["stream"].startswith(s_pref)]
        if not sub:
            continue
        dms = sorted(x["delta_mean_nll"] for x in sub)
        n = len(dms)
        stream_stats[s_pref] = {
            "count": n,
            "mean_delta_mean_nll": round(sum(dms) / n, 3),
            "median_delta_mean_nll": dms[n // 2],
            "p90_delta_mean_nll": dms[int(n * 0.9)],
            "gt_1_count": sum(1 for v in dms if v >= 1.0),
            "gt_2_count": sum(1 for v in dms if v >= 2.0),
        }

    findings = {
        "meta": {
            "bilge_meta": b_data["meta"],
            "fuzz_counts": q_data["counts"],
            "attributed_unique_forms": attributed_count,
            "total_unique_forms": len(set(all_forms)),
            "stream_score_distributions": stream_stats,
        },
        "worst_flag_paths": worst_flag_paths[:80],
        "worst_1hop_rules": worst_1hop_rules[:80],
        "lowest_attestation_rules": [
            r for r in q_data.get("rule_attestation_stats", []) if r["total"] >= 10 and (r["att_rate"] or 0) < 0.02
        ][:60],
        "lowest_attestation_edges": [
            e for e in q_data.get("edge_attestation_stats", []) if e["total"] >= 10 and (e["att_rate"] or 0) < 0.02
        ][:60],
        "worst_stems": worst_stems[:100],
        "stream_b_summary": {
            "total": len(stream_b_recs),
            "high_anomaly_count": len(stream_b_high),
            "by_mutation_type": dict(b_type_counts.most_common()),
            "top_causing_flags": dict(b_flag_counts.most_common(30)),
            "top_100_traps": [
                {
                    "control": r["control"],
                    "src_freq": r["src_freq"],
                    "accepted_typo": r["form"],
                    "mtype": r["flag_path"],
                    "delta_mean_nll": r["delta_mean_nll"],
                    "delta_sum_nll": r["delta_sum_nll"],
                    "attr_stem": r["attr_stem"],
                    "attr_flags": "+".join(r["attr_flags"]),
                }
                for r in stream_b_high[:100]
            ],
        },
        "stream_c_summary": stream_c_summary,
    }

    out_json = ROOT_DIR / "raw_data" / "step6_overgen_findings.json"
    out_json.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # Build Markdown Diagnostic Report
    # =========================================================================
    md = [
        "# Turkspell Step 6 Phase 6A Report: Overgeneration Perplexity Fuzzer (`BILGEM-AI/Bilge-9B-base`)",
        "",
        "> **Status**: Phase 6A diagnostic audit complete (review-only; `tr.aff`, `tr.dic`, `lexicons/`, and `tools/build.py` NOT modified yet).",
        "",
        "## 1. Fuzzer & Bilge-9B-base Summary",
        f"- **Model / GPU**: `{b_data['meta']['model_id']}` on `{b_data['meta']['gpu']}` (`{b_data['meta']['unique_words']:,}` unique words scored in `{b_data['meta']['score_time_s']}s`)",
        f"- **Total Fuzzer Candidates (all verified accepted by `hunspell -d tr -l`)**: **{len(enriched):,}**",
        f"  - Stream A (SFX/PFX & 2-hop continuation rules across `751` flag paths): **{stream_stats.get('A_', {}).get('count', 0):,}** (`mean Δ NLL = {stream_stats.get('A_', {}).get('mean_delta_mean_nll', 0):+.3f}`, `p90 = {stream_stats.get('A_', {}).get('p90_delta_mean_nll', 0):+.3f}`)",
        f"  - Stream B (Edit-distance-1 real-typo FN traps from top 20k vocab): **{stream_stats.get('B_', {}).get('count', 0):,}** (of `22,550` raw traps; `mean Δ NLL = {stream_stats.get('B_', {}).get('mean_delta_mean_nll', 0):+.3f}`, `Δ >= 1.0`: `{stream_stats.get('B_', {}).get('gt_1_count', 0):,}`)",
        f"  - Stream C (Targeted linguistic stress probes): **{stream_stats.get('C_', {}).get('count', 0):,}** (`mean Δ NLL = {stream_stats.get('C_', {}).get('mean_delta_mean_nll', 0):+.3f}`, `Δ >= 1.0`: `{stream_stats.get('C_', {}).get('gt_1_count', 0):,}`)",
        f"- **`hunspell -d tr -m` Attribution Coverage**: `{attributed_count:,} / {len(set(all_forms)):,}` unique accepted forms (`{attributed_count/max(1,len(set(all_forms)))*100:.1f}%`)",
        "",
        "## 2. Worst Overgenerating `SFX` / `PFX` Flag Paths (<5% Corpus Attestation, Ranked by Bilge Δ)",
        "| Flag Path | Corpus Attest | Mean Δ Mean NLL | Mean Δ Sum NLL | Items | Concrete Examples (`form` vs `control`) |",
        "|---|---|---:|---:|---:|---|",
    ]
    for fp in worst_flag_paths[:30]:
        exs = ", ".join(f"`{e['form']}` (vs `{e['control']}`, `+{e['delta_mean']:.2f}`)" for e in fp["examples"][:2])
        md.append(
            f"| `{fp['flag_path']}` | `{fp['corpus_att_counts']}` | `{fp['mean_delta_mean_nll']:+.3f}` | `{fp['mean_delta_sum_nll']:+.3f}` | {fp['n_items']} | {exs} |"
        )

    md.extend([
        "",
        "## 3. Worst Overgenerating 1-Hop Rules (<5% Corpus Attestation, `n >= 5`)",
        "| Flag : Rule | Corpus Attest | Mean Δ Mean NLL | Mean Δ Sum NLL | Concrete Examples |",
        "|---|---|---:|---:|---|",
    ])
    for r1 in worst_1hop_rules[:25]:
        exs = ", ".join(f"`{e['form']}` (`{e['delta_mean']:+.2f}`)" for e in r1["examples"][:3])
        md.append(
            f"| `{r1['rule_sig']}` | `{r1['corpus_att_counts']}` | `{r1['mean_delta_mean_nll']:+.3f}` | `{r1['mean_delta_sum_nll']:+.3f}` | {exs} |"
        )

    md.extend([
        "",
        "## 4. Worst Overgenerating `tr.dic` Stems (Short / Function / Bogus / Wrong-Flag Stems)",
        "| Stem | Len | B Traps | C Leaks | Cum B Freq | Mean Δ | `.dic` Flags (Count) | Top Leaking Examples |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ])
    for ws in worst_stems[:40]:
        exs = ", ".join(f"`{t['form']}`←`{t['control']}` (`{t['fl']}`)" for t in ws["top_traps"][:3])
        md.append(
            f"| `{ws['stem']}` | {ws['len']} | {ws['stream_b_cnt']} | {ws['stream_c_cnt']} | {ws['b_freq_impact']:,} | `{ws['mean_delta_mean_nll']:+.2f}` | {ws['dic_flags_count']} | {exs} |"
        )

    md.extend([
        "",
        "## 5. Edit-Distance-1 Real-Typo FN Traps Breakdown & Top 40 High-Impact Traps",
        f"- **Mutation Breakdown (top 15k traps)**: `{dict(b_type_counts.most_common())}`",
        f"- **Top Attributable `.aff` Flag Causes**: `{dict(b_flag_counts.most_common(15))}`",
        "",
        "| Rank | Real Word | Corpus Freq | Accepted Typo (FN!) | Type | Bilge Δ Mean | Bilge Δ Sum | Attributed Stem & Flags |",
        "|---:|---|---:|---|---|---:|---:|---|",
    ])
    for idx, t in enumerate(findings["stream_b_summary"]["top_100_traps"][:40], 1):
        md.append(
            f"| {idx} | `{t['control']}` | {t['src_freq']:,} | `{t['accepted_typo']}` | `{t['mtype']}` | `{t['delta_mean_nll']:+.2f}` | `{t['delta_sum_nll']:+.2f}` | `{t['attr_stem']}` / `{t['attr_flags']}` |"
        )

    md.extend([
        "",
        "## 6. Targeted Linguistic Stress Probe Leaks (Stream C)",
        "| Probe Category | Leaked Count | Mean Δ Mean NLL | `Δ >= 1.0` | Top High-Penalty Leaks (Attributed Stem + Flags) |",
        "|---|---:|---:|---:|---|",
    ])
    for cat, cs in stream_c_summary.items():
        exs = ", ".join(
            f"`{e['form']}` (`{e['attr_stem']}`/`{e['attr_flags']}`, `{e['delta_mean']:+.2f}`)"
            for e in cs["top_examples"][:4]
        )
        md.append(f"| `{cat}` | {cs['count']:,} | `{cs['mean_delta_mean_nll']:+.2f}` | {cs['flagged_by_bilge_gt1']:,} | {exs} |")

    out_md = ROOT_DIR / "reports" / "step6_overgeneration_fuzzer_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[4/4] Saved {out_json} and {out_md} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
