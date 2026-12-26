"""
tools/analyze_step19_audit.py
=============================
Step 19 Phase 19A — Step 4:
Cross-joins:
  - raw_data/step19_queue.json
  - raw_data/step19_qwen4_audit.json
  - raw_data/step19_bilge_audit.json

Verifies proposed Track 2B/2C REP rules against the 338 regression pairs in
raw_data/step14_dev_suite.json (fast local temp-dict check).

Does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Saves:
  - raw_data/step19_findings.json
  - reports/step19_circumflex_abbrev_audit_report.md

Usage:
  python tools/analyze_step19_audit.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
PRIOR_CUM_SPEND = 8.89  # Steps 0-18A cumulative Modal spend (incl. Step 18 1st parse retry)


def check_338_regressions(extra_reps: list[str], dict_prefix: str) -> tuple[int, int, list[dict]]:
    dev = json.loads((ROOT / "raw_data" / "step14_dev_suite.json").read_text(encoding="utf-8"))
    reg = dev["regression_pairs"]
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        aff_lines = (Path(dict_prefix + ".aff")).read_text(encoding="utf-8").splitlines()
        out_aff: list[str] = []
        inserted = False
        for l in aff_lines:
            if l.startswith("REP ") and not inserted:
                parts = l.split()
                if len(parts) == 2 and parts[1].isdigit():
                    out_aff.append(f"REP {int(parts[1]) + len(extra_reps)}")
                    out_aff.extend(extra_reps)
                    inserted = True
                    continue
            out_aff.append(l)
        if not inserted:
            out_aff.append(f"REP {len(extra_reps)}")
            out_aff.extend(extra_reps)
        (td_p / "tr.aff").write_text("\n".join(out_aff) + "\n", encoding="utf-8")
        shutil.copy(dict_prefix + ".dic", td_p / "tr.dic")

        words = [r["typo"] for r in reg]
        proc = subprocess.run(
            ["hunspell", "-d", str(td_p / "tr"), "-a"],
            input="\n".join(words) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        sugs: dict[str, list[str]] = {}
        idx = 0
        for raw in proc.stdout.splitlines():
            s = raw.strip()
            if not s:
                idx += 1
                continue
            if s.startswith("@"):
                continue
            cur = words[idx] if idx < len(words) else None
            if s.startswith("&"):
                parts = s.split(":", 1)
                if cur and cur not in sugs:
                    sugs[cur] = [x.strip() for x in parts[1].split(",") if x.strip()] if len(parts) > 1 else []
            elif s.startswith(("#", "?", "*", "+", "-")):
                if cur and cur not in sugs:
                    sugs[cur] = []
        passed = 0
        fails = []
        for r in reg:
            sl = sugs.get(r["typo"], [])
            tgt = r["target"]
            mr = r.get("max_rank", 1)
            rank = (sl.index(tgt) + 1) if tgt in sl else 0
            if 1 <= rank <= mr:
                passed += 1
            else:
                fails.append({"typo": r["typo"], "target": tgt, "max_rank": mr, "got": sl[:3]})
    return passed, len(reg), fails


def main() -> None:
    q = json.loads((ROOT / "raw_data" / "step19_queue.json").read_text(encoding="utf-8"))
    qw_raw = json.loads((ROOT / "raw_data" / "step19_qwen4_audit.json").read_text(encoding="utf-8"))
    bi_raw = json.loads((ROOT / "raw_data" / "step19_bilge_audit.json").read_text(encoding="utf-8"))

    qw = {r["id"]: r for r in qw_raw["results"]}
    scores = bi_raw["scores"]

    def gap_word(unhatted: str, hatted: str) -> float | None:
        a = scores.get(f"Metinde geçen {unhatted} kelimesi doğrudur.")
        b = scores.get(f"Metinde geçen {hatted} kelimesi doğrudur.")
        return round(b - a, 2) if (a is not None and b is not None) else None

    def gap_abbr(target: str, top1: str) -> float | None:
        if not top1:
            return None
        a = scores.get(f"Resmî metinde {top1} kısaltması yer alır.")
        b = scores.get(f"Resmî metinde {target} kısaltması yer alır.")
        return round(b - a, 2) if (a is not None and b is not None) else None

    # Track 1B enriched
    t1b = []
    for x in q["track1b_leaked_unhatted"]:
        qr = qw.get(f"1b:{x['unhatted']}", {})
        t1b.append({
            **x,
            "verdict": qr.get("verdict", "missing"),
            "canonical": qr.get("canonical", x["hatted"]),
            "note": qr.get("note", ""),
            "bilge_gap": gap_word(x["unhatted"], x["hatted"]),
        })
    t1b_counts = Counter(x["verdict"] for x in t1b)
    t1b_homographs = [x for x in t1b if x["verdict"] == "valid_noun_inflection_homograph"]
    t1b_illicit_tdk = [x for x in t1b if x["verdict"] == "illicit_unhatted_leak_tdk_only"]
    t1b_illicit_both = [x for x in t1b if x["verdict"] == "illicit_unhatted_leak_both"]

    # Track 1C enriched
    t1c = []
    for x in q["track1c_circumflex_rep_gaps"]:
        t1c.append({
            **x,
            "bilge_gap": gap_word(x["unhatted"], x["hatted"]),
        })

    # Track 2A enriched
    t2a = []
    for x in q["track2a_missing_tdk_abbrevs"]:
        qr = qw.get(f"2a:{x['abbrev']}", {})
        t2a.append({
            **x,
            "verdict": qr.get("verdict", "missing"),
            "canonical": qr.get("canonical", x["abbrev"]),
            "note": qr.get("note", ""),
        })

    # Track 2B enriched
    t2b = []
    for x in q["track2b_dotted_rep_gaps"]:
        qr = qw.get(f"2b:{x['probe']}>{x['target']}", {})
        t2b.append({
            **x,
            "verdict": qr.get("verdict", "missing"),
            "note": qr.get("note", ""),
            "bilge_gap": gap_abbr(x["target"], x["top1"]),
        })
    t2b_counts = Counter(x["verdict"] for x in t2b)
    t2b_safe = [x for x in t2b if x["verdict"] == "safe_abbrev_rep"]
    t2b_unsafe = [x for x in t2b if x["verdict"] != "safe_abbrev_rep"]

    # Track 2B ALL-CAPS leaks
    t2b_allcaps = q["track2b_allcaps_leaks"]

    # Track 2C multi-dot acronyms
    t2c = q["track2c_multidot_acronym_rep_gaps"]

    # Proposed REP rules for quick 338-pair regression verification
    prop_t1c_reps = [f"REP ^{x['unhatted']}$ {x['hatted']}" for x in t1c]
    prop_t2b_reps = [f"REP ^{x['probe']}$ {x['target']}" for x in t2b_safe]
    prop_t2c_reps = [f"REP ^{x['probe']}$ {x['target']}" for x in t2c]
    all_prop_reps = list(dict.fromkeys(prop_t1c_reps + prop_t2b_reps + prop_t2c_reps))

    reg_pass, reg_total, reg_fails = check_338_regressions(
        list(dict.fromkeys(prop_t2b_reps + prop_t2c_reps)),
        str(ROOT / "dist" / "turkspell-universal" / "tr"),
    )
    reg_pass_tdk, reg_total_tdk, reg_fails_tdk = check_338_regressions(
        all_prop_reps,
        str(ROOT / "dist" / "turkspell-tdk" / "tr"),
    )

    c_qw = float(qw_raw["meta"]["est_cost_usd"])
    c_bi = float(bi_raw["meta"]["est_cost_usd"])
    c_tot = round(c_qw + c_bi, 4)
    c_cum = round(PRIOR_CUM_SPEND + c_tot, 2)

    findings = {
        "modal_costs": {
            "qwen4_h100_usd": c_qw,
            "bilge_l4_usd": c_bi,
            "step19a_total_usd": c_tot,
            "cumulative_usd": c_cum,
            "remaining_usd": round(30.0 - c_cum, 2),
        },
        "meta": q["meta"],
        "t1b_counts": dict(t1b_counts),
        "t1b_homographs": t1b_homographs,
        "t1b_illicit_tdk": t1b_illicit_tdk,
        "t1b_illicit_both": t1b_illicit_both,
        "t1c_rep_gaps": t1c,
        "t2a_missing": t2a,
        "t2b_counts": dict(t2b_counts),
        "t2b_safe": t2b_safe,
        "t2b_unsafe": t2b_unsafe,
        "t2b_allcaps_leaks": t2b_allcaps,
        "t2c_multidot_reps": t2c,
        "regression_check": {
            "universal_t2_only": {"pass": reg_pass, "total": reg_total, "fails": reg_fails},
            "tdk_t1_and_t2": {"pass": reg_pass_tdk, "total": reg_total_tdk, "fails": reg_fails_tdk},
        },
        "proposed_rep_counts": {
            "t1c_circumflex": len(prop_t1c_reps),
            "t2b_dotted_safe": len(prop_t2b_reps),
            "t2c_multidot_acronyms": len(prop_t2c_reps),
        },
    }
    (ROOT / "raw_data" / "step19_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Render Markdown report
    lines = [
        "# Step 19 Phase 19A — TDK Circumflex/Nispet (`â`/`î`/`û`) & Dotted/Multi-Dot Abbreviation Audit",
        "",
        "> **Status:** Review-only Phase 19A complete (zero changes applied to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`).",
        "> **Zero benchmark leakage:** Built exclusively from `raw_data/tdk_words.txt`, `raw_data/tdk_dizin_2026.json`, `raw_data/tdk_kisaltmalar_2026.json`, `raw_data/dil_dernegi_words.txt`, and `raw_data/fineweb2_full_vocab_freq.json.gz`.",
        "",
        "## 1. Modal Runs & Spend",
        "| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |",
        "|---|---|---|---:|---:|",
        f"| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `{qw_raw['meta']['returned']}/{qw_raw['meta']['total_items']}` items (`init_partial={qw_raw['meta']['init_partial']}`, `retry_fail={qw_raw['meta']['retry_fail']}`) | `{qw_raw['meta']['wall_s']}s` | `\\${c_qw:.4f}` |",
        f"| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `{bi_raw['meta']['scored']}/{bi_raw['meta']['total_sentences']}` sentences | `{bi_raw['meta']['wall_s']}s` | `\\${c_bi:.4f}` |",
        f"| **Step 19A Total** | — | — | — | **`\\${c_tot:.4f}`** |",
        "",
        f"**Cumulative Modal Spend (Steps 0–19A):** `\\${c_cum:.2f} / $30.00` (~`\\${30.0 - c_cum:.2f}` remaining).",
        "",
        "## 2. Executive Summary & 338-Pair Regression Gate",
        f"- **Track 1A (`missing_hatted_tdk`):** **`{q['meta']['t1a_missing_hatted']}`** of `{q['meta']['tdk_hatted_scanned']}` hatted TDK lemmas missing (all 805 accepted in lowercase or Title-case!).",
        f"- **Track 1B (`leaked_unhatted_tdk`, n={len(t1b)}):** `{dict(t1b_counts)}`",
        f"- **Track 1C (`circumflex_rep_gaps`):** **`{len(t1c)}`** unhatted TDK twins/inflections where hatted gold ≠ Top-1.",
        f"- **Track 2A (`missing_tdk_abbrevs`):** **`{len(t2a)}`** of `1,043` official TDK abbreviations missing.",
        f"- **Track 2B (`dotted_rep_gaps`, n={len(t2b)}):** **`{len(t2b_safe)}`** safe `REP` rules vs. `{len(t2b_unsafe)}` unsafe/uncertain excluded (`{dict(t2b_counts)}`).",
        f"- **Track 2B (`allcaps_leaks`):** **`{len(t2b_allcaps)}`** lowercase TDK dotted abbreviations accepting illegal ALL-CAPS forms (missing `FORBIDDENWORD`).",
        f"- **Track 2C (`multidot_acronym_rep_gaps`):** **`{len(t2c)}`** deterministic `X.Y.Z. → XYZ` `REP` gaps.",
        f"- **338-pair regression check (temp dict):** Universal (T2B+T2C REPs) = **`{reg_pass}/{reg_total}`** | TDK (T1C+T2B+T2C REPs) = **`{reg_pass_tdk}/{reg_total_tdk}`**.",
        "",
        f"## 3. Track 1B — Illicit Unhatted Leaks in BOTH TDK & DD (`n={len(t1b_illicit_both)}`)",
        "| Unhatted | Hatted Gold | Kind | FW2 | Bilge Δ | `hunspell -m` Cause (TDK) | Note |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for x in t1b_illicit_both[:40]:
        bg = f"{x['bilge_gap']:+.2f}" if x["bilge_gap"] is not None else "n/a"
        mc = "; ".join(x["morph_tdk"][:2])[:60]
        lines.append(f"| `{x['unhatted']}` | `{x['hatted']}` | {x['kind']} | {x['fw2']} | {bg} | `{mc}` | {x['note']} |")

    lines += [
        "",
        f"## 4. Track 1B — Illicit Unhatted Leaks in TDK Only (`n={len(t1b_illicit_tdk)}`)",
        "| Unhatted | Hatted Gold | Kind | in_DD | FW2 | Bilge Δ | `hunspell -m` Cause | Note |",
        "|---|---|---|---|---:|---:|---|---|",
    ]
    for x in t1b_illicit_tdk[:40]:
        bg = f"{x['bilge_gap']:+.2f}" if x["bilge_gap"] is not None else "n/a"
        mc = "; ".join(x["morph_tdk"][:2])[:60]
        lines.append(f"| `{x['unhatted']}` | `{x['hatted']}` | {x['kind']} | {x['in_dd']} | {x['fw2']} | {bg} | `{mc}` | {x['note']} |")

    lines += [
        "",
        f"## 5. Track 1B — Preserved Valid Noun-Inflection Homographs (`n={len(t1b_homographs)}`)",
        "Sample: " + ", ".join(f"`{x['unhatted']}` (`{x['hatted']}`)" for x in t1b_homographs[:30]),
        "",
        f"## 6. Track 1C — Missing Circumflex `REP` Rules on TDK (`n={len(t1c)}`)",
        "| Unhatted | Hatted Gold | FW2 | Current Top-1 | Gold Rank | Bilge Δ |",
        "|---|---|---:|---|---:|---:|",
    ]
    for x in t1c[:35]:
        bg = f"{x['bilge_gap']:+.2f}" if x["bilge_gap"] is not None else "n/a"
        lines.append(f"| `{x['unhatted']}` | `{x['hatted']}` | {x['fw2']} | `{x['top1']}` | {x['gold_rank']} | {bg} |")

    lines += [
        "",
        f"## 7. Track 2A — Missing Official TDK Abbreviations (`n={len(t2a)}`)",
    ]
    for x in t2a:
        lines.append(f"- `{x['abbrev']}` (`{x['anlam']}`) — miss_univ={x['miss_univ']}, miss_tdk={x['miss_tdk']}, verdict=`{x['verdict']}`")

    lines += [
        "",
        f"## 8. Track 2B — Missing `FORBIDDENWORD` on ALL-CAPS Forms of Lowercase Dotted TDK Abbrevs (`n={len(t2b_allcaps)}`)",
        ", ".join(f"`{x['allcaps']}→{x['target']}`" for x in t2b_allcaps[:60]),
        "",
        f"## 9. Track 2B — Safe Dotted-Abbreviation `REP` Rules (`n={len(t2b_safe)}`)",
        "| Probe | Target | Kind | Current Top-1 | Gold Rank | Bilge Δ | Note |",
        "|---|---|---|---|---:|---:|---|",
    ]
    for x in t2b_safe[:45]:
        bg = f"{x['bilge_gap']:+.2f}" if x["bilge_gap"] is not None else "n/a"
        lines.append(f"| `{x['probe']}` | `{x['target']}` | {x['kind']} | `{x['top1']}` | {x['gold_rank']} | {bg} | {x['note']} |")

    lines += [
        "",
        f"## 10. Track 2B — Excluded Unsafe/Uncertain Collisions (`n={len(t2b_unsafe)}`)",
        ", ".join(f"`{x['probe']}→{x['target']}` (`{x['verdict']}`)" for x in t2b_unsafe[:40]),
        "",
        f"## 11. Track 2C — Deterministic Multi-Dot Acronym `REP` Rules (`X.Y.Z. → XYZ`, `n={len(t2c)}`)",
        "| Dotted Probe | Acronym | in_TDK | FW2 | Current Top-1 | Gold Rank |",
        "|---|---|---|---:|---|---:|",
    ]
    for x in t2c[:35]:
        lines.append(f"| `{x['probe']}` | `{x['target']}` | {x['in_tdk_abbrevs']} | {x['fw2']:,} | `{x['top1']}` | {x['gold_rank']} |")

    lines += [
        "",
        "## 12. Candidate Phase 19B Options",
        f"- **Option 1 (Combined Track 1 + Track 2 — Recommended):** Add `{len(prop_t1c_reps)}` circumflex `REP`s (TDK-guarded or universal where non-DD), `{len(prop_t2b_reps)}` safe dotted-abbrev `REP`s, `{len(prop_t2c_reps)}` multi-dot acronym `REP`s, extend `FORBIDDENWORD` (`FB`) to the `{len(t2b_allcaps)}` illegal ALL-CAPS lowercase dotted forms, and purge confirmed illicit unhatted derivatives (`{len(t1b_illicit_both)}` both / `{len(t1b_illicit_tdk)}` TDK-only — **leaving all `{len(t1b_homographs)}` valid noun-inflection homographs untouched**).",
        f"- **Option 2 (Track 2 only — Zero `.dic` risk, pure `REP` + `FORBIDDENWORD`):** Add `{len(prop_t2b_reps)}` dotted-abbrev `REP`s + `{len(prop_t2c_reps)}` multi-dot acronym `REP`s + `{len(t2b_allcaps)}` `FORBIDDENWORD` ALL-CAPS forms (`338/338` check: `{reg_pass}/{reg_total}`).",
        f"- **Option 3 (Track 1 only — TDK circumflex/nispet hardening):** Purge illicit unhatted derivatives + add `{len(prop_t1c_reps)}` circumflex `REP`s.",
        "",
    ]
    rep = ROOT / "reports" / "step19_circumflex_abbrev_audit_report.md"
    rep.write_text("\n".join(lines), encoding="utf-8")
    print(f"[+] Saved {rep}")
    print(f"[+] Regression checks: univ_t2={reg_pass}/{reg_total} (fails={len(reg_fails)}), tdk_t1t2={reg_pass_tdk}/{reg_total_tdk} (fails={len(reg_fails_tdk)})")
    print(f"[+] Modal cost: Step 19A=${c_tot:.4f}, cumulative=${c_cum:.2f}/$30.00")


if __name__ == "__main__":
    main()
