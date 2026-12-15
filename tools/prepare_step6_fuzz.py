#!/usr/bin/env python3
"""Step 6 Phase 6A: Three-Stream Turkish Hunspell Overgeneration Fuzzer.

Generates raw_data/step6_fuzz_queue.json.gz with ~35k-45k Hunspell-accepted
unattested/suspect forms + paired same-stem / source controls across:
  - Stream A: Exhaustive SFX/PFX rule & 2-hop continuation fuzzer + corpus attestation stats
  - Stream B: Edit-distance-1 real-typo False-Negative trap scanner (top 20k vocab)
  - Stream C: Targeted linguistic stress probes (function words, verbs, chains, boundaries)

Read-only with respect to tr.aff, tr.dic, lexicons/, build/, and tools/build.py.
"""
from __future__ import annotations

import gzip
import json
import random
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
from build_common import find_hunspell, tr_lower
from utf8_flag_mapping import UTF8_TO_LONG

HUNSPELL_BIN = find_hunspell() or "hunspell"
DICT_BASE = str(ROOT_DIR / "tr")

VOWELS = "aeıioöuüâîû"
BACK_VOWELS = "aıouâû"
FRONT_VOWELS = "eiöüî"


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_cap(s: str) -> str:
    return (tr_upper(s[0]) + s[1:]) if s else s


def hunspell_filter_accepted(words: list[str], chunk_size: int = 80000) -> set[str]:
    """Return subset of `words` that Hunspell accepts (NOT flagged by hunspell -l)."""
    uniq = sorted(set(w for w in words if w and " " not in w))
    rejected = set()
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", DICT_BASE, "-l"],
            input="\n".join(batch) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
        if p.returncode != 0:
            raise RuntimeError(f"hunspell -l failed: {p.stderr[:300]}")
        for line in p.stdout.splitlines():
            w = line.strip()
            if w:
                rejected.add(w)
    return set(uniq) - rejected


def parse_aff(aff_path: Path):
    """Parse SFX and PFX rule blocks cleanly from tr.aff."""
    sfx_rules: dict[str, list[tuple[str, str, str, re.Pattern | None]]] = defaultdict(list)
    pfx_rules: dict[str, list[tuple[str, str, str, re.Pattern | None]]] = defaultdict(list)
    cross_product: dict[str, bool] = {}

    for line in aff_path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0] not in ("SFX", "PFX"):
            continue
        kind, flag = parts[0], parts[1]
        if parts[2] in ("Y", "N"):
            cross_product[flag] = (parts[2] == "Y")
            continue
        if len(parts) < 5:
            continue
        strip = "" if parts[2] == "0" else parts[2]
        raw_add = parts[3]
        if "/" in raw_add:
            add_part, cont = raw_add.split("/", 1)
        else:
            add_part, cont = raw_add, ""
        add = "" if add_part == "0" else add_part
        cond = parts[4]
        pat = None
        if cond != ".":
            try:
                regex_str = (cond + "$") if kind == "SFX" else ("^" + cond)
                pat = re.compile(regex_str)
            except re.error:
                pat = None
        entry = (strip, add, cont, pat)
        if kind == "SFX":
            sfx_rules[flag].append(entry)
        else:
            pfx_rules[flag].append(entry)

    return dict(sfx_rules), dict(pfx_rules), cross_product


def apply_sfx(word: str, rule: tuple[str, str, str, re.Pattern | None]) -> str | None:
    strip, add, _, pat = rule
    if strip and not word.endswith(strip):
        return None
    if pat is not None and not pat.search(word):
        return None
    base = word[: -len(strip)] if strip else word
    return base + add


def apply_pfx(word: str, rule: tuple[str, str, str, re.Pattern | None]) -> str | None:
    strip, add, _, pat = rule
    if strip and not word.startswith(strip):
        return None
    if pat is not None and not pat.search(word):
        return None
    base = word[len(strip) :] if strip else word
    return add + base


