"""
tools/analyze_step13_audit.py
============================
Step 13 Phase 13A Synthesis & Audit Report Generator:
Combines BILGEM-AI/Bilge-9B-base minimal-pair log-probs (raw_data/step13_bilge_scores.json),
Qwen/Qwen4-35B-A3B-FP8 morphological audit (raw_data/step13_qwen4_results.json),
FineWeb-2 corpus frequencies, and Turkspell lexicon provenance (raw_data/step13_queue.json).

Outputs:
  raw_data/step13_findings.json
  reports/step13_compound_p3sg_audit_report.md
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
CONSONANTS = set("bcçdfgğhjklmnprsştvyzxwq")

# Known compound heads where a standalone root also happens to exist in tr.dic
COMPOUND_TAILS_WITH_BASE = (
    "dili", "babası", "bozumu", "taşı", "helvası", "kızı",
    "aşığı", "âşığı", "güveyisi", "ayağı", "adı", "kırımı", "örtüsü",
)

# Bare +su words (root N2 = "su", plural = *sular, NEVER *sları) vs V+su (dokusu/kurusu/doğusu)
BARE_SU_NOUNS = {
    "akarsu", "ağırsu", "atıksu", "karasu", "tatlısu", "acısu", "sodalısu", "madenisu",
}

NON_COMPOUND_EXACT = {
    "kalevi", "ananevi", "dımışki", "yangı", "varsağı", "geritepi", "dikaçı",
    "daluyku", "horgörü", "ballıdarı", "kediyaladı", "sinekkaydı", "atabarı",
    "tırıvırı", "toprakbastı", "ayakbastı", "aybastı", "ciğerdeldi", "karyağdı",
    "kopkoyu", "sütlabi", "telörgü", "kansıvı", "kalıtyazı", "telyazı", "simgeyazı",
    "içtersaçı", "dıştersaçı", "gündoğrusu", "ayaltı", "donatı", "kaşağı",
    "işleticiliği", "edilemezliği", "sayıbilgeliği",
}


def is_simulative_c_si(w: str) -> bool:
    """Consonant + s + [ıiuü] like kolsu, kemiksi, demirsi, şablonsu (except -göğsü)."""
    if w.endswith(("göğsü", "göğüsü")):
        return False
    return len(w) >= 4 and w[-2] == "s" and w[-3] in CONSONANTS


def is_non_compound_add_trap(it: dict) -> str | None:
    w = it["word"]
    if w in NON_COMPOUND_EXACT:
        return "exact_non_compound_trap"
    if is_simulative_c_si(w):
        return "simulative_C_si"
    if w in BARE_SU_NOUNS or (w.endswith("su") and not w.endswith(("usu", "üsü", "ısı", "isi")) and not w.endswith("suyu")):
        return "bare_su_compound"
    if w.endswith("oğlu"):
        return "oglu_vowel_drop"
    if w.endswith(("vi", "vî")) and not w.endswith(("evi", "övi", "avi")):
        return "arabic_vi_adj"
    if w.endswith(("rtı", "ltı", "ntı", "bastı", "kaydı", "yağdı", "deldi")):
        return "non_compound_ti_or_di"
    if it["fw_b"] > it["fw_c"] and it["fw_b"] >= 10:
        return "fw_b_dominates"
    if it["has_base_root"] and not w.endswith(COMPOUND_TAILS_WITH_BASE):
        return "has_base_inflected_or_nisba"
    if w.endswith("suyu"):
        # -suyu plurals are -suları, handled separately from generic C2
        return "suyu_compound_special"
    return None


def main():
    q = json.loads((ROOT / "raw_data" / "step13_queue.json").read_text(encoding="utf-8"))
    b = json.loads((ROOT / "raw_data" / "step13_bilge_scores.json").read_text(encoding="utf-8"))
    q4_raw = json.loads((ROOT / "raw_data" / "step13_qwen4_results.json").read_text(encoding="utf-8"))

    b_scores = b["scores_by_word"]
    q4 = {x["word"]: x for x in q4_raw["results"]}

    add_verified = []
    add_dropped = Counter()
    remove_verified = []
    remove_skipped = []
    dual_verified = []
    suyu_special = []
    keep_dg_confirmed = []
    devoice_bug_confirmed = []

    for it in q["items"]:
        w = it["word"]
        bs = b_scores[w]
        qr = q4.get(w, {"role": "missing", "plural_stem_behavior": "none", "confidence": "low"})
        role = qr.get("role", "missing")
        beh = qr.get("plural_stem_behavior", "none")

        if it["queue"] == "existing_c":
            # Protected spatial/temporal -dışı/-içi/-altı/-üstü/-oğlu/-suyu compounds where Bilge loc > 0
            if role in ("regular_non_compound", "corrupted_or_inflected_surface"):
                if w.endswith(("dışı", "içi", "altı", "üstü")) and bs["d_loc"] > 0.2:
                    remove_skipped.append({"word": w, "reason": "spatial_postposition_loc_positive", "d_loc": bs["d_loc"], "mean": bs["mean_c_delta"]})
                elif w == "suyu" or w.endswith("suyu"):
                    suyu_special.append({"word": w, "mean": bs["mean_c_delta"], "fw_c": it["fw_c"]})
                elif w.endswith("oğlu"):
                    remove_skipped.append({"word": w, "reason": "oglu_special_vowel_drop", "mean": bs["mean_c_delta"]})
                elif w in ("suyosunu", "hindistansülünü"):
                    remove_skipped.append({"word": w, "reason": "true_compound_q4_misread", "mean": bs["mean_c_delta"]})
                elif bs["mean_c_delta"] < 2.5 or is_simulative_c_si(w) or w.endswith(("kâri", "bari", "tamsayı", "ataerki", "anaerki", "dayıerki")):
                    remove_verified.append({
                        "word": w,
                        "role": role,
                        "confidence": qr.get("confidence"),
                        "mean_c_delta": bs["mean_c_delta"],
                        "d_pl": bs["d_pl"],
                        "d_loc": bs["d_loc"],
                        "fw_c": it["fw_c"],
                        "fw_b": it["fw_b"],
                        "c_flags": it["c_flags"],
                        "sources": it["sources"],
                    })
                else:
                    remove_skipped.append({"word": w, "reason": "high_bilge_mean_guard", "mean": bs["mean_c_delta"], "role": role})
            elif role == "strict_compound_p3sg" and bs["mean_c_delta"] < -2.0 and it["fw_c"] == 0:
                # Clear non-compound false C1..C4 despite Qwen4 hesitation (e.g. özdeşbaskı, üstderi, mıknatısi, demirhindi, oymabaskı)
                remove_verified.append({
                    "word": w,
                    "role": "bilge_strong_negative_false_c",
                    "confidence": "bilge_override",
                    "mean_c_delta": bs["mean_c_delta"],
                    "d_pl": bs["d_pl"],
                    "d_loc": bs["d_loc"],
                    "fw_c": it["fw_c"],
                    "fw_b": it["fw_b"],
                    "c_flags": it["c_flags"],
                    "sources": it["sources"],
                })
            elif role == "dual_compound_and_lexicalized":
                dual_verified.append({
                    "word": w,
                    "queue": "existing_c",
                    "mean_c_delta": bs["mean_c_delta"],
                    "fw_c": it["fw_c"],
                    "fw_b": it["fw_b"],
                    "beh": beh,
                })

            # Check existing devoicing / keep_dg evidence
            if bs["d_dev"] is not None and role in ("strict_compound_p3sg", "dual_compound_and_lexicalized") and bs["mean_c_delta"] > 0:
                if bs["d_dev"] < -1.0 and w.endswith(("bağı", "dağı", "yağı", "adı")):
                    keep_dg_confirmed.append({"word": w, "d_dev": bs["d_dev"], "pl_keep": it["forms"]["pl_c_keep"], "pl_dev": it["forms"]["pl_c_dev"]})
                elif w.endswith("kanadı") and bs["d_dev"] > 2.0:
                    devoice_bug_confirmed.append({"word": w, "d_dev": bs["d_dev"], "pl_dev": it["forms"]["pl_c_dev"], "pl_keep": it["forms"]["pl_c_keep"]})

        elif it["queue"] == "add_candidate":
            if role == "strict_compound_p3sg":
                trap = is_non_compound_add_trap(it)
                if trap:
                    add_dropped[trap] += 1
                    if trap == "suyu_compound_special" and bs["mean_c_delta"] >= 1.5:
                        suyu_special.append({"word": w, "mean": bs["mean_c_delta"], "fw_c": it["fw_c"]})
                    continue
                if bs["mean_c_delta"] >= 1.5 or (bs["mean_c_delta"] >= 0.8 and bs["d_pl"] > 0 and bs["d_loc"] > 0):
                    # Also detect -bağı/-dağı/-yağı/-adı keep_dg items
                    is_keep_dg = (
                        w in ("soyadı", "yeradı", "göbekadı")
                        or (w.endswith("yağı") and not w.endswith(("ayağı", "kayağı")))
                        or w.endswith(("elmayağı", "yağlamayağı"))
                        or (w.endswith("dağı") and not w.endswith(("udağı", "odağı")))
                        or (w.endswith("bağı") and not w.endswith(("kabağı", "tabağı", "zambağı")))
                    )
                    if is_keep_dg and bs["d_dev"] is not None and bs["d_dev"] < -0.5:
                        keep_dg_confirmed.append({"word": w, "d_dev": bs["d_dev"], "pl_keep": it["forms"]["pl_c_keep"], "pl_dev": it["forms"]["pl_c_dev"]})
                    add_verified.append({
                        "word": w,
                        "mean_c_delta": bs["mean_c_delta"],
                        "d_pl": bs["d_pl"],
                        "d_loc": bs["d_loc"],
                        "d_p3": bs["d_p3"],
                        "d_dev": bs["d_dev"],
                        "beh": beh,
                        "in_tdk_prof": it["in_tdk_prof"],
                        "in_dd_prof": it["in_dd_prof"],
                        "sources": it["sources"],
                        "pos": it["pos"],
                        "fw_base": it["fw_base"],
                        "fw_c": it["fw_c"],
                        "fw_b": it["fw_b"],
                        "pl_c": it["forms"]["pl_c"],
                    })
                else:
                    add_dropped["below_bilge_threshold"] += 1
            elif role == "dual_compound_and_lexicalized":
                if w not in ("akarsu", "anlatı", "şarkı"):
                    dual_verified.append({
                        "word": w,
                        "queue": "add_candidate",
                        "mean_c_delta": bs["mean_c_delta"],
                        "fw_c": it["fw_c"],
                        "fw_b": it["fw_b"],
                        "beh": beh,
                    })

    # Clean non-vowel bugs (separate abbreviations from real common nouns)
    non_vowel_common_bugs = [
        x for x in q["non_vowel_bugs"]
        if x["word"] in ("büyükşehir", "kübit", "nötrino", "ortaparmak", "şöylemesine")
    ]

    findings = {
        "meta": {
            "bilge": b["meta"],
            "qwen4": q4_raw["meta"],
            "total_cost_usd": round(b["meta"]["est_cost_usd"] + q4_raw["meta"]["est_cost_usd"], 4),
        },
        "counts": {
            "add_verified": len(add_verified),
            "add_verified_tdk": sum(1 for x in add_verified if x["in_tdk_prof"]),
            "add_verified_dd_only": sum(1 for x in add_verified if x["in_dd_prof"] and not x["in_tdk_prof"]),
            "remove_verified": len(remove_verified),
            "remove_skipped": len(remove_skipped),
            "non_vowel_common_bugs": len(non_vowel_common_bugs),
            "dual_verified": len(dual_verified),
            "keep_dg_confirmed": len(keep_dg_confirmed),
            "devoice_bug_confirmed": len(devoice_bug_confirmed),
            "add_dropped": dict(add_dropped),
        },
        "add_verified": sorted(add_verified, key=lambda x: (-x["mean_c_delta"], x["word"])),
        "remove_verified": sorted(remove_verified, key=lambda x: (x["mean_c_delta"], x["word"])),
        "remove_skipped": remove_skipped,
        "non_vowel_common_bugs": non_vowel_common_bugs,
        "dual_verified": dual_verified,
        "suyu_special": suyu_special,
        "keep_dg_confirmed": sorted(keep_dg_confirmed, key=lambda x: x["d_dev"]),
        "devoice_bug_confirmed": devoice_bug_confirmed,
    }

    out_json = ROOT / "raw_data" / "step13_findings.json"
    out_json.write_text(json.dumps(findings, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Saved {out_json}")
    print("Counts:", json.dumps(findings["counts"], ensure_ascii=False, indent=2))

    # Write detailed Markdown report
    lines = [
        "# Step 13 (Phase 13A) Audit Report: `CompoundP3sg` (`-(s)I` Possessive Compound) & Affix Hardening",
        "",
        "## 1. Modal Run Summary (Zero Benchmark Leakage)",
        f"- **Bilge-9B-base (`BILGEM-AI/Bilge-9B-base`, Modal L4, pure `bfloat16` log-prob scoring):** `{b['meta']['total_sentences']:,}` sentences across `{b['meta']['total_stems']:,}` stems in `{b['meta']['wall_time_s']}s` (~`\\${b['meta']['est_cost_usd']:.4f}`)",
        f"- **Qwen4-35B (`Qwen/Qwen4-35B-A3B-FP8`, Modal H100, vLLM offline batch):** `{q4_raw['meta']['parsed']:,}/{q4_raw['meta']['total_input']:,}` stems adjudicated in `{q4_raw['meta']['wall_time_s']}s` (gen `{q4_raw['meta']['gen_time_s']}s`, ~`\\${q4_raw['meta']['est_cost_usd']:.4f}`)",
        f"- **Combined Phase 13A GPU Cost:** **~`\\${findings['meta']['total_cost_usd']:.4f}`**",
        "- **Zero-leakage input sources:** Exclusively `tr.dic`, `lexicons/*.json`, and `raw_data/fineweb2_full_vocab_freq.json.gz` (never `turkspell-benchmarks` or `trwiki`).",
        "",
        "## 2. Key Linguistic & Structural Findings",
        "",
        f"1. **Missing `CompoundP3sg` Stems Discovered:** **`{len(add_verified):,}`** verified Turkish `-(s)I` possessive compounds currently mis-tagged as plain vowel stems (`B3/B4/F3/F4`) — `{findings['counts']['add_verified_tdk']:,}` in TDK profile + `{findings['counts']['add_verified_dd_only']:,}` DD/Universal-only (e.g., `adaçayı`, `adasoğanı`, `adatavşanı`, `ağustosböceği`, `akdenizkansızlığı`, `anadili`, `başsağlığı`, `belsoğukluğu`, `baldırkemiği`, `kedinanesi`, `milletvekilliği`, `yılankemiği`). Currently Hunspell rejects `adaçayları` and accepts bogus `*adaçayılar`, `*adaçayıda`, `*adaçayısı`.",
        f"2. **False `CompoundP3sg` Stems in Existing `C1..C4` (`1,370` audited):** **`{len(remove_verified):,}`** non-compound/simulative/nisba/regular entries wrongly carry `C1..C4` (e.g., `tamsayı`, `ataerki`, `eylemsi`, `heykelsi`, `demirsi`, `ayrıksı`, `buğdaysı`, `kamışsı`, `horozsu`, `istihbari`, `hesabi`, `kitabi`, `mıknatısi`, `demirhindi`, `parazitemi`, `malakâri`, `amiralbattı`, `üstderi`, `oymabaskı`, `özdeşbaskı`), plus **`{len(non_vowel_common_bugs)}` corrupted non-vowel-ending stems** (`büyükşehir`, `ortaparmak`, `kübit` [`A4/C4` rejects `kübiti`!], `nötrino` [`A2/C2` rejects `nötrinoyu`!], `şöylemesine`).",
        "3. **`COMPOUND_P3SG_FLAGS` Overgeneration on Strict `CompoundP3sg` Stems:** In `tools/build.py`, `COMPOUND_P3SG_FLAGS` & `noun_chain('C1..C4')` attach `L1/L2` (`-da/-de`), `R1/R2` (`-dan/-den`), `PB/PF` (`-lar/-ler`), `PS/PT/PU/PV` (`-sı/-si/-su/-sü`), and `Q1/Q2` (`-ca/-ce`) directly onto `CompoundP3sg` stems — causing Hunspell to accept ungrammatical `*buzdolabılar`, `*buzdolabıda`, `*buzdolabısı`, `*gökcismileri`, `*gökcismide`, `*gökcismisi`, `*zeytinyağılar`, `*zeytinyağıda`, `*zeytinyağısı`! Dropping those non-compound inflection flags while keeping `C1..C4` + `P1..P8` + `PM..PZ` (valid `buzdolabım`/`soyadım`/`havalimanımız`) + `CL/cl` (`buzdolabıdır`) + derivational flags (`LI/LK/SZ/CI/CK/SL/DE/DL/DT`) eliminates millions of overgenerated forms cleanly (`elebaşı`, `yeraltı`, `yılbaşı`, `denizaltı`, `işbaşı`, `ustabaşı`, `çeribaşı` preserved as `dual`).",
        f"4. **Intrinsic `d/ğ` Preservation vs Devoicing (`C1`) Leaks:** In `build/generate_grammar_rules.py:310–345`, `C1` had `('d', 't')` and `('ğ', 'k')` active on ALL `dı`/`ğı` stems while adding `keep` rules for `(\"adı\", \"[ybd]ağı\")` on top — leaking `*soyatları`, `*zeytinyakları`, `*buzdakları`, AND wrongly matching `*kanadları` (`kuşkanadı` `d_dev=+5.82`, `kazkanadı` `d_dev=+3.56`, `kartalkanadı` `d_dev=+11.65`) and allowing `*tavşanayağları`, `*balkabağları`. Bilge-9B (`{len(keep_dg_confirmed)}` `keep_dg` confirmations, e.g., `soybağı` `-8.58`, `belbağı` `-6.93`, `gözdağı` `-6.64`, `buzdağı` `-13.34`, `soyadı` `-9.18`, `yeradı` `-1.07`) shows exact phonetic separation: keep `d` ONLY on `[oöeyr]adı`? (`soyadı`, `yeradı`, `göbekadı`), keep `ğ` ONLY on oil/bond/mountain (`[^ak]yağı` + `mayağı`, `[^ktm]bağı` except `danabağı`, `[^ou]dağı`), and devoice `-kanadı`, `-kâğıdı`, `-ayağı`, `-kabağı`, `-tabağı`, `-zambağı`, `-dudağı`, `-odağı`, `-budağı` exclusively without emitting the wrong twin.",
        "",
        "## 3. Sample Top Verified Additions (`CompoundP3sg` Missing -> Add `C1..C4`)",
        "",
        "| Stem | TDK? | Bilge Mean Δ | Bilge Pl Δ | Bilge Loc Δ | Correct Plural | FW2 C-freq |",
        "|---|---|---:|---:|---:|---|---:|",
    ]
    for x in findings["add_verified"][:35]:
        lines.append(
            f"| `{x['word']}` | {'TDK' if x['in_tdk_prof'] else 'DD/Univ'} | `{x['mean_c_delta']:+.2f}` | `{x['d_pl']:+.2f}` | `{x['d_loc']:+.2f}` | `{x['pl_c']}` | `{x['fw_c']:,}` |"
        )

    lines.extend([
        "",
        "## 4. Sample False `CompoundP3sg` Entries to Remove",
        "",
        "| Stem | Current | Audit Reason | Bilge Mean Δ | FW2 C vs B |",
        "|---|---|---|---:|---|",
    ])
    for x in findings["remove_verified"][:30]:
        lines.append(
            f"| `{x['word']}` | `{','.join(x['c_flags'])}` | `{x['role']}` | `{x['mean_c_delta']:+.2f}` | `{x['fw_c']}` vs `{x['fw_b']}` |"
        )

    lines.extend([
        "",
        "## 5. Non-Vowel Bug Fixes & Dual-Use Exceptions",
        "- **Non-vowel corrupted stems (`5` common words):**",
    ])
    for x in non_vowel_common_bugs:
        lines.append(f"  - `{x['word']}` (currently `{','.join(x['c_flags'])}`)")
    lines.append("- **Dual-use compounds keeping both CompoundP3sg and regular noun paradigms:**")
    for x in dual_verified:
        lines.append(f"  - `{x['word']}` (`{x['queue']}`, Bilge `{x['mean_c_delta']:+.2f}`, FW2 C=`{x['fw_c']}` / B=`{x['fw_b']}`)")

    rep_path = ROOT / "reports" / "step13_compound_p3sg_audit_report.md"
    rep_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Saved {rep_path}")


if __name__ == "__main__":
    main()
