"""
tools/build_step2_dev_typos.py
==============================
Builds an independent 4,000-pair Turkish Dev Typo Suite strictly from
FineWeb-2 data (zero benchmark leakage from turkspell-benchmarks):
  - Slice A (empirical, 1,500): Real typos from raw_data/fineweb2_parsed_entries.json
  - Slice B (q_keyboard, 1,000): Turkish-Q adjacent single-key substitutions
  - Slice C (edit_ops, 1,000): Single-char deletion, insertion, transposition
  - Slice D (diacritic, 500): Turkish diacritic/circumflex drops

Also extracts unit-test regression pairs from tests/test_suggestions.py so
Step 2 workers verify zero regressions on every candidate .aff/.dic config.

Output: raw_data/step2_dev_typos.json
Usage:  python tools/build_step2_dev_typos.py
"""

import ast
import gzip
import json
import random
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell

TR_ALPHABET = "abcçdefgğhıijklmnoöprsştuüvyz"
VALID_WORD_RE = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
VALID_CORRECTION_RE = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîûABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZÂÎÛ'’.\s-]+$")

# Turkish-Q keyboard neighbors (lowercase)
Q_NEIGHBORS = {
    "q": "wa",
    "w": "qesa",
    "e": "wrsd",
    "r": "etdf",
    "t": "ryfg",
    "y": "tugh",
    "u": "yıhj",
    "ı": "uojk",
    "o": "ıpşl",
    "p": "oğşi",
    "ğ": "püi",
    "ü": "ğ",
    "a": "qwsz",
    "s": "awedzx",
    "d": "serfxc",
    "f": "drtgcv",
    "g": "ftyhvb",
    "h": "gyujbn",
    "j": "huıknm",
    "k": "jıolmö",
    "l": "kopşöç",
    "ş": "lpğüç",
    "i": "pğş",
    "z": "asx",
    "x": "zsdc",
    "c": "xdfv",
    "v": "cfgb",
    "b": "vghn",
    "n": "bhjm",
    "m": "njkö",
    "ö": "mkçl",
    "ç": "ölş",
}

DIACRITIC_DROP = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def hunspell_rejected(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    rejected = set()
    batch_size = 50000
    for i in range(0, len(words), batch_size):
        batch = words[i : i + batch_size]
        proc = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-l"],
            input="\n".join(batch) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout.splitlines():
            w = line.strip()
            if w:
                rejected.add(w)
    return rejected


def extract_regression_pairs(test_path: Path) -> list[dict]:
    """Extracts (typo, target, max_rank) assertions from tests/test_suggestions.py."""
    tree = ast.parse(test_path.read_text(encoding="utf-8"))
    pairs = []
    seen = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Tuple) and len(node.elts) in (2, 3):
            e0, e1 = node.elts[0], node.elts[1]
            if not (isinstance(e0, ast.Constant) and isinstance(e0.value, str)):
                continue
            typo = e0.value
            if isinstance(e1, ast.Constant) and isinstance(e1.value, str):
                target = e1.value
            elif isinstance(e1, ast.IfExp) and isinstance(e1.orelse, ast.Constant) and isinstance(e1.orelse.value, str):
                # Universal profile branch (herhâlde if is_tdk_profile() else herhalde)
                target = e1.orelse.value
            else:
                continue
            max_rank = 1
            if len(node.elts) == 3:
                e2 = node.elts[2]
                if isinstance(e2, ast.Constant) and isinstance(e2.value, int):
                    max_rank = e2.value
                else:
                    continue
            if typo not in seen:
                seen.add(typo)
                pairs.append({"typo": typo, "target": target, "max_rank": max_rank})
    return pairs