def parse_dic(dic_path: Path):
    stems_by_flag: dict[str, list[str]] = defaultdict(list)
    stem_to_flags: dict[str, str] = {}
    all_heads: list[tuple[str, str]] = []
    for i, line in enumerate(dic_path.read_text(encoding="utf-8").splitlines()):
        if i == 0 and line.strip().isdigit():
            continue
        line = line.strip()
        if not line or " " in line:
            continue
        if "/" in line:
            head, fl = line.split("/", 1)
        else:
            head, fl = line, ""
        stem_to_flags[head] = fl
        all_heads.append((head, fl))
        for ch in fl:
            stems_by_flag[ch].append(head)
    return dict(stems_by_flag), stem_to_flags, all_heads


def flag_label(fl: str) -> str:
    return UTF8_TO_LONG.get(fl, fl)


def select_flag_stems(
    flag: str,
    candidates: list[str],
    stem_freqs: dict[str, int],
    vocab_ge5: dict[str, int],
    cap_ge5: dict[str, int],
    stem_to_flags: dict[str, str],
) -> list[str]:
    """Select up to 35 stems per flag: top 20 by freq + 15 edge-case stems."""
    if not candidates:
        return []

    def sf(w: str) -> int:
        wl = tr_lower(w)
        return max(stem_freqs.get(w, 0), stem_freqs.get(wl, 0), vocab_ge5.get(wl, 0), cap_ge5.get(w, 0))

    sorted_by_freq = sorted(candidates, key=lambda w: (-sf(w), len(w), w))
    top_high = [w for w in sorted_by_freq if sf(w) >= 500][:20]
    if len(top_high) < 20:
        top_high = sorted_by_freq[:20]

    picked = list(dict.fromkeys(top_high))
    picked_set = set(picked)

    # 15 diverse edge-case stems (preferring attested ones so leaks reflect real Turkish words)
    edge_buckets = [
        lambda w: len(w) <= 3,
        lambda w: w[-1] in VOWELS,
        lambda w: w[-1] in "pçtk",
        lambda w: w[-1] == "l",
        lambda w: tr_lower(w).endswith(("lık", "lik", "luk", "lük", "lı", "li", "lu", "lü", "cı", "ci", "sız", "siz")),
        lambda w: "X" in stem_to_flags.get(w, ""),
    ]
    edge_picked: list[str] = []
    for pred in edge_buckets:
        matches = [w for w in sorted_by_freq if w not in picked_set and pred(w)]
        for w in matches[:3]:
            if len(edge_picked) >= 15:
                break
            edge_picked.append(w)
            picked_set.add(w)
    if len(edge_picked) < 15:
        for w in sorted_by_freq:
            if w not in picked_set:
                edge_picked.append(w)
                picked_set.add(w)
                if len(edge_picked) >= 15:
                    break
    return picked + edge_picked


