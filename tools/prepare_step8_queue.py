#!/usr/bin/env python3
"""Step 8 Phase 8A: Prepare Round-2 30k Typo Queue + Dotted-Abbrev Probes.

Produces:
  - raw_data/step8_typo_queue.json (30,000 targets across 3 buckets:
      1: <=10k multi-diacritic ASCII-dropped typos failing Rank #1
      2: <=5k joined-compound spacing typos failing Rank #1
      3: general high-freq unseen Turkish typos up to 30,000 total)
  - raw_data/step8_dotted_abbrev_probes.json (deterministic TDK dotted-abbrev audit)

Read-only with respect to tr.aff, tr.dic, lexicons/, and tools/build.py.
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
sys.path.insert(0, str(ROOT_DIR / "tools"))

from build_common import find_hunspell, tr_lower, tr_title
from corpus_rule_miner import FOREIGN_AND_WEB_STOPWORDS

HUNSPELL_BIN = find_hunspell() or "hunspell"
DICT_BASE = str(ROOT_DIR / "tr")

VALID_TR_LOWER_RE = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
ASCII_LOWER_RE = re.compile(r"^[a-z]+$")
EXTRA_SPAM_STOPWORDS = {
    "bonus", "bonusu", "bonuslar", "bonusları", "slot", "slotlar", "casino", "casinolar",
    "escort", "escortlar", "bahis", "betting", "poker", "rulet", "jackpot", "mostbet",
    "whatsapp", "telegram", "tiktok", "spotify", "netflix", "linkedin", "discord",
    "android", "iphone", "ipad", "macbook", "samsung", "huawei", "xiaomi", "online",
    "email", "login", "admin", "hotel", "club", "free", "full", "play", "pro",
}
STOPWORDS = FOREIGN_AND_WEB_STOPWORDS | EXTRA_SPAM_STOPWORDS

FOLD_TRANS = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
    "â": "a", "î": "i", "û": "u",
})


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def hunspell_rejected(words: list[str], chunk_size: int = 60000) -> set[str]:
    uniq = sorted(set(w for w in words if w and " " not in w))
    rej = set()
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", DICT_BASE, "-l"],
            input="\n".join(batch) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        for line in p.stdout.splitlines():
            w = line.strip()
            if w:
                rej.add(w)
    return rej


def hunspell_top1_and_top3(words: list[str], chunk_size: int = 2500) -> dict[str, list[str]]:
    res = {w: [] for w in words}
    uniq = list(dict.fromkeys(words))
    qset = set(uniq)
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", DICT_BASE, "-a"],
            input="\n".join(batch) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        for line in p.stdout.splitlines():
            line = line.strip()
            if line.startswith("&"):
                parts = line.split(":", 1)
                hdr = parts[0].split()
                if len(hdr) >= 2 and hdr[1] in qset and len(parts) > 1:
                    res[hdr[1]] = [s.strip() for s in parts[1].split(",") if s.strip()][:3]
    return res


def main() -> None:
    t0 = time.time()
    print("[1/5] Loading FineWeb-2 frequencies & prior adjudications...")
    with gzip.open(ROOT_DIR / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw2 = json.load(f)
    vocab_ge5: dict[str, int] = fw2["vocab_ge5"]
    cap_ge5: dict[str, int] = fw2.get("cap_ge5", {})

    # Exclusions from Step 3 & Step 5 (keep only Step 5 typo_or_non_tdk & splittable compounds)
    step3_words = set()
    s3_path = ROOT_DIR / "raw_data" / "step3_qwen4_adjudicated.json"
    if s3_path.exists():
        s3_data = json.loads(s3_path.read_text(encoding="utf-8"))
        for r in s3_data.get("results", []):
            if r.get("word"):
                step3_words.add(tr_lower(r["word"]))

    step5_exclude = set()
    s5_keep_typos = set()
    s5_path = ROOT_DIR / "raw_data" / "step5_qwen4_lexicon.json"
    if s5_path.exists():
        s5_data = json.loads(s5_path.read_text(encoding="utf-8"))
        for r in s5_data.get("results", []):
            w = tr_lower(r.get("word", ""))
            if not w:
                continue
            if r.get("category") == "typo_or_non_tdk":
                s5_keep_typos.add(w)
            else:
                step5_exclude.add(w)

    s5_prop_path = ROOT_DIR / "raw_data" / "step5_proposed_lexicon.json"
    s5_splits = set()
    if s5_prop_path.exists():
        sp5 = json.loads(s5_prop_path.read_text(encoding="utf-8"))
        for x in sp5.get("splittable_compounds_audit", []):
            if x.get("lemma"):
                s5_splits.add(tr_lower(x["lemma"]))
                step5_exclude.discard(tr_lower(x["lemma"]))

    existing_reps = json.loads((ROOT_DIR / "lexicons" / "extra_rep_rules.json").read_text(encoding="utf-8"))
    existing_split_srcs = set()
    for r in existing_reps:
        parts = r.replace("REP ", "").split()
        if len(parts) >= 2 and "_" in parts[1]:
            existing_split_srcs.add(tr_lower(parts[0].lstrip("^").rstrip("$")))

    # Validate high-freq Turkish vocabulary
    print("[2/5] Identifying valid Turkish vocabulary & rejection status in tr...")
    cand_ge30 = [w for w, fq in vocab_ge5.items() if fq >= 30 and 3 <= len(w) <= 30 and VALID_TR_LOWER_RE.match(w)]
    cand_all = [w for w, fq in vocab_ge5.items() if fq >= 10 and 4 <= len(w) <= 28 and VALID_TR_LOWER_RE.match(w)]
    probe_union = list(set(cand_ge30) | set(cand_all) | s5_keep_typos | s5_splits)
    probe_with_cases = []
    for w in probe_union:
        probe_with_cases.extend([w, tr_title(w), tr_upper(w)])
    rej_all = hunspell_rejected(probe_with_cases)

    valid_vocab = {w: vocab_ge5[w] for w in cand_ge30 if w not in rej_all and vocab_ge5[w] >= 50}
    valid_split_halves = {w: vocab_ge5[w] for w in valid_vocab if vocab_ge5[w] >= 200 and len(w) >= 2}

    def is_unknown_in_tr(w: str) -> bool:
        return (w in rej_all) and (tr_title(w) in rej_all) and (tr_upper(w) in rej_all)

    # Fold map for Bucket 1
    fold_to_valid: dict[str, list[tuple[str, int]]] = {}
    for vw, vfreq in valid_vocab.items():
        fv = vw.translate(FOLD_TRANS)
        if fv != vw:
            fold_to_valid.setdefault(fv, []).append((vw, vfreq))
    for fv in fold_to_valid:
        fold_to_valid[fv].sort(key=lambda x: -x[1])

    # =========================================================================
    # BUCKET 1: Multi-Diacritic ASCII-Dropped Typos (up to 10,000)
    # =========================================================================
    print("[3/5] Mining Bucket 1 (Multi-Diacritic) & Bucket 2 (Joined Compounds)...")
    b1_raw = []
    for w in cand_all:
        if w in step3_words or w in step5_exclude or w in STOPWORDS:
            continue
        if not ASCII_LOWER_RE.match(w) or not is_unknown_in_tr(w):
            continue
        cands = fold_to_valid.get(w)
        if not cands:
            continue
        tgt, tfreq = cands[0]
        diac_diffs = sum(1 for a, b in zip(w, tgt) if a != b)
        if diac_diffs >= 2:
            b1_raw.append({"word": w, "freq": vocab_ge5.get(w, 0), "hint": tgt, "hint_freq": tfreq, "diac_diffs": diac_diffs})

    b1_raw.sort(key=lambda x: (-x["freq"], -x["diac_diffs"]))
    b1_probe_list = [x["word"] for x in b1_raw[:25000]]
    b1_sugs = hunspell_top1_and_top3(b1_probe_list)
    bucket1 = []
    seen_words = set()
    for x in b1_raw[:25000]:
        sugs = b1_sugs.get(x["word"], [])
        if sugs and tr_lower(sugs[0]) == tr_lower(x["hint"]):
            continue  # Already Rank #1!
        seen_words.add(x["word"])
        bucket1.append({
            "word": x["word"],
            "bucket": "multi_diacritic",
            "freq": x["freq"],
            "hint": x["hint"],
            "hunspell_top3": sugs,
        })
        if len(bucket1) >= 10000:
            break

    # =========================================================================
    # BUCKET 2: Joined-Compound Spacing Typos (up to 5,000)
    # =========================================================================
    b2_candidates_pool = [
        (w, vocab_ge5.get(w, 0)) for w in (set(cand_ge30) | s5_splits | s5_keep_typos)
        if 5 <= len(w) <= 26 and VALID_TR_LOWER_RE.match(w)
        and w not in seen_words and w not in step3_words and w not in step5_exclude
        and w not in STOPWORDS and w not in existing_split_srcs
        and is_unknown_in_tr(w)
        and vocab_ge5.get(w, 0) >= 30
    ]
    b2_candidates_pool.sort(key=lambda kv: -kv[1])

    b2_raw = []
    for w, fq in b2_candidates_pool[:40000]:
        best_split = None
        best_score = -1
        for k in range(2, len(w) - 1):
            p1, p2 = w[:k], w[k:]
            f1 = valid_split_halves.get(p1)
            f2 = valid_split_halves.get(p2)
            if f1 and f2:
                # Reject tiny 2-char halves unless very common (prevents bogus splits)
                if (len(p1) == 2 and f1 < 5000) or (len(p2) == 2 and f2 < 5000):
                    continue
                score = min(f1, f2)
                if score > best_score:
                    best_score = score
                    best_split = f"{p1} {p2}"
        if best_split:
            b2_raw.append({"word": w, "freq": fq, "hint": best_split, "split_score": best_score})

    b2_raw.sort(key=lambda x: -x["freq"])
    b2_sugs = hunspell_top1_and_top3([x["word"] for x in b2_raw[:15000]])
    bucket2 = []
    for x in b2_raw[:15000]:
        sugs = b2_sugs.get(x["word"], [])
        if sugs and tr_lower(sugs[0]) == tr_lower(x["hint"]):
            continue
        seen_words.add(x["word"])
        bucket2.append({
            "word": x["word"],
            "bucket": "joined_compound",
            "freq": x["freq"],
            "hint": x["hint"],
            "hunspell_top3": sugs,
        })
        if len(bucket2) >= 5000:
            break

    # =========================================================================
    # BUCKET 3: General High-Freq Unseen Typos (fill up to 30,000)
    # =========================================================================
    print("[4/5] Building Bucket 3 (General high-freq unseen typos) & Bucket 4 (Dotted Abbrevs)...")
    target_b3 = 30000 - len(bucket1) - len(bucket2)
    b3_pool = []
    # Include all remaining high-freq unknown words (prioritizing non-ASCII or Step 5 typo_or_non_tdk)
    cand_b3 = [
        (w, vocab_ge5.get(w, 0)) for w in (set(vocab_ge5.keys()) | s5_keep_typos)
        if 4 <= len(w) <= 26 and VALID_TR_LOWER_RE.match(w)
        and w not in seen_words and w not in step3_words and w not in step5_exclude
        and w not in STOPWORDS
        and vocab_ge5.get(w, 0) >= 40
    ]
    # Filter only those rejected by tr
    cand_b3_words = [w for w, _ in cand_b3]
    b3_probe = []
    for w in cand_b3_words:
        b3_probe.extend([w, tr_title(w), tr_upper(w)])
    rej_b3 = hunspell_rejected(b3_probe)
    for w, fq in sorted(cand_b3, key=lambda kv: -kv[1]):
        if (w in rej_b3) and (tr_title(w) in rej_b3) and (tr_upper(w) in rej_b3):
            # Skip likely proper nouns where capitalized freq dominates heavily
            if cap_ge5.get(tr_title(w), 0) > fq * 0.45 and w not in s5_keep_typos:
                continue
            b3_pool.append({"word": w, "freq": fq})
            if len(b3_pool) >= target_b3 + 4000:
                break

    b3_sugs = hunspell_top1_and_top3([x["word"] for x in b3_pool])
    bucket3 = []
    for x in b3_pool:
        seen_words.add(x["word"])
        bucket3.append({
            "word": x["word"],
            "bucket": "general_typo",
            "freq": x["freq"],
            "hint": None,
            "hunspell_top3": b3_sugs.get(x["word"], []),
        })
        if len(bucket3) >= target_b3:
            break

    queue = bucket1 + bucket2 + bucket3
    q_out = ROOT_DIR / "raw_data" / "step8_typo_queue.json"
    q_out.write_text(
        json.dumps(
            {
                "counts": {
                    "bucket1_multi_diacritic": len(bucket1),
                    "bucket2_joined_compound": len(bucket2),
                    "bucket3_general_typo": len(bucket3),
                    "total": len(queue),
                },
                "items": queue,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # =========================================================================
    # BUCKET 4: Deterministic TDK Dotted-Abbreviation REP Audit
    # =========================================================================
    bw = json.loads((ROOT_DIR / "lexicons" / "build_wordlists.json").read_text(encoding="utf-8"))
    dot_flags = bw.get("dotted_abbrev_flags", {})
    custom_abbs = json.loads((ROOT_DIR / "lexicons" / "custom_abbreviations.json").read_text(encoding="utf-8"))
    all_dotted_targets = sorted({k for k in dot_flags if k.endswith(".")} | {x["lemma"].strip() for x in custom_abbs if x.get("lemma", "").strip().endswith(".")})

    dot_variants = []
    seen_var_tgt = set()
    for tgt in all_dotted_targets:
        if len(tgt) < 2 or " " in tgt:
            continue
        base = tgt[:-1]
        cands = {
            base,
            tr_lower(base),
            tr_title(base),
            tr_upper(base),
            tr_lower(tgt),
            tr_title(tgt),
        }
        # Also test missing internal dot for multi-dot like a.g.e. -> age / a.g.e
        if tgt.count(".") >= 2:
            cands.add(tgt.replace(".", ""))
            cands.add(tr_lower(tgt.replace(".", "")))
        for v in sorted(cands):
            if v != tgt and v and len(v) >= 2 and (v, tgt) not in seen_var_tgt:
                seen_var_tgt.add((v, tgt))
                dot_variants.append((v, tgt))

    rej_vars = hunspell_rejected([v for v, _ in dot_variants])
    rejected_pairs = [(v, tgt) for v, tgt in dot_variants if v in rej_vars]
    var_sugs = hunspell_top1_and_top3([v for v, _ in rejected_pairs])

    dotted_probes = []
    for v, tgt in rejected_pairs:
        sugs = var_sugs.get(v, [])
        already_top1 = bool(sugs and sugs[0] == tgt)
        dotted_probes.append({
            "variant": v,
            "target": tgt,
            "already_top1": already_top1,
            "current_top3": sugs,
            "is_missing_dot": not v.endswith("."),
        })

    d_out = ROOT_DIR / "raw_data" / "step8_dotted_abbrev_probes.json"
    d_out.write_text(json.dumps(dotted_probes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    missing_top1 = [x for x in dotted_probes if not x["already_top1"]]
    print(f"[5/5] Done in {time.time() - t0:.1f}s:")
    print(f"  step8_typo_queue.json: B1(multi_diac)={len(bucket1):,}, B2(compound)={len(bucket2):,}, B3(general)={len(bucket3):,} -> total={len(queue):,}")
    print(f"  step8_dotted_abbrev_probes.json: {len(dotted_probes):,} non-word variants -> {len(missing_top1):,} currently missing Rank #1")


if __name__ == "__main__":
    main()
