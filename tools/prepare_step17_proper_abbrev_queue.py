"""
tools/prepare_step17_proper_abbrev_queue.py
===========================================
Step 17 Phase 17A — Step 1 (review-only):
Builds raw_data/step17_queue.json covering 5 zero-leakage tracks using ONLY
workspace files (dist/turkspell-{universal,tdk}/tr.{dic,aff}, lexicons/*,
raw_data/tdk_words.txt, raw_data/dil_dernegi_words.txt,
raw_data/fineweb2_full_vocab_freq.json.gz, raw_data/step1_mined_entities_abbrevs.json).

Zero reads from c:\\gemini\\turkspell-benchmarks.
Zero edits to any tracked repo file.
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
from build_common import find_hunspell, tr_lower, tr_title  # noqa: E402
import utf8_flag_mapping as ufm  # noqa: E402

HUNSPELL = find_hunspell() or "hunspell"
UNI_DICT = ROOT / "dist" / "turkspell-universal" / "tr"
TDK_DICT = ROOT / "dist" / "turkspell-tdk" / "tr"

FLAG_MAP = next(
    v for v in vars(ufm).values()
    if isinstance(v, dict) and len(v) > 50 and all(isinstance(a, str) and isinstance(b, str) for a, b in v.items())
)
INV_FLAG = {v: k for k, v in FLAG_MAP.items()}

PROPER_FLAG_PREFIXES = ("p",)
PLAIN_NOUN_FLAGS = {
    "L1", "L2", "N1", "N2", "N3", "N4", "n1", "n2", "n3", "n4",
    "DA", "AC", "AB", "IN", "PB", "PF", "B1", "B2", "B3", "B4",
    "F1", "F2", "F3", "F4", "P1", "P2", "P3", "P4", "P5", "P6",
    "P7", "P8", "PM", "PO", "PP", "PQ", "PN", "PR", "PW", "PZ",
    "PS", "PT", "PU", "PV", "C1", "C2", "C3", "C4",
}

JUNK_SUBSTR = (
    "bet", "casino", "slot", "bahis", "poker", "rulet", "jackpot", "bonus",
    "sweet", "deneme", "yatirim", "cevrim", "escort", "porno", "sex", "xxx",
    "http", "www.", ".com", ".net", ".org", ".tr", ".io", ".co", ".gov", ".edu",
)

DOTTED_HARMONY_GROUPS = {
    "N5": "front_unrounded",
    "N6": "back_unrounded",
    "N7": "front_rounded",
    "N8": "back_rounded",
    "N9": "front_unrounded",
    "NA": "back_rounded",
    "NB": "back_unrounded",
    "NC": "front_unrounded",
    "ND": "front_rounded",
}


def run_hunspell_l(words: list[str], dict_path: Path) -> set[str]:
    if not words:
        return set()
    p = subprocess.run(
        [HUNSPELL, "-d", str(dict_path), "-l"],
        input="\n".join(words) + "\n",
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    if p.returncode != 0:
        raise RuntimeError(f"hunspell -l failed on {dict_path}: {p.stderr[:300]}")
    return {l.strip() for l in p.stdout.splitlines() if l.strip()}


def run_hunspell_a(words: list[str], dict_path: Path, chunk_size: int = 400) -> dict[str, tuple[bool, list[str]]]:
    """Returns {word: (accepted, suggestions)}."""
    out: dict[str, tuple[bool, list[str]]] = {}
    for start in range(0, len(words), chunk_size):
        chunk = words[start : start + chunk_size]
        p = subprocess.run(
            [HUNSPELL, "-d", str(dict_path), "-a"],
            input="\n".join(chunk) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
        )
        if p.returncode != 0:
            raise RuntimeError(f"hunspell -a failed on {dict_path}: {p.stderr[:300]}")
        # Each non-empty line group separated by blank line corresponds to one input word
        idx = 0
        for line in p.stdout.splitlines():
            s = line.strip()
            if not s:
                idx += 1
                continue
            if s.startswith("@"):
                continue
            if idx >= len(chunk):
                continue
            w = chunk[idx]
            if w in out:
                continue
            if s.startswith(("*", "+", "-")):
                out[w] = (True, [])
            elif s.startswith("&"):
                parts = s.split(":", 1)
                sugs = [x.strip() for x in parts[1].split(",") if x.strip()] if len(parts) > 1 else []
                out[w] = (False, sugs)
            elif s.startswith(("#", "?")):
                out[w] = (False, [])
        for w in chunk:
            if w not in out:
                out[w] = (True, [])
    return out


def load_dic_entries(dic_path: Path) -> list[tuple[str, list[str]]]:
    entries = []
    for raw in dic_path.read_text(encoding="utf-8").splitlines()[1:]:
        line = raw.strip()
        if not line:
            continue
        head = line.split("\t", 1)[0]
        w, fls = (head.split("/", 1) + [""])[:2]
        entries.append((w, [INV_FLAG.get(c, c) for c in fls]))
    return entries


def main():
    print("[*] Loading lexicons, dictionaries, and FineWeb-2 artifacts...")
    uni_entries = load_dic_entries(Path(f"{UNI_DICT}.dic"))
    tdk_entries = load_dic_entries(Path(f"{TDK_DICT}.dic"))
    uni_words = {w for w, _ in uni_entries}
    tdk_words_dic = {w for w, _ in tdk_entries}

    names_raw = json.loads((ROOT / "lexicons" / "custom_names.json").read_text(encoding="utf-8"))
    abbrevs_raw = json.loads((ROOT / "lexicons" / "custom_abbreviations.json").read_text(encoding="utf-8"))
    modern_raw = json.loads((ROOT / "lexicons" / "modern_turkish_lexicon.json").read_text(encoding="utf-8"))
    zemb_raw = json.loads((ROOT / "lexicons" / "zemberek_lexicon.json").read_text(encoding="utf-8"))
    bw = json.loads((ROOT / "lexicons" / "build_wordlists.json").read_text(encoding="utf-8"))

    tdk_auth = {l.strip() for l in (ROOT / "raw_data" / "tdk_words.txt").read_text(encoding="utf-8").splitlines() if l.strip()}
    dd_auth = {l.strip() for l in (ROOT / "raw_data" / "dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines() if l.strip()}

    tdk_auth_lc = {tr_lower(w) for w in tdk_auth}
    dd_auth_lc = {tr_lower(w) for w in dd_auth}
    tdk_auth_has_exact_lc = {w for w in tdk_auth if w == tr_lower(w) and " " not in w}
    dd_auth_has_exact_lc = {w for w in dd_auth if w == tr_lower(w) and " " not in w}

    name_lemmas = {x["lemma"] for x in names_raw}
    name_lc_map: dict[str, list[str]] = defaultdict(list)
    for x in names_raw:
        if " " not in x["lemma"]:
            name_lc_map[tr_lower(x["lemma"])].append(x["lemma"])

    abbrev_lemmas = {x["lemma"] for x in abbrevs_raw}
    abbrev_upper_map: dict[str, list[str]] = defaultdict(list)
    for x in abbrevs_raw:
        lem = x["lemma"]
        if " " not in lem and "." not in lem and "'" not in lem and lem.isupper() and len(lem) >= 2:
            abbrev_upper_map[tr_lower(lem)].append(lem)

    modern_lemmas = {x["lemma"] for x in modern_raw}
    zemb_lemmas = {x["lemma"] for x in zemb_raw} if isinstance(zemb_raw, list) else set(zemb_raw.keys())
    pure_proper = set(bw.get("pure_proper_nouns", []))

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw_data = json.load(f)
    fw_vocab: dict[str, int] = fw_data.get("vocab_ge5", {}) or fw_data.get("lower_freq", {})
    if not fw_vocab:
        for k, v in fw_data.items():
            if isinstance(v, dict) and len(v) > 100000:
                fw_vocab = v
                break
    fw_stems: dict[str, int] = fw_data.get("stem_freqs", {})
    print(f"  Loaded FW2 vocab={len(fw_vocab):,}, stems={len(fw_stems):,}")

    s1 = json.loads((ROOT / "raw_data" / "step1_mined_entities_abbrevs.json").read_text(encoding="utf-8"))
    s1_entities: list[dict] = s1["rejected_proper_entities"]
    s1_abbrevs: list[dict] = s1["rejected_abbrev_inflections"]
    fw_entity_freq = {e["entity"]: e["total_freq"] for e in s1_entities}
    fw_entity_lc_freq: Counter[str] = Counter()
    for e in s1_entities:
        fw_entity_lc_freq[tr_lower(e["entity"])] += e["total_freq"]

    # =========================================================================
    # TRACK 1: Pre-inflected apostrophe lemmas in universal & tdk tr.dic
    # =========================================================================
    print("[*] Track 1: Auditing pre-inflected apostrophe lemmas...")
    apos_entries = [(w, fls) for w, fls in uni_entries if "'" in w]
    src_counts = Counter()
    apos_with_p = []
    double_apos_probes = []
    title_clone_of_upper = []
    apos_samples = []
    upper_apos_set = {w for w, _ in apos_entries if w.split("'")[0].isupper()}

    for w, fls in apos_entries:
        base, suf = w.split("'", 1)
        has_p = any(f.startswith("p") for f in fls)
        srcs = []
        if w in name_lemmas:
            srcs.append("custom_names")
        if w in abbrev_lemmas:
            srcs.append("custom_abbrevs")
        if w in modern_lemmas:
            srcs.append("modern")
        if w in zemb_lemmas:
            srcs.append("zemberek")
        if w in tdk_auth:
            srcs.append("tdk_words")
        if w in dd_auth:
            srcs.append("dd_words")
        if not srcs:
            # Check case-folded match in custom_abbrevs/names
            if any(tr_lower(x) == tr_lower(w) for x in ()):
                srcs.append("folded")
            elif f"{base.upper()}'{suf}" in abbrev_lemmas or f"{base.upper()}'{suf}" in upper_apos_set:
                srcs.append("title_clone_of_upper_abbrev")
                title_clone_of_upper.append(w)
            elif w[0].isupper() and tr_lower(w) in {tr_lower(x) for x in ()}:
                srcs.append("title_clone")
            else:
                srcs.append("derived_or_injected")
        for s in srcs:
            src_counts[s] += 1
        if has_p:
            apos_with_p.append(w)
            double_apos_probes.append(f"{w}'de")
            double_apos_probes.append(f"{w}'ye")
        if len(apos_samples) < 25:
            apos_samples.append({"word": w, "flags": fls[:6], "sources": srcs, "in_tdk": w in tdk_words_dic})

    # Check exact source for ALL apostrophe lemmas (fast folded lookup)
    abbrev_upper_apos_lc = {tr_lower(x) for x in abbrev_lemmas if "'" in x}
    name_apos_lc = {tr_lower(x) for x in name_lemmas if "'" in x}
    src_breakdown = Counter()
    re_derived_upper_match = 0
    for w, fls in apos_entries:
        wl = tr_lower(w)
        if w in abbrev_lemmas:
            src_breakdown["exact_custom_abbrevs"] += 1
        elif w in name_lemmas:
            src_breakdown["exact_custom_names"] += 1
        elif wl in abbrev_upper_apos_lc:
            src_breakdown["title_clone_of_custom_abbrevs"] += 1
            re_derived_upper_match += 1
        elif wl in name_apos_lc:
            src_breakdown["title_clone_of_custom_names"] += 1
        elif w in tdk_auth or w in dd_auth:
            src_breakdown["tdk_or_dd_auth"] += 1
        elif w in zemb_lemmas or w in modern_lemmas:
            src_breakdown["zemberek_or_modern"] += 1
        else:
            src_breakdown["other_injected"] += 1

    # Test sample of double-apostrophe leaks on entries carrying p* flags
    probe_dbl = double_apos_probes[:200]
    rej_dbl = run_hunspell_l(probe_dbl, UNI_DICT)
    leaked_dbl = [w for w in probe_dbl if w not in rej_dbl]
    tdk_apos_count = sum(1 for w, _ in tdk_entries if "'" in w)
    tdk_apos_p_count = sum(1 for w, fls in tdk_entries if "'" in w and any(f.startswith("p") for f in fls))

    track1_summary = {
        "universal_apos_total": len(apos_entries),
        "universal_apos_with_p_flags": len(apos_with_p),
        "tdk_apos_total": tdk_apos_count,
        "tdk_apos_with_p_flags": tdk_apos_p_count,
        "source_breakdown": dict(src_breakdown),
        "title_clones_of_upper_apos": len(title_clone_of_upper),
        "double_apos_probed": len(probe_dbl),
        "double_apos_leaked": len(leaked_dbl),
        "double_apos_leak_samples": leaked_dbl[:20],
        "apos_with_p_samples": apos_with_p[:20],
        "apos_samples": apos_samples,
    }
    print(f"  Track 1: uni_apos={len(apos_entries)} (p*={len(apos_with_p)}), tdk_apos={tdk_apos_count} (p*={tdk_apos_p_count}), dbl_leaked={len(leaked_dbl)}/{len(probe_dbl)}")

    # =========================================================================
    # TRACK 2: Lowercase clones of ALL-CAPS acronyms & Title-case proper nouns
    # =========================================================================
    print("[*] Track 2: Auditing lowercase proper-noun / acronym clones...")
    lc_entries = [(w, fls) for w, fls in uni_entries if " " not in w and "." not in w and "'" not in w and w == tr_lower(w) and len(w) >= 2]
    collisions = []
    for w, fls in lc_entries:
        is_acro_coll = w in abbrev_upper_map
        is_name_coll = w in name_lc_map or w in pure_proper
        if not (is_acro_coll or is_name_coll):
            continue
        in_tdk_lc = w in tdk_auth_has_exact_lc
        in_dd_lc = w in dd_auth_has_exact_lc
        fw_lc = int(fw_vocab.get(w, 0))
        fw_ent = int(fw_entity_lc_freq.get(w, 0))
        upper_forms = abbrev_upper_map.get(w, [])
        name_forms = name_lc_map.get(w, [])
        has_noun_fl = any(f in PLAIN_NOUN_FLAGS for f in fls)
        # Skip low-priority pure common nouns unless they collide with an ALL-CAPS acronym
        if not is_acro_coll and in_tdk_lc and in_dd_lc and fw_ent < 50:
            continue
        collisions.append({
            "lc": w,
            "kind": "acronym_collision" if is_acro_coll else "proper_collision",
            "upper_forms": upper_forms[:4],
            "name_forms": name_forms[:4],
            "in_tdk_exact_lc": in_tdk_lc,
            "in_dd_exact_lc": in_dd_lc,
            "in_tdk_dic": w in tdk_words_dic,
            "has_plain_noun_flags": has_noun_fl,
            "fw2_lc": fw_lc,
            "fw2_entity_apos": fw_ent,
            "cap_ratio": round(fw_ent / (fw_ent + fw_lc), 4) if (fw_ent + fw_lc) > 0 else 0.0,
        })

    # Prioritize acronym collisions first, then non-TDK lowercase proper collisions, then high-cap_ratio
    collisions.sort(key=lambda x: (
        0 if x["kind"] == "acronym_collision" else 1,
        0 if not x["in_tdk_exact_lc"] else 1,
        -x["fw2_entity_apos"],
        -x["fw2_lc"],
    ))

    # Probe missing-apostrophe hijacking on ALL acronym collisions + top 200 proper collisions
    probe_items = [c for c in collisions if c["kind"] == "acronym_collision"] + [c for c in collisions if c["kind"] == "proper_collision"][:200]
    probe_words = []
    probe_meta = []
    for c in probe_items:
        target_base = c["upper_forms"][0] if c["upper_forms"] else (c["name_forms"][0] if c["name_forms"] else tr_title(c["lc"]))
        for suf in ("ya", "da", "de", "ye"):
            probe_words.append(f"{target_base}{suf}")
            probe_meta.append((c["lc"], target_base, suf))
    probe_res = run_hunspell_a(list(dict.fromkeys(probe_words)), UNI_DICT)
    hijacks_by_lc: dict[str, list[dict]] = defaultdict(list)
    for pw, (lc, tbase, suf) in zip(probe_words, probe_meta):
        acc, sugs = probe_res.get(pw, (True, []))
        if not acc and sugs:
            top1 = sugs[0]
            expected = f"{tbase}'{suf}"
            if "'" not in top1 and tr_lower(top1) == tr_lower(pw) and top1 != expected:
                hijacks_by_lc[lc].append({"probe": pw, "top1": top1, "expected": expected, "top3": sugs[:3]})

    for c in collisions:
        c["hijack_examples"] = hijacks_by_lc.get(c["lc"], [])[:2]

    # Queue up to 450 items for Qwen4 adjudication
    t2_acro = [c for c in collisions if c["kind"] == "acronym_collision"]
    t2_hijack = [c for c in collisions if c["kind"] == "proper_collision" and c["hijack_examples"]]
    t2_other_prop = [c for c in collisions if c["kind"] == "proper_collision" and not c["hijack_examples"] and (not c["in_tdk_exact_lc"] or c["fw2_entity_apos"] >= 100)]
    t2_queue = (t2_acro + t2_hijack + t2_other_prop)[:450]

    track2_summary = {
        "total_collisions": len(collisions),
        "acronym_collisions": len(t2_acro),
        "proper_collisions": len(collisions) - len(t2_acro),
        "lc_hijack_count": len(hijacks_by_lc),
        "queued_for_qwen": len(t2_queue),
        "acronym_collision_samples": t2_acro[:25],
        "hijack_samples": [{"lc": c["lc"], "upper": c["upper_forms"], "name": c["name_forms"], "in_tdk_lc": c["in_tdk_exact_lc"], "hijacks": c["hijack_examples"]} for c in collisions if c["hijack_examples"]][:25],
    }
    print(f"  Track 2: collisions={len(collisions)} (acro={len(t2_acro)}, prop={len(collisions)-len(t2_acro)}), hijacks={len(hijacks_by_lc)}, qwen_q={len(t2_queue)}")

    # =========================================================================
    # TRACK 3: Zero-leakage proper-noun apostrophe & suggestion diagnostic
    # =========================================================================
    print("[*] Track 3: Running zero-leakage proper-noun apostrophe diagnostic...")
    # Select top clean proper entities from step1 (excluding junk & already multi-word)
    diag_entities = []
    seen_ent = set()
    for e in s1_entities:
        ent = e["entity"]
        if len(diag_entities) >= 250:
            break
        if " " in ent or "'" in ent or "." in ent or len(ent) < 3:
            continue
        el = tr_lower(ent)
        if any(j in el for j in JUNK_SUBSTR):
            continue
        if ent in uni_words and el not in seen_ent:
            # Find most frequent valid Turkish apostrophe suffix from suffixes dict
            sufs = [(s, fq) for s, fq in e["suffixes"].items() if s in ("da", "de", "ta", "te", "dan", "den", "tan", "ten", "ya", "ye", "a", "e", "ın", "in", "un", "ün", "nın", "nin", "nun", "nün", "yı", "yi", "yu", "yü", "ı", "i", "u", "ü")]
            if not sufs:
                continue
            sufs.sort(key=lambda x: -x[1])
            seen_ent.add(el)
            diag_entities.append((ent, sufs[0][0], e["total_freq"]))

    # Also add top 50 Turkish ALL-CAPS acronyms present in uni_words
    top_acros = ["TBMM", "NATO", "UNESCO", "OECD", "UEFA", "FIFA", "NASA", "PDF", "HTML", "API", "AI", "CPU", "GPU", "URL", "SQL", "USB", "SMS", "GPS", "VPN", "YÖK", "MEB", "SGK", "TÜİK", "ÖSYM", "TCDD", "AFAD", "KVKK", "RTÜK", "BDDK", "TÜBİTAK", "ASELSAN", "THY", "TRT", "TSK", "TSK", "AKP", "CHP", "MHP", "IMF", "WHO", "AB", "ABD", "BM", "DTÖ", "AGİT", "SPK", "EPDK", "BTK", "TCMB", "KYK", "GSB"]
    seen_a = set()
    acro_diag_pairs = []
    for a in top_acros:
        if a in seen_a or a not in uni_words:
            continue
        seen_a.add(a)
        # Match actual accepted apostrophe suffix on universal first so probe target is valid
        cands = [f"{a}'{s}" for s in ("da", "de", "ta", "te", "ya", "ye", "a", "e", "nın", "nin", "nun", "nün", "ın", "in", "un", "ün")]
        rej_c = run_hunspell_l(cands, UNI_DICT)
        ok_c = [c for c in cands if c not in rej_c]
        if ok_c:
            suf = ok_c[0].split("'", 1)[1]
            acro_diag_pairs.append((a, suf, 9999))

    diag_all = diag_entities + acro_diag_pairs
    # Keep only pairs where the apostrophed target IS accepted in uni_dict
    target_forms = [f"{ent}'{suf}" for ent, suf, _ in diag_all]
    rej_targets = run_hunspell_l(target_forms, UNI_DICT)
    missing_apos_cases = [(f"{ent}{suf}", f"{ent}'{suf}", ent, suf, fq) for (ent, suf, fq), tf in zip(diag_all, target_forms) if tf not in rej_targets]

    # False-apostrophe traps (TDK rules)
    trap_bases = [ent for ent, _, _ in diag_entities[:100]]
    false_apos_cases = []
    for b in trap_bases:
        lv = next((c for c in reversed(b) if c in "aeıioöuüâîûAEIİOÖUÜÂÎÛ"), "a")
        back = tr_lower(lv) in "aıouâû"
        pl = "lar" if back else "ler"
        li = "lı" if tr_lower(lv) in "aıâ" else ("lu" if tr_lower(lv) in "ouû" else ("li" if tr_lower(lv) in "eiî" else "lü"))
        false_apos_cases.append((f"{b}'{pl}", f"{b}{pl}"))
        false_apos_cases.append((f"{b}'{li}", f"{b}{li}"))

    def eval_diag(dict_path: Path, cases: list[tuple[str, str]], is_missing_apos: bool) -> dict:
        qs = [c[0] for c in cases]
        res = run_hunspell_a(qs, dict_path)
        leaked = 0
        top1 = 0
        top5 = 0
        fail_modes = Counter()
        fail_samples = []
        for q, expected in cases:
            acc, sugs = res.get(q, (True, []))
            if acc:
                leaked += 1
                fail_modes["false_accepted_leak"] += 1
                if len(fail_samples) < 25:
                    fail_samples.append({"query": q, "expected": expected, "mode": "LEAK", "sugs": []})
                continue
            if sugs and sugs[0] == expected:
                top1 += 1
                top5 += 1
            elif expected in sugs[:5]:
                top5 += 1
                if is_missing_apos:
                    s0 = sugs[0]
                    if "'" not in s0 and tr_lower(s0) == tr_lower(q):
                        fail_modes["lc_or_case_clone_outranks"] += 1
                    elif " " in s0:
                        fail_modes["space_split_outranks"] += 1
                    elif "'" in s0:
                        fail_modes["other_apostrophe_outranks"] += 1
                    else:
                        fail_modes["common_neighbor_outranks"] += 1
                    if len(fail_samples) < 25:
                        fail_samples.append({"query": q, "expected": expected, "mode": "RANK_2_5", "sugs": sugs[:4]})
            else:
                fail_modes["not_in_top5"] += 1
                if len(fail_samples) < 25:
                    fail_samples.append({"query": q, "expected": expected, "mode": "MISS", "sugs": sugs[:4]})
        n = max(1, len(cases))
        return {
            "total": len(cases),
            "leaked": leaked,
            "leak_pct": round(100.0 * leaked / n, 2),
            "top1_pct": round(100.0 * top1 / n, 2),
            "top5_pct": round(100.0 * top5 / n, 2),
            "fail_modes": dict(fail_modes),
            "fail_samples": fail_samples,
        }

    ma_pairs = [(q, exp) for q, exp, _, _, _ in missing_apos_cases]
    track3_summary = {
        "missing_apos_universal": eval_diag(UNI_DICT, ma_pairs, True),
        "missing_apos_tdk": eval_diag(TDK_DICT, ma_pairs, True),
        "false_apos_universal": eval_diag(UNI_DICT, false_apos_cases, False),
        "false_apos_tdk": eval_diag(TDK_DICT, false_apos_cases, False),
    }
    print(f"  Track 3 missing_apos UNI: leak={track3_summary['missing_apos_universal']['leak_pct']}% T1={track3_summary['missing_apos_universal']['top1_pct']}% T5={track3_summary['missing_apos_universal']['top5_pct']}%")
    print(f"  Track 3 false_apos   UNI: leak={track3_summary['false_apos_universal']['leak_pct']}% T1={track3_summary['false_apos_universal']['top1_pct']}% T5={track3_summary['false_apos_universal']['top5_pct']}%")

    # =========================================================================
    # TRACK 4: Dotted abbreviations & acronym harmony/inflection audit
    # =========================================================================
    print("[*] Track 4: Auditing dotted abbreviations and acronym harmony...")
    dotted_dic = [(w, fls) for w, fls in uni_entries if "." in w and not re.match(r"^\d", w) and " " not in w]
    multi_harmony_dotted = []
    for w, fls in dotted_dic:
        n_flags = [f for f in fls if f in DOTTED_HARMONY_GROUPS]
        h_classes = sorted({DOTTED_HARMONY_GROUPS[f] for f in n_flags})
        if len(h_classes) > 1:
            multi_harmony_dotted.append({"abbrev": w, "n_flags": n_flags, "harmonies": h_classes})

    # Common lowercase/title dotted abbrev coverage check
    common_dotted_checks = [
        "vb.", "vs.", "Dr.", "Prof.", "Doç.", "Av.", "Cad.", "Mah.", "Sok.", "Blv.",
        "Apt.", "No.", "St.", "Tel.", "Fax.", "Sf.", "Sh.", "Şb.", "Tlf.", "Bk.", "Bkz.",
        "Çev.", "Haz.", "Yay.", "Krş.", "Ör.", "Örn.", "Alb.", "Yrb.", "Bnb.", "Yzb.",
        "Ütğm.", "Tğm.", "Atğm.", "Müh.", "Mim.", "Ecz.", "Vet.", "Öğr.", "Arş.", "Gör.",
        "Ed.", "Der.", "Akt.", "S.", "C.", "Yy.", "yy.", "s.", "c.", "no.", "apt.",
        "blv.", "st.", "mah.", "cad.", "sok.", "dr.", "prof.", "doç.", "av.", "çev.",
        "haz.", "bk.", "bkz.", "krş.", "ör.", "örn.", "sf.", "tel.", "tlf.", "şb.",
        "T.C.", "A.Ş.", "Ltd.", "Şti.", "A.B.D.", "M.Ö.", "M.S.", "a.g.e.", "a.g.m.",
        "İng.", "Alm.", "Fr.", "Ar.", "Osm.", "Lat.", "Yun.", "Rus.", "İsp.", "İt.",
    ]
    rej_dotted_common = run_hunspell_l(common_dotted_checks, UNI_DICT)
    missing_common_dotted = [w for w in common_dotted_checks if w in rej_dotted_common]

    # Mine rejected dotted forms from step1_abbrevs
    dotted_s1_cands = []
    for item in s1_abbrevs:
        form = item["form"]
        fq = item["freq"]
        if fq < 20 or len(dotted_s1_cands) >= 220:
            continue
        if "." not in form:
            continue
        fl = tr_lower(form)
        if any(bad in fl for bad in (".com", ".net", ".org", ".tr", ".io", ".gov", ".edu", ".uk", ".de", ".ru", "www.", ".php", ".html", ".pdf", ".jpg", ".png", ".exe", ".zip", ".mp", ".js", ".css")):
            continue
        if re.match(r"^[A-Za-zÇĞİÖŞÜçğıöşü]{1,6}\.[A-Za-zÇĞİÖŞÜçğıöşü\.']{0,10}$", form):
            dotted_s1_cands.append((form, fq))
    rej_d_s1 = run_hunspell_l([f for f, _ in dotted_s1_cands], UNI_DICT)
    dotted_qwen_queue = [
        {"track": "dotted_abbrev", "token": f, "fw2": fq, "source": "fineweb2_step1"}
        for f, fq in dotted_s1_cands if f in rej_d_s1
    ][:180]
    # Add missing common dotted checks + multi-harmony dotted items to Qwen4 queue
    for w in missing_common_dotted:
        dotted_qwen_queue.append({"track": "dotted_abbrev", "token": w, "fw2": 0, "source": "common_probe"})
    for mh in multi_harmony_dotted:
        dotted_qwen_queue.append({"track": "dotted_abbrev", "token": mh["abbrev"], "fw2": 0, "source": f"multi_harmony:{','.join(mh['n_flags'])}"})

    # Acronym harmony audit from step1_abbrevs (ALL-CAPS with apostrophe) + abbrev_harmony_overrides
    acro_suf_obs: dict[str, Counter[str]] = defaultdict(Counter)
    for item in s1_abbrevs:
        form = item["form"]
        fq = item["freq"]
        if "'" in form:
            base, suf = form.split("'", 1)
            if base.isupper() and 2 <= len(base) <= 8 and re.match(r"^[A-ZÇĞİÖŞÜ]+$", base) and re.match(r"^[a-zçğıöşü]+$", suf):
                acro_suf_obs[base][suf] += fq

    # Re-test current acceptance of top acronym inflections
    all_acro_forms = []
    for base, sc in sorted(acro_suf_obs.items(), key=lambda x: -sum(x[1].values()))[:400]:
        for suf, fq in sc.most_common(6):
            if fq >= 15:
                all_acro_forms.append((base, suf, fq, f"{base}'{suf}"))
    rej_acro_forms = run_hunspell_l([x[3] for x in all_acro_forms], UNI_DICT)

    acro_overrides = bw.get("abbrev_harmony_overrides", {})
    acro_qwen_queue = []
    bilge_pairs = []
    seen_bp = set()

    def add_pair(kind: str, key: str, cand: str, foil: str, sent_tpl: str, fw2: int = 0):
        pid = (kind, key, cand, foil)
        if pid in seen_bp or cand == foil:
            return
        seen_bp.add(pid)
        bilge_pairs.append({
            "kind": kind,
            "key": key,
            "cand": cand,
            "foil": foil,
            "s_cand": sent_tpl.format(w=cand),
            "s_foil": sent_tpl.format(w=foil),
            "fw2": fw2,
        })

    # Dotted-abbrev harmony minimal pairs (multi-harmony + key standard dotted abbrevs)
    dotted_pair_specs = [
        ("Prof.", "Prof.ün", "Prof.un", "Bu konuda {w} görüşü önemlidir."),
        ("Prof.", "Prof.e", "Prof.a", "Mektubu {w} ilettik."),
        ("Dr.", "Dr.un", "Dr.ün", "Hasta {w} muayenesine gitti."),
        ("Dr.", "Dr.a", "Dr.e", "Randevuyu {w} aldık."),
        ("Doç.", "Doç.in", "Doç.ün", "Bu çalışma {w} rehberliğinde yapıldı."),
        ("Doç.", "Doç.e", "Doç.a", "Sunumu {w} gönderdik."),
        ("T.C.", "T.C.de", "T.C.da", "Bu kural {w} yürürlüktedir."),
        ("T.C.", "T.C.nin", "T.C.nın", "Bu karar {w} resmi gazetesinde yayımlandı."),
        ("yy.", "yy.da", "yy.de", "Olay 19. {w} meydana geldi."),
        ("yy.", "yy.ın", "yy.in", "Bu eser 18. {w} sonlarında yazıldı."),
        ("vb.", "vb.leri", "vb.ları", "Kitap, defter {w} masanın üzerindeydi."),
        ("İng.", "İng.de", "İng.da", "Bu kelime {w} sıkça kullanılır."),
        ("Alm.", "Alm.da", "Alm.de", "Bu terim {w} farklı anlam taşır."),
        ("No.", "No.lu", "No.lı", "Konu 123 {w} kararda yer aldı."),
        ("Apt.", "Apt.da", "Apt.de", "Toplantı Güneş {w} yapılacak."),
    ]
    for key, c_w, f_w, tpl in dotted_pair_specs:
        add_pair("dotted_harmony", key, c_w, f_w, tpl)

    # Queue top 300 acronyms for Qwen4 harmony adjudication + build Bilge minimal pairs for vowel harmony
    harmony_flip = {
        "da": "de", "de": "da", "ta": "te", "te": "ta",
        "dan": "den", "den": "dan", "tan": "ten", "ten": "tan",
        "ya": "ye", "ye": "ya", "a": "e", "e": "a",
        "yı": "yi", "yi": "yı", "yu": "yü", "yü": "yu",
        "ı": "i", "i": "ı", "u": "ü", "ü": "u",
        "ın": "in", "in": "ın", "un": "ün", "ün": "un",
        "nın": "nin", "nin": "nın", "nun": "nün", "nün": "nun",
    }
    acro_by_base = sorted(acro_suf_obs.items(), key=lambda x: -sum(x[1].values()))
    acro_rejected_summary = []
    for base, sc in acro_by_base[:350]:
        total_fq = sum(sc.values())
        rej_sufs = [(s, fq) for s, fq in sc.most_common(6) if fq >= 15 and f"{base}'{s}" in rej_acro_forms]
        if any(j in tr_lower(base) for j in JUNK_SUBSTR):
            continue
        if len(acro_qwen_queue) < 300 and (rej_sufs or base in acro_overrides or total_fq >= 200):
            acro_qwen_queue.append({
                "track": "acronym_harmony",
                "token": base,
                "fw2": total_fq,
                "observed_suffixes": [{"suf": s, "freq": fq, "rejected": f"{base}'{s}" in rej_acro_forms} for s, fq in sc.most_common(6)],
                "in_uni": base in uni_words,
                "current_override": acro_overrides.get(base),
            })
        if rej_sufs:
            acro_rejected_summary.append({"acro": base, "total_fw2": total_fq, "in_uni": base in uni_words, "rejected_sufs": rej_sufs[:4]})
        # Build 1 harmony minimal pair for top 250 acronyms
        if len(bilge_pairs) < 320:
            for s, fq in sc.most_common(4):
                if s in harmony_flip:
                    c_w = f"{base}'{s}"
                    f_w = f"{base}'{harmony_flip[s]}"
                    add_pair("acronym_harmony", base, c_w, f_w, "Son rapora göre {w} ilişkin açıklama yapıldı.", fq)
                    break

    # Also add harmony pairs for key modern tech/TR acronyms
    for base, c_s, f_s in [
        ("PDF", "de", "da"), ("PDF", "yi", "yı"), ("HTML", "de", "da"), ("API", "ye", "ya"),
        ("AI", "ın", "in"), ("CPU", "ya", "ye"), ("GPU", "da", "de"), ("SQL", "de", "da"),
        ("URL", "de", "da"), ("USB", "ye", "ya"), ("SMS", "de", "da"), ("VPN", "e", "a"),
        ("GPS", "te", "ta"), ("OECD", "nin", "nın"), ("UNESCO", "nun", "nün"), ("NATO", "ya", "ye"),
        ("UEFA", "ya", "ye"), ("FIFA", "da", "de"), ("IMF", "nin", "nın"), ("WHO", "nun", "nün"),
    ]:
        add_pair("acronym_harmony", base, f"{base}'{c_s}", f"{base}'{f_s}", "Yeni düzenlemede {w} dair bilgi verildi.")

    # =========================================================================
    # TRACK 5: High-FW2 missing proper nouns & acronyms from FineWeb-2
    # =========================================================================
    print("[*] Track 5: Mining currently rejected high-FW2 proper nouns & acronyms...")
    cand_ents = []
    for e in s1_entities:
        ent = e["entity"]
        if len(cand_ents) >= 500:
            break
        if " " in ent or "'" in ent or "." in ent or len(ent) < 3:
            continue
        el = tr_lower(ent)
        if any(j in el for j in JUNK_SUBSTR):
            continue
        if ent not in uni_words:
            cand_ents.append((ent, e["total_freq"], list(e["suffixes"].items())[:5]))
    # Double-check against current uni_dict
    rej_ents_now = run_hunspell_l([c[0] for c in cand_ents], UNI_DICT)
    t5_queue = []
    for ent, fq, sufs in cand_ents:
        if ent in rej_ents_now:
            t5_queue.append({
                "track": "missing_proper",
                "token": ent,
                "fw2": fq,
                "observed_suffixes": [{"suf": s, "freq": sf} for s, sf in sufs],
                "is_upper": ent.isupper(),
            })
        if len(t5_queue) >= 300:
            break

    # Combine all Qwen4 items cleanly
    qwen_items = []
    for c in t2_queue:
        qwen_items.append({
            "id": f"t2:{c['lc']}",
            "track": "lowercase_collision",
            "token": c["lc"],
            "context": {
                "kind": c["kind"],
                "upper_forms": c["upper_forms"],
                "name_forms": c["name_forms"],
                "in_tdk_exact_lc": c["in_tdk_exact_lc"],
                "in_dd_exact_lc": c["in_dd_exact_lc"],
                "fw2_lc": c["fw2_lc"],
                "fw2_entity_apos": c["fw2_entity_apos"],
                "hijacks": c["hijack_examples"],
            },
        })
    for idx, d in enumerate(dotted_qwen_queue):
        qwen_items.append({"id": f"t4d:{d['token']}", "track": "dotted_abbrev", "token": d["token"], "context": {"fw2": d["fw2"], "source": d["source"]}})
    for a in acro_qwen_queue:
        qwen_items.append({
            "id": f"t4a:{a['token']}",
            "track": "acronym_harmony",
            "token": a["token"],
            "context": {"fw2": a["fw2"], "observed_suffixes": a["observed_suffixes"], "in_uni": a["in_uni"], "current_override": a["current_override"]},
        })
    for m in t5_queue:
        qwen_items.append({
            "id": f"t5:{m['token']}",
            "track": "missing_proper",
            "token": m["token"],
            "context": {"fw2": m["fw2"], "observed_suffixes": m["observed_suffixes"], "is_upper": m["is_upper"]},
        })

    # Deduplicate Bilge sentences
    unique_sentences = list(dict.fromkeys([s for p in bilge_pairs for s in (p["s_cand"], p["s_foil"])]))

    # Dotted probes summary (T.C.'de, Prof.'un, Dr.'a, etc.)
    dotted_probes = [
        "vb.", "vs.", "Dr.", "Prof.", "Doç.", "Av.", "Cad.", "Mah.", "Sok.", "tel.",
        "no.", "apt.", "blv.", "st.", "No.", "Apt.", "Blv.", "St.",
        "Dr", "Prof", "vb", "vs", "yy.'da", "Dr.'a", "Prof.'un", "T.C.'de", "a.g.e.'de",
        "Prof.ün", "Prof.un", "Doç.in", "Doç.ün", "yy.da", "vb.leri", "İng.yi", "Alm.dan",
    ]
    d_probe_res = run_hunspell_a(dotted_probes, UNI_DICT)
    dotted_probe_table = {w: {"accepted": acc, "top5": sugs[:5]} for w, (acc, sugs) in d_probe_res.items()}

    out = {
        "track1_apostrophe_lemmas": track1_summary,
        "track2_lowercase_collisions": track2_summary,
        "track2_all_collisions": collisions,
        "track3_diagnostic": track3_summary,
        "track4_dotted_summary": {
            "total_dotted_non_num": len(dotted_dic),
            "dotted_abbrev_flags_count": len(bw.get("dotted_abbrev_flags", {})),
            "abbrev_harmony_overrides_count": len(acro_overrides),
            "proper_harmony_overrides_count": len(bw.get("proper_harmony_overrides", {})),
            "multi_harmony_dotted": multi_harmony_dotted,
            "missing_common_dotted": missing_common_dotted,
            "dotted_probe_table": dotted_probe_table,
            "top_rejected_acros": acro_rejected_summary[:50],
        },
        "qwen_items": qwen_items,
        "bilge_pairs": bilge_pairs,
        "unique_sentences": unique_sentences,
    }

    out_path = ROOT / "raw_data" / "step17_queue.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] Saved {out_path}")
    print(f"  Qwen4 items: {len(qwen_items)} (t2={len(t2_queue)}, t4d={len(dotted_qwen_queue)}, t4a={len(acro_qwen_queue)}, t5={len(t5_queue)})")
    print(f"  Bilge pairs: {len(bilge_pairs)} ({len(unique_sentences)} unique sentences)")


if __name__ == "__main__":
    main()
