#!/usr/bin/env python3
"""
tools/prepare_step12_queues.py
==============================
Step 12 Phase 12A:
Builds three zero-leakage artifacts strictly from FineWeb-2 & post-Step-11 `universal`:
  1. raw_data/step12_dev_suite.json
       - step2_dev_typos active pairs (~4,000) + 338 regression_pairs
       - 1,000 stratified multi-diacritic `ascii_stripped` pairs (strictly held out)
       - 500 `circumflex_guard` pairs
       - 500 `compound_guard` pairs
  2. raw_data/step12_rep_candidates.json
       - Generalized multi-diacritic `^prefix`, `suffix$`, and `mid` REP rules mined from
         25,000 high-freq FineWeb-2 words where Hunspell fails Top-1 on the ASCII form
         (strictly excluding all held-out dev pairs).
  3. raw_data/step12_spoiler_candidates.json
       - Standalone (non-X, non-NoSuggest, non-hatted, len 2..7) FW2=0 / paradigm<=5
         edit-1 spoilers of Top-5,000 common Turkish words.
"""
from __future__ import annotations

import gzip
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell  # noqa: E402

HUNSPELL_BIN = find_hunspell() or "hunspell"
DICT_PATH = ROOT_DIR / "dist" / "turkspell-universal" / "tr"

TR_DIAC = set("çğıöşü")
DEHAT = str.maketrans("âîû", "aiu")
ASCII_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
TR_ALPHA = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
TR_ALPHA_NO_HAT = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyz]+$")

PARADIGM_SUFFIXES = (
    "a", "e", "ı", "i", "u", "ü",
    "da", "de", "ta", "te",
    "dan", "den", "tan", "ten",
    "lar", "ler", "ları", "leri", "ların", "lerin", "larda", "lerde", "lardan", "lerden",
    "ın", "in", "un", "ün", "nın", "nin", "nun", "nün",
    "sı", "si", "su", "sü", "yı", "yi", "yu", "yü",
    "lık", "lik", "luk", "lük", "lı", "li", "lu", "lü",
    "cı", "ci", "cu", "cü", "sız", "siz", "suz", "süz",
    "dı", "di", "du", "dü", "tı", "ti", "tu", "tü",
    "ıyor", "iyor", "uyor", "üyor", "yor",
    "mış", "miş", "muş", "müş",
    "acak", "ecek", "mak", "mek", "ma", "me",
    "ar", "er", "ır", "ir", "ur", "ür",
)

Q_KEY_NEIGHBORS = {
    "a": "sqw", "b": "vgn", "c": "xvd", "ç": "ö", "d": "sfce", "e": "wrd",
    "f": "dgv", "g": "fhbt", "ğ": "pü", "h": "gjyn", "ı": "uoj", "i": "şl",
    "j": "hkın", "k": "jlm", "l": "kiş", "m": "nö", "n": "bm", "o": "ıp",
    "ö": "mç", "p": "oğ", "r": "etf", "s": "adw", "ş": "li", "t": "ryg",
    "u": "yıj", "ü": "ği", "v": "cfb", "y": "tuğ", "z": "xs",
}


def hunspell_accepted(words: list[str]) -> set[str]:
    uniq = sorted({w for w in words if w and " " not in w})
    acc: set[str] = set()
    for i in range(0, len(uniq), 50000):
        batch = uniq[i : i + 50000]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", str(DICT_PATH), "-i", "UTF-8", "-G"],
            input="\n".join(batch) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        )
        acc.update(line for line in p.stdout.splitlines() if line)
    return acc