def main() -> None:
    t0 = time.time()
    rng = random.Random(42)
    print("[1/5] Loading tr.aff, tr.dic, and FineWeb-2 frequencies...")
    sfx_rules, pfx_rules, _ = parse_aff(ROOT_DIR / "tr.aff")
    stems_by_flag, stem_to_flags, all_heads = parse_dic(ROOT_DIR / "tr.dic")

    with gzip.open(ROOT_DIR / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab_ge5: dict[str, int] = fw["vocab_ge5"]
    cap_ge5: dict[str, int] = fw["cap_ge5"]
    stem_freqs: dict[str, int] = fw["stem_freqs"]
    print(f"  SFX={len(sfx_rules)}, PFX={len(pfx_rules)}, dic={len(all_heads):,}, vocab_ge5={len(vocab_ge5):,}, cap_ge5={len(cap_ge5):,}")

    def is_attested(w: str) -> bool:
        wl = tr_lower(w)
        return (w in vocab_ge5) or (w in cap_ge5) or (wl in vocab_ge5)

    def get_freq(w: str) -> int:
        wl = tr_lower(w)
        return max(vocab_ge5.get(w, 0), cap_ge5.get(w, 0), vocab_ge5.get(wl, 0))

    # =========================================================================
    # STREAM A: Exhaustive SFX / PFX Rule & 2-Hop Continuation Fuzzer
    # =========================================================================
    print("[2/5] Running Stream A: Exhaustive SFX/PFX & 2-hop continuation fuzzer...")
    rule_stats: dict[str, dict] = {}
    edge_stats: dict[str, dict] = {}

    raw_stream_a: list[dict] = []
    # Cache legal high-freq control form per stem
    stem_control_cache: dict[str, tuple[str, int]] = {}

    def get_stem_control(stem: str) -> tuple[str, int]:
        if stem in stem_control_cache:
            return stem_control_cache[stem]
        fl = stem_to_flags.get(stem, "")
        best_w = stem if ("X" not in fl and is_attested(stem)) else ""
        best_f = get_freq(stem) if best_w else -1
        for fchar in fl:
            if fchar in ("X", "∰", "∥") or fchar not in sfx_rules:
                continue
            for r in sfx_rules[fchar][:80]:
                out = apply_sfx(stem, r)
                if out and is_attested(out):
                    fq = get_freq(out)
                    if fq > best_f:
                        best_f = fq
                        best_w = out
        if not best_w:
            best_w = stem
            best_f = get_freq(stem)
        stem_control_cache[stem] = (best_w, best_f)
        return best_w, best_f

    # Iterate all SFX flags
    all_sfx_flags = sorted(sfx_rules.keys())
    for fl1 in all_sfx_flags:
        cands = stems_by_flag.get(fl1, [])
        if not cands:
            continue
        selected = select_flag_stems(fl1, cands, stem_freqs, vocab_ge5, cap_ge5, stem_to_flags)
        rules1 = sfx_rules[fl1]
        # Cap rules per flag if huge (>120) cleanly via deterministic stride + all with cont
        if len(rules1) > 150:
            step = max(1, len(rules1) // 150)
            rules1_sample = rules1[::step][:150]
        else:
            rules1_sample = rules1

        l1 = flag_label(fl1)
        for r1 in rules1_sample:
            strip1, add1, cont1, _ = r1
            rsig1 = f"{l1}:-{strip1 or '0'}+{add1 or '0'}"
            rs = rule_stats.setdefault(rsig1, {
                "flag": fl1, "flag_long": l1, "rule": f"-{strip1 or '0'}+{add1 or '0'}",
                "total": 0, "attested": 0, "samples": [],
            })
            cont_is_needaffix = ("X" in cont1)

            for stem in selected:
                sf_val = max(stem_freqs.get(stem, 0), stem_freqs.get(tr_lower(stem), 0), get_freq(stem))
                out1 = apply_sfx(stem, r1)
                if not out1:
                    continue

                if not cont_is_needaffix:
                    is_hf = sf_val >= 2000
                    if is_hf:
                        rs["total"] += 1
                    att1 = is_attested(out1)
                    if att1:
                        if is_hf:
                            rs["attested"] += 1
                    elif sf_val >= 1000:
                        if is_hf and len(rs["samples"]) < 4:
                            rs["samples"].append(out1)
                        ctrl_w, ctrl_f = get_stem_control(stem)
                        if ctrl_f >= 200 and out1 != ctrl_w:
                            raw_stream_a.append({
                                "stream": "A_rule_1hop",
                                "form": out1,
                                "control": ctrl_w,
                                "stem": stem,
                                "flag_path": l1,
                                "rule_sig": rsig1,
                                "src_freq": max(sf_val, ctrl_f),
                                "corpus_freq": get_freq(out1),
                            })

                # 2-hop continuations from SFX1 -> SFX2
                for fl2 in cont1:
                    if fl2 in ("X", "∰", "∥") or fl2 not in sfx_rules:
                        continue
                    l2 = flag_label(fl2)
                    edge_key = f"{l1}->{l2}"
                    es = edge_stats.setdefault(edge_key, {
                        "fl1": l1, "fl2": l2, "total": 0, "attested": 0, "samples": [],
                    })
                    rules2 = sfx_rules[fl2]
                    # Sample up to 6 rules per edge per 1-hop to keep combinatorial fan-out fast
                    r2_slice = rules2 if len(rules2) <= 6 else rules2[:: max(1, len(rules2) // 6)][:6]
                    for r2 in r2_slice:
                        if "X" in r2[2]:
                            continue
                        out2 = apply_sfx(out1, r2)
                        if not out2:
                            continue
                        is_hf = sf_val >= 2000
                        if is_hf:
                            es["total"] += 1
                        att2 = is_attested(out2)
                        if att2:
                            if is_hf:
                                es["attested"] += 1
                        elif sf_val >= 1000:
                            if is_hf and len(es["samples"]) < 4:
                                es["samples"].append(out2)
                            ctrl_w, ctrl_f = get_stem_control(stem)
                            if ctrl_f >= 200 and out2 != ctrl_w:
                                strip2, add2, _, _ = r2
                                raw_stream_a.append({
                                    "stream": "A_edge_2hop",
                                    "form": out2,
                                    "control": ctrl_w,
                                    "stem": stem,
                                    "flag_path": edge_key,
                                    "rule_sig": f"{rsig1}->{l2}:-{strip2 or '0'}+{add2 or '0'}",
                                    "src_freq": max(sf_val, ctrl_f),
                                    "corpus_freq": get_freq(out2),
                                })

    # Also test PFX rules
    for fl1, rules1 in pfx_rules.items():
        cands = stems_by_flag.get(fl1, [])
        selected = select_flag_stems(fl1, cands, stem_freqs, vocab_ge5, cap_ge5, stem_to_flags)
        l1 = flag_label(fl1)
        for r1 in rules1:
            strip1, add1, _, _ = r1
            rsig1 = f"{l1}:+{add1}-"
            rs = rule_stats.setdefault(rsig1, {
                "flag": fl1, "flag_long": l1, "rule": f"+{add1}",
                "total": 0, "attested": 0, "samples": [],
            })
            for stem in selected:
                out1 = apply_pfx(stem, r1)
                if not out1:
                    continue
                sf_val = max(stem_freqs.get(stem, 0), get_freq(stem))
                if sf_val >= 2000:
                    rs["total"] += 1
                if is_attested(out1):
                    if sf_val >= 2000:
                        rs["attested"] += 1
                elif sf_val >= 500:
                    if sf_val >= 2000 and len(rs["samples"]) < 4:
                        rs["samples"].append(out1)
                    ctrl_w, ctrl_f = get_stem_control(stem)
                    raw_stream_a.append({
                        "stream": "A_pfx_1hop",
                        "form": out1,
                        "control": ctrl_w,
                        "stem": stem,
                        "flag_path": l1,
                        "rule_sig": rsig1,
                        "src_freq": max(sf_val, ctrl_f),
                        "corpus_freq": get_freq(out1),
                    })

    # Compute attestation rates
    for d in list(rule_stats.values()) + list(edge_stats.values()):
        d["att_rate"] = round(d["attested"] / d["total"], 4) if d["total"] > 0 else None

    print(f"  Raw Stream A unattested candidates before Hunspell filter: {len(raw_stream_a):,}")
    acc_a = hunspell_filter_accepted([x["form"] for x in raw_stream_a])
    raw_stream_a = [x for x in raw_stream_a if x["form"] in acc_a]

    # Deduplicate by form and stratify across all flag_paths prioritizing low-attestation rules/edges
    by_form_a: dict[str, dict] = {}
    for x in raw_stream_a:
        f_w = x["form"]
        if f_w not in by_form_a or x["src_freq"] > by_form_a[f_w]["src_freq"]:
            by_form_a[f_w] = x

    grouped_a: dict[str, list[dict]] = defaultdict(list)
    for x in by_form_a.values():
        grouped_a[x["flag_path"]].append(x)

    stream_a_items: list[dict] = []
    # 1st pass: take up to 22 from every flag_path (edges & 1-hop flags)
    for fp, lst in sorted(grouped_a.items()):
        lst.sort(key=lambda x: (
            rule_stats.get(x["rule_sig"], {}).get("att_rate") or 1.0,
            -x["src_freq"],
        ))
        stream_a_items.extend(lst[:22])
    # 2nd pass: fill up to 20,000 prioritizing low-attestation + high-freq
    if len(stream_a_items) < 20000:
        picked_forms = {x["form"] for x in stream_a_items}
        rem = [x for x in by_form_a.values() if x["form"] not in picked_forms]
        rem.sort(key=lambda x: (
            rule_stats.get(x["rule_sig"], {}).get("att_rate") if rule_stats.get(x["rule_sig"], {}).get("total", 0) >= 3 else 0.5,
            -x["src_freq"],
        ))
        stream_a_items.extend(rem[: 20000 - len(stream_a_items)])
    elif len(stream_a_items) > 20000:
        rng.shuffle(stream_a_items)
        stream_a_items = stream_a_items[:20000]
    print(f"  Stream A final accepted & stratified items: {len(stream_a_items):,} (distinct flag_paths={len(grouped_a)})")

    # =========================================================================
    # STREAM B: Edit-Distance-1 Real-Typo False-Negative Trap Scanner
    # =========================================================================
    print("[3/5] Running Stream B: Edit-distance-1 real-typo FN trap scanner...")
    top_words_raw = [
        (w, f) for w, f in vocab_ge5.items()
        if len(w) >= 4 and w.isalpha() and all(c in "abcçdefgğhıijklmnoöprsştuüvyzâîû" for c in w)
    ]
    top_words_raw.sort(key=lambda kv: -kv[1])
    top_25k_words = [w for w, _ in top_words_raw[:25000]]
    acc_top = hunspell_filter_accepted(top_25k_words)
    top_20k = [(w, vocab_ge5[w]) for w in top_25k_words if w in acc_top][:20000]

    DIAC_SWAPS = {
        "ş": "s", "s": "ş", "ç": "c", "c": "ç", "ğ": "g", "g": "ğ",
        "ı": "i", "i": "ı", "ö": "o", "o": "ö", "ü": "u", "u": "ü",
        "â": "a", "î": "i", "û": "u",
    }
    Q_NEIGHBORS = {
        "q": "wa", "w": "qes", "e": "wrd", "r": "etf", "t": "ryg", "y": "tuh", "u": "yıj",
        "ı": "uok", "o": "ıpl", "p": "oğş", "ğ": "püi", "ü": "ğ",
        "a": "qsz", "s": "awdx", "d": "sefc", "f": "drgv", "g": "fthb", "h": "gyjn", "j": "hukm",
        "k": "jılö", "l": "koşç", "ş": "lpği", "i": "ğş",
        "z": "asx", "x": "zsdc", "c": "xdfv", "v": "cfgb", "b": "vghn", "n": "bhjm", "m": "njk",
        "ö": "klç", "ç": "lö",
    }
    HARM_FLIP = {"a": "e", "e": "a", "ı": "i", "i": "ı", "o": "ö", "ö": "o", "u": "ü", "ü": "u"}

    mut_best_src: dict[str, tuple[str, int, str]] = {}
    for w, freq in top_20k:
        n = len(w)
        muts: list[tuple[str, str]] = []
        # 1. Diacritic swaps/drops
        for i, ch in enumerate(w):
            if ch in DIAC_SWAPS:
                muts.append((w[:i] + DIAC_SWAPS[ch] + w[i + 1 :], "diacritic"))
        # 2. Adjacent transpositions
        for i in range(n - 1):
            if w[i] != w[i + 1]:
                muts.append((w[:i] + w[i + 1] + w[i] + w[i + 2 :], "transpose"))
        # 3. Single-char deletions
        for i in range(n):
            if n - 1 >= 3:
                muts.append((w[:i] + w[i + 1 :], "delete"))
        # 4. Q-keyboard neighbors
        for i, ch in enumerate(w):
            for nb in Q_NEIGHBORS.get(ch, ""):
                muts.append((w[:i] + nb + w[i + 1 :], "keyboard"))
        # 5. Suffix-vowel harmony corruptions (last 2 vowels)
        v_idxs = [i for i, ch in enumerate(w) if ch in HARM_FLIP]
        for idx in v_idxs[-2:]:
            muts.append((w[:idx] + HARM_FLIP[w[idx]] + w[idx + 1 :], "harmony_flip"))

        for m, mtype in muts:
            if m == w:
                continue
            mfreq = vocab_ge5.get(m, 0)
            # Exclude genuine alternative words
            if mfreq >= max(5, int(0.0005 * freq)):
                continue
            prev = mut_best_src.get(m)
            if prev is None or freq > prev[1]:
                mut_best_src[m] = (w, freq, mtype)

    print(f"  Generated {len(mut_best_src):,} unique unattested ed-1 mutations from 20k top words; checking Hunspell...")
    acc_muts = hunspell_filter_accepted(list(mut_best_src.keys()))
    stream_b_all = []
    for m in acc_muts:
        src_w, src_f, mtype = mut_best_src[m]
        stream_b_all.append({
            "stream": f"B_ed1_{mtype}",
            "form": m,
            "control": src_w,
            "stem": "",
            "flag_path": mtype,
            "rule_sig": f"{src_w}->{m}",
            "src_freq": src_f,
            "corpus_freq": vocab_ge5.get(m, 0),
        })
    stream_b_all.sort(key=lambda x: -x["src_freq"])
    stream_b_items = stream_b_all[:15000]
    print(f"  Stream B accepted real-typo FN traps: {len(stream_b_all):,} total -> kept top {len(stream_b_items):,}")

    # =========================================================================
    # STREAM C: Targeted Linguistic Stress Probes
    # =========================================================================
    print("[4/5] Running Stream C: Targeted linguistic stress probes...")
    raw_c: list[dict] = []

    # C1: Function words / particles / conjunctions / adverbs x noun suffixes
    func_words = [
        "ve", "ama", "fakat", "çünkü", "bile", "ile", "için", "gibi", "ancak", "lakin",
        "meğer", "oysa", "halbuki", "sanki", "keşke", "bari", "dahi", "hem", "yahut",
        "veyahut", "zira", "madem", "mademki", "oysaki", "şayet", "eğer", "hatta",
        "yoksa", "zaten", "henüz", "artık", "hâlâ", "sadece", "yalnızca", "tamamen",
        "kısmen", "mutlaka", "elbette", "belki", "galiba", "neredeyse", "oldukça",
        "gayet", "pek", "çok", "daha", "en", "nasıl", "neden", "niçin", "niye",
        "hani", "acaba",
    ]
    noun_sufs = [
        "lar", "ler", "lık", "lik", "luk", "lük", "cı", "ci", "cu", "cü", "çı", "çi",
        "lı", "li", "lu", "lü", "sız", "siz", "suz", "süz", "da", "de", "ta", "te",
        "dan", "den", "tan", "ten", "ın", "in", "un", "ün", "nın", "nin", "a", "e",
        "ya", "ye", "ı", "i", "u", "ü", "yı", "yi", "ca", "ce", "ça", "çe", "cık", "cik",
    ]
    for fw_tok in func_words:
        for suf in noun_sufs:
            cand = fw_tok + suf
            if not is_attested(cand):
                raw_c.append({
                    "stream": "C_func_word", "form": cand, "control": fw_tok,
                    "stem": fw_tok, "flag_path": "func_word", "rule_sig": f"{fw_tok}+{suf}",
                    "src_freq": max(get_freq(fw_tok), 5000), "corpus_freq": 0,
                })

    # C2: Verb stress probes (top 300 verbs from tr.dic)
    top_verbs = [
        h for h, fl in all_heads
        if h.endswith(("mak", "mek")) and h.islower() and max(stem_freqs.get(h, 0), get_freq(h)) >= 2000
    ]
    top_verbs.sort(key=lambda h: -max(stem_freqs.get(h, 0), get_freq(h)))
    top_verbs = top_verbs[:300]
    for v_inf in top_verbs:
        root = v_inf[:-3]
        if len(root) < 2:
            continue
        is_bk = any(c in BACK_VOWELS for c in root[-3:])
        ctrl_v = v_inf
        bad_v_forms = []
        # Wrong aorist & double/impossible stacks
        if root[-1] not in VOWELS:
            for suf in ("ar", "er", "ır", "ir", "ur", "ür"):
                bad_v_forms.append((root + suf, "aorist_probe"))
                bad_v_forms.append((root + suf + "ım", "aorist_1sg"))
                bad_v_forms.append((root + suf + "sın", "aorist_2sg"))
                bad_v_forms.append((root + suf + "sin", "aorist_2sg"))
        # Passive -Il- on l-final or vowel-final verb stems
        if root[-1] in ("l", *VOWELS):
            for suf in ("ıldı", "ildi", "uldu", "üldü", "ılmak", "ilmek"):
                bad_v_forms.append((root + suf, "illegal_passive_l_v"))
        # Voicing on verb stems ending in p/ç/t/k
        voicing_tbl = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}
        if root[-1] in voicing_tbl:
            v_root = root[:-1] + voicing_tbl[root[-1]]
            for suf in ("ıyor", "iyor", "uyor", "üyor", "ar", "er", "acak", "ecek"):
                bad_v_forms.append((v_root + suf, "verb_voicing_probe"))
        # Impossible tense stacks / wrong harmony
        for suf in ("didi", "dıdı", "mışmış", "yorlarım", "yorumlar", "acaktıydı", "ecektiydi",
                    "ebilecekmişdi", "dımım", "dimim", "ıyordudum", "iyordudum", "makçı", "mekçi"):
            bad_v_forms.append((root + suf, "impossible_tense_stack"))
        for form, tag in bad_v_forms:
            if not is_attested(form):
                raw_c.append({
                    "stream": f"C_{tag}", "form": form, "control": ctrl_v,
                    "stem": v_inf, "flag_path": tag, "rule_sig": f"{v_inf}->{form}",
                    "src_freq": max(stem_freqs.get(v_inf, 0), get_freq(v_inf)), "corpus_freq": 0,
                })

    # C3: 2-hop chained derivations on top 250 nouns
    top_nouns = [
        h for h, fl in all_heads
        if h.islower() and not h.endswith(("mak", "mek")) and len(h) >= 3
        and max(stem_freqs.get(h, 0), get_freq(h)) >= 5000
    ]
    top_nouns.sort(key=lambda h: -max(stem_freqs.get(h, 0), get_freq(h)))
    top_nouns = top_nouns[:250]
    chains = [
        ("lıkçı", "likçi"), ("lıklı", "likli"), ("lıksız", "liksiz"), ("lıklık", "liklik"),
        ("lılıkçı", "lilikçi"), ("sızcı", "sizci"), ("cılıklı", "cilikli"),
        ("sallıkçı", "sellikçi"), ("cıklık", "ciklik"), ("cıkçı", "cikçi"),
    ]
    for noun in top_nouns:
        for ch_b, ch_f in chains:
            for suf in (ch_b, ch_f):
                cand = noun + suf
                if not is_attested(cand):
                    raw_c.append({
                        "stream": "C_chained_deriv", "form": cand, "control": noun,
                        "stem": noun, "flag_path": "chained_deriv", "rule_sig": f"{noun}+{suf}",
                        "src_freq": max(stem_freqs.get(noun, 0), get_freq(noun)), "corpus_freq": 0,
                    })

    # C4: Proper nouns apostrophe-less / dotted abbrev apostrophe / bare virtual stems
    top_props = [h for h, fl in all_heads if h[0].isupper() and h.isalpha() and len(h) >= 3]
    top_props.sort(key=lambda h: -max(cap_ge5.get(h, 0), get_freq(h)))
    for prop in top_props[:500]:
        for suf in ("da", "de", "dan", "den", "ta", "te", "ı", "i", "ın", "in"):
            cand = prop + suf
            if not is_attested(cand):
                raw_c.append({
                    "stream": "C_proper_no_apos", "form": cand, "control": prop,
                    "stem": prop, "flag_path": "proper_no_apos", "rule_sig": f"{prop}+{suf}",
                    "src_freq": max(cap_ge5.get(prop, 0), 1000), "corpus_freq": 0,
                })
    dot_abbrevs = [h for h, _ in all_heads if h.endswith(".")][:200]
    for dab in dot_abbrevs:
        for suf in ("'da", "'de", "'un", "'ün", "'in", "'ın", "'a", "'e", "'ları", "'leri"):
            cand = dab + suf
            if not is_attested(cand):
                raw_c.append({
                    "stream": "C_dotted_apos_leak", "form": cand, "control": dab,
                    "stem": dab, "flag_path": "dotted_apos_leak", "rule_sig": f"{dab}+{suf}",
                    "src_freq": 1000, "corpus_freq": 0,
                })
    virtual_heads = [h for h, fl in all_heads if "X" in fl and h.islower() and len(h) >= 3][:300]
    for vh in virtual_heads:
        raw_c.append({
            "stream": "C_bare_virtual", "form": vh, "control": vh + "i",
            "stem": vh, "flag_path": "bare_virtual", "rule_sig": f"bare:{vh}",
            "src_freq": 1000, "corpus_freq": 0,
        })
        for suf in ("lar", "ler", "ta", "te", "da", "de", "tan", "ten", "dan", "den"):
            cand = vh + suf
            if not is_attested(cand):
                raw_c.append({
                    "stream": "C_virtual_cons_suf", "form": cand, "control": vh + "a",
                    "stem": vh, "flag_path": "virtual_cons_suf", "rule_sig": f"{vh}+{suf}",
                    "src_freq": 1000, "corpus_freq": 0,
                })

    print(f"  Generated {len(raw_c):,} Stream C probes; checking Hunspell...")
    acc_c = hunspell_filter_accepted([x["form"] for x in raw_c])
    by_form_c: dict[str, dict] = {}
    for x in raw_c:
        if x["form"] in acc_c:
            f_w = x["form"]
            if f_w not in by_form_c or x["src_freq"] > by_form_c[f_w]["src_freq"]:
                by_form_c[f_w] = x
    stream_c_items = sorted(by_form_c.values(), key=lambda x: (x["stream"], -x["src_freq"], x["form"]))
    print(f"  Stream C Hunspell-accepted stress probe leaks: {len(stream_c_items):,}")
    c_counts = Counter(x["stream"] for x in stream_c_items)
    for k, v in c_counts.most_common():
        print(f"    {k}: {v}")

    # Combine all streams
    all_items = stream_a_items + stream_b_items + stream_c_items
    for idx, it in enumerate(all_items):
        it["id"] = idx

    uniq_score_strings = sorted({it["form"] for it in all_items} | {it["control"] for it in all_items})

    out_obj = {
        "counts": {
            "stream_a": len(stream_a_items),
            "stream_b": len(stream_b_items),
            "stream_c": len(stream_c_items),
            "stream_c_breakdown": dict(c_counts),
            "total_items": len(all_items),
            "unique_strings_to_score": len(uniq_score_strings),
        },
        "items": all_items,
        "rule_attestation_stats": sorted(
            [v for v in rule_stats.values() if v["total"] >= 3],
            key=lambda x: (x["att_rate"] if x["att_rate"] is not None else 1.0, -x["total"]),
        ),
        "edge_attestation_stats": sorted(
            [v for v in edge_stats.values() if v["total"] >= 5],
            key=lambda x: (x["att_rate"] if x["att_rate"] is not None else 1.0, -x["total"]),
        ),
    }

    out_path = ROOT_DIR / "raw_data" / "step6_fuzz_queue.json.gz"
    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        json.dump(out_obj, f, ensure_ascii=False)

    print(f"\n[5/5] Saved {out_path} in {time.time() - t0:.1f}s")
    print(f"  Total items: {len(all_items):,} | Unique strings for Bilge L4: {len(uniq_score_strings):,}")
    print("\nTop 20 lowest-attestation SFX rules (total >= 10 high-freq stems):")
    low_rules = [r for r in out_obj["rule_attestation_stats"] if r["total"] >= 10][:20]
    for r in low_rules:
        print(f"  {r['flag_long']:<6} {r['rule']:<22} attested={r['attested']:3d}/{r['total']:3d} ({r['att_rate']*100:5.1f}%) samples={r['samples'][:3]}")


if __name__ == "__main__":
    main()
