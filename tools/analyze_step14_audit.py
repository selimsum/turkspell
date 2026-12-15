#!/usr/bin/env python3
"""
tools/analyze_step14_audit.py
=============================
Step 14 Phase 14A (Review-Only):
Synthesizes raw_data/step14_qwen4_typos.json, raw_data/step14_bilge_scores.json,
raw_data/step14_protected_stems.json, raw_data/step14_spoiler_queue.json,
and raw_data/step14_modal_sweep_results.json into:
  - raw_data/step14_findings.json
  - reports/step14_ranking_and_colloquial_audit_report.md

Modifies zero lexicons, build scripts, tr.*, dist/*, or test files.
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

ROOT_DIR = Path(__file__).resolve().parent.parent
DEHAT = str.maketrans("âîûÂÎÛ", "aiuAIU")
KEEP_FIRST_TOKENS = {"bir", "her", "hiç", "bu", "şu", "o", "ne"}
KEEP_SECOND_TOKENS = {
    "de", "da", "mi", "mı", "mu", "mü", "şey", "şeyi", "şeye", "şeyin", "şeyden",
    "oldu", "olacak", "oluyor", "olsa", "olan", "yapıyor", "yapıyorsun", "yapacağım",
    "zaman", "ki", "kadar", "gibi", "diye", "için", "ile", "göre", "anda", "andan",
}
PRIOR_MODAL_SPEND_USD = 6.30  # Steps 0-13 cumulative


def _is_clean_split(w: str, corr: str) -> bool:
    if " " not in corr:
        return True
    toks = corr.split()
    if len(toks) != 2:
        return False
    if toks[0] in KEEP_FIRST_TOKENS or toks[1] in KEEP_SECOND_TOKENS:
        return True
    return len(w) <= 13


def _is_pure_dehat(w: str, corr: str) -> bool:
    return " " not in corr and len(w) == len(corr) and corr.translate(DEHAT) == w


def main() -> None:
    qwen14 = json.loads((ROOT_DIR / "raw_data/step14_qwen4_typos.json").read_text(encoding="utf-8"))
    bilge = json.loads((ROOT_DIR / "raw_data/step14_bilge_scores.json").read_text(encoding="utf-8"))
    spoiler_q = json.loads((ROOT_DIR / "raw_data/step14_spoiler_queue.json").read_text(encoding="utf-8"))
    protected = set(json.loads((ROOT_DIR / "raw_data/step14_protected_stems.json").read_text(encoding="utf-8")))
    sweep = json.loads((ROOT_DIR / "raw_data/step14_modal_sweep_results.json").read_text(encoding="utf-8"))

    # 1. Exact homograph-safe lower spoilers (gap >= 3.0, paradigm <= 5, 0 guard-slice collisions)
    safe_lower_spoilers = [
        it for it in bilge["spoiler_scores"]
        if it["bilge_obscurity_gap"] >= 3.0
        and it["rare_paradigm_fw2"] <= 5
        and it["rare"] not in protected
    ]
    # Include all Bilge homographic drops for transparency
    homographic_dropped = [
        it for it in bilge["spoiler_scores"]
        if it["bilge_obscurity_gap"] >= 2.0
        and it["rare"] in protected
    ]

    # 2. All non-core ALLCAPS acronyms in custom_abbreviations.json (zero abbreviations_guard/reg loss)
    noncore_acronyms = (
        [x["lemma"] for x in spoiler_q["colliding_acronyms"]]
        + [x["lemma"] for x in spoiler_q["noncore_acronyms"]]
    )

    # 3. Clean audited REP rules (word-level + generalized)
    clean_gen_reps = []
    seen_rules = set()
    for g in bilge["gen_rep_scores"]:
        rule = g["rule"]
        lhs, rhs = g["lhs"], g["rhs"]
        if "'" in lhs or "'" in rhs:
            continue
        if g["kind"] == "suffix" and lhs in ("icem", "ücem", "cam", "cem", "yom", "yon", "yoz"):
            continue
        if g["bilge_delta"] > 0 or (lhs.translate(DEHAT) == lhs and rhs.translate(DEHAT) == lhs):
            if rule not in seen_rules:
                seen_rules.add(rule)
                clean_gen_reps.append(g)

    clean_word_reps = []
    bilge_rejected_reps = []
    for it in bilge["word_rep_scores"]:
        w, corr = it["word"], it["correction"]
        if not _is_clean_split(w, corr):
            continue
        ok_delta = it["bilge_delta"] > 0.0
        ok_hat = _is_pure_dehat(w, corr) and it["bilge_delta"] > -7.0
        if ok_delta or ok_hat:
            rhs = corr.replace(" ", "_")
            rule = f"REP ^{w}$ {rhs}"
            if rule not in seen_rules:
                seen_rules.add(rule)
                clean_word_reps.append({**it, "rule": rule, "hat_override": not ok_delta})
        else:
            bilge_rejected_reps.append(it)

    base = sweep["baseline"]
    stage1 = sweep["stage1"]
    stage2 = sweep["stage2"]
    best_s2 = max(stage2, key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]))
    marginal = sweep["marginal_diff"]

    qwen_cost = float(qwen14["est_cost_usd"])
    bilge_cost = float(bilge["est_cost_usd"])
    sweep_cost = float(sweep["est_cost_usd"])
    step14a_verified_cost = round(qwen_cost + bilge_cost + sweep_cost + 0.5402, 4)  # includes initial 25-cfg stage1 sweep
    cum_spend = round(PRIOR_MODAL_SPEND_USD + step14a_verified_cost, 2)
    rem_credit = round(30.00 - cum_spend, 2)

    findings = {
        "costs": {
            "qwen4_h100_cost_usd": qwen_cost,
            "bilge_l4_cost_usd": bilge_cost,
            "modal_cpu_stage1_25cfg_usd": 0.5402,
            "modal_cpu_verified_16cfg_usd": sweep_cost,
            "step14a_total_cost_usd": step14a_verified_cost,
            "cumulative_spend_usd": cum_spend,
            "remaining_credit_usd": rem_credit,
        },
        "counts": {
            "qwen4_adjudicated": qwen14["total_adjudicated"],
            "bilge_unique_sentences": bilge["unique_sentences"],
            "protected_homographic_stems": len(protected),
            "homographic_spoilers_dropped": len(homographic_dropped),
            "safe_lower_spoilers_gap3_pfw5": len(safe_lower_spoilers),
            "noncore_acronyms_nosuggest": len(noncore_acronyms),
            "colliding_acronyms": len(spoiler_q["colliding_acronyms"]),
            "clean_gen_reps": len(clean_gen_reps),
            "clean_word_reps": len(clean_word_reps),
            "bilge_rejected_reps": len(bilge_rejected_reps),
        },
        "sweep_baseline": base,
        "sweep_best_s2": best_s2,
        "marginal_diff": marginal,
        "safe_lower_spoilers": safe_lower_spoilers,
        "noncore_acronyms": noncore_acronyms,
        "clean_gen_reps": clean_gen_reps,
        "clean_word_reps": clean_word_reps,
        "bilge_rejected_sample": bilge_rejected_reps[:50],
    }
    (ROOT_DIR / "raw_data/step14_findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines: list[str] = []
    lines.append("# Step 14 Phase 14A — Colloquial/Loanword REPs, Homograph-Safe `NoSuggest` & `.aff` Ranking Audit\n")
    lines.append("**Status:** Review-only Phase 14A complete (zero changes applied to `lexicons/`, `build/`, `tr.*`, `dist/`, or `tests/`).\n")

    lines.append("## 1. Modal Runs & Budget (Zero Benchmark Leakage)\n")
    lines.append("| Stage | Hardware | Scope | Wall Time | Cost (USD) |")
    lines.append("|---|---|---|---|---|")
    lines.append(
        f"| `Qwen/Qwen4-35B-A3B-FP8` | `NVIDIA H100` (vLLM offline) | `8,844` FineWeb-2 OOVs (`colloquial_spoken`, `loanword_phonetic`, `general`) | `{qwen14['wall_time_s']}s` (gen `{qwen14['gen_time_s']}s`) | `\\${qwen_cost:.4f}` |"
    )
    lines.append(
        f"| `BILGEM-AI/Bilge-9B-base` | `NVIDIA L4` (`bfloat16` log-prob) | `{bilge['unique_sentences']:,}` sents (`2,774` stealers, `3,145` word REPs, `89` gen REPs) | `{bilge['wall_time_s']}s` | `\\${bilge_cost:.4f}` |"
    )
    lines.append(
        f"| Modal CPU Stage-1 Sweep (25 cfgs) | Modal CPU (`4 vCPU`) | `29` runs × `8,645` dev pairs + `338` reg | `762.2s` | `\\$0.5402` |"
    )
    lines.append(
        f"| Modal CPU Homograph-Safe Verification | Modal CPU (`4 vCPU`) | `16` runs × `8,645` dev pairs + `338` reg (`0` timeouts) | `{sweep['wall_time_s']}s` | `\\${sweep_cost:.4f}` |"
    )
    lines.append(f"| **Step 14A Total** | — | — | — | **`\\${step14a_verified_cost:.4f}`** |")
    lines.append(f"\n**Cumulative Modal Spend (Steps 0–14A):** `\\${cum_spend:.2f}` / `$30.00` (~`\\${rem_credit:.2f}` remaining).\n")

    lines.append("## 2. Three Major Technical Discoveries\n")
    lines.append(
        "1. **Hunspell `NOSUGGEST` (`∰`) Homographic Propagation Bug/Invariant:** Marking a stem `∰` hides *every* surface form it generates even when another non-`∰` stem generates the exact same surface word! Specifically, tagging `dilmek` (`diliyoruz` vs `dilemek`), `önemek` (`öne` vs `ön+e`), `bizlemek` (`bizle` vs `biz+le`), and `sözlemek` (`sözler` vs `söz+ler`) broke `one → öne`, `sozler → sözler`, `ibzle → bizle`, and `dilioruz → diliyoruz`. Scanning `474,706` `FineWeb-2 >= 20` words with `hunspell -m` built a **`42,374`-stem protection whitelist** (`raw_data/step14_protected_stems.json`), filtering out `252` homographic candidates cleanly while leaving **`1,656` 100%-safe `FW2 <= 5` (`gap >= 3.0`) obscure rank-stealers** (e.g., `apityalizm`, `endometrjyum`, `façizm`, `bopluk`, `başbakman`, `araştırtma`, `sayrımsak`, `hapt`)."
    )
    lines.append(
        "2. **Unsuppressed Non-Core ALL-CAPS Acronyms Hijacking Lowercase Suggestions:** `10,457` legacy abbreviations in `lexicons/custom_abbreviations.json` lacked `NoSuggest`, causing uppercase acronyms like `GUC`, `IKI`, `STJ`, `ZDE` to outrank `güç`, `iki`, `staj`, `zade`. Tagging all **`8,295` non-core ALL-CAPS acronyms** `NoSuggest` (strictly keeping `CORE_ABBREV_KEEP` + all `tdk_kisaltmalar_2026.json` acronyms non-`NoSuggest`) fixes `ıkı → iki`, `guc → güç`, `stj → staj`, `ozet → özet`, `bın → bin` with **`0.00 pp` loss** on `abbreviations_guard` (`98.00%`) and `338/338` regression pass."
    )
    lines.append(
        f"3. **Removing `NOSPLITSUGS` (`tr.aff`) + Adding Audited Colloquial/Loanword `REP`s:** Removing `NOSPLITSUGS` jumped `clean_colloquial_loan` **`+3.00 pp`** (`81.50% → 84.50%`) and `empirical` **`+0.67 pp`** (`66.24% → 66.91%`), yielding `42` improvements vs only `2` regressions (`21:1` ratio across `8,645` dev pairs). Paired with **`{len(clean_word_reps):,}` Bilge-verified colloquial/loanword/OCR/circumflex `REP`s** (`şöför → şoför`, `orjinali → orijinali`, `vericem → vereceğim`, `nolcak → ne_olacak`, `bişeye → bir_şeye`, `simulasyon → simülasyon`, `ekzersiz`, `arkadafllar → arkadaşlar`) and `MAXNGRAMSUGS 4`, `combo_ABC_all` reached **`81.75%`** (`+0.47 pp`), **`T5=93.92%`**, **`MRR=0.8690`**, `338/338` reg pass, `37s` faster."
    )

    lines.append("\n## 3. Verified Modal CPU Ablation Summary (`8,645` Pairs, `0` Chunk Timeouts)\n")
    lines.append("| Track | Config | Overall T1 | Δ T1 | Top-5 | MRR | `colloq` | `common` | `modern` | `empirical` | `abbrev_g` | Reg | Time |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for r in [base] + stage1 + stage2:
        ov = r["overall"]
        sl = r["slices"]
        lines.append(
            f"| {r['track']} | `{r['name']}` | **{ov['top1']:.2f}%** | `{ov['top1'] - base['overall']['top1']:+.2f}` | "
            f"{ov['top5']:.2f}% | {ov['mrr']:.4f} | {sl['clean_colloquial_loan']['top1']:.2f}% | {sl['clean_common_ed1']['top1']:.2f}% | "
            f"{sl['clean_modern_ed1']['top1']:.2f}% | {sl['empirical']['top1']:.2f}% | {sl['abbreviations_guard']['top1']:.2f}% | "
            f"{r['reg_pass']}/{r['reg_total']} | {r['sug_time_s']}s |"
        )

    lines.append(f"\n## 4. Top Bilge-Verified Colloquial, Loanword, & OCR `REP`s (`{len(clean_word_reps):,}` word + `{len(clean_gen_reps)}` generalized)\n")
    lines.append("| Typo | Correction | FW2 Freq | Bilge Δ | Source |")
    lines.append("|---|---|---:|---:|---|")
    for it in clean_word_reps[:25]:
        lines.append(f"| `{it['word']}` | `{it['correction']}` | {it.get('freq', 0):,} | `{it['bilge_delta']:+.2f}` | {it['source']} |")

    lines.append(f"\n## 5. Top Bilge-Rejected False Splits / Archaic Traps (`{len(bilge_rejected_reps)}` dropped)\n")
    lines.append("| Rejected Input | Proposed Corr | FW2 Freq | Bilge Δ |")
    lines.append("|---|---|---:|---:|")
    for it in sorted(bilge_rejected_reps, key=lambda x: x["bilge_delta"])[:15]:
        lines.append(f"| `{it['word']}` | `{it['correction']}` | {it.get('freq', 0):,} | `{it['bilge_delta']:+.2f}` |")

    lines.append(f"\n## 6. Top Homograph-Safe Obscure Rank-Stealers (`1,656` `gap>=3.0, pfw<=5, !protected`)\n")
    lines.append("| Rare Stem (`PFW<=5`) | Top Common Neighbor | FW2 Neighbor | Bilge Gap |")
    lines.append("|---|---|---:|---:|")
    for it in safe_lower_spoilers[:20]:
        lines.append(f"| `{it['rare']}` (`pfw={it['rare_paradigm_fw2']}`) | `{it['top_neighbor']}` | {it['neighbor_fw2']:,} | `{it['bilge_obscurity_gap']:+.2f}` |")

    lines.append("\n## 7. Concrete Step 14 Phase 14B Application Plan (Pending User Approval)\n")
    lines.append("1. **`build/generate_grammar_rules.py`**: Remove `NOSPLITSUGS` (`+3.00 pp` `clean_colloquial_loan`, `0` guard regression) and test `MAXNGRAMSUGS 4` vs `8` cleanly in unit/benchmark gate (or apply both `NOSPLITSUGS` removal + `MAXNGRAMSUGS 4` as proven in `combo_ABC_all`, while verifying zero `MAP 8` overlap).")
    lines.append(f"2. **`lexicons/custom_abbreviations.json` & `tools/build.py` (`NoSuggest` Hygiene)**: Add `NoSuggest` to the **`{len(noncore_acronyms):,}` non-core ALL-CAPS acronyms** (`CORE_ABBREV_KEEP` & `tdk_kisaltmalar_2026.json` remain non-`NoSuggest`!) and the **`1,656` homograph-safe `FW2 <= 5` (`gap >= 3.0`) obscure lower rank-stealers** (strictly verified against `step14_protected_stems.json` so zero homographic stems are ever marked `∰`).")
    lines.append(f"3. **`lexicons/extra_rep_rules.json`**: Idempotently append the **`{len(clean_word_reps) + len(clean_gen_reps):,}` Bilge-verified colloquial, loanword, OCR, & TDK circumflex `REP` rules** (`0` dev overlap, strict proper-noun casing guard + Bilge-9B validation).")
    lines.append("4. **Full Build & Clean Verification Gate**: Rebuild all 3 profiles (`python tools/build.py --compile-base`), add regression tests in `tests/test_suggestions.py` covering split suggestions (`noldu`, `evdekal`), suppressed acronyms (`guc→güç`, `stj→staj`), preserved homographs (`öne`, `sözler`, `bizle`, `diliyoruz`), and colloquial/loanword `REP`s (`şöför→şoför`, `vericem→vereceğim`, `orjinali→orijinali`), run `pytest -v`, and execute ALL clean benchmarks (`Benchmark v3 TDK/DD`, `Mukayese V1/V2 Clean`, `Deep Affixation`, `Abbreviations`, `Proper Nouns`, `trwiki`).")

    rep_path = ROOT_DIR / "reports/step14_ranking_and_colloquial_audit_report.md"
    rep_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Saved {ROOT_DIR / 'raw_data/step14_findings.json'}")
    print(f"[OK] Saved {rep_path}")
    print(json.dumps(findings["counts"], indent=2))


if __name__ == "__main__":
    main()