def _hs_a_chunk(batch: list[str]) -> dict[str, list[str]]:
    p = subprocess.run(
        [HUNSPELL_BIN, "-d", str(DICT_PATH), "-i", "UTF-8", "-a"],
        input="\n".join(batch) + "\n",
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    out: dict[str, list[str]] = {}
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith("&"):
            parts = line.split(":", 1)
            hdr = parts[0].split()
            if len(hdr) >= 2 and len(parts) > 1:
                out[hdr[1]] = [s.strip() for s in parts[1].split(",") if s.strip()]
    return out


def hunspell_top1_parallel(words: list[str], workers: int = 4) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(words))
    chunks = [uniq[i : i + 500] for i in range(0, len(uniq), 500)]
    res: dict[str, list[str]] = {w: [] for w in uniq}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for part in ex.map(_hs_a_chunk, chunks):
            res.update(part)
    return res


def main() -> None:
    rng = random.Random(42)
    print("[*] Loading FineWeb-2 vocab, tr.aff flags, tr.dic, and Step 2 dev typos...")
    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        vocab: dict[str, int] = json.load(f)["vocab_ge5"]

    aff_txt = (ROOT_DIR / "dist/turkspell-universal/tr.aff").read_text(encoding="utf-8")
    ns_flag = re.search(r"^NOSUGGEST\s+(\S+)", aff_txt, re.MULTILINE).group(1)
    na_flag = re.search(r"^NEEDAFFIX\s+(\S+)", aff_txt, re.MULTILINE).group(1)

    dic_lc: dict[str, str] = {}
    with open(ROOT_DIR / "dist/turkspell-universal/tr.dic", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            parts = line.rstrip("\n").split("/", 1)
            h = parts[0]
            fl = parts[1] if len(parts) > 1 else ""
            if h and h.islower() and TR_ALPHA.fullmatch(h):
                dic_lc[h] = fl

    step2 = json.loads((ROOT_DIR / "raw_data/step2_dev_typos.json").read_text(encoding="utf-8"))
    step2_pairs = step2["pairs"]
    step2_reg = step2.get("regression_pairs", [])
    used_typos = {p["typo"] for p in step2_pairs}
    used_targets = {p["target"] for p in step2_pairs}

    # Verify active Step 2 pairs against post-Step-11 tr.dic
    s2_tokens = set()
    for p in step2_pairs:
        s2_tokens.add(p["typo"])
        for t in p["target"].split():
            s2_tokens.add(t)
    s2_acc = hunspell_accepted(list(s2_tokens))
    active_s2 = []
    for p in step2_pairs:
        if p["typo"] not in s2_acc and all(t in s2_acc for t in p["target"].split()):
            active_s2.append(p)
    print(f"Step 2 pairs active: {len(active_s2)} / {len(step2_pairs)}")

    # =========================================================================
    # 1. Build 1,000 ascii_stripped + 500 circumflex_guard + 500 compound_guard
    # =========================================================================
    fw_diac_cands = []
    fw_diac_words = []
    fw_fold_words = []
    for w, freq in vocab.items():
        if freq < 30 or not (6 <= len(w) <= 22) or not TR_ALPHA_NO_HAT.fullmatch(w):
            continue
        dc = sum(1 for c in w if c in TR_DIAC)
        if dc >= 2 and w not in used_targets:
            af = w.translate(ASCII_FOLD)
            if af != w and af not in used_typos:
                fw_diac_cands.append((w, af, freq, dc))
                fw_diac_words.append(w)
                fw_fold_words.append(af)

    acc_diac = hunspell_accepted(fw_diac_words)
    acc_fold = hunspell_accepted(fw_fold_words)

    buckets_dc = {2: [], 3: [], 4: []}
    for w, af, freq, dc in fw_diac_cands:
        if w in acc_diac and af not in acc_fold:
            buckets_dc[4 if dc >= 4 else dc].append({
                "typo": af, "target": w, "slice": "ascii_stripped", "freq": freq, "diacritics": dc
            })

    for b in buckets_dc.values():
        rng.shuffle(b)
    # Stratified 400 (2-diac), 400 (3-diac), 200 (4+-diac)
    ascii_dev = buckets_dc[2][:400] + buckets_dc[3][:400] + buckets_dc[4][:200]
    if len(ascii_dev) < 1000:
        leftover = buckets_dc[2][400:] + buckets_dc[3][400:] + buckets_dc[4][200:]
        ascii_dev.extend(leftover[: 1000 - len(ascii_dev)])
    ascii_dev = ascii_dev[:1000]
    heldout_ascii_gold = {x["target"] for x in ascii_dev}
    heldout_ascii_input = {x["typo"] for x in ascii_dev}

    # Circumflex guard (500 pairs)
    hat_cands = []
    for w, fl in dic_lc.items():
        if na_flag in fl or ns_flag in fl:
            continue
        if any(c in w for c in "âîû") and 4 <= len(w) <= 16 and w not in used_targets:
            for suf in ("", "ı", "i", "e", "a", "lar", "ler"):
                inf = w + suf
                dh = inf.translate(DEHAT)
                if dh != inf and dh not in used_typos:
                    hat_cands.append((dh, inf))
    hat_acc_t = hunspell_accepted([t for _, t in hat_cands])
    hat_acc_d = hunspell_accepted([d for d, _ in hat_cands])
    valid_hat = []
    seen_dh = set()
    for d, t in hat_cands:
        if t in hat_acc_t and d not in hat_acc_d and d not in seen_dh:
            seen_dh.add(d)
            valid_hat.append({"typo": d, "target": t, "slice": "circumflex_guard", "freq": vocab.get(t, 1)})
    rng.shuffle(valid_hat)
    circumflex_guard = valid_hat[:500]

    # Compound / mid-freq long-word guard (500 pairs)
    long_cands = [
        w for w, fl in dic_lc.items()
        if na_flag not in fl and ns_flag not in fl
        and 8 <= len(w) <= 18 and 5 <= vocab.get(w, 0) <= 200
        and w not in used_targets and w not in heldout_ascii_gold
        and not any(c in w for c in "âîû")
    ]
    rng.shuffle(long_cands)
    mut_pairs = []
    for w in long_cands[:1500]:
        pos = rng.randrange(1, len(w) - 1)
        kind = rng.choice(["trans", "swap", "drop"])
        typo = None
        if kind == "trans" and w[pos] != w[pos + 1]:
            typo = w[:pos] + w[pos + 1] + w[pos] + w[pos + 2 :]
        elif kind == "swap" and w[pos] in Q_KEY_NEIGHBORS:
            rep_c = rng.choice(Q_KEY_NEIGHBORS[w[pos]])
            typo = w[:pos] + rep_c + w[pos + 1 :]
        else:
            typo = w[:pos] + w[pos + 1 :]
        if typo and typo != w and typo not in used_typos and typo not in heldout_ascii_input:
            mut_pairs.append((typo, w))
    mut_acc_typo = hunspell_accepted([t for t, _ in mut_pairs])
    mut_acc_gold = hunspell_accepted([g for _, g in mut_pairs])
    compound_guard = []
    for t, g in mut_pairs:
        if t not in mut_acc_typo and g in mut_acc_gold:
            compound_guard.append({"typo": t, "target": g, "slice": "compound_guard", "freq": vocab.get(g, 5)})
            if len(compound_guard) >= 500:
                break

    dev_pairs = active_s2 + ascii_dev + circumflex_guard + compound_guard
    slice_counts = Counter(p["slice"] for p in dev_pairs)
    (ROOT_DIR / "raw_data/step12_dev_suite.json").write_text(
        json.dumps({
            "meta": {"total_pairs": len(dev_pairs), "slices": dict(slice_counts), "regression_pairs": len(step2_reg)},
            "pairs": dev_pairs,
            "regression_pairs": step2_reg,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Saved step12_dev_suite.json: {len(dev_pairs):,} pairs -> {dict(slice_counts)}")

    # =========================================================================
    # 2. Mine generalized multi-diacritic REP pattern candidates (zero dev overlap)
    # =========================================================================
    print("[*] Scanning FineWeb-2 accepted vocabulary (freq >= 10) for pattern precision...")
    fw_valid_raw = [
        w for w, freq in vocab.items()
        if freq >= 10 and 4 <= len(w) <= 24 and TR_ALPHA_NO_HAT.fullmatch(w)
    ]
    fw_valid_acc = hunspell_accepted(fw_valid_raw)
    accepted_fw_freq = {w: vocab[w] for w in fw_valid_acc}

    # Build train pool: freq >= 15, >= 2 diacritics, len 5..24, strictly excluding heldout dev
    train_pool = []
    train_fold_words = []
    for w, freq in accepted_fw_freq.items():
        if freq < 15 or not (5 <= len(w) <= 24) or w in heldout_ascii_gold:
            continue
        if sum(1 for c in w if c in TR_DIAC) >= 2:
            af = w.translate(ASCII_FOLD)
            if af != w and af not in accepted_fw_freq and af not in heldout_ascii_input:
                train_pool.append((w, af, freq))
                train_fold_words.append(af)

    train_fold_acc = hunspell_accepted(train_fold_words)
    train_filtered = [(w, af, freq) for w, af, freq in train_pool if af not in train_fold_acc]
    train_filtered.sort(key=lambda x: -x[2])
    top25k = train_filtered[:25000]
    print(f"Top-25k train ASCII-folded typos: {len(top25k):,}; checking local hunspell -a Top-1...")
    sugs_map = hunspell_top1_parallel([af for _, af, _ in top25k], workers=4)

    failing = []
    for w, af, freq in top25k:
        sugs = sugs_map.get(af, [])
        if not sugs or sugs[0] != w:
            failing.append((w, af, freq))
    print(f"Failing Top-1 on post-Step-11 tr: {len(failing):,} / {len(top25k):,}")

    # Load existing REPs to avoid duplicates
    existing_reps = set(json.loads((ROOT_DIR / "lexicons/extra_rep_rules.json").read_text(encoding="utf-8")))

    # Pre-index accepted_fw_freq prefixes, suffixes, and substrings for exact precision computation
    print("[*] Computing pattern ambiguity precision across accepted FineWeb-2 vocabulary...")
    pref_stats = defaultdict(lambda: [0, 0])  # (ascii_pref, actual_pref) -> [types, freq]
    pref_tot = defaultdict(lambda: [0, 0])    # ascii_pref -> [types, freq]
    suf_stats = defaultdict(lambda: [0, 0])
    suf_tot = defaultdict(lambda: [0, 0])
    mid_stats = defaultdict(lambda: [0, 0])
    mid_tot = defaultdict(lambda: [0, 0])

    # Mine raw candidate patterns from failing first so we only index matching lengths/substrings
    p_fixes = defaultdict(list)  # (lhs, rhs) -> list of (w, af, freq)
    s_fixes = defaultdict(list)
    m_fixes = defaultdict(list)

    for w, af, freq in failing:
        n = len(w)
        # Prefix len 4..min(12, n)
        for L in range(4, min(12, n) + 1):
            lhs, rhs = af[:L], w[:L]
            diac_diffs = sum(1 for a, b in zip(lhs, rhs) if a != b)
            if diac_diffs >= 2 and w[L:] == af[L:]:
                p_fixes[(lhs, rhs)].append((w, af, freq))
        # Suffix len 4..min(12, n)
        for L in range(4, min(12, n) + 1):
            lhs, rhs = af[n - L :], w[n - L :]
            diac_diffs = sum(1 for a, b in zip(lhs, rhs) if a != b)
            if diac_diffs >= 2 and w[: n - L] == af[: n - L]:
                s_fixes[(lhs, rhs)].append((w, af, freq))
        # Mid substring len 5..10 where ONLY that single span differs
        diffs = [i for i in range(n) if af[i] != w[i]]
        if len(diffs) >= 2:
            span_start = diffs[0]
            span_end = diffs[-1] + 1
            if 5 <= (span_end - span_start) <= 10:
                lhs = af[span_start:span_end]
                rhs = w[span_start:span_end]
                # Only internal (or general) if appears strictly internal in words
                if span_start > 0 and span_end < n:
                    m_fixes[(lhs, rhs)].append((w, af, freq))
            # Also expand 1 char left/right if short span
            elif (span_end - span_start) < 5:
                for l_pad in range(0, min(3, span_start) + 1):
                    for r_pad in range(0, min(3, n - span_end) + 1):
                        st = span_start - l_pad
                        en = span_end + r_pad
                        if 5 <= (en - st) <= 9 and st > 0 and en < n:
                            m_fixes[(af[st:en], w[st:en])].append((w, af, freq))

    # Filter candidate keys with >= 2 types (P/S) or >= 5 types (M) before full-vocab precision scan
    p_cand_lhs = {lhs for (lhs, _), v in p_fixes.items() if len(v) >= 2}
    s_cand_lhs = {lhs for (lhs, _), v in s_fixes.items() if len(v) >= 2}
    m_cand_lhs = {lhs for (lhs, _), v in m_fixes.items() if len(v) >= 5}

    for w, freq in accepted_fw_freq.items():
        af = w.translate(ASCII_FOLD)
        n = len(w)
        for L in range(4, min(12, n) + 1):
            ap = af[:L]
            if ap in p_cand_lhs:
                pref_stats[(ap, w[:L])][0] += 1
                pref_stats[(ap, w[:L])][1] += freq
                pref_tot[ap][0] += 1
                pref_tot[ap][1] += freq
            asuf = af[n - L :]
            if asuf in s_cand_lhs:
                suf_stats[(asuf, w[n - L :])][0] += 1
                suf_stats[(asuf, w[n - L :])][1] += freq
                suf_tot[asuf][0] += 1
                suf_tot[asuf][1] += freq
        if m_cand_lhs:
            for L in range(5, min(10, n) + 1):
                for i in range(0, n - L + 1):
                    am = af[i : i + L]
                    if am in m_cand_lhs:
                        mid_stats[(am, w[i : i + L])][0] += 1
                        mid_stats[(am, w[i : i + L])][1] += freq
                        mid_tot[am][0] += 1
                        mid_tot[am][1] += freq

    def _build_family(fixes_dict, stats_dict, tot_dict, kind, min_types, min_t_prec, limit):
        out = []
        for (lhs, rhs), ex_list in fixes_dict.items():
            if len(ex_list) < min_types:
                continue
            rule = f"REP ^{lhs} {rhs}" if kind == "prefix" else (f"REP {lhs}$ {rhs}" if kind == "suffix" else f"REP {lhs} {rhs}")
            if rule in existing_reps:
                continue
            pt, pf = stats_dict[(lhs, rhs)]
            tt, tf = tot_dict[lhs]
            t_prec = pt / tt if tt else 0.0
            f_prec = pf / tf if tf else 0.0
            if t_prec < min_t_prec and not (f_prec >= 0.90 and t_prec >= min_t_prec - 0.05):
                continue
            ex_w, ex_af, _ = max(ex_list, key=lambda t: t[2])
            tot_fail_freq = sum(t[2] for t in ex_list)
            out.append({
                "kind": kind,
                "lhs": lhs,
                "rhs": rhs,
                "rule": rule,
                "types_fixed": len(ex_list),
                "total_fail_freq": tot_fail_freq,
                "type_precision": round(t_prec, 4),
                "freq_precision": round(f_prec, 4),
                "example_ascii": ex_af,
                "example_correct": ex_w,
            })
        out.sort(key=lambda r: (-r["types_fixed"], -r["total_fail_freq"], -r["type_precision"]))
        return out[:limit]

    fam_p = _build_family(p_fixes, pref_stats, pref_tot, "prefix", min_types=2, min_t_prec=0.85, limit=400)
    fam_s = _build_family(s_fixes, suf_stats, suf_tot, "suffix", min_types=2, min_t_prec=0.85, limit=300)
    fam_m = _build_family(m_fixes, mid_stats, mid_tot, "mid", min_types=5, min_t_prec=0.90, limit=100)

    (ROOT_DIR / "raw_data/step12_rep_candidates.json").write_text(
        json.dumps({
            "stats": {
                "train_top25k": len(top25k),
                "train_failing_top1": len(failing),
                "family_p_count": len(fam_p),
                "family_s_count": len(fam_s),
                "family_m_count": len(fam_m),
            },
            "prefix": fam_p,
            "suffix": fam_s,
            "mid": fam_m,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Saved step12_rep_candidates.json: P={len(fam_p)}, S={len(fam_s)}, M={len(fam_m)}")
    print("  Top 10 P:", [(x["rule"], x["types_fixed"], x["type_precision"]) for x in fam_p[:10]])
    print("  Top 10 S:", [(x["rule"], x["types_fixed"], x["type_precision"]) for x in fam_s[:10]])
    print("  Top 10 M:", [(x["rule"], x["types_fixed"], x["type_precision"]) for x in fam_m[:10]])

    # =========================================================================
    # 3. Surgical Rare-Spoiler NoSuggest Candidates
    # =========================================================================
    rare_cands = [
        (w, fl) for w, fl in dic_lc.items()
        if na_flag not in fl and ns_flag not in fl
        and not any(c in w for c in "âîû")
        and vocab.get(w, 0) == 0
        and 2 <= len(w) <= 7
    ]
    top5k = sorted(
        [w for w, fl in dic_lc.items() if na_flag not in fl and vocab.get(w, 0) >= 1000 and 3 <= len(w) <= 8],
        key=lambda w: -vocab[w],
    )[:5000]

    alpha = "abcçdefgğhıijklmnoöprsştuüvyz"
    rare_flag_map = dict(rare_cands)
    rare_set = set(rare_flag_map.keys())
    spoilers: dict[str, dict] = {}
    for cw in top5k:
        splits = [(cw[:i], cw[i:]) for i in range(len(cw) + 1)]
        ed1 = set()
        for L, R in splits:
            if R:
                ed1.add(L + R[1:])
                for c in alpha:
                    ed1.add(L + c + R[1:])
            if len(R) > 1:
                ed1.add(L + R[1] + R[0] + R[2:])
            for c in alpha:
                ed1.add(L + c + R)
        for hit in (ed1 & rare_set):
            if hit not in spoilers:
                p_sum = sum(vocab.get(hit + s, 0) for s in PARADIGM_SUFFIXES)
                if p_sum > 5:
                    continue
                spoilers[hit] = {
                    "rare": hit,
                    "rare_flags": rare_flag_map[hit],
                    "rare_fw2": 0,
                    "rare_paradigm_fw2": p_sum,
                    "top_neighbor": cw,
                    "neighbor_fw2": vocab[cw],
                    "neighbors": [(cw, vocab[cw])],
                }
            else:
                if len(spoilers[hit]["neighbors"]) < 3 and cw not in [x[0] for x in spoilers[hit]["neighbors"]]:
                    spoilers[hit]["neighbors"].append((cw, vocab[cw]))

    spoiler_list = sorted(spoilers.values(), key=lambda x: -x["neighbor_fw2"])
    (ROOT_DIR / "raw_data/step12_spoiler_candidates.json").write_text(
        json.dumps({"total": len(spoiler_list), "items": spoiler_list}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Saved step12_spoiler_candidates.json: {len(spoiler_list):,} surgical spoiler candidates")


if __name__ == "__main__":
    main()