def main():
    rng = random.Random(42)
    hunspell_bin = find_hunspell()
    if not hunspell_bin:
        raise RuntimeError("hunspell binary not found")
    dict_path = ROOT_DIR / "tr"

    print("[*] Loading FineWeb-2 full vocab frequencies...")
    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw2 = json.load(f)
    vocab_ge5: dict[str, int] = fw2["vocab_ge5"]
    cap_ge5: dict[str, int] = fw2.get("cap_ge5", {})

    # Optional pool frequencies for empirical prioritization
    pool_freq = {}
    pool_path = ROOT_DIR / "raw_data/fineweb2_unrecognized_large_pool.json"
    if pool_path.exists():
        with open(pool_path, encoding="utf-8") as f:
            for item in json.load(f):
                if isinstance(item, dict) and item.get("word"):
                    pool_freq[item["word"]] = item.get("freq", 0)

    # 1. Clean candidate valid words from FineWeb-2 (lowercase, len 4..18, freq >= 30, low cap ratio)
    words_ge30 = [
        w for w, c in vocab_ge5.items()
        if c >= 30 and 4 <= len(w) <= 18 and VALID_WORD_RE.match(w) and (cap_ge5.get(w, 0) / c) < 0.35
    ]
    print(f"[*] Checking {len(words_ge30):,} FineWeb-2 words (>=30) against Hunspell...")
    rej_ge30 = hunspell_rejected(words_ge30, hunspell_bin, dict_path)
    valid_words_ge30 = [w for w in words_ge30 if w not in rej_ge30]
    valid_words_ge50 = [w for w in valid_words_ge30 if vocab_ge5[w] >= 50]
    print(f"    Valid >=30: {len(valid_words_ge30):,} | Valid >=50: {len(valid_words_ge50):,}")

    used_typos = set()

    # --- Slice A: Empirical (1,500 pairs) ---
    print("[*] Building Slice A (empirical, 1,500 pairs)...")
    with open(ROOT_DIR / "raw_data/fineweb2_parsed_entries.json", encoding="utf-8") as f:
        parsed_entries = json.load(f)

    emp_raw = []
    seen_emp = set()
    for e in parsed_entries:
        if not isinstance(e, dict) or e.get("lemma") is not None:
            continue
        w = (e.get("word") or "").strip()
        corr = (e.get("correction") or "").strip()
        if not w or not corr or w == corr or len(w) < 3 or w in seen_emp:
            continue
        if not VALID_WORD_RE.match(w) or not VALID_CORRECTION_RE.match(corr):
            continue
        seen_emp.add(w)
        freq = max(vocab_ge5.get(w, 0), pool_freq.get(w, 0))
        emp_raw.append((freq, w, corr))

    # Sort descending by corpus frequency, with deterministic tiebreak
    emp_raw.sort(key=lambda x: (-x[0], x[1]))
    top_emp = emp_raw[:6000]
    emp_typos = [w for _, w, _ in top_emp]
    emp_targets = sorted({tok for _, _, corr in top_emp for tok in corr.split()})
    rej_emp_typos = hunspell_rejected(emp_typos, hunspell_bin, dict_path)
    rej_emp_targets = hunspell_rejected(emp_targets, hunspell_bin, dict_path)

    slice_a = []
    for freq, w, corr in top_emp:
        if w not in rej_emp_typos:
            continue
        toks = corr.split()
        if not toks or any(t in rej_emp_targets for t in toks):
            continue
        if w in used_typos:
            continue
        used_typos.add(w)
        slice_a.append({"typo": w, "target": corr, "slice": "empirical", "freq": freq})
        if len(slice_a) >= 1500:
            break

    # --- Helper to verify generated mutation pools in batch ---
    def _filter_mutations(candidates: list[tuple[str, str, str]], limit: int) -> list[dict]:
        uniq = []
        local_seen = set()
        for typo, target, sl in candidates:
            if typo == target or typo in used_typos or typo in local_seen or len(typo) < 3:
                continue
            local_seen.add(typo)
            uniq.append((typo, target, sl))
        rej = hunspell_rejected([t for t, _, _ in uniq], hunspell_bin, dict_path)
        out = []
        for typo, target, sl in uniq:
            if typo in rej:
                used_typos.add(typo)
                out.append({"typo": typo, "target": target, "slice": sl})
                if len(out) >= limit:
                    break
        return out

    # --- Slice B: Turkish-Q keyboard substitutions (1,000 pairs) ---
    print("[*] Building Slice B (q_keyboard, 1,000 pairs)...")
    pool_b = list(valid_words_ge50)
    rng.shuffle(pool_b)
    cand_b = []
    for w in pool_b:
        idxs = [i for i, ch in enumerate(w) if ch in Q_NEIGHBORS]
        if not idxs:
            continue
        pos = rng.choice(idxs)
        rep = rng.choice(Q_NEIGHBORS[w[pos]])
        mutated = w[:pos] + rep + w[pos + 1 :]
        cand_b.append((mutated, w, "q_keyboard"))
        if len(cand_b) >= 4000:
            break
    slice_b = _filter_mutations(cand_b, 1000)

    # --- Slice C: Edit ops (del / ins / swap, 1,000 pairs) ---
    print("[*] Building Slice C (edit_ops, 1,000 pairs)...")
    pool_c = list(valid_words_ge50)
    rng.shuffle(pool_c)
    cand_del, cand_ins, cand_swap = [], [], []
    for w in pool_c:
        op = rng.randrange(3)
        if op == 0 and len(w) >= 5:
            pos = rng.randrange(len(w))
            cand_del.append((w[:pos] + w[pos + 1 :], w, "edit_ops"))
        elif op == 1:
            pos = rng.randrange(len(w) + 1)
            ch = rng.choice(TR_ALPHABET)
            cand_ins.append((w[:pos] + ch + w[pos:], w, "edit_ops"))
        else:
            pos = rng.randrange(len(w) - 1)
            if w[pos] != w[pos + 1]:
                cand_swap.append((w[:pos] + w[pos + 1] + w[pos] + w[pos + 2 :], w, "edit_ops"))
        if len(cand_del) >= 1400 and len(cand_ins) >= 1400 and len(cand_swap) >= 1400:
            break

    s_del = _filter_mutations(cand_del, 334)
    s_ins = _filter_mutations(cand_ins, 333)
    s_swap = _filter_mutations(cand_swap, 333)
    slice_c = s_del + s_ins + s_swap

    # --- Slice D: Diacritic / circumflex drops (500 pairs) ---
    print("[*] Building Slice D (diacritic, 500 pairs)...")
    diac_words = [w for w in valid_words_ge30 if any(c in w for c in "çğıöşüâîû")]
    rng.shuffle(diac_words)
    cand_d = []
    for w in diac_words:
        # Mix of full drop and single-char drop
        if rng.random() < 0.5:
            mutated = w.translate(DIACRITIC_DROP)
        else:
            idxs = [i for i, c in enumerate(w) if c in "çğıöşüâîû"]
            pos = rng.choice(idxs)
            mutated = w[:pos] + w[pos].translate(DIACRITIC_DROP) + w[pos + 1 :]
        if mutated != w:
            cand_d.append((mutated, w, "diacritic"))
        if len(cand_d) >= 3500:
            break
    slice_d = _filter_mutations(cand_d, 500)

    all_pairs = slice_a + slice_b + slice_c + slice_d
    reg_pairs = extract_regression_pairs(ROOT_DIR / "tests/test_suggestions.py")

    out_payload = {
        "meta": {
            "total_pairs": len(all_pairs),
            "slices": {
                "empirical": len(slice_a),
                "q_keyboard": len(slice_b),
                "edit_ops": len(slice_c),
                "diacritic": len(slice_d),
            },
            "regression_pairs": len(reg_pairs),
        },
        "pairs": all_pairs,
        "regression_pairs": reg_pairs,
    }
    out_path = ROOT_DIR / "raw_data/step2_dev_typos.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_payload, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Saved {out_path}: {out_payload['meta']}")


if __name__ == "__main__":
    main()
