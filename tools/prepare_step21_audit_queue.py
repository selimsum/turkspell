"""
tools/prepare_step21_audit_queue.py
===================================
Step 21 Phase 21A — Step 1:
Builds:
  1. raw_data/step21_queue.json: true non-common TitleCase proper nouns locked
     behind NoSuggest (∰) with cap_ge5 >= 500, cap_ratio >= 0.65, len >= 4,
     enriched with English-word flag and O(1) deletion-key edit-1 collision
     neighbors against valid lowercase Turkish words (vocab_ge5 >= 500).
  2. raw_data/step21_proper_dev.json: zero-leakage proper-noun dev suite built
     strictly from FineWeb-2 + tr.dic (up to 1,000 missing-apostrophe pairs +
     up to 500 lowercase proper-noun pairs).

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/prepare_step21_audit_queue.py
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")
LOWER_TR_RE = re.compile(r"^[a-zçğıöşüâîû]+$")
APOS_SUFFIXES = (
    "nın", "nin", "nun", "nün", "ın", "in", "un", "ün",
    "dan", "den", "tan", "ten", "da", "de", "ta", "te",
    "ya", "ye", "yı", "yi", "yu", "yü", "a", "e", "ı", "i", "u", "ü",
)


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def hunspell_rejected(dict_path: str, words: list[str], chunk_size: int = 10000) -> set[str]:
    uniq = list(dict.fromkeys(words))
    rej: set[str] = set()
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            ["hunspell", "-d", dict_path, "-l"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        for line in p.stdout.splitlines():
            w = line.strip()
            if w:
                rej.add(w)
    return rej


def ed_le1(a: str, b: str) -> bool:
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        return sum(1 for x, y in zip(a, b) if x != y) <= 1
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    i = j = diff = 0
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
        else:
            diff += 1
            if diff > 1:
                return False
            j += 1
    return True


def main() -> None:
    t0 = time.time()
    print("[*] Loading FineWeb-2 frequencies & English wordlist...")
    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab: dict[str, int] = fw["vocab_ge5"]
    cap: dict[str, int] = fw["cap_ge5"]

    eng_set = {
        w.strip().lower()
        for w in (ROOT / "raw_data" / "english_words_large.txt").read_text(encoding="utf-8", errors="ignore").splitlines()
        if w.strip()
    }

    print("[*] Scanning dist/turkspell-universal/tr.dic for NS-locked TitleCase stems...")
    dic_lines = (ROOT / "dist" / "turkspell-universal" / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
    ns_cap = []
    for l in dic_lines:
        h, fl = l.split("/", 1) if "/" in l else (l, "")
        if not h or " " in h or "∰" not in fl:
            continue
        if h[0].isupper() and not h.isupper():
            ns_cap.append(h)

    rej_lower = hunspell_rejected(UNIV_DICT, [tr_lower(h) for h in ns_cap], chunk_size=10000)
    cand_stems = []
    for h in ns_cap:
        lo = tr_lower(h)
        if lo not in rej_lower:
            continue
        cf = cap.get(lo, 0)
        vf = vocab.get(lo, 0)
        if cf < 500 or vf <= 0 or len(h) < 4:
            continue
        ratio = cf / vf
        if ratio < 0.65:
            continue
        cand_stems.append((cf, vf, ratio, h, lo))
    cand_stems.sort(reverse=True)
    print(f"    NS TitleCase={len(ns_cap):,}, lower-rejected={len(rej_lower):,}, filtered (cap>=500, ratio>=0.65, len>=4)={len(cand_stems):,}")

    # Build O(1) deletion-key index for valid lowercase Turkish words (vocab_ge5 >= 500)
    print("[*] Building deletion-key edit-1 collision index over valid lowercase vocab_ge5 >= 500...")
    common_pool = [
        w for w, f in vocab.items()
        if f >= 500 and 3 <= len(w) <= 20 and LOWER_TR_RE.match(w) and cap.get(w, 0) / f < 0.65
    ]
    rej_common = hunspell_rejected(UNIV_DICT, common_pool, chunk_size=10000)
    valid_common = {w: vocab[w] for w in common_pool if w not in rej_common}
    del_idx: dict[str, list[str]] = defaultdict(list)
    for w in valid_common:
        del_idx[w].append(w)
        for i in range(len(w)):
            del_idx[w[:i] + w[i + 1 :]].append(w)
    print(f"    Indexed {len(valid_common):,} valid common Turkish words ({len(del_idx):,} keys).")

    qwen_items = []
    for cf, vf, ratio, h, lo in cand_stems:
        # Collect edit-1 neighbors via exact + 1-delete keys
        nb_set = set(del_idx.get(lo, ()))
        for i in range(len(lo)):
            nb_set.update(del_idx.get(lo[:i] + lo[i + 1 :], ()))
        nbs = sorted(
            ((valid_common[w], w) for w in nb_set if w != lo and ed_le1(lo, w)),
            reverse=True,
        )[:3]
        max_ed1_f = nbs[0][0] if nbs else 0
        is_eng = lo in eng_set
        qwen_items.append({
            "id": f"21:{h}",
            "token": h,
            "context": {
                "cap_freq": cf,
                "total_freq": vf,
                "cap_ratio": round(ratio, 3),
                "len": len(h),
                "is_english": is_eng,
                "max_ed1_common_freq": max_ed1_f,
                "ed1_common_neighbors": [{"w": w, "f": f} for f, w in nbs],
            },
        })

    # Build zero-leakage proper-noun dev suite strictly from FineWeb-2 + tr.dic
    print("[*] Building zero-leakage raw_data/step21_proper_dev.json...")
    test_bad: list[str] = []
    test_good: list[str] = []
    pair_meta: list[tuple[str, str, str, int]] = []  # (stem, bad, good, cf)
    for cf, vf, ratio, h, lo in cand_stems[:2500]:
        if lo in eng_set or len(h) < 4:
            continue
        for suf in APOS_SUFFIXES:
            good = f"{h}'{suf}"
            bad = f"{h}{suf}"
            test_bad.append(bad)
            test_good.append(good)
            pair_meta.append((h, bad, good, cf))
            if len(pair_meta) >= 12000:
                break
        if len(pair_meta) >= 12000:
            break

    rej_bad = hunspell_rejected(UNIV_DICT, test_bad, chunk_size=10000)
    rej_good = hunspell_rejected(UNIV_DICT, test_good, chunk_size=10000)

    missing_apos_dev = []
    used_stems = Counter()
    for h, bad, good, cf in pair_meta:
        if used_stems[h] >= 2:
            continue
        if bad in rej_bad and good not in rej_good:
            used_stems[h] += 1
            missing_apos_dev.append({
                "slice": "missing_apos_dev",
                "typo": bad,
                "target": good,
                "stem": h,
                "cap_freq": cf,
            })
            if len(missing_apos_dev) >= 1000:
                break

    lowercase_proper_dev = []
    for cf, vf, ratio, h, lo in cand_stems:
        if ratio >= 0.90 and lo not in eng_set and len(h) >= 5:
            lowercase_proper_dev.append({
                "slice": "lowercase_proper_dev",
                "typo": lo,
                "target": h,
                "stem": h,
                "cap_freq": cf,
            })
            if len(lowercase_proper_dev) >= 500:
                break

    q_out = {
        "meta": {
            "created_s": round(time.time() - t0, 1),
            "total_qwen_items": len(qwen_items),
            "is_english_count": sum(1 for it in qwen_items if it["context"]["is_english"]),
            "has_ed1_neighbor_count": sum(1 for it in qwen_items if it["context"]["max_ed1_common_freq"] > 0),
        },
        "qwen_items": qwen_items,
    }
    (ROOT / "raw_data" / "step21_queue.json").write_text(
        json.dumps(q_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    dev_out = {
        "meta": {
            "missing_apos_count": len(missing_apos_dev),
            "lowercase_proper_count": len(lowercase_proper_dev),
            "total_pairs": len(missing_apos_dev) + len(lowercase_proper_dev),
        },
        "pairs": missing_apos_dev + lowercase_proper_dev,
    }
    (ROOT / "raw_data" / "step21_proper_dev.json").write_text(
        json.dumps(dev_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"[+] Saved step21_queue.json ({len(qwen_items):,} items, is_eng={q_out['meta']['is_english_count']}, has_ed1={q_out['meta']['has_ed1_neighbor_count']})")
    print(f"[+] Saved step21_proper_dev.json (missing_apos={len(missing_apos_dev)}, lowercase={len(lowercase_proper_dev)}) in {q_out['meta']['created_s']}s")


if __name__ == "__main__":
    main()
