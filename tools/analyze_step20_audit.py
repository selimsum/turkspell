"""
tools/analyze_step20_audit.py
=============================
Step 20 Phase 20A — Step 5:
Synthesizes raw_data/step20_queue.json, step20_qwen4_audit.json,
step20_bilge_audit.json, and step20_cpu_sweep_results.json into:
  - raw_data/step20_findings.json
  - reports/step20_ranking_and_proper_audit_report.md

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/analyze_step20_audit.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
PRIOR_SPEND_USD = 9.07  # Cumulative Steps 0-19A


def _carrier(word: str) -> str:
    return f"Bu metinde {word.replace('_', ' ')} geçmektedir."


def _check_valid_targets(dict_path: str, targets: list[str]) -> set[str]:
    uniq = sorted({t.replace("_", " ") for t in targets if t})
    valid = set()
    for i in range(0, len(uniq), 3000):
        batch = uniq[i : i + 3000]
        words = list({tok for w in batch for tok in w.split() if tok})
        if not words:
            continue
        p = subprocess.run(
            ["hunspell", "-d", dict_path, "-l"],
            input="\n".join(words) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        rej = {line.strip() for line in p.stdout.splitlines() if line.strip()}
        for w in batch:
            if all(tok not in rej for tok in w.split()):
                valid.add(w.replace(" ", "_"))
    return valid


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step20_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((ROOT / "raw_data" / "step20_qwen4_audit.json").read_text(encoding="utf-8"))
    bilge_data = json.loads((ROOT / "raw_data" / "step20_bilge_audit.json").read_text(encoding="utf-8"))
    bilge = bilge_data["scores"]
    sweep = json.loads((ROOT / "raw_data" / "step20_cpu_sweep_results.json").read_text(encoding="utf-8"))

    def lp(w: str) -> float | None:
        return bilge.get(_carrier(w))

    all_targets = [
        (rec.get("canonical") or "").strip().replace(" ", "_")
        for rec in qwen["results"]
        if rec.get("verdict") in ("valid_typo_rep", "safe_apostrophe_rep")
    ]
    valid_targets = _check_valid_targets(str(ROOT / "dist" / "turkspell-universal" / "tr"), all_targets)

    verdict_counts: dict[str, Counter] = {}
    t1b_word_strict = []
    t1b_word_med = []
    t1b_missing_lex = []
    t1b_gen_safe = []
    t2a_strip_plain = []
    t2a_keep_dual = []
    t2a_valid_deriv = []
    t2b_tdk_add = []
    t2b_dd_only = []
    t2c_apos_safe = []

    for rec in qwen["results"]:
        it = qmap.get(rec.get("id", ""))
        if not it:
            continue
        tr = it["track"]
        v = rec.get("verdict", "unknown")
        verdict_counts.setdefault(tr, Counter())[v] += 1
        canon = (rec.get("canonical") or "").strip().replace(" ", "_")
        tok = it["token"]
        ctx = it["context"]
        note = rec.get("note", "")

        if tr == "fw2_typos":
            if v == "valid_typo_rep" and canon and canon != tok and canon in valid_targets:
                lb, lg = lp(tok), lp(canon)
                top5 = ctx.get("top5", [])
                top1 = top5[0].get("s", "") if top5 else ""
                lt1 = lp(top1) if top1 and top1.replace(" ", "_") != canon else None
                if lb is not None and lg is not None:
                    delta = round(lg - lb, 2)
                    beats_top1 = (lt1 is None) or (lg > lt1)
                    row = {
                        "probe": tok,
                        "target": canon,
                        "freq": ctx.get("freq", 0),
                        "prev_top1": top1,
                        "bilge_delta": delta,
                        "beats_top1": beats_top1,
                        "note": note,
                    }
                    if delta >= 2.0 and beats_top1:
                        t1b_word_strict.append(row)
                    if delta >= 1.0 and beats_top1:
                        t1b_word_med.append(row)
            elif v == "valid_word_missing_lexicon":
                t1b_missing_lex.append({"token": tok, "freq": ctx.get("freq", 0), "note": note})
        elif tr == "gen_stem_reps" and v == "safe_general_rep":
            gp = (ctx.get("target") or "").strip()
            deltas = []
            for ex in ctx.get("examples", []):
                if "->" in ex:
                    a, b = ex.split("->", 1)
                    la, lb_ = lp(a.strip()), lp(b.strip())
                    if la is not None and lb_ is not None:
                        deltas.append(round(lb_ - la, 2))
            if deltas and (sum(deltas) / len(deltas)) >= 1.5 and all(d > 0 for d in deltas):
                t1b_gen_safe.append({
                    "prefix": tok,
                    "target": gp,
                    "examples": ctx.get("examples", []),
                    "avg_bilge_delta": round(sum(deltas) / len(deltas), 2),
                    "note": note,
                })
        elif tr == "proper_flag_leaks":
            row = {"token": tok, "kind": ctx.get("kind"), "has_lower_stem": ctx.get("has_lower_stem"), "accepts_unapostrophed": ctx.get("accepts_unapostrophed", []), "note": note}
            if v == "strip_plain_flags_proper_only":
                t2a_strip_plain.append(row)
            elif v == "keep_homograph_dual":
                t2a_keep_dual.append(row)
            elif v == "valid_apostropheless_derivative":
                t2a_valid_deriv.append(row)
        elif tr == "tdk_proper_precision":
            row = {"token": tok, "kind": ctx.get("kind"), "freq": ctx.get("freq", 0), "only_univ": ctx.get("only_univ", []), "note": note}
            if v == "valid_tdk_derived_or_voicing_add":
                t2b_tdk_add.append(row)
            elif v == "dd_only_keep_rejected_tdk":
                t2b_dd_only.append(row)
        elif tr == "apostrophe_reps" and v == "safe_apostrophe_rep" and canon and canon != tok and canon in valid_targets:
            lb, lg = lp(tok), lp(canon)
            if lb is not None and lg is not None and (lg - lb) >= 1.0:
                t2c_apos_safe.append({
                    "probe": tok,
                    "target": canon,
                    "kind": ctx.get("kind"),
                    "freq": ctx.get("freq", 0),
                    "bilge_delta": round(lg - lb, 2),
                    "note": note,
                })

    t1b_word_strict.sort(key=lambda r: (-r["freq"], -r["bilge_delta"]))
    t1b_word_med.sort(key=lambda r: (-r["freq"], -r["bilge_delta"]))
    t1b_missing_lex.sort(key=lambda r: -r["freq"])
    t1b_gen_safe.sort(key=lambda r: -r["avg_bilge_delta"])
    t2c_apos_safe.sort(key=lambda r: (-r["freq"], -r["bilge_delta"]))

    q_cost = float(qwen["meta"]["est_cost_usd"])
    b_cost = float(bilge_data["meta"]["est_cost_usd"])
    s_cost = float(sweep["meta"]["est_cost_usd"])
    step20_cost = round(q_cost + b_cost + s_cost, 4)
    cum_cost = round(PRIOR_SPEND_USD + step20_cost, 2)
    rem_cost = round(30.0 - cum_cost, 2)

    findings = {
        "meta": {
            "qwen4": qwen["meta"],
            "bilge": bilge_data["meta"],
            "cpu_sweep": sweep["meta"],
            "step20a_cost_usd": step20_cost,
            "cumulative_cost_usd": cum_cost,
            "remaining_credits_usd": rem_cost,
        },
        "verdict_counts": {k: dict(v) for k, v in verdict_counts.items()},
        "rep_shadowing": q["rep_shadowing"],
        "t1b_word_strict": t1b_word_strict,
        "t1b_word_med": t1b_word_med,
        "t1b_missing_lex": t1b_missing_lex[:100],
        "t1b_gen_safe": t1b_gen_safe,
        "t2a_strip_plain": t2a_strip_plain,
        "t2a_keep_dual": t2a_keep_dual,
        "t2a_valid_deriv": t2a_valid_deriv,
        "t2b_tdk_add": t2b_tdk_add,
        "t2b_dd_only": t2b_dd_only,
        "t2c_apos_safe": t2c_apos_safe,
        "sweep_results": sweep["results"],
    }

    (ROOT / "raw_data" / "step20_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Render Markdown report
    base = next((r for r in sweep["results"] if r["name"] == "baseline"), None)
    base_t1 = base["overall"]["t1"] if base else 0.0

    lines = [
        "# Step 20 Phase 20A — `REP` Shadowing, Next-Tier FineWeb-2 `REP`s & Proper-Noun/Apostrophe Audit",
        "",
        "> **Status:** Review-only Phase 20A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, `tests/`, or `README.md`).",
        "> **Zero benchmark leakage:** Built exclusively from `fineweb2_full_vocab_freq.json.gz`, `step18_dev_suite.json`, `tdk_words.txt`, `dil_dernegi_words.txt`, `lexicons/`, and `dist/turkspell-*/tr.{aff,dic}`.",
        "",
        "## 1. Modal Runs & Spend",
        "| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |",
        "|---|---|---|---:|---:|",
        f"| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `{qwen['meta']['returned']}/{qwen['meta']['total_items']}` items (`retry_fail={qwen['meta']['retry_fail']}`) | `{qwen['meta']['wall_s']}s` | `\\${q_cost:.4f}` |",
        f"| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `{bilge_data['meta']['scored']}/{bilge_data['meta']['total_sentences']}` sents | `{bilge_data['meta']['wall_s']}s` | `\\${b_cost:.4f}` |",
        f"| Modal CPU Ablation Sweep | 2 vCPU × `{sweep['meta']['configs']}` cfgs | `10,645` dev + `338` reg | `{sweep['meta']['wall_s']}s` | `\\${s_cost:.4f}` |",
        f"| **Step 20A Total** | — | — | — | **`\\${step20_cost:.4f}`** |",
        "",
        f"**Cumulative Modal Spend (Steps 0–20A):** `\\${cum_cost:.2f} / \\$30.00` (~`\\${rem_cost:.2f}` remaining).",
        "",
        "## 2. Track 1A — `REP` Ordering / Shadowing Audit",
        f"- **Universal `tr.aff`:** `{q['rep_shadowing']['universal']['total_rep']:,}` total `REP`s; `{q['rep_shadowing']['universal']['anchored_after_first_general']:,}` anchored `^word$` rules sit after the first general rule; **`{q['rep_shadowing']['universal']['potentially_shadowed_anchored']:,}`** potentially shadowed.",
        f"- **TDK `tr.aff`:** `{q['rep_shadowing']['tdk']['total_rep']:,}` total `REP`s; **`{q['rep_shadowing']['tdk']['potentially_shadowed_anchored']:,}`** potentially shadowed.",
        "",
        "## 3. Modal CPU Ablation Sweep (10,645 Zero-Leakage Dev Pairs + 338 Regression)",
        "| Config | Top-1 (%) | Δ T1 | Top-3 (%) | Top-5 (%) | MRR | Reg Pass | +REPs |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in sweep["results"]:
        o = r["overall"]
        lines.append(
            f"| `{r['name']}` | **{o['t1']:.2f}%** | `{o['t1'] - base_t1:+.2f}` | {o['t3']:.2f}% | {o['t5']:.2f}% | {o['mrr']:.4f} | {r['reg_pass']}/{r['reg_total']} | {r['added_reps']} |"
        )

    lines.extend([
        "",
        "## 4. Qwen4 + Bilge Verified Finding Counts",
        f"- **Track 1B (`fw2_typos`):** `{len(t1b_word_strict):,}` strict (`Bilge Δ ≥ 2.0` & beats prev Top-1), `{len(t1b_word_med):,}` medium (`Δ ≥ 1.0`), `{len(t1b_missing_lex):,}` valid words missing lexicon.",
        f"- **Track 1B (`gen_stem_reps`):** `{len(t1b_gen_safe):,}` safe generalized stem-prefix `REP`s (`avg Bilge Δ ≥ 1.5`, all examples positive).",
        f"- **Track 2A (`proper_flag_leaks`):** **`{len(t2a_strip_plain)}`** proper nouns to strip plain case flags from, `{len(t2a_keep_dual)}` valid dual-flagged homographs, `{len(t2a_valid_deriv)}` valid apostrophe-less derivatives.",
        f"- **Track 2B (`tdk_proper_precision`):** `{len(t2b_tdk_add)}` TDK-valid derived/voicing additions, `{len(t2b_dd_only)}` DD-only (keep rejected in TDK).",
        f"- **Track 2C (`apostrophe_reps`):** **`{len(t2c_apos_safe)}`** safe missing/false-apostrophe `REP`s (`Bilge Δ ≥ 1.0`).",
        "",
        "### Sample Track 1B Strict Word `REP`s (Top 20 by freq)",
        "| Probe | Target | Freq | Prev Top-1 | Bilge Δ |",
        "|---|---|---:|---|---:|",
    ])
    for r in t1b_word_strict[:20]:
        lines.append(f"| `{r['probe']}` | `{r['target']}` | {r['freq']:,} | `{r['prev_top1']}` | {r['bilge_delta']:+.2f} |")

    lines.extend([
        "",
        "### Sample Track 1B Generalized Stem-Prefix `REP`s (Top 15)",
        "| Prefix | Target | Examples | Avg Bilge Δ |",
        "|---|---|---|---:|",
    ])
    for r in t1b_gen_safe[:15]:
        lines.append(f"| `{r['prefix']}` | `{r['target']}` | {', '.join(r['examples'][:3])} | {r['avg_bilge_delta']:+.2f} |")

    lines.extend([
        "",
        "### Track 2A Proper Nouns Flagged `strip_plain_flags_proper_only`",
        ", ".join(f"`{r['token']}`" for r in t2a_strip_plain) or "_None_",
        "",
        "### Track 2B `valid_tdk_derived_or_voicing_add`",
        "\n".join(f"- `{r['token']}` ({r['kind']}, freq={r['freq']}, only_univ={r['only_univ']}): {r['note']}" for r in t2b_tdk_add) or "_None_",
        "",
        "### Sample Track 2C Safe Apostrophe `REP`s (Top 20 by freq)",
        "| Probe | Target | Kind | Freq | Bilge Δ |",
        "|---|---|---|---:|---:|",
    ])
    for r in t2c_apos_safe[:20]:
        lines.append(f"| `{r['probe']}` | `{r['target']}` | `{r['kind']}` | {r['freq']:,} | {r['bilge_delta']:+.2f} |")

    out_md = ROOT / "reports" / "step20_ranking_and_proper_audit_report.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[+] Wrote {out_md} & raw_data/step20_findings.json")
    print(f"    Costs: qwen=${q_cost:.4f} bilge=${b_cost:.4f} sweep=${s_cost:.4f} total=${step20_cost:.4f} cum=${cum_cost:.2f}")
    print(f"    Counts: 1b_strict={len(t1b_word_strict)} 1b_med={len(t1b_word_med)} 1b_gen={len(t1b_gen_safe)} 2a_strip={len(t2a_strip_plain)} 2b_add={len(t2b_tdk_add)} 2c_apos={len(t2c_apos_safe)}")


if __name__ == "__main__":
    main()
