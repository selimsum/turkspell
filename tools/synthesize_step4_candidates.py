"""
tools/synthesize_step4_candidates.py
====================================
Step 4 Phase 4A Synthesis:
Combines:
  - raw_data/step4_entities_queue.json
  - raw_data/step4_qwen4_entities.json
  - raw_data/step4_bilge_harmony.json
  - raw_data/step1_audit_report.json
and checks against tr.dic / dist/turkspell-tdk / dist/turkspell-dd / tools/build.py
rules to produce:
  - raw_data/step4_proposed_additions.json
  - reports/step4_entities_abbrevs_report.md

Does NOT modify lexicons/ or tools/build.py.
"""

import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell, tr_lower

HARMONY_TO_FLAG = {
    "back_unrounded": "B",
    "back_rounded": "O",
    "front_unrounded": "F",
    "front_rounded": "U",
}

VOWEL_TO_HARMONY = {
    "a": "back_unrounded", "ı": "back_unrounded", "â": "back_unrounded",
    "o": "back_rounded", "u": "back_rounded", "û": "back_rounded",
    "e": "front_unrounded", "i": "front_unrounded", "î": "front_unrounded",
    "ö": "front_rounded", "ü": "front_rounded",
}

# Disambiguating suffixes -> harmony class
SUF_TO_HARMONY = {
    "a": "back_unrounded", "ı": "back_unrounded", "ın": "back_unrounded", "nın": "back_unrounded",
    "ya": "back_unrounded", "yı": "back_unrounded", "da": "back_unrounded", "ta": "back_unrounded",
    "dan": "back_unrounded", "tan": "back_unrounded", "la": "back_unrounded", "yla": "back_unrounded",
    "lı": "back_unrounded", "lık": "back_unrounded", "cı": "back_unrounded", "dır": "back_unrounded",
    "tı": "back_unrounded", "dı": "back_unrounded", "daki": "back_unrounded", "taki": "back_unrounded",
    "u": "back_rounded", "un": "back_rounded", "nun": "back_rounded", "yu": "back_rounded",
    "du": "back_rounded", "tu": "back_rounded", "dur": "back_rounded", "tur": "back_rounded",
    "lu": "back_rounded", "luk": "back_rounded", "su": "back_rounded", "sun": "back_rounded",
    "e": "front_unrounded", "i": "front_unrounded", "in": "front_unrounded", "nin": "front_unrounded",
    "ye": "front_unrounded", "yi": "front_unrounded", "de": "front_unrounded", "te": "front_unrounded",
    "den": "front_unrounded", "ten": "front_unrounded", "le": "front_unrounded", "yle": "front_unrounded",
    "li": "front_unrounded", "lik": "front_unrounded", "ci": "front_unrounded", "dir": "front_unrounded",
    "ti": "front_unrounded", "di": "front_unrounded", "deki": "front_unrounded", "teki": "front_unrounded",
    "ü": "front_rounded", "ün": "front_rounded", "nün": "front_rounded", "yü": "front_rounded",
    "dü": "front_rounded", "tü": "front_rounded", "dür": "front_rounded", "tür": "front_rounded",
    "lü": "front_rounded", "lük": "front_rounded", "sü": "front_rounded", "cü": "front_rounded",
}

VOWEL_FINAL_SUFS = {"nın", "nin", "nun", "nün", "ya", "ye", "yı", "yi", "yu", "yü", "yla", "yle", "si", "sı", "su", "sü", "nda", "nde", "ndan", "nden"}
CONS_FINAL_SUFS = {"ın", "in", "un", "ün", "a", "e", "ı", "i", "u", "ü", "la", "le"}


def infer_surface_harmony(token: str) -> str:
    for ch in reversed(tr_lower(token)):
        if ch in VOWEL_TO_HARMONY:
            return VOWEL_TO_HARMONY[ch]
    return "front_unrounded"


