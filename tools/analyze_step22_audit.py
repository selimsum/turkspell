"""
tools/analyze_step22_audit.py
=============================
Step 22 Phase 22A — Step 4:
Synthesizes raw_data/step22_queue.json, step22_qwen4_audit.json, and
step22_bilge_audit.json into:
  - raw_data/step22_findings.json
  - reports/step22_entities_modern_circumflex_audit_report.md

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/analyze_step22_audit.py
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
PRIOR_SPEND_USD = 9.91  # Cumulative Steps 0-21A
VOICE_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}


def _carrier(word: str) -> str:
    return f"Bu metinde {word.replace('_', ' ')} geçmektedir."


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step22_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((ROOT / "raw_data" / "step22_qwen4_audit.json").read_text(encoding="utf-8"))
    bilge_data = json.loads((ROOT / "raw_data" / "step22_bilge_audit.json").read_text(encoding="utf-8"))
    bilge = bilge_data["scores"]

    def lp(w: str) -> float | None:
        return bilge.get(_carrier(w))

    verdict_counts: dict[str, Counter] = {}
    proper_adds = []
    acro_reps = []
    tdk_modern_adds = []
    univ_modern_adds = []
    dual_keep = []
    dual_illicit = []
    infl_homograph = []
    infl_illicit_tdk = []
    infl_illicit_both = []
    archaic_reps = []

    for rec in qwen["results"]:
        it = qmap.get(rec.get("id", ""))
        if not it:
            continue
        tr = it["track"]
        v = rec.get("verdict", "unknown")
        verdict_counts.setdefault(tr, Counter())[v] += 1
        tok = it["token"]
        canon = (rec.get("canonical") or tok).strip()
        ctx = it["context"]
        note = rec.get("note", "")

        if tr == "missing_proper_nouns" and v == "valid_proper_add":
            if canon == "İslâm":
                continue  # Strict hard guard
            # Empirically verify front vs back harmony via Bilge
            l_a, l_e = lp(f"{canon}'a"), lp(f"{canon}'e")
            l_da, l_de = lp(f"{canon}'da"), lp(f"{canon}'de")
            bilge_h = None
            if None not in (l_a, l_e, l_da, l_de):
                bilge_h = "front" if (l_e + l_de) > (l_a + l_da) else "back"
            proper_adds.append({
                "lemma": canon,
                "cap_freq": ctx.get("cap_freq", 0),
                "qwen_harmony": rec.get("harmony", ""),
                "bilge_harmony": bilge_h,
                "note": note,
            })
        elif tr == "titlecase_acronym_reps" and v == "safe_acronym_rep":
            lb, lg = lp(tok), lp(canon)
            delta = round(lg - lb, 2) if (lb is not None and lg is not None) else 0.0
            acro_reps.append({
                "probe": tok,
                "target": canon,
                "cap_freq": ctx.get("cap_freq", 0),
                "bilge_delta": delta,
                "note": note,
            })
        elif tr == "missing_modern_sci_words" and v in ("valid_tdk_add", "valid_universal_modern_add"):
            attrs = []
            if canon and canon[-1] in VOICE_MAP:
                vw = canon[:-1] + VOICE_MAP[canon[-1]]
                lv = max(x for x in (lp(f"{vw}ı"), lp(f"{vw}i")) if x is not None) if (lp(f"{vw}ı") is not None and lp(f"{vw}i") is not None) else None
                lu = max(x for x in (lp(f"{canon}ı"), lp(f"{canon}i")) if x is not None) if (lp(f"{canon}ı") is not None and lp(f"{canon}i") is not None) else None
                if lv is not None and lu is not None:
                    attrs.append("Voicing" if lv > lu + 1.0 else "NoVoicing")
            elif canon and canon.endswith("l"):
                la, le = lp(f"{canon}a"), lp(f"{canon}e")
                if la is not None and le is not None and le > la + 1.5:
                    attrs.append("InverseHarmony")
            row = {"lemma": canon, "freq": ctx.get("freq", 0), "attrs": attrs, "in_tdk_2026": ctx.get("in_tdk_2026", False), "note": note}
            if v == "valid_tdk_add":
                tdk_modern_adds.append(row)
            else:
                univ_modern_adds.append(row)
        elif tr == "tdk_dual_hatted_pairs":
            row = {"unhatted": tok, "hatted": ctx["hatted"], "verdict": v, "in_dd": ctx.get("unhatted_in_dd", False), "note": note}
            if v == "true_homograph_keep_both":
                dual_keep.append(row)
            elif v.startswith("illicit_unhatted"):
                lb, lg = lp(tok), lp(ctx["hatted"])
                row["bilge_delta"] = round(lg - lb, 2) if (lb is not None and lg is not None) else None
                dual_illicit.append(row)
        elif tr == "tdk_inflected_circumflex_leaks":
            row = {"unhatted": tok, "hatted": ctx["hatted"], "stem": ctx["hatted_stem"], "freq": ctx.get("freq", 0), "in_dd": ctx.get("in_dd", False), "note": note}
            if v == "valid_noun_inflection_homograph":
                infl_homograph.append(row)
            elif v == "illicit_unhatted_inflection_tdk_only":
                lb, lg = lp(tok), lp(ctx["hatted"])
                row["bilge_delta"] = round(lg - lb, 2) if (lb is not None and lg is not None) else None
                infl_illicit_tdk.append(row)
            elif v == "illicit_unhatted_inflection_both":
                lb, lg = lp(tok), lp(ctx["hatted"])
                row["bilge_delta"] = round(lg - lb, 2) if (lb is not None and lg is not None) else None
                infl_illicit_both.append(row)
        elif tr == "archaic_hat_typos" and v == "safe_archaic_hat_rep":
            lb, lg = lp(tok), lp(canon)
            delta = round(lg - lb, 2) if (lb is not None and lg is not None) else None
            archaic_reps.append({"probe": tok, "target": canon, "freq": ctx.get("freq", 0), "bilge_delta": delta, "note": note})

    proper_adds.sort(key=lambda r: -r["cap_freq"])
    acro_reps.sort(key=lambda r: -r["cap_freq"])
    tdk_modern_adds.sort(key=lambda r: -r["freq"])
    univ_modern_adds.sort(key=lambda r: -r["freq"])
    infl_illicit_tdk.sort(key=lambda r: -r["freq"])
    infl_illicit_both.sort(key=lambda r: -r["freq"])
    archaic_reps.sort(key=lambda r: -r["freq"])

    q_cost = float(qwen["meta"]["est_cost_usd"])
    b_cost = float(bilge_data["meta"]["est_cost_usd"])
    step22_cost = round(q_cost + b_cost, 4)
    cum_cost = round(PRIOR_SPEND_USD + step22_cost, 2)
    rem_cost = round(30.0 - cum_cost, 2)

    islam_entry = next((r for r in archaic_reps if r["probe"] == "İslâm"), None)

    findings = {
        "meta": {
            "qwen4": qwen["meta"],
            "bilge": bilge_data["meta"],
            "step22a_cost_usd": step22_cost,
            "cumulative_cost_usd": cum_cost,
            "remaining_credits_usd": rem_cost,
            "islam_mapped_to_unhatted": islam_entry,
        },
        "verdict_counts": {k: dict(v) for k, v in verdict_counts.items()},
        "proper_adds": proper_adds,
        "acro_reps": acro_reps,
        "tdk_modern_adds": tdk_modern_adds,
        "univ_modern_adds": univ_modern_adds,
        "dual_keep": dual_keep,
        "dual_illicit": dual_illicit,
        "infl_homograph": infl_homograph,
        "infl_illicit_tdk": infl_illicit_tdk,
        "infl_illicit_both": infl_illicit_both,
        "archaic_reps": archaic_reps,
    }
    (ROOT / "raw_data" / "step22_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Step 22 Phase 22A — Missing Entities, Modern/Scientific Vocab & TDK 2026 Circumflex Audit",
        "",
        "> **Status:** Review-only Phase 22A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, `tests/`, or `README.md`).",
        "> **Strict TDK 2026 rule enforced:** `İslâm` is **rejected/mapped to `İslam`** (`" + (str(islam_entry) if islam_entry else "not in archaic_reps") + "`).",
        "",
        "## 1. Modal Runs & Spend",
        "| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |",
        "|---|---|---|---:|---:|",
        f"| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `{qwen['meta']['returned']}/{qwen['meta']['total_items']}` items (`retry_fail={qwen['meta']['retry_fail']}`) | `{qwen['meta']['wall_s']}s` | `\\${q_cost:.4f}` |",
        f"| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `{bilge_data['meta']['scored']}/{bilge_data['meta']['total_sentences']}` sents | `{bilge_data['meta']['wall_s']}s` | `\\${b_cost:.4f}` |",
        f"| **Step 22A Total** | — | — | — | **`\\${step22_cost:.4f}`** |",
        "",
        f"**Cumulative Modal Spend (Steps 0–22A):** `\\${cum_cost:.2f} / \\$30.00` (~`\\${rem_cost:.2f}` remaining).",
        "",
        "## 2. Summary Counts Across All 6 Tracks",
        f"- **Track 1A (`missing_proper_nouns`):** **`{len(proper_adds)}`** Qwen4-verified proper nouns to add (hard-excluding `İslâm`).",
        f"- **Track 1A (`titlecase_acronym_reps`):** **`{len(acro_reps)}`** safe Title-case acronym `REP`s (`Tbmm -> TBMM`, `Kpss -> KPSS`, etc.).",
        f"- **Track 1B (`missing_modern_sci_words`):** **`{len(tdk_modern_adds)}`** TDK-valid additions + **`{len(univ_modern_adds)}`** Universal-only modern/scientific/medical additions.",
        f"- **Track 2A (`tdk_dual_hatted_pairs`):** `{len(dual_keep)}` true homographs kept; **`{len(dual_illicit)}`** illicit unhatted forms flagged.",
        f"- **Track 2B (`tdk_inflected_circumflex_leaks`):** `{len(infl_homograph)}` valid noun-inflection homographs kept; **`{len(infl_illicit_both)}`** illicit-both + **`{len(infl_illicit_tdk)}`** illicit-TDK-only.",
        f"- **Track 2C (`archaic_hat_typos`):** **`{len(archaic_reps)}`** archaic circumflex `REP`s (incl. `İslâm -> İslam`).",
        "",
        "### Top 25 Missing Proper Nouns (`valid_proper_add`)",
        ", ".join(f"`{r['lemma']}` ({r['cap_freq']:,}, {r['qwen_harmony']}/{r['bilge_harmony']})" for r in proper_adds[:25]) or "_None_",
        "",
        "### Top 25 Title-Case Acronym `REP`s (`safe_acronym_rep`)",
        ", ".join(f"`{r['probe']} → {r['target']}` ({r['cap_freq']:,}, Δ={r['bilge_delta']:+.2f})" for r in acro_reps[:25]) or "_None_",
        "",
        "### Top 25 TDK-Valid Missing Words (`valid_tdk_add`)",
        ", ".join(f"`{r['lemma']}` ({r['freq']:,}{', ' + '/'.join(r['attrs']) if r['attrs'] else ''})" for r in tdk_modern_adds[:25]) or "_None_",
        "",
        "### Top 25 Universal-Only Modern/Scientific Words (`valid_universal_modern_add`)",
        ", ".join(f"`{r['lemma']}` ({r['freq']:,}{', ' + '/'.join(r['attrs']) if r['attrs'] else ''})" for r in univ_modern_adds[:25]) or "_None_",
        "",
        "### Track 2A Illicit Dual-Hatted Pairs",
        ", ".join(f"`{r['unhatted']} → {r['hatted']}` ({r['verdict']}, Δ={r['bilge_delta']})" for r in dual_illicit) or "_None_",
        "",
        "### Top 25 Track 2B Illicit Inflected Circumflex Forms (Both / TDK-Only)",
        "**Both:** " + (", ".join(f"`{r['unhatted']} → {r['hatted']}` ({r['freq']:,})" for r in infl_illicit_both[:20]) or "_None_"),
        "",
        "**TDK-Only:** " + (", ".join(f"`{r['unhatted']} → {r['hatted']}` ({r['freq']:,})" for r in infl_illicit_tdk[:20]) or "_None_"),
        "",
        "### Top 20 Track 2C Archaic Non-TDK Circumflex `REP`s",
        ", ".join(f"`{r['probe']} → {r['target']}` ({r['freq']:,}, Δ={r['bilge_delta']})" for r in archaic_reps[:20]) or "_None_",
    ]
    out_md = ROOT / "reports" / "step22_entities_modern_circumflex_audit_report.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[+] Wrote {out_md} & raw_data/step22_findings.json")
    print(f"    Costs: qwen=${q_cost:.4f} bilge=${b_cost:.4f} total=${step22_cost:.4f} cum=${cum_cost:.2f}")
    print(f"    Counts: proper={len(proper_adds)} acro={len(acro_reps)} tdk_mod={len(tdk_modern_adds)} univ_mod={len(univ_modern_adds)} dual_illicit={len(dual_illicit)} infl_both={len(infl_illicit_both)} infl_tdk={len(infl_illicit_tdk)} archaic={len(archaic_reps)}")


if __name__ == "__main__":
    main()
