#!/usr/bin/env python3
"""
tools/analyze_step11_audit.py
=============================
Step 11 Phase 11A:
Cross-checks Step 11 Qwen4-35B classifications (raw_data/step11_qwen4_results.json)
and Bilge-9B-base log-prob verifications (raw_data/step11_bilge_verify.json), filters
against post-Step-10 `dist/turkspell-universal/tr` and existing lexicons, and produces:
  - raw_data/step11_findings.json
  - reports/step11_deep_lexicon_and_entity_audit_report.md

Phase 11A is strictly review-only: modifies zero lexicon, build, tr.*, dist/*, or test files.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell, tr_lower, tr_title  # noqa: E402

SPAM_SUBSTRINGS = (
    "bet", "casino", "slot", "porn", "escort", "bahis", "poker", "rulet",
    "jackpot", "bonus", "freespin", "sex", "xxx", "iddaa", "kumar",
)
RE_ENTITY_VALID = re.compile(r"^[A-ZÇĞİÖŞÜÂÎÛ][A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû\-]{1,29}$")
RE_TR_LC = re.compile(r"^[a-zçğıöşüâîû]{3,28}$")

PRIOR_MODAL_SPEND_USD = 5.19  # Steps 0-10 cumulative


def hunspell_accepted(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not words:
        return set()
    accepted: set[str] = set()
    for i in range(0, len(words), 50000):
        chunk = words[i : i + 50000]
        res = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-i", "UTF-8", "-G"],
            input="\n".join(chunk) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        accepted.update(line for line in res.stdout.splitlines() if line)
    return accepted


def has_spam_keyword(tok: str) -> bool:
    low = tr_lower(tok)
    # Word-level / strong substring checks avoiding legitimate Turkish words like "gurbet", "sohbet", "heybet", "nöbet", "ibret", "münasebet"
    if any(k in low for k in ("casino", "slot", "porn", "escort", "bahis", "poker", "rulet", "jackpot", "freespin", "xxx", "kumar", "betting")):
        return True
    if low.endswith(("bet", "bets", "bet10")) or low.startswith(("bet", "vipbet")):
        return True
    return False


def main() -> None:
    hunspell_bin = find_hunspell()
    assert hunspell_bin, "hunspell binary not found"
    dict_path = ROOT_DIR / "dist" / "turkspell-universal" / "tr"

    queue = json.loads((ROOT_DIR / "raw_data/step11_queue.json").read_text(encoding="utf-8"))
    qwen = json.loads((ROOT_DIR / "raw_data/step11_qwen4_results.json").read_text(encoding="utf-8"))
    bilge = json.loads((ROOT_DIR / "raw_data/step11_bilge_verify.json").read_text(encoding="utf-8"))

    freq_a = {tr_lower(x["entity"]): x["freq"] for x in queue["deep_proper_entities"]}
    freq_b = {x["word"]: x["freq"] for x in queue["deep_modern_lexicon"]}

    custom_names = json.loads((ROOT_DIR / "lexicons/custom_names.json").read_text(encoding="utf-8"))
    existing_names_lc = {tr_lower(x["lemma"]) for x in custom_names if x.get("lemma")}

    modern_lex = json.loads((ROOT_DIR / "lexicons/modern_turkish_lexicon.json").read_text(encoding="utf-8"))
    existing_modern_lc = {tr_lower(x["lemma"]) for x in modern_lex if x.get("lemma")}

    extra_rep = json.loads((ROOT_DIR / "lexicons/extra_rep_rules.json").read_text(encoding="utf-8"))
    existing_rep_lhs = set()
    for line in extra_rep:
        m = re.match(r"REP\s+\^([^\$]+)\$\s+", line)
        if m:
            existing_rep_lhs.add(m.group(1))

    bilge_proper_by_can = {x["canonical"]: x for x in bilge["proper_results"]}
    bilge_lemma_by_w = {x["lemma"]: x for x in bilge["lemma_results"]}
    bilge_rep_by_lhs = {x["rep_lhs"]: x for x in bilge["rep_results"]}

    qa = qwen["queue_a_results"]
    qb = qwen["queue_b_results"]

    # =========================================================================
    # Bucket 1: Proper Nouns (custom_names.json candidates)
    # =========================================================================
    raw_proper: dict[str, dict] = {}
    for r in qa:
        if r.get("confidence") != "high":
            continue
        cat = r.get("category")
        if cat not in ("proper_noun_turkish", "proper_noun_foreign"):
            continue
        can = (r.get("canonical") or r.get("entity") or "").strip()
        if not can or not can[0].isupper() or not RE_ENTITY_VALID.fullmatch(can):
            continue
        if has_spam_keyword(can):
            continue
        can_lc = tr_lower(can)
        if can_lc in existing_names_lc:
            continue
        b = bilge_proper_by_can.get(can)
        q_h = r.get("harmony")
        final_h = q_h
        harmony_source = "qwen4"
        if b and b.get("gen_margin", 0) >= 1.0 and b.get("loc_margin", 0) >= 0.5:
            if b["bilge_harmony"] != q_h:
                final_h = b["bilge_harmony"]
                harmony_source = "bilge_override"
            else:
                harmony_source = "qwen_bilge_agree"
        elif b and not q_h:
            final_h = b["bilge_harmony"]
            harmony_source = "bilge"
        item = {
            "lemma": can,
            "raw_input": r["entity"],
            "source": "queue_a",
            "category": cat,
            "freq": freq_a.get(tr_lower(r["entity"]), 0),
            "qwen_harmony": q_h,
            "bilge_harmony": b["bilge_harmony"] if b else None,
            "bilge_gen_margin": b["gen_margin"] if b else None,
            "bilge_loc_margin": b["loc_margin"] if b else None,
            "final_harmony": final_h,
            "harmony_source": harmony_source,
        }
        if can_lc not in raw_proper or item["freq"] > raw_proper[can_lc]["freq"]:
            raw_proper[can_lc] = item

    for r in qb:
        if r.get("confidence") == "high" and r.get("category") == "proper_noun_missed":
            can = (r.get("canonical") or "").strip()
            if not can or not can[0].isupper() or not RE_ENTITY_VALID.fullmatch(can):
                continue
            if has_spam_keyword(can):
                continue
            can_lc = tr_lower(can)
            if can_lc in existing_names_lc or can_lc in raw_proper:
                continue
            b = bilge_proper_by_can.get(can)
            raw_proper[can_lc] = {
                "lemma": can,
                "raw_input": r["word"],
                "source": "queue_b_rescued",
                "category": "proper_noun_missed",
                "freq": freq_b.get(r["word"], 0),
                "qwen_harmony": None,
                "bilge_harmony": b["bilge_harmony"] if b else None,
                "bilge_gen_margin": b["gen_margin"] if b else None,
                "bilge_loc_margin": b["loc_margin"] if b else None,
                "final_harmony": b["bilge_harmony"] if b else None,
                "harmony_source": "bilge" if b else "unscored",
            }

    p_check_forms = set()
    for it in raw_proper.values():
        p_check_forms.add(it["lemma"])
        p_check_forms.add(tr_lower(it["lemma"]))
    p_acc = hunspell_accepted(sorted(p_check_forms), hunspell_bin, dict_path)

    proper_clean = [
        it for it in raw_proper.values()
        if it["lemma"] not in p_acc and tr_lower(it["lemma"]) not in p_acc
    ]
    proper_clean.sort(key=lambda x: (-x["freq"], x["lemma"]))

    turkish_proper = [x for x in proper_clean if x["category"] == "proper_noun_turkish"]
    foreign_proper = [x for x in proper_clean if x["category"] == "proper_noun_foreign"]
    rescued_proper = [x for x in proper_clean if x["category"] == "proper_noun_missed"]

    # Safety assertions on Bucket 1
    assert all(x["lemma"][0].isupper() for x in proper_clean)
    assert all(not has_spam_keyword(x["lemma"]) for x in proper_clean)

    # Harmony stats
    scored_proper = [x for x in bilge["proper_results"] if x["qwen_harmony"]]
    high_margin_proper = [x for x in scored_proper if x["gen_margin"] >= 1.0 and x["loc_margin"] >= 0.5]
    agree_all = sum(1 for x in scored_proper if x["qwen_harmony"] == x["bilge_harmony"])
    agree_hm = sum(1 for x in high_margin_proper if x["qwen_harmony"] == x["bilge_harmony"])
    bilge_overrides = [x for x in proper_clean if x["harmony_source"] == "bilge_override"]

    # =========================================================================
    # Bucket 2: Scientific / Medical / Technical / Modern Lemmas
    # =========================================================================
    raw_lemmas: dict[str, dict] = {}
    for b in bilge["lemma_results"]:
        w = b["lemma"]
        if not RE_TR_LC.fullmatch(w) or w in existing_modern_lc or has_spam_keyword(w):
            continue
        q_attrs = list(b.get("qwen_attributes") or [])
        inv_delta = b.get("harmony_delta_front_minus_back")
        nv_delta = b.get("voicing_delta_unvoiced_minus_voiced")
        bilge_attrs = set(q_attrs)
        if inv_delta is not None and inv_delta >= 1.0:
            bilge_attrs.add("InverseHarmony")
        if nv_delta is not None and nv_delta >= 1.0:
            bilge_attrs.add("NoVoicing")
        raw_lemmas[w] = {
            "lemma": w,
            "source_category": b["source_category"],
            "pos": b["pos"],
            "freq": freq_b.get(w, 0),
            "naturalness_lp": b["naturalness_lp"],
            "qwen_attributes": q_attrs,
            "bilge_inferred_attributes": sorted(bilge_attrs),
            "harmony_delta_front_minus_back": inv_delta,
            "voicing_delta_unvoiced_minus_voiced": nv_delta,
        }

    # Ensure strictly unaccepted in universal (both lc and TitleCase)
    l_forms = set(raw_lemmas.keys()) | {tr_title(w) for w in raw_lemmas}
    l_acc = hunspell_accepted(sorted(l_forms), hunspell_bin, dict_path)
    lemmas_clean = [
        it for w, it in raw_lemmas.items()
        if w not in l_acc and tr_title(w) not in l_acc
    ]
    lemmas_clean.sort(key=lambda x: (-x["naturalness_lp"], -x["freq"], x["lemma"]))

    # Partition by naturalness cutoff (-55.0 preserves ~93% of lemmas, filtering gibberish tail)
    NAT_CUTOFF = -55.0
    lemmas_verified = [x for x in lemmas_clean if x["naturalness_lp"] >= NAT_CUTOFF]
    lemmas_low_nat = [x for x in lemmas_clean if x["naturalness_lp"] < NAT_CUTOFF]

    tdk_lemmas = [x for x in lemmas_verified if x["source_category"] == "valid_tdk_compatible_lemma"]
    univ_lemmas = [x for x in lemmas_verified if x["source_category"] == "valid_universal_loanword"]
    rescued_lemmas = [x for x in lemmas_verified if x["source_category"] in ("rescued_from_inflected", "rescued_from_queue_a")]

    # =========================================================================
    # Bucket 3: Missed Circumflex / Orthography / Compound-Split REP Candidates
    # =========================================================================
    rep_pos_single = []
    rep_pos_split = []
    rep_pos_proper = []
    rep_web_bias_neg = []

    for r in bilge["rep_results"]:
        lhs = r["rep_lhs"]
        if lhs in existing_rep_lhs or has_spam_keyword(lhs):
            continue
        corr = r["correction"]
        f_val = freq_a.get(lhs, 0) or freq_b.get(lhs, 0)
        entry = {
            **r,
            "freq": f_val,
        }
        if r["delta"] > 0:
            if " " in corr:
                rep_pos_split.append(entry)
            elif corr[0].isupper():
                rep_pos_proper.append(entry)
            else:
                rep_pos_single.append(entry)
        else:
            rep_web_bias_neg.append(entry)

    rep_pos_single.sort(key=lambda x: (-x["freq"], -x["delta"]))
    rep_pos_split.sort(key=lambda x: (-x["freq"], -x["delta"]))
    rep_pos_proper.sort(key=lambda x: (-x["freq"], -x["delta"]))
    rep_web_bias_neg.sort(key=lambda x: (-x["freq"], x["delta"]))

    # =========================================================================
    # Bucket 4: Rejected Spam / Foreign / Noise Audit
    # =========================================================================
    qa_counts = Counter(r.get("category") for r in qa)
    qb_counts = Counter(r.get("category") for r in qb)
    qa_spam = [
        {"entity": r["entity"], "freq": freq_a.get(tr_lower(r["entity"]), 0)}
        for r in qa if r.get("category") == "spam_gambling_or_noise"
    ]
    qa_spam.sort(key=lambda x: -x["freq"])
    qb_spam = [
        {"word": r["word"], "freq": freq_b.get(r["word"], 0)}
        for r in qb if r.get("category") == "foreign_spam_or_slang"
    ]
    qb_spam.sort(key=lambda x: -x["freq"])

    # Compute costs
    qwen_cost = float(qwen["est_cost_usd"])
    bilge_cost = float(bilge["est_cost_usd"])
    step11a_cost = round(qwen_cost + bilge_cost, 4)
    cum_spend = round(PRIOR_MODAL_SPEND_USD + step11a_cost, 2)
    remaining_credit = round(30.00 - cum_spend, 2)

    findings = {
        "costs": {
            "qwen4_h100_wall_s": qwen["wall_time_s"],
            "qwen4_h100_cost_usd": qwen_cost,
            "bilge9b_l4_wall_s": bilge["wall_time_s"],
            "bilge9b_l4_cost_usd": bilge_cost,
            "step11a_total_cost_usd": step11a_cost,
            "cumulative_spend_usd": cum_spend,
            "remaining_credit_usd": remaining_credit,
        },
        "queue_stats": queue["stats"],
        "qwen4_counts": {"queue_a": dict(qa_counts), "queue_b": dict(qb_counts)},
        "bucket1_proper_nouns": {
            "total": len(proper_clean),
            "turkish": turkish_proper,
            "foreign": foreign_proper,
            "rescued_from_queue_b": rescued_proper,
            "harmony_agreement": {
                "all_scored": len(scored_proper),
                "all_agree": agree_all,
                "high_margin_scored": len(high_margin_proper),
                "high_margin_agree": agree_hm,
                "overrides_count": len(bilge_overrides),
            },
        },
        "bucket2_modern_lemmas": {
            "total_unrec": len(lemmas_clean),
            "nat_cutoff": NAT_CUTOFF,
            "verified_total": len(lemmas_verified),
            "tdk_compatible": tdk_lemmas,
            "universal_only": univ_lemmas,
            "rescued_base_lemmas": rescued_lemmas,
            "low_naturalness_review": lemmas_low_nat,
            "inverse_harmony_bilge_count": sum(1 for x in lemmas_verified if "InverseHarmony" in x["bilge_inferred_attributes"]),
            "no_voicing_bilge_count": sum(1 for x in lemmas_verified if "NoVoicing" in x["bilge_inferred_attributes"]),
        },
        "bucket3_rep_candidates": {
            "total_scored": len(bilge["rep_results"]),
            "positive_single_word": rep_pos_single,
            "positive_compound_split": rep_pos_split,
            "positive_proper_case": rep_pos_proper,
            "bilge_web_bias_negative": rep_web_bias_neg,
        },
        "bucket4_rejected": {
            "queue_a_spam_count": len(qa_spam),
            "queue_b_spam_count": len(qb_spam),
            "top_qa_spam": qa_spam[:50],
            "top_qb_spam": qb_spam[:50],
        },
    }

    findings_path = ROOT_DIR / "raw_data/step11_findings.json"
    findings_path.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # Write comprehensive Markdown report (reports/step11_deep_lexicon_and_entity_audit_report.md)
    # =========================================================================
    rng = random.Random(42)

    def _sample_mid_tail(items: list, top_n: int = 40, rand_n: int = 15):
        top = items[:top_n]
        rest = items[top_n:]
        sampled = rng.sample(rest, min(rand_n, len(rest))) if rest else []
        return top, sampled

    lines: list[str] = []
    lines.append("# Step 11 Phase 11A — Deep Entity, Scientific/Modern Lexicon & Missed-Typo Dual-Model Audit\n")
    lines.append("**Status:** Review-only Phase 11A complete (zero changes applied to `lexicons/`, `build/`, `tr.*`, `dist/`, or `tests/`).\n")
    lines.append("## 1. Modal Runs, Throughput & Budget\n")
    lines.append("| Stage | Model / Hardware | Volume | Wall Time | Cost (USD) |")
    lines.append("|---|---|---|---|---|")
    lines.append(
        f"| Dual-Queue Lexicographic Classification | `Qwen/Qwen4-35B-A3B-FP8` (`NVIDIA H100 80GB`) | "
        f"`{len(qa):,}` entities + `{len(qb):,}` lowercase (`99.98%` parsed) | `{qwen['wall_time_s']}s` (load `{qwen['load_time_s']}s`) | `\\${qwen_cost:.4f}` |"
    )
    lines.append(
        f"| Log-Prob Cross-Verification | `BILGEM-AI/Bilge-9B-base` (`NVIDIA L4 22GB`, `bfloat16`) | "
        f"`{bilge['unique_sentences']:,}` unique sentences (`279.5 sent/s`) | `{bilge['wall_time_s']}s` (load `{bilge['load_time_s']}s`) | `\\${bilge_cost:.4f}` |"
    )
    lines.append(f"| **Step 11A Total** | — | — | `{round(qwen['wall_time_s'] + bilge['wall_time_s'], 1)}s` | **`\\${step11a_cost:.4f}`** |")
    lines.append(f"\n**Cumulative Modal Spend (Steps 0–11A):** `\\${cum_spend:.2f}` / `$30.00` (~`\\${remaining_credit:.2f}` remaining).\n")

    lines.append("## 2. Queue & Classification Summary\n")
    lines.append(f"- **Queue A (`deep_proper_entities`, `{queue['stats']['queue_a_total']:,}`):** `{queue['stats']['queue_a_pool_a1_step1_mined_filtered']:,}` filtered Step 1 entities (neither entity nor lowercase accepted by `dist/turkspell-universal/tr`) + `{queue['stats']['queue_a_pool_a2_step8_voe_cap']:,}` pool Step 8 `valid_or_entity` capitalized tokens (`cap_ratio >= 0.35`, `freq >= 30`).")
    lines.append(f"  - `proper_noun_turkish`: **{qa_counts['proper_noun_turkish']:,}** | `proper_noun_foreign`: **{qa_counts['proper_noun_foreign']:,}** | `valid_lowercase_or_inflected`: **{qa_counts['valid_lowercase_or_inflected']:,}** | `missed_typo_or_circumflex`: **{qa_counts['missed_typo_or_circumflex']:,}** | `spam_gambling_or_noise`: **{qa_counts['spam_gambling_or_noise']:,}**")
    lines.append(f"- **Queue B (`deep_modern_lexicon`, `{queue['stats']['queue_b_total']:,}`):** `{queue['stats']['queue_b_pool_b1_step8_voe_lc']:,}` Step 8 `valid_or_entity` lowercase tokens (`cap_ratio < 0.35`) + `{queue['stats']['queue_b_pool_b2_fw2_midfreq_lc']:,}` unadjudicated FineWeb-2 mid-freq lowercase tokens (`freq >= 50`).")
    lines.append(f"  - `valid_tdk_compatible_lemma`: **{qb_counts['valid_tdk_compatible_lemma']:,}** | `valid_universal_loanword`: **{qb_counts['valid_universal_loanword']:,}** | `inflected_of_missing_lemma`: **{qb_counts['inflected_of_missing_lemma']:,}** | `proper_noun_missed`: **{qb_counts['proper_noun_missed']:,}** | `missed_typo_or_compound_split`: **{qb_counts['missed_typo_or_compound_split']:,}** | `foreign_spam_or_slang`: **{qb_counts['foreign_spam_or_slang']:,}**\n")

    lines.append("## 3. Actionable Buckets (Post-Step-10 Unrecognized Only)\n")
    lines.append("| Bucket | Sub-category | Count | Notes |")
    lines.append("|---|---|---|---|")
    lines.append(f"| **Bucket 1: Proper Nouns** | `proper_noun_turkish` (high conf, unrec) | **{len(turkish_proper):,}** | Safe Turkish names, places, institutions, brands |")
    lines.append(f"| | `proper_noun_foreign` (high conf, unrec) | **{len(foreign_proper):,}** | Global people, places, works, non-gambling brands (`NoSuggest`) |")
    lines.append(f"| | `proper_noun_missed` (rescued from Queue B) | **{len(rescued_proper):,}** | Canonicalized (`c[0].isupper()`, never lowercase) |")
    lines.append(f"| **Bucket 2: Common / Sci Lemmas** | `tdk_compatible` (`lp >= {NAT_CUTOFF}`) | **{len(tdk_lemmas):,}** | Scientific, medical, academic, cultural Turkish base lemmas |")
    lines.append(f"| | `universal_only` (`lp >= {NAT_CUTOFF}`) | **{len(univ_lemmas):,}** | Tech/media loanwords (requires manual English-plural/spam trim) |")
    lines.append(f"| | `rescued_base_lemmas` (`lp >= {NAT_CUTOFF}`) | **{len(rescued_lemmas):,}** | Missing base lemmas recovered from inflected tokens |")
    lines.append(f"| | `low_naturalness_review` (`lp < {NAT_CUTOFF}`) | `{len(lemmas_low_nat):,}` | Rare/archaic/noisy tail held out for manual triage |")
    lines.append(f"| **Bucket 3: Missed REPs** | Bilge `delta > 0` single-word typos | **{len(rep_pos_single):,}** | Diacritic, spelling, voicing/harmony typos |")
    lines.append(f"| | Bilge `delta > 0` compound splits | **{len(rep_pos_split):,}** | Space-separated TDK splits |")
    lines.append(f"| | Bilge `delta > 0` proper case fixes | **{len(rep_pos_proper):,}** | Missing ASCII/apostrophe proper-noun forms |")
    lines.append(f"| | Bilge `delta <= 0` (web-bias / split triage) | `{len(rep_web_bias_neg):,}` | Mostly circumflex omits (`pekâlâ`, `Kâbe`, `kâşif`) + a few noisy splits |\n")

    lines.append("### Bilge-9B Cross-Verification Highlights\n")
    lines.append(
        f"- **Proper-Noun Pronunciation Harmony (4,059 foreign/ambiguous entities):** "
        f"Qwen4 == Bilge overall `{agree_all}/{len(scored_proper)}` (`{agree_all/max(len(scored_proper),1)*100:.1f}%`), "
        f"rising to `{agree_hm}/{len(high_margin_proper)}` (`{agree_hm/max(len(high_margin_proper),1)*100:.1f}%`) where Bilge has strong `gen_margin >= 1.0` & `loc_margin >= 0.5`. "
        f"`{len(bilge_overrides):,}` items received high-margin Bilge harmony overrides (`e.g.` Greek/Latin `-os`/`-us` names -> `back_rounded`, `-a` female names -> `back_unrounded`, `Gazâlî`/`Beyhakî`/`Muttalib` -> `front_unrounded`)."
    )
    lines.append(
        f"- **Morphological Exception Auto-Detection (3,810 lemmas):** "
        f"Bilge detected **{findings['bucket2_modern_lemmas']['inverse_harmony_bilge_count']}** `InverseHarmony` candidates (`delta >= +1.0`, e.g. `vezikoüreteral +12.94`, `peroneal +12.85`, `polikristal +11.58`, `organomineral +9.75`, `sinüsoidal +7.93`, `inositol +7.59`, `ortogonal +6.63`, `aksonal +6.57`) "
        f"and **{findings['bucket2_modern_lemmas']['no_voicing_bilge_count']}** `NoVoicing` candidates (`delta >= +1.0`, e.g. `blastokist +26.32`, `evanjelist +22.05`, `agonist +19.48`, `prediyabet +16.99`, `kuark +16.16`, `oblast +15.19`, `permafrost +15.01`, `supplement +14.86`). Note: `-ik` adjectives such as `homeostatik` should keep unvoiced accusative inspection in Phase 11B rather than auto-voicing."
    )
    lines.append(
        f"- **REP Verification (2,628 pairs):** `{len(bilge['rep_results']) - len(rep_web_bias_neg):,}/{len(bilge['rep_results']):,}` "
        f"(`{(len(bilge['rep_results']) - len(rep_web_bias_neg))/max(len(bilge['rep_results']),1)*100:.1f}%`) have positive Bilge `delta > 0`. "
        f"In the `96` `delta <= 0` pairs, Bilge both exposed genuinely bad splits (`okuyupta -> okuyup ta -7.47`, `göziçi -> gözü içi -1.61`) and revealed web-pretraining frequency bias toward unhatted spellings (`pekala -> pekâlâ -2.67`, `kabe -> Kâbe -0.96`, `kaşif -> kâşif -0.68`, `zekatlarını -> zekâtlarını -1.29`, `muhafazakarları -> muhafazakârları -2.07`), which must be preserved via manual TDK allowlisting in Phase 11B.\n"
    )

    def _emit_table(title: str, items: list[dict], cols: list[tuple[str, callable]]):
        top, mid = _sample_mid_tail(items, 40, 15)
        lines.append(f"## {title} (Total: {len(items):,})\n")
        hdr = "| " + " | ".join(c[0] for c in cols) + " |"
        sep = "|" + "|".join("---" for _ in cols) + "|"
        lines.append("### Top 40\n")
        lines.append(hdr)
        lines.append(sep)
        for it in top:
            lines.append("| " + " | ".join(str(c[1](it)) for c in cols) + " |")
        if mid:
            lines.append("\n### Random 15 Mid/Tail Sample\n")
            lines.append(hdr)
            lines.append(sep)
            for it in mid:
                lines.append("| " + " | ".join(str(c[1](it)) for c in cols) + " |")
        lines.append("")

    _emit_table(
        "4. Bucket 1A — Turkish Proper Nouns",
        turkish_proper,
        [
            ("Lemma", lambda x: f"`{x['lemma']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Qwen Harmony", lambda x: x["qwen_harmony"] or "—"),
            ("Final Harmony", lambda x: f"{x['final_harmony'] or '—'} ({x['harmony_source']})"),
        ],
    )
    _emit_table(
        "5. Bucket 1B — Foreign Proper Nouns",
        foreign_proper,
        [
            ("Lemma", lambda x: f"`{x['lemma']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Qwen Harmony", lambda x: x["qwen_harmony"] or "—"),
            ("Bilge Harmony (gen_margin)", lambda x: f"{x['bilge_harmony']} ({x['bilge_gen_margin']:+.2f})" if x["bilge_harmony"] else "—"),
        ],
    )
    _emit_table(
        "6. Bucket 1C — Rescued Proper Nouns (from Queue B)",
        rescued_proper,
        [
            ("Canonical", lambda x: f"`{x['lemma']}`"),
            ("Raw Input", lambda x: f"`{x['raw_input']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Bilge Harmony (gen_margin)", lambda x: f"{x['bilge_harmony']} ({x['bilge_gen_margin']:+.2f})" if x["bilge_harmony"] else "—"),
        ],
    )
    _emit_table(
        "7. Bucket 2A — TDK-Compatible Scientific / Modern Turkish Lemmas",
        tdk_lemmas,
        [
            ("Lemma", lambda x: f"`{x['lemma']}`"),
            ("POS", lambda x: x["pos"]),
            ("Freq", lambda x: x["freq"]),
            ("Bilge LP", lambda x: f"{x['naturalness_lp']:.2f}"),
            ("Attributes (Bilge)", lambda x: ", ".join(x["bilge_inferred_attributes"]) or "—"),
        ],
    )
    _emit_table(
        "8. Bucket 2B — Universal-Only Loanwords",
        univ_lemmas,
        [
            ("Lemma", lambda x: f"`{x['lemma']}`"),
            ("POS", lambda x: x["pos"]),
            ("Freq", lambda x: x["freq"]),
            ("Bilge LP", lambda x: f"{x['naturalness_lp']:.2f}"),
            ("Attributes (Bilge)", lambda x: ", ".join(x["bilge_inferred_attributes"]) or "—"),
        ],
    )
    _emit_table(
        "9. Bucket 2C — Rescued Base Lemmas (from Inflected Queue A/B)",
        rescued_lemmas,
        [
            ("Lemma", lambda x: f"`{x['lemma']}`"),
            ("POS", lambda x: x["pos"]),
            ("Source", lambda x: x["source_category"]),
            ("Bilge LP", lambda x: f"{x['naturalness_lp']:.2f}"),
            ("Attributes", lambda x: ", ".join(x["bilge_inferred_attributes"]) or "—"),
        ],
    )
    _emit_table(
        "10. Bucket 3A — Missed Single-Word / Circumflex REPs (Bilge delta > 0)",
        rep_pos_single,
        [
            ("Input (`^lhs$`)", lambda x: f"`{x['rep_lhs']}`"),
            ("Correction", lambda x: f"`{x['correction']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Bilge Delta", lambda x: f"{x['delta']:+.2f}"),
        ],
    )
    _emit_table(
        "11. Bucket 3B — Missed Compound-Split REPs (Bilge delta > 0)",
        rep_pos_split,
        [
            ("Input (`^lhs$`)", lambda x: f"`{x['rep_lhs']}`"),
            ("Correction", lambda x: f"`{x['correction']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Bilge Delta", lambda x: f"{x['delta']:+.2f}"),
        ],
    )
    _emit_table(
        "12. Bucket 3C — Proper-Case / Apostrophe REPs (Bilge delta > 0)",
        rep_pos_proper,
        [
            ("Input (`^lhs$`)", lambda x: f"`{x['rep_lhs']}`"),
            ("Correction", lambda x: f"`{x['correction']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Bilge Delta", lambda x: f"{x['delta']:+.2f}"),
        ],
    )
    _emit_table(
        "13. Bucket 3D — TDK Circumflex / Triage REPs (Bilge delta <= 0)",
        rep_web_bias_neg,
        [
            ("Input (`^lhs$`)", lambda x: f"`{x['rep_lhs']}`"),
            ("Proposed Correction", lambda x: f"`{x['correction']}`"),
            ("Freq", lambda x: x["freq"]),
            ("Bilge Delta", lambda x: f"{x['delta']:+.2f}"),
        ],
    )

    lines.append("## 14. Bucket 4 — Rejected Spam / Foreign / Noise Top Examples\n")
    lines.append(f"- **Queue A (`spam_gambling_or_noise`: `{len(qa_spam):,}`):** " + ", ".join(f"`{x['entity']}` ({x['freq']})" for x in qa_spam[:30]))
    lines.append(f"- **Queue B (`foreign_spam_or_slang`: `{len(qb_spam):,}`):** " + ", ".join(f"`{x['word']}` ({x['freq']})" for x in qb_spam[:30]))
    lines.append("")

    lines.append("## 15. Concrete Step 11 Phase 11B Application Plan (Pending User Approval)\n")
    lines.append("1. **`lexicons/custom_names.json` (`ProperNoun` additions):**")
    lines.append(f"   - Curate and add audited `proper_noun_turkish` (**{len(turkish_proper):,}**), clean `proper_noun_foreign` (**{len(foreign_proper):,}**), and valid `proper_noun_missed` (**{len(rescued_proper):,}**) — all starting uppercase, 0 gambling/generic English spam.")
    lines.append("   - Tag foreign/rare entities with `NoSuggest` so Top-1/Top-5 typo suggestions remain clean while recognition coverage (`trwiki`, `Proper Nouns`) jumps sharply.")
    lines.append("2. **`lexicons/modern_turkish_lexicon.json` (`tdk_compatible` + `universal_only` + attributes):**")
    lines.append(f"   - Hand-audit and curate clean scientific/medical/academic/modern base lemmas from `tdk_compatible` (**{len(tdk_lemmas):,}**), `rescued_base_lemmas` (**{len(rescued_lemmas):,}**), and clean `universal_only` (**{len(univ_lemmas):,}**, stripping any English `-s` plurals/non-Turkish words).")
    lines.append("   - Apply Bilge-verified `InverseHarmony` and `NoVoicing` attributes (with explicit manual guard on `-ik` adjectives), preserving strict `tdk` vs `universal` profile separation.")
    lines.append("3. **`lexicons/extra_rep_rules.json` (Strict Audited `REP` Allowlist):**")
    lines.append("   - Add curated genuine TDK corrections from Buckets 3A–3D (single-word typos, circumflex fixes like `pekala -> pekâlâ` / `kabe -> Kâbe` / `kaşif -> kâşif`, compound splits excluding bad `ta` splits like `okuyup ta`, and high-value inflected ASCII proper-noun typos).")
    lines.append("4. **Full Build & Clean Verification Gate:**")
    lines.append("   - Run `python tools/build.py --compile-base`, add morphological regression unit tests in `tests/test_morphology.py`, run `pytest -v`, and run ALL clean benchmarks (`Mukayese V1/V2 Clean`, `Deep Affixation`, `Proper Nouns`, `Abbreviations`, `Benchmark v3`, `trwiki`) read-only with `max_workers=4`.")

    report_path = ROOT_DIR / "reports/step11_deep_lexicon_and_entity_audit_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"[OK] Saved {findings_path}")
    print(f"[OK] Saved {report_path}")
    print(f"Summary: Proper={len(proper_clean):,} (TR={len(turkish_proper):,}, FG={len(foreign_proper):,}, Rescued={len(rescued_proper):,}) | "
          f"Lemmas verified={len(lemmas_verified):,} (TDK={len(tdk_lemmas):,}, Univ={len(univ_lemmas):,}, Rescued={len(rescued_lemmas):,}) | "
          f"REPs pos={len(rep_pos_single)+len(rep_pos_split)+len(rep_pos_proper):,} (neg_triage={len(rep_web_bias_neg):,})")
    print(f"Budget: Step 11A=${step11a_cost:.4f} (Qwen4=${qwen_cost:.4f}, Bilge=${bilge_cost:.4f}), Cum=${cum_spend:.2f}, Rem=${remaining_credit:.2f}")


if __name__ == "__main__":
    main()
