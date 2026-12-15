"""
tools/synthesize_step5_candidates.py
====================================
Step 5 Phase 5A Synthesis:
Combines:
  - raw_data/step5_vocab_queue.json
  - raw_data/step5_qwen4_lexicon.json
  - raw_data/step5_bilge_verified.json
  - raw_data/fineweb2_full_vocab_freq.json.gz
  - tr.dic, bad_stems.json, build_wordlists.json, tests/test_overgeneration.py
into:
  - raw_data/step5_proposed_lexicon.json
  - reports/step5_lexicon_expansion_report.md

Does NOT modify lexicons/ or tools/build.py.
"""

import ast
import gzip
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
from build_common import find_hunspell, tr_lower, tr_title

HAT_STRIP = str.maketrans({"â": "a", "î": "i", "û": "u", "Â": "A", "Î": "I", "Û": "U"})
UNVOICE = {"d": "t", "b": "p", "c": "ç", "ğ": "k"}

# Known slang / truncated / non-TDK / proper leaks to always drop or move
EXTRA_EXCLUDE_LEMMAS = {
    "halbu", "çet", "kilou", "standard", "fetullahçı", "fetöcü", "sakso", "porno",
    "erotik", "seks", "amcık", "yarrak", "orospu", "göt", "siktir", "piç", "pezevenk",
    "kahpe", "fahişe", "zenci", "kürd", "murad", "ahmed", "mehmed", "rab",
    "rabbim", "rabbimiz", "hakk", "teâlâ", "islâm", "âyet", "ilâhî",
}


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def extract_overgen_illegal_tokens() -> set[str]:
    bad = set()
    p = ROOT_DIR / "tests/test_overgeneration.py"
    if not p.exists():
        return bad
    tree = ast.parse(p.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            w = node.value.strip()
            if w and " " not in w and "." not in w:
                bad.add(tr_lower(w))
    return bad


def hunspell_accepted(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not words:
        return set()
    acc = set()
    for i in range(0, len(words), 40000):
        chunk = words[i : i + 40000]
        res = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-G"],
            input="\n".join(chunk) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        acc.update(res.stdout.splitlines())
    return acc


def find_compound_split(lem: str, lower_dic_words: set[str]) -> tuple[str, str] | None:
    if len(lem) < 6:
        return None
    for idx in range(3, len(lem) - 2):
        w1, w2 = lem[:idx], lem[idx:]
        if w1 in lower_dic_words and w2 in lower_dic_words:
            return w1, w2
    return None


def main() -> None:
    hunspell_bin = find_hunspell()
    assert hunspell_bin, "hunspell binary not found"

    queue_items = json.loads((ROOT_DIR / "raw_data/step5_vocab_queue.json").read_text(encoding="utf-8"))["items"]
    freq_map = {x["word"]: x["freq"] for x in queue_items}
    qwen_res = json.loads((ROOT_DIR / "raw_data/step5_qwen4_lexicon.json").read_text(encoding="utf-8"))["results"]
    bilge_map = json.loads((ROOT_DIR / "raw_data/step5_bilge_verified.json").read_text(encoding="utf-8"))["lemmas"]
    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        v_ge5 = json.load(f)["vocab_ge5"]

    bad_stems = {tr_lower(x) for x in json.loads((ROOT_DIR / "lexicons/bad_stems.json").read_text(encoding="utf-8"))}
    bw = json.loads((ROOT_DIR / "lexicons/build_wordlists.json").read_text(encoding="utf-8"))
    mandatory_unhatted = {tr_lower(v) for v in bw.get("mandatory_hatted_words", {}).values()}
    custom_names = {x["lemma"] for x in json.loads((ROOT_DIR / "lexicons/custom_names.json").read_text(encoding="utf-8"))}
    overgen_illegal = extract_overgen_illegal_tokens()

    # Load active tr.dic stems
    dic_heads = set()
    dic_lower_all = set()
    dic_lower_hat_stripped = set()
    with open(ROOT_DIR / "tr.dic", encoding="utf-8") as f:
        next(f, None)
        for line in f:
            h = line.rstrip("\n").split("/", 1)[0]
            if h:
                dic_heads.add(h)
                if h.islower() and h.isalpha():
                    dic_lower_all.add(h)
                    dic_lower_hat_stripped.add(h.translate(HAT_STRIP))

    # Also collect recognized lowercase words up to len 16 in v_ge5 for compound split check
    common_ge20 = [w for w, c in v_ge5.items() if c >= 20 and w.islower() and w.isalpha() and 3 <= len(w) <= 16]
    acc_common = hunspell_accepted(common_ge20, hunspell_bin, ROOT_DIR / "tr")
    lower_valid_vocab = dic_lower_all | acc_common

    # 1. Group Qwen4 high-conf valid_turkish_lemma
    grouped = {}
    for r in qwen_res:
        if r.get("category") != "valid_turkish_lemma" or r.get("confidence") != "high":
            continue
        lem = (r.get("lemma") or "").strip().lower()
        pos = r.get("pos") or "Noun"
        if not lem or not lem.isalpha() or len(lem) < 3 or pos not in ("Noun", "Adjective", "Verb", "Adverb"):
            continue
        rec = grouped.setdefault(lem, {
            "lemma": lem,
            "pos": pos,
            "qwen_attrs": set(),
            "tdk_compatible": bool(r.get("tdk_compatible")),
            "total_freq": 0,
            "forms": Counter(),
        })
        w = r["word"]
        f_w = freq_map.get(w, v_ge5.get(w, 0))
        rec["total_freq"] += f_w
        rec["forms"][w] += f_w
        rec["qwen_attrs"].update(r.get("attributes") or [])
        if r.get("tdk_compatible"):
            rec["tdk_compatible"] = True

    # Batch-check Hunspell acceptance of candidate lemmas & hat-stripped variants
    all_lems = sorted(grouped.keys())
    all_hat_stripped = sorted({l.translate(HAT_STRIP) for l in all_lems})
    acc_lems = hunspell_accepted(all_lems, hunspell_bin, ROOT_DIR / "tr")
    acc_stripped = hunspell_accepted(all_hat_stripped, hunspell_bin, ROOT_DIR / "tr")

    # 2. Audit & reconcile each lemma candidate
    clean_lemmas = []
    excluded_buckets = Counter()
    splittable_compounds = []
    low_plausibility_audit = []
    bilge_corrections = []

    for lem, rec in sorted(grouped.items(), key=lambda kv: -kv[1]["total_freq"]):
        stripped = lem.translate(HAT_STRIP)
        if lem in EXTRA_EXCLUDE_LEMMAS or lem in bad_stems or stripped in bad_stems:
            excluded_buckets["bad_or_excluded_list"] += 1
            continue
        if lem in overgen_illegal or stripped in overgen_illegal:
            excluded_buckets["overgeneration_illegal"] += 1
            continue
        if lem in mandatory_unhatted:
            excluded_buckets["mandatory_hatted_unhatted_form"] += 1
            continue
        if lem in acc_lems or stripped in acc_stripped or stripped in dic_lower_hat_stripped:
            excluded_buckets["already_accepted_or_hat_clone"] += 1
            continue
        # Voicing stems mapped to virtual voiced stem (like kayt -> kayıt, standard -> standart)
        if lem[-1] in UNVOICE and (lem[:-1] + UNVOICE[lem[-1]]) in dic_lower_all:
            excluded_buckets["voiced_variant_of_existing_stem"] += 1
            continue
        # Check inflected-suffix leakage: if all observed corpus forms start with an existing stem + short suffix
        split = find_compound_split(lem, lower_valid_vocab)
        if split and rec["pos"] != "Verb":
            splittable_compounds.append({
                "lemma": lem,
                "split": f"{split[0]} + {split[1]}",
                "freq": rec["total_freq"],
                "pos": rec["pos"],
                "forms": [w for w, _ in rec["forms"].most_common(4)],
            })
            excluded_buckets["splittable_compound_held_for_audit"] += 1
            continue

        binfo = bilge_map.get(lem, {})
        plaus = binfo.get("plausibility_mean", -99.0)
        if plaus < -7.25 and rec["total_freq"] < 1500:
            low_plausibility_audit.append({"lemma": lem, "freq": rec["total_freq"], "plausibility": plaus})
            excluded_buckets["low_bilge_plausibility"] += 1
            continue

        # Reconcile attributes: Bilge strong evidence overrides Qwen4
        attrs = set(rec["qwen_attrs"])
        if "voicing" in binfo:
            vd = binfo["voicing"]["delta_A_minus_B"]
            if vd >= 3.0:
                if "NoVoicing" in attrs:
                    bilge_corrections.append({"lemma": lem, "type": "Voicing (+)", "delta": vd, "qwen": sorted(attrs)})
                attrs.discard("NoVoicing")
                attrs.add("Voicing")
            elif vd <= -5.0:
                if "Voicing" in attrs or lem.endswith(("st", "kt", "pt", "nt", "rt", "park", "ment")):
                    if "Voicing" in attrs:
                        bilge_corrections.append({"lemma": lem, "type": "NoVoicing (-)", "delta": vd, "qwen": sorted(attrs)})
                attrs.discard("Voicing")
                attrs.add("NoVoicing")

        if "inverse_harmony" in binfo:
            ihd = binfo["inverse_harmony"]["delta_A_minus_B"]
            if ihd >= 3.5:
                if "InverseHarmony" not in attrs:
                    bilge_corrections.append({"lemma": lem, "type": "InverseHarmony (+)", "delta": ihd, "qwen": sorted(attrs)})
                attrs.add("InverseHarmony")
            elif ihd <= -3.0 and "InverseHarmony" in attrs:
                bilge_corrections.append({"lemma": lem, "type": "No InverseHarmony (-)", "delta": ihd, "qwen": sorted(attrs)})
                attrs.discard("InverseHarmony")

        if "compound_p3sg" in binfo:
            p3d = binfo["compound_p3sg"]["delta_A_minus_B"]
            if p3d >= 3.5:
                attrs.add("CompoundP3sg")
            elif p3d <= -2.0 and "CompoundP3sg" in attrs:
                attrs.discard("CompoundP3sg")

        # Keep valid attributes subset
        clean_attrs = sorted(a for a in attrs if a in {"Voicing", "NoVoicing", "InverseHarmony", "CompoundP3sg", "LastVowelDrop", "Doubling"})

        clean_lemmas.append({
            "lemma": lem,
            "pos": rec["pos"],
            "attributes": clean_attrs,
            "tdk_compatible": rec["tdk_compatible"],
            "total_freq": rec["total_freq"],
            "plausibility_mean": plaus,
            "forms": [{"word": w, "freq": c} for w, c in rec["forms"].most_common(6)],
            "bilge": {k: binfo[k] for k in ("voicing", "inverse_harmony", "compound_p3sg") if k in binfo},
        })

    # 3. Also aggregate Qwen4 high-conf valid_turkish_proper not yet in custom_names
    VOICED_PROPER_EXCLUDE = {
        "Ahmed", "Mehmed", "Murad", "Mahmud", "Davud", "Mesud", "Yakub", "Zeyneb",
        "Halid", "Semerkand", "Kürd", "Keykubad", "Hamid", "Bağdad", "Said",
        "Abdülhamid", "Abdülmecid", "Talib", "Kutub", "Rüşd",
    }
    proper_agg = defaultdict(lambda: {"freq": 0, "words": []})
    for r in qwen_res:
        if r.get("category") != "valid_turkish_proper" or r.get("confidence") != "high":
            continue
        lem = (r.get("lemma") or "").strip()
        if not lem or not lem[0].isupper() or not lem.isalpha() or len(lem) < 3:
            continue
        if lem in custom_names or lem in VOICED_PROPER_EXCLUDE:
            continue
        w = r["word"]
        f_w = freq_map.get(w, v_ge5.get(w, 0))
        proper_agg[lem]["freq"] += f_w
        if len(proper_agg[lem]["words"]) < 4:
            proper_agg[lem]["words"].append(w)

    proper_cands = [
        {"lemma": k, "total_freq": v["freq"], "forms": v["words"]}
        for k, v in sorted(proper_agg.items(), key=lambda kv: -kv[1]["freq"])
        if v["freq"] >= 300
    ]

    # 4. Precision audit samples of filtered noise & typos
    typo_samples = sorted(
        [{"word": r["word"], "freq": freq_map.get(r["word"], 0)} for r in qwen_res if r.get("category") == "typo_or_non_tdk"],
        key=lambda x: -x["freq"],
    )[:30]
    spam_samples = sorted(
        [{"word": r["word"], "freq": freq_map.get(r["word"], 0)} for r in qwen_res if r.get("category") == "foreign_spam_or_slang"],
        key=lambda x: -x["freq"],
    )[:30]

    pos_counts = Counter(x["pos"] for x in clean_lemmas)
    tdk_cnt = sum(1 for x in clean_lemmas if x["tdk_compatible"])
    total_tokens_covered = sum(x["total_freq"] for x in clean_lemmas) + sum(x["total_freq"] for x in proper_cands)

    proposed = {
        "counts": {
            "clean_lemmas": len(clean_lemmas),
            "tdk_compatible_lemmas": tdk_cnt,
            "universal_only_lemmas": len(clean_lemmas) - tdk_cnt,
            "proper_nouns_ge300": len(proper_cands),
            "total_corpus_tokens_covered": total_tokens_covered,
            "splittable_compounds_held": len(splittable_compounds),
            "bilge_attribute_corrections": len(bilge_corrections),
            "pos_breakdown": dict(pos_counts.most_common()),
            "excluded_buckets": dict(excluded_buckets.most_common()),
        },
        "clean_lemmas": clean_lemmas,
        "proper_nouns": proper_cands,
        "splittable_compounds_audit": sorted(splittable_compounds, key=lambda x: -x["freq"]),
        "bilge_attribute_corrections": bilge_corrections,
        "low_plausibility_audit": low_plausibility_audit,
        "filtered_samples": {"typo_or_non_tdk": typo_samples, "foreign_spam_or_slang": spam_samples},
    }

    out_json = ROOT_DIR / "raw_data/step5_proposed_lexicon.json"
    out_json.write_text(json.dumps(proposed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write Markdown report
    c = proposed["counts"]
    lines = [
        "# Turkspell Step 5 Phase 5A Report: FineWeb-2 Lexicon Expansion & Bilge Verification",
        "",
        "> **Status**: Phase 5A proposal generated (review-only; `lexicons/` and `tools/build.py` NOT modified yet).",
        "",
        "## 1. Pipeline Summary",
        f"- **Queue Adjudicated (`Qwen4-35B-A3B-FP8`, H100)**: `20,000 / 20,000` (`0` retry failures)",
        f"- **Clean Missing Turkish Lemmas (`clean_lemmas`)**: **{c['clean_lemmas']:,}** (`{c['tdk_compatible_lemmas']:,}` `tdk_compatible`, `{c['universal_only_lemmas']:,}` `universal`-only)",
        f"- **POS Breakdown**: " + ", ".join(f"`{k}`: {v:,}" for k, v in pos_counts.most_common()),
        f"- **Additional Lowercased Turkish Proper Nouns (`freq >= 300`)**: **{c['proper_nouns_ge300']:,}**",
        f"- **Corpus Token Frequency Covered (FineWeb-2 1.12B tokens)**: **{c['total_corpus_tokens_covered']:,}** occurrences",
        f"- **Bilge-9B-base Attribute Corrections**: **{c['bilge_attribute_corrections']:,}** | **Splittable Compounds Held for Audit**: **{c['splittable_compounds_held']:,}**",
        f"- **Excluded During Hygiene Filtering**: `{dict(excluded_buckets.most_common())}`",
        "",
        "## 2. Top 40 Missing Turkish Lemmas (Clean & Bilge-Verified)",
        "| Lemma | POS | Corpus Freq | Attributes | TDK? | Plaus | Top Observed Forms |",
        "|---|---|---:|---|:---:|---:|---|",
    ]
    for x in clean_lemmas[:40]:
        fstr = ", ".join(f"`{f['word']}`" for f in x["forms"][:3])
        astr = ", ".join(x["attributes"]) if x["attributes"] else "-"
        lines.append(
            f"| `{x['lemma']}` | {x['pos']} | {x['total_freq']:,} | `{astr}` | "
            f"{'yes' if x['tdk_compatible'] else 'no'} | {x['plausibility_mean']:.2f} | {fstr} |"
        )

    lines.extend([
        "",
        "## 3. Bilge-9B-base Attribute Corrections vs Qwen4 (Top 25)",
        "| Lemma | Fix | Bilge Δ | Qwen4 Prior |",
        "|---|---|---:|---|",
    ])
    for x in sorted(bilge_corrections, key=lambda r: -abs(r["delta"]))[:25]:
        lines.append(f"| `{x['lemma']}` | {x['type']} | `{x['delta']:+.2f}` | `{x['qwen']}` |")

    lines.extend([
        "",
        "## 4. Splittable Compounds Held Out (Preventing Compound-Segmentation Leaks, Top 25)",
        "| Token | Split | Corpus Freq | Observed Forms |",
        "|---|---|---:|---|",
    ])
    for x in proposed["splittable_compounds_audit"][:25]:
        lines.append(f"| `{x['lemma']}` | `{x['split']}` | {x['freq']:,} | {', '.join(x['forms'][:3])} |")

    lines.extend([
        "",
        "## 5. Top 25 Proper Nouns Mined from Lowercased Web Tokens (`freq >= 300`)",
        "| Proper Noun | Corpus Freq | Observed Tokens |",
        "|---|---:|---|",
    ])
    for x in proper_cands[:25]:
        lines.append(f"| `{x['lemma']}` | {x['total_freq']:,} | {', '.join(x['forms'][:3])} |")

    lines.extend([
        "",
        "## 6. Filtered Noise & Typo Samples (Precision Check)",
        "- **Typo / Non-TDK / Unhatted**: " + ", ".join(f"`{x['word']}` ({x['freq']:,})" for x in typo_samples[:20]),
        "- **Foreign / Spam / Slang**: " + ", ".join(f"`{x['word']}` ({x['freq']:,})" for x in spam_samples[:20]),
        "",
    ])

    out_md = ROOT_DIR / "reports/step5_lexicon_expansion_report.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")

    print(f"[DONE] Saved {out_json} and {out_md}")
    for k, v in c.items():
        print(f"  {k:32s}: {v}")


if __name__ == "__main__":
    main()