def infer_corpus_harmony(top_suffixes: dict[str, int]) -> tuple[str | None, float, int, bool | None]:
    counts = Counter()
    vow_votes = 0
    cons_votes = 0
    for suf, cnt in top_suffixes.items():
        h = SUF_TO_HARMONY.get(suf)
        if h:
            counts[h] += cnt
        if suf in VOWEL_FINAL_SUFS:
            vow_votes += cnt
        elif suf in CONS_FINAL_SUFS:
            cons_votes += cnt
    tot = sum(counts.values())
    if tot == 0:
        return None, 0.0, 0, None
    best_h, best_c = counts.most_common(1)[0]
    ratio = best_c / tot
    ends_vow = None
    if vow_votes + cons_votes >= 20:
        if vow_votes / (vow_votes + cons_votes) >= 0.70:
            ends_vow = True
        elif cons_votes / (vow_votes + cons_votes) >= 0.70:
            ends_vow = False
    return best_h, ratio, tot, ends_vow


def reconcile_harmony(q_harm: str | None, b_item: dict | None, top_suffixes: dict[str, int], fallback_token: str) -> tuple[str, str, bool]:
    """Reconcile Corpus > high-margin Bilge > Qwen4 > surface vowel harmony."""
    corp_h, corp_ratio, corp_tot, _ = infer_corpus_harmony(top_suffixes)
    b_harm = b_item["bilge_harmony"] if b_item else None
    b_margin = b_item.get("gen_margin", 0.0) if b_item else 0.0
    b_agree = b_item.get("loc_gen_fb_agree", True) if b_item else True

    disagrees = bool(corp_h and corp_tot >= 50 and corp_ratio >= 0.80 and b_harm and corp_h != b_harm and b_margin >= 1.5)

    # Strong corpus wins unless it's tiny
    if corp_h and corp_tot >= 50 and corp_ratio >= 0.80:
        return corp_h, "corpus", disagrees
    if b_harm and (b_margin >= 1.5 or b_agree):
        return b_harm, "bilge", disagrees
    if corp_h and corp_tot >= 15 and corp_ratio >= 0.75:
        return corp_h, "corpus_low", disagrees
    if q_harm in HARMONY_TO_FLAG:
        return q_harm, "qwen4", disagrees
    return infer_surface_harmony(fallback_token), "surface", disagrees


def hunspell_check(tokens: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not tokens:
        return set()
    res = subprocess.run(
        [hunspell_bin, "-d", str(dict_path), "-G"],
        input="\n".join(tokens) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return set(res.stdout.splitlines())


def main() -> None:
    queue = json.loads((ROOT_DIR / "raw_data/step4_entities_queue.json").read_text(encoding="utf-8"))
    qwen = json.loads((ROOT_DIR / "raw_data/step4_qwen4_entities.json").read_text(encoding="utf-8"))
    bilge = json.loads((ROOT_DIR / "raw_data/step4_bilge_harmony.json").read_text(encoding="utf-8"))
    audit = json.loads((ROOT_DIR / "raw_data/step1_audit_report.json").read_text(encoding="utf-8"))
    bw = json.loads((ROOT_DIR / "lexicons/build_wordlists.json").read_text(encoding="utf-8"))
    dotted_abbrev_flags = bw.get("dotted_abbrev_flags", {})

    pq = {x["entity"]: x for x in queue["proper_entities"]}
    aq = {x["abbrev"]: x for x in queue["abbreviations"]}
    bh_proper = {x["token"]: x for x in bilge["items"] if x["kind"] == "proper"}
    bh_acro = {x["token"]: x for x in bilge["items"] if x["kind"] == "acronym"}

    # 1. Proper nouns, compound proper heads, spam/forbidden samples
    proper_cands = []
    compound_heads = []
    forbidden_samples = []
    spam_proper_samples = []
    proper_disagreements = []

    for r in qwen["proper_results"]:
        ent = r["entity"]
        cat = r.get("category")
        conf = r.get("confidence")
        q_info = pq.get(ent, {})
        freq = q_info.get("rejected_freq", 0)
        sufs = q_info.get("top_suffixes", {})
        has_lower = q_info.get("has_lower_in_dic", False)

        if cat == "proper_noun" and conf == "high":
            b_item = bh_proper.get(ent)
            harm, src, disagrees = reconcile_harmony(r.get("harmony"), b_item, sufs, ent)
            rec = {
                "entity": ent,
                "freq": freq,
                "has_lower_in_dic": has_lower,
                "harmony": harm,
                "flag_letter": HARMONY_TO_FLAG[harm],
                "harmony_source": src,
                "qwen_harmony": r.get("harmony"),
                "bilge_harmony": b_item["bilge_harmony"] if b_item else None,
                "bilge_margin": b_item["gen_margin"] if b_item else None,
                "top_suffixes": sufs,
                "examples": q_info.get("examples", []),
            }
            proper_cands.append(rec)
            if disagrees:
                proper_disagreements.append(rec)
        elif cat == "compound_proper_head" and conf == "high":
            compound_heads.append({
                "entity": ent,
                "lower": tr_lower(ent),
                "freq": freq,
                "has_lower_in_dic": has_lower,
                "examples": q_info.get("examples", []),
            })
        elif cat == "tdk_forbidden_apostrophe":
            forbidden_samples.append({"entity": ent, "freq": freq, "examples": q_info.get("examples", [])})
        elif cat == "spam_gambling_or_noise":
            spam_proper_samples.append({"entity": ent, "freq": freq, "examples": q_info.get("examples", [])})

    # 2. Acronyms & typo_abbrev REPs
    acronym_cands = []
    acronym_disagreements = []
    typo_abbrevs_raw = []
    spam_abbrev_samples = []

    for r in qwen["abbrev_results"]:
        abb = r["abbrev"]
        cat = r.get("category")
        conf = r.get("confidence")
        q_info = aq.get(abb, {})
        freq = q_info.get("total_freq", 0)
        sufs = q_info.get("top_suffixes", {})

        if cat == "valid_acronym" and conf == "high":
            b_item = bh_acro.get(abb)
            harm, src, disagrees = reconcile_harmony(r.get("harmony"), b_item, sufs, abb)
            _, _, _, corp_vow = infer_corpus_harmony(sufs)
            ends_vow = corp_vow if corp_vow is not None else (b_item["ends_vowel_sound"] if b_item else False)
            rec = {
                "abbrev": abb,
                "freq": freq,
                "in_abbrev_set": q_info.get("in_abbrev_set", False),
                "in_tr_dic": q_info.get("in_tr_dic", False),
                "harmony": harm,
                "flag_letter": HARMONY_TO_FLAG[harm],
                "harmony_source": src,
                "ends_vowel_sound": ends_vow,
                "qwen_harmony": r.get("harmony"),
                "bilge_harmony": b_item["bilge_harmony"] if b_item else None,
                "bilge_margin": b_item["gen_margin"] if b_item else None,
                "top_suffixes": sufs,
                "examples": q_info.get("examples", []),
            }
            acronym_cands.append(rec)
            if disagrees:
                acronym_disagreements.append(rec)
        elif cat == "typo_abbrev" and conf == "high" and r.get("correction"):
            typo_abbrevs_raw.append({
                "abbrev": abb,
                "correction": r["correction"].strip(),
                "freq": freq,
            })
        elif cat == "spam_or_noise":
            spam_abbrev_samples.append({"abbrev": abb, "freq": freq, "examples": q_info.get("examples", [])})

    # Validate typo_abbrev REPs against Hunspell across universal, tdk, dd
    hunspell_bin = find_hunspell()
    typo_srcs = [x["abbrev"] for x in typo_abbrevs_raw]
    typo_dsts = sorted({x["correction"] for x in typo_abbrevs_raw})
    uni_src_acc = hunspell_check(typo_srcs, hunspell_bin, ROOT_DIR / "tr")
    uni_dst_acc = hunspell_check(typo_dsts, hunspell_bin, ROOT_DIR / "tr")
    tdk_dst_acc = hunspell_check(typo_dsts, hunspell_bin, ROOT_DIR / "dist/turkspell-tdk/tr")
    dd_dst_acc = hunspell_check(typo_dsts, hunspell_bin, ROOT_DIR / "dist/turkspell-dd/tr")

    typo_abbrev_reps = []
    typo_abbrev_rejected = []
    for x in typo_abbrevs_raw:
        src, dst = x["abbrev"], x["correction"]
        if src != dst and src not in uni_src_acc and dst in uni_dst_acc and dst in tdk_dst_acc and dst in dd_dst_acc:
            typo_abbrev_reps.append({**x, "rule": f"REP {src} {dst}"})
        else:
            typo_abbrev_rejected.append({
                **x,
                "src_accepted": src in uni_src_acc,
                "dst_in_all_profiles": (dst in uni_dst_acc and dst in tdk_dst_acc and dst in dd_dst_acc),
            })

    # 3. Step 1 Audit verified fixes
    v_all = audit["categories"]["voicing"]["tier1_items"] + audit["categories"]["voicing"]["tier2_items"]
    v_only_a = [
        x for x in v_all
        if x["hunspell_state"] == "A" and x["delta_A_minus_B"] <= -6.0
    ]
    v_only_a_groups = Counter()
    for x in v_only_a:
        st = x["stem"]
        for suf in ("blast", "plast", "perest", "ticaret", "devlet", "iyet", "ist", "st", "kt", "nt", "rt", "pt"):
            if st.endswith(suf):
                v_only_a_groups[f"-{suf}"] += 1
                break
        else:
            v_only_a_groups[f"other (-{st[-1]})"] += 1

    # Inspect virtual voiced stems vs real verb collisions
    tr_dic_heads = {
        line.split("/", 1)[0]
        for line in (ROOT_DIR / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
        if line.strip()
    }
    v_both_b = [
        x for x in v_all
        if x["hunspell_state"] == "both"
        and x["count_B"] >= 500
        and x["count_A"] <= x["count_B"] * 0.01
        and x["delta_A_minus_B"] <= -10.0
    ]
    voicing_table = {"p": "b", "ç": "c", "t": "d", "k": "ğ", "g": "ğ"}
    virtual_voiced_collisions = []
    verb_homograph_voiced = []
    for x in v_both_b:
        st = x["stem"]
        v_st = (st[:-1] + voicing_table[st[-1]]) if st and st[-1] in voicing_table else ""
        if v_st and v_st in tr_dic_heads:
            virtual_voiced_collisions.append({**x, "virtual_stem": v_st})
        else:
            verb_homograph_voiced.append(x)

    v_only_b = [
        x for x in v_all
        if x["hunspell_state"] == "B" and x["delta_A_minus_B"] >= 6.0 and x["count_A"] >= 100
    ]

    ih_all = audit["categories"]["inverse_harmony"]["tier1_items"] + audit["categories"]["inverse_harmony"]["tier2_items"]
    ih_fixes = [x for x in ih_all if x["hunspell_state"] == "B" and x["delta_A_minus_B"] >= 6.0]

    ab_items = audit["categories"]["abbreviations"]["items"]
    ab_mismatches = [
        x for x in ab_items
        if not x["hunspell_accepts_best"] and (x["in_tdk"] or x["total_inflected_freq"] >= 50)
    ]

    dotted_missing_kc = sorted([
        k for k in dotted_abbrev_flags
        if k.islower() and "KC" not in dotted_abbrev_flags[k]
    ])

    proposed = {
        "counts": {
            "proper_nouns": len(proper_cands),
            "proper_new_to_dic": sum(1 for x in proper_cands if not x["has_lower_in_dic"]),
            "proper_lowercase_homograph": sum(1 for x in proper_cands if x["has_lower_in_dic"]),
            "compound_proper_heads": len(compound_heads),
            "acronyms": len(acronym_cands),
            "typo_abbrev_reps_verified": len(typo_abbrev_reps),
            "voicing_only_a_to_novoicing": len(v_only_a),
            "voicing_virtual_stem_leaks": len(virtual_voiced_collisions),
            "voicing_only_b_to_voicing": len(v_only_b),
            "inverse_harmony_fixes": len(ih_fixes),
            "abbrev_harmony_mismatches": len(ab_mismatches),
            "dotted_lowercase_missing_kc": len(dotted_missing_kc),
        },
        "proper_nouns": sorted(proper_cands, key=lambda x: -x["freq"]),
        "proper_harmony_disagreements": proper_disagreements,
        "compound_proper_heads": sorted(compound_heads, key=lambda x: -x["freq"]),
        "acronyms": sorted(acronym_cands, key=lambda x: -x["freq"]),
        "acronym_harmony_disagreements": acronym_disagreements,
        "typo_abbrev_reps": typo_abbrev_reps,
        "typo_abbrev_rejected": typo_abbrev_rejected,
        "step1_audit_fixes": {
            "voicing_only_a_groups": dict(v_only_a_groups.most_common()),
            "voicing_only_a_to_novoicing": sorted(v_only_a, key=lambda x: x["delta_A_minus_B"]),
            "voicing_virtual_stem_leaks": virtual_voiced_collisions,
            "voicing_verb_homograph_note": verb_homograph_voiced,
            "voicing_only_b_to_voicing": v_only_b,
            "inverse_harmony_fixes": sorted(ih_fixes, key=lambda x: -x["delta_A_minus_B"]),
            "abbrev_harmony_mismatches": sorted(ab_mismatches, key=lambda x: -x["total_inflected_freq"]),
            "dotted_lowercase_missing_kc": dotted_missing_kc,
        },
        "spam_or_rejected_samples": {
            "spam_gambling_or_noise": sorted(spam_proper_samples, key=lambda x: -x["freq"])[:30],
            "tdk_forbidden_apostrophe": sorted(forbidden_samples, key=lambda x: -x["freq"])[:30],
            "spam_abbrev_or_noise": sorted(spam_abbrev_samples, key=lambda x: -x["freq"])[:30],
        },
    }

    out_json = ROOT_DIR / "raw_data/step4_proposed_additions.json"
    out_json.write_text(json.dumps(proposed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write Markdown report
    c = proposed["counts"]
    lines = [
        "# Turkspell Step 4 Phase 4A Report: Entity, Abbreviation & Step 1 Audit Synthesis",
        "",
        "> **Status**: Phase 4A proposal generated (review-only; `lexicons/` and `tools/build.py` NOT modified yet).",
        "",
        "## 1. Mined Candidate Counts",
        f"- **Proper Nouns (Qwen4 high-conf)**: **{c['proper_nouns']:,}** (`{c['proper_new_to_dic']:,}` not lowercase in `tr.dic`, `{c['proper_lowercase_homograph']:,}` lowercase homographs)",
        f"- **Compound Proper Headwords (Qwen4 high-conf)**: **{c['compound_proper_heads']:,}** (e.g., `Bölgesi`, `Günü`, `İlçesi`, `Bayramı`, `Bey`, `Paşa`)",
        f"- **Acronyms (Qwen4 high-conf)**: **{c['acronyms']:,}** (reconciled via Corpus suffixes + `Bilge-9B-base` 12-way scoring)",
        f"- **Typo-Abbrev `REP`s (verified in all 3 profiles)**: **{c['typo_abbrev_reps_verified']:,}** (out of `{len(typo_abbrevs_raw)}` Qwen4 high-conf)",
        f"- **Dotted Lowercase Abbrevs missing `KC` (`KEEPCASE`)**: **{c['dotted_lowercase_missing_kc']:,}** (fixes `VB.`, `VD.`, `VS.`, `YY.`, `SF.`, `BKZ.`, etc.)",
        "",
        "## 2. Step 1 Audit High-Confidence Fixes",
        f"- **Voicing ONLY-A -> NoVoicing (`Bilge <= -6.0`)**: **{c['voicing_only_a_to_novoicing']:,}** (`{dict(v_only_a_groups.most_common())}`)",
        f"- **Spurious Virtual Voiced Stems (`teşkilad`, `kontrasd`, etc.)**: **{c['voicing_virtual_stem_leaks']:,}**",
        f"- **Voicing ONLY-B -> Voicing (`A >= 100, Bilge >= +6.0`)**: **{c['voicing_only_b_to_voicing']:,}** (`{[x['stem'] for x in v_only_b]}`)",
        f"- **InverseHarmony B -> A (`Bilge >= +6.0`)**: **{c['inverse_harmony_fixes']:,}** (`{[x['stem'] for x in ih_fixes]}`)",
        f"- **Existing Abbrev Harmony Mismatches (`TDK or freq >= 50`)**: **{c['abbrev_harmony_mismatches']:,}**",
        "",
        "## 3. Top Proper Noun Candidates (Top 20)",
        "| Entity | Freq | Lower in dic? | Final Harmony | Source | Bilge | Top Corpus Suffixes |",
        "|---|---:|:---:|:---:|:---:|:---:|---|",
    ]
    for x in proposed["proper_nouns"][:20]:
        sufs = ", ".join(f"`{k}`:{v}" for k, v in list(x["top_suffixes"].items())[:3])
        lines.append(
            f"| `{x['entity']}` | {x['freq']:,} | {'yes' if x['has_lower_in_dic'] else 'no'} | "
            f"`{x['harmony']}` (`{x['flag_letter']}`) | `{x['harmony_source']}` | `{x['bilge_harmony'] or '-'}` | {sufs} |"
        )

    lines.extend([
        "",
        "## 4. Top Acronym Candidates (Top 20)",
        "| Acronym | Freq | Final Harmony | Vowel End? | Source | Qwen4 | Bilge | Top Corpus Suffixes |",
        "|---|---:|:---:|:---:|:---:|:---:|:---:|---|",
    ])
    for x in proposed["acronyms"][:20]:
        sufs = ", ".join(f"`{k}`:{v}" for k, v in list(x["top_suffixes"].items())[:3])
        lines.append(
            f"| `{x['abbrev']}` | {x['freq']:,} | `{x['harmony']}` (`{x['flag_letter']}`) | "
            f"{'yes' if x['ends_vowel_sound'] else 'no'} | `{x['harmony_source']}` | `{x['qwen_harmony']}` | `{x['bilge_harmony']}` | {sufs} |"
        )

    lines.extend([
        "",
        "## 5. Top Compound Proper Headwords (Top 20)",
        "| Headword | Lowercase | Freq | Lower in dic? | Examples |",
        "|---|---|---:|:---:|---|",
    ])
    for x in proposed["compound_proper_heads"][:20]:
        lines.append(f"| `{x['entity']}` | `{x['lower']}` | {x['freq']:,} | {'yes' if x['has_lower_in_dic'] else 'no'} | {', '.join(x['examples'][:2])} |")

    lines.extend([
        "",
        "## 6. Verified Typo-Abbrev `REP`s",
        "| Rule | Freq |",
        "|---|---:|",
    ])
    for x in proposed["typo_abbrev_reps"][:25]:
        lines.append(f"| `{x['rule']}` | {x['freq']:,} |")

    lines.extend([
        "",
        "## 7. Filtered Spam / Forbidden Apostrophe Samples (Audit Precision Check)",
        "- **Gambling / Spam / Noise**: " + ", ".join(f"`{x['entity']}` ({x['freq']:,})" for x in proposed["spam_or_rejected_samples"]["spam_gambling_or_noise"][:15]),
        "- **TDK-Forbidden Apostrophes**: " + ", ".join(f"`{x['entity']}` ({x['freq']:,})" for x in proposed["spam_or_rejected_samples"]["tdk_forbidden_apostrophe"][:15]),
        "- **Abbrev Spam / Noise**: " + ", ".join(f"`{x['abbrev']}` ({x['freq']:,})" for x in proposed["spam_or_rejected_samples"]["spam_abbrev_or_noise"][:15]),
        "",
    ])

    out_md = ROOT_DIR / "reports/step4_entities_abbrevs_report.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"[DONE] Saved {out_json} and {out_md}")
    for k, v in c.items():
        print(f"  {k:32s}: {v}")
    print(f"  virtual_voiced_collisions ({len(virtual_voiced_collisions)}):", [(x["stem"], x["virtual_stem"]) for x in virtual_voiced_collisions])


if __name__ == "__main__":
    main()
