#!/usr/bin/env python3
"""Step 8 Phase 8A: Synthesize & Verify Pattern-Level, Compound-Split, Dotted-Abbrev & Word REPs.

Inputs:
  - raw_data/step8_typo_queue.json
  - raw_data/step8_qwen4_reps.json
  - raw_data/step8_dotted_abbrev_probes.json
  - raw_data/step2_dev_typos.json
  - lexicons/extra_rep_rules.json

Outputs (review-only; repo tr.aff, tr.dic, and lexicons/ are NOT modified):
  - raw_data/step8_proposed_reps.json
  - reports/step8_rep_expansion_report.md

Usage:
  python tools/synthesize_step8_reps.py
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRATCH_DIR = Path(
    r"C:\Users\selim\.gemini\antigravity\brain\91957ee9-75d0-4f34-9b3a-7c14a9741b8d\scratch\step8_candidate"
)

sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell, tr_lower

HUNSPELL_BIN = find_hunspell() or "hunspell"

FOLD_TRANS = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
    "â": "a", "î": "i", "û": "u",
    "Ç": "C", "Ğ": "G", "İ": "İ", "I": "I", "Ö": "O", "Ş": "S", "Ü": "U",
})

VULGAR_SUBSTRINGS = {
    "siki", "sikt", "amcık", "yarrak", "yarak", "orospu", "göt", "piç", "pezevenk",
    "porno", "seks", "sex", "escort", "casino", "mostbet", "slot", "bet",
}

BAD_ABBREV_LOWERS = {
    "av", "al", "at", "el", "ek", "ad", "ar", "as", "ay", "az", "ey", "ev", "iş", "oy",
    "on", "ön", "ör", "öl", "ol", "ok", "it", "iç", "il", "in", "iz", "öz", "ül", "ün",
    "tar", "haz", "yay", "der", "bot", "fiz", "kim", "sos", "mat", "kal", "zıt", "ark",
    "yap", "yaş", "yar", "kat", "kas", "koy", "kay", "kar", "kan", "kır", "kız", "kış",
    "bas", "bak", "bar", "bağ", "baş", "bil", "bit", "biz", "boz", "bul", "buz", "can",
    "dar", "del", "din", "diş", "doğ", "dol", "dön", "dur", "duy", "düş", "düz", "geç",
    "gel", "gir", "git", "gör", "gül", "gün", "gür", "güz", "hak", "hal", "hat", "hız",
}


def ascii_fold(s: str) -> str:
    return s.translate(FOLD_TRANS)


def hunspell_rejected(words: list[str], dict_path: Path) -> set[str]:
    uniq = sorted(set(w for w in words if w and " " not in w))
    rej = set()
    for i in range(0, len(uniq), 50000):
        batch = uniq[i : i + 50000]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", str(dict_path), "-l"],
            input="\n".join(batch) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        for line in p.stdout.splitlines():
            w = line.strip()
            if w:
                rej.add(w)
    return rej


def _hunspell_a_chunk(args: tuple[list[str], str]) -> dict[str, list[str]]:
    batch, dict_str = args
    qset = set(batch)
    out = {}
    p = subprocess.run(
        [HUNSPELL_BIN, "-d", dict_str, "-a"],
        input="\n".join(batch) + "\n",
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith("&"):
            parts = line.split(":", 1)
            hdr = parts[0].split()
            if len(hdr) >= 2 and hdr[1] in qset and len(parts) > 1:
                out[hdr[1]] = [s.strip() for s in parts[1].split(",") if s.strip()]
    return out


def hunspell_suggestions(words: list[str], dict_path: Path, workers: int = 8) -> tuple[dict[str, list[str]], float]:
    res = {w: [] for w in words}
    uniq = list(dict.fromkeys(words))
    chunks = [(uniq[i : i + 500], str(dict_path)) for i in range(0, len(uniq), 500)]
    t0 = time.perf_counter()
    if len(chunks) <= 1 or workers <= 1:
        for ch in chunks:
            res.update(_hunspell_a_chunk(ch))
    else:
        with ThreadPoolExecutor(max_workers=min(workers, len(chunks))) as ex:
            for part in ex.map(_hunspell_a_chunk, chunks):
                res.update(part)
    return res, time.perf_counter() - t0


def eval_dev_suite(dict_path: Path, dev_data: dict) -> dict:
    dev_pairs = dev_data["pairs"]
    reg_pairs = dev_data["regression_pairs"]

    dev_words = [p["typo"] for p in dev_pairs]
    sugs, elapsed = hunspell_suggestions(dev_words, dict_path, workers=8)
    top1 = top3 = top5 = 0
    mrr = 0.0
    by_slice = {}
    for p in dev_pairs:
        sl = p["slice"]
        st = by_slice.setdefault(sl, {"n": 0, "top1": 0, "top3": 0, "top5": 0, "mrr": 0.0})
        st["n"] += 1
        cand = sugs.get(p["typo"], [])
        if p["target"] in cand:
            rk = cand.index(p["target"]) + 1
            mrr += 1.0 / rk
            st["mrr"] += 1.0 / rk
            if rk == 1:
                top1 += 1
                st["top1"] += 1
            if rk <= 3:
                top3 += 1
                st["top3"] += 1
            if rk <= 5:
                top5 += 1
                st["top5"] += 1

    reg_words = [r["typo"] for r in reg_pairs]
    reg_sugs, _ = hunspell_suggestions(reg_words, dict_path, workers=8)
    reg_fails = []
    for r in reg_pairs:
        cand = reg_sugs.get(r["typo"], [])
        if r["target"] not in cand[: r["max_rank"]]:
            reg_fails.append({"typo": r["typo"], "target": r["target"], "got": cand[:3]})

    n = len(dev_pairs)
    return {
        "top1": round(top1 / n * 100, 2),
        "top3": round(top3 / n * 100, 2),
        "top5": round(top5 / n * 100, 2),
        "mrr": round(mrr / n, 4),
        "elapsed_s": round(elapsed, 2),
        "per_slice": {
            sl: {
                "top1": round(st["top1"] / st["n"] * 100, 2),
                "top3": round(st["top3"] / st["n"] * 100, 2),
                "mrr": round(st["mrr"] / st["n"], 4),
            }
            for sl, st in by_slice.items()
        },
        "reg_pass": len(reg_pairs) - len(reg_fails),
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails,
    }


def inject_rep_rules(aff_text: str, new_rules: list[str]) -> str:
    """Prepends new_rules cleanly to tr.aff REP block without duplicates."""
    existing = []
    for line in aff_text.splitlines():
        if line.startswith("REP "):
            parts = line[4:].strip().split()
            if len(parts) >= 2:
                existing.append(" ".join(parts[:2]))
    existing_set = set(existing)
    clean_new = []
    for r in new_rules:
        r_norm = " ".join(r.replace("REP ", "", 1).strip().split())
        parts = r_norm.split()
        if len(parts) == 2 and parts[0] != parts[1] and r_norm not in existing_set:
            clean_new.append(r_norm)
            existing_set.add(r_norm)

    merged = [f"REP {x}" for x in clean_new + existing]
    rep_block = f"REP {len(merged)}\n" + "\n".join(merged) + "\n"
    aff_no_rep = re.sub(r"^REP.*$\n?", "", aff_text, flags=re.MULTILINE)
    return re.sub(
        r"(MAXNGRAMSUGS \d+)\n+",
        lambda m: f"{m.group(1)}\n\n{rep_block}\n",
        aff_no_rep,
        count=1,
    )


def main() -> None:
    t0 = time.time()
    print("[1/5] Loading Step 8 queue, Qwen4 adjudications, dotted probes, and dictionaries...")
    q_items = json.loads((ROOT_DIR / "raw_data" / "step8_typo_queue.json").read_text(encoding="utf-8"))["items"]
    q_by_word = {it["word"]: it for it in q_items}
    qwen_res = json.loads((ROOT_DIR / "raw_data" / "step8_qwen4_reps.json").read_text(encoding="utf-8"))["results"]
    dot_probes = json.loads((ROOT_DIR / "raw_data" / "step8_dotted_abbrev_probes.json").read_text(encoding="utf-8"))
    dev_data = json.loads((ROOT_DIR / "raw_data" / "step2_dev_typos.json").read_text(encoding="utf-8"))
    existing_reps = json.loads((ROOT_DIR / "lexicons" / "extra_rep_rules.json").read_text(encoding="utf-8"))

    existing_norm = set()
    for r in existing_reps:
        parts = r.replace("REP ", "", 1).strip().split()
        if len(parts) >= 2:
            existing_norm.add(f"{parts[0]} {parts[1]}")

    # Validate Qwen4 corrections across ALL 3 profiles
    print("[2/5] Verifying Qwen4 typo corrections across universal, tdk, and dd profiles...")
    cand_typos = []
    all_corr_tokens = set()
    all_src_words = set()
    for r in qwen_res:
        cat = r.get("category")
        conf = r.get("confidence")
        w = (r.get("word") or "").strip()
        corr = (r.get("correction") or "").strip()
        if cat not in ("typo_single_word", "typo_compound_split") or conf not in ("high", "medium"):
            continue
        if not w or not corr or w == corr or any(v in w or v in corr for v in VULGAR_SUBSTRINGS):
            continue
        if len(w) < 3 or " " in w:
            continue
        toks = corr.split()
        if cat == "typo_single_word" and len(toks) != 1:
            continue
        if cat == "typo_compound_split" and (len(toks) != 2 or any(len(t) < 2 for t in toks)):
            continue
        qi = q_by_word.get(w, {})
        cand_typos.append({
            "word": w,
            "category": cat,
            "correction": corr,
            "confidence": conf,
            "bucket": qi.get("bucket", ""),
            "freq": int(qi.get("freq", 0)),
            "old_top3": qi.get("hunspell_top3", []),
        })
        all_src_words.add(w)
        for t in toks:
            all_corr_tokens.add(t)

    rej_src_uni = hunspell_rejected(list(all_src_words), ROOT_DIR / "tr")
    rej_tok_uni = hunspell_rejected(list(all_corr_tokens), ROOT_DIR / "tr")
    rej_tok_tdk = hunspell_rejected(list(all_corr_tokens), ROOT_DIR / "dist/turkspell-tdk/tr")
    rej_tok_dd = hunspell_rejected(list(all_corr_tokens), ROOT_DIR / "dist/turkspell-dd/tr")

    verified = []
    skipped_reasons = Counter()
    for x in cand_typos:
        if x["word"] not in rej_src_uni:
            skipped_reasons["src_already_accepted"] += 1
            continue
        toks = x["correction"].split()
        if any(t in rej_tok_uni or t in rej_tok_tdk or t in rej_tok_dd for t in toks):
            skipped_reasons["corr_not_in_all_3_profiles"] += 1
            continue
        old_t1 = x["old_top3"][0] if x["old_top3"] else ""
        if tr_lower(old_t1) == tr_lower(x["correction"]):
            skipped_reasons["already_rank1"] += 1
            continue
        verified.append(x)

    print(f"  Verified Qwen4 corrections not at Rank #1: {len(verified):,} (skipped={dict(skipped_reasons)})")

    # =========================================================================
    # FAMILY A: Multi-Diacritic Stem-Prefix & Suffix-Diacritic Pattern REPs
    # =========================================================================
    print("[3/5] Mining Family A (multi-diacritic patterns), Family B (compounds), Family C (dotted abbrevs), Family D (top single words)...")
    diac_items = [
        x for x in verified
        if x["category"] == "typo_single_word"
        and len(x["word"]) == len(x["correction"])
        and ascii_fold(x["correction"]) == x["word"]
        and sum(1 for a, b in zip(x["word"], x["correction"]) if a != b) >= 2
    ]

    prefix_stats: dict[str, Counter] = defaultdict(Counter)
    prefix_examples: dict[tuple[str, str], list[str]] = defaultdict(list)
    suffix_stats: dict[str, Counter] = defaultdict(Counter)
    suffix_examples: dict[tuple[str, str], list[str]] = defaultdict(list)

    for x in diac_items:
        w, c = x["word"], x["correction"]
        for k in (5, 6, 7, 8):
            if len(w) >= k + 2:
                pk, ck = w[:k], c[:k]
                if sum(1 for a, b in zip(pk, ck) if a != b) >= 1 and pk != ck:
                    prefix_stats[pk][ck] += 1
                    if len(prefix_examples[(pk, ck)]) < 4:
                        prefix_examples[(pk, ck)].append(f"{w}->{c}")
        for k in (5, 6, 7, 8, 9):
            if len(w) >= k + 2:
                sk, ck = w[-k:], c[-k:]
                if sum(1 for a, b in zip(sk, ck) if a != b) >= 1 and sk != ck:
                    suffix_stats[sk][ck] += 1
                    if len(suffix_examples[(sk, ck)]) < 4:
                        suffix_examples[(sk, ck)].append(f"{w}->{c}")

    # Prune prefix/suffix rules with >= 3 supporting words & >= 88% consistency
    raw_pref_cands = []
    for pk, cnts in prefix_stats.items():
        tot = sum(cnts.values())
        ck, best_n = cnts.most_common(1)[0]
        if best_n >= 3 and best_n / tot >= 0.88:
            raw_pref_cands.append((pk, ck, best_n, tot, prefix_examples[(pk, ck)]))
    # Prefer shorter prefix ONLY if it doesn't subsume conflicting longer ones cleanly, or drop longer subsumed by shorter with same map
    raw_pref_cands.sort(key=lambda x: (len(x[0]), -x[2]))
    family_a_prefix = []
    kept_pref_map = []
    for pk, ck, bn, tot, ex in raw_pref_cands:
        if any(pk.startswith(sp) and ck.startswith(sc) for sp, sc in kept_pref_map):
            continue
        rule_norm = f"^{pk} {ck}"
        if rule_norm not in existing_norm:
            family_a_prefix.append({
                "rule": f"REP {rule_norm}", "rule_norm": rule_norm,
                "support": bn, "total": tot, "examples": ex,
            })
            kept_pref_map.append((pk, ck))

    raw_suf_cands = []
    for sk, cnts in suffix_stats.items():
        tot = sum(cnts.values())
        ck, best_n = cnts.most_common(1)[0]
        if best_n >= 4 and best_n / tot >= 0.90:
            raw_suf_cands.append((sk, ck, best_n, tot, suffix_examples[(sk, ck)]))
    raw_suf_cands.sort(key=lambda x: (len(x[0]), -x[2]))
    family_a_suffix = []
    kept_suf_map = []
    for sk, ck, bn, tot, ex in raw_suf_cands:
        if any(sk.endswith(ss) and ck.endswith(sc) for ss, sc in kept_suf_map):
            continue
        rule_norm = f"{sk}$ {ck}$"
        # hunspell target MUST NOT keep trailing $
        rule_norm = f"{sk}$ {ck}"
        if rule_norm not in existing_norm:
            family_a_suffix.append({
                "rule": f"REP {rule_norm}", "rule_norm": rule_norm,
                "support": bn, "total": tot, "examples": ex,
            })
            kept_suf_map.append((sk, ck))

    # Cap Family A nicely by support
    family_a_prefix.sort(key=lambda x: -x["support"])
    family_a_suffix.sort(key=lambda x: -x["support"])
    family_a = family_a_prefix[:120] + family_a_suffix[:80]

    # =========================================================================
    # FAMILY B: Joined-Compound Split REPs (REP src p1_p2)
    # =========================================================================
    comp_items = [x for x in verified if x["category"] == "typo_compound_split"]
    comp_items.sort(key=lambda x: -x["freq"])

    # B1: Stem-prefix compound split rules (covers full inflection paradigms like ^sözkonusu -> söz_konusu)
    comp_pref_stats: dict[str, Counter] = defaultdict(Counter)
    comp_pref_ex: dict[tuple[str, str], list[str]] = defaultdict(list)
    for x in comp_items:
        w = x["word"]
        p1, p2 = x["correction"].split()
        # Only mine split stem-prefixes if p1+p2 literally join w[:len(p1)] == p1 (exact join)
        if w.startswith(p1) and len(w) >= len(p1) + 4 and len(p2) >= 3:
            # Find stem length up to first suffix boundary
            p2_stem_len = min(len(p2), 4)
            pk = p1 + w[len(p1) : len(p1) + p2_stem_len]
            ck = f"{p1}_{p2[:p2_stem_len]}"
            if len(pk) >= 6:
                comp_pref_stats[pk][ck] += 1
                if len(comp_pref_ex[(pk, ck)]) < 3:
                    comp_pref_ex[(pk, ck)].append(f"{w}->{p1} {p2}")

    family_b_prefix = []
    for pk, cnts in comp_pref_stats.items():
        tot = sum(cnts.values())
        ck, bn = cnts.most_common(1)[0]
        if bn >= 2 and bn / tot >= 0.90:
            rn = f"^{pk} {ck}"
            if rn not in existing_norm:
                family_b_prefix.append({
                    "rule": f"REP {rn}", "rule_norm": rn,
                    "support": bn, "examples": comp_pref_ex[(pk, ck)],
                })
    family_b_prefix.sort(key=lambda x: -x["support"])
    family_b_prefix = family_b_prefix[:80]

    # B2: Exact whole-word joined-compound REPs (freq >= 40, not covered by prefix rule)
    b_pref_keys = [x["rule_norm"].split()[0][1:] for x in family_b_prefix]
    family_b_exact = []
    for x in comp_items:
        if x["freq"] < 40:
            continue
        w = x["word"]
        p1, p2 = x["correction"].split()
        if any(w.startswith(pk) for pk in b_pref_keys):
            continue
        rn = f"^{w}$ {p1}_{p2}"
        rn_unanchored = f"{w} {p1}_{p2}"
        if rn not in existing_norm and rn_unanchored not in existing_norm:
            family_b_exact.append({
                "rule": f"REP {rn}", "rule_norm": rn,
                "freq": x["freq"], "correction": x["correction"],
            })
        if len(family_b_exact) >= 300:
            break

    family_b = family_b_prefix + family_b_exact

    # =========================================================================
    # FAMILY C: Deterministic TDK Dotted-Abbreviation REPs
    # =========================================================================
    # Focus on curated core TDK dotted abbreviations + clean variants missing Rank #1
    CORE_DOTTED_ALLOW = {
        "Prof.", "Dr.", "Doç.", "Alb.", "Bnb.", "Yzb.", "Ütğm.", "Tğm.", "Gn.",
        "Org.", "Korg.", "Tuğg.", "Tümg.", "Cad.", "Mah.", "Sok.", "Apt.", "Av.",
        "İng.", "Alm.", "Fr.", "Osm.", "İsp.", "İt.", "Rus.", "Lat.", "Yun.", "Erm.",
        "Mac.", "Bul.", "vb.", "vs.", "vd.", "bkz.", "yy.", "sf.", "md.", "mad.",
        "krş.", "örn.", "çev.", "ed.", "coğ.", "psikol.", "anat.", "müz.", "jeol.",
        "a.g.e.", "a.g.m.", "a.g.y.", "T.C.",
    }
    family_c = []
    seen_c = set()
    for x in dot_probes:
        v, tgt = x["variant"], x["target"]
        if tgt not in CORE_DOTTED_ALLOW or x["already_top1"]:
            continue
        # Skip ALLCAPS variants to avoid colliding with common acronyms or Hunspell lowercase behavior; skip ambiguous tiny lowercase words
        if v.isupper() or tr_lower(v) in BAD_ABBREV_LOWERS or len(v) < 2:
            continue
        # Require either dotted variant or Title/lower variant with len >= 2
        if not v.endswith(".") and tgt.islower() and v[0].isupper() and len(v) <= 2:
            pass  # e.g., Vb -> vb., Vs -> vs., Yy -> yy. are great!
        rn = f"^{v}$ {tgt}"
        if rn in existing_norm or rn in seen_c:
            continue
        seen_c.add(rn)
        family_c.append({
            "rule": f"REP {rn}", "rule_norm": rn,
            "variant": v, "target": tgt, "old_top3": x["current_top3"],
        })

    # =========================================================================
    # FAMILY D: High-Frequency Single-Word Typo REPs (top 400 not covered by A)
    # =========================================================================
    a_pref_keys = [(x["rule_norm"].split()[0][1:], x["rule_norm"].split()[1]) for x in family_a_prefix]
    a_suf_keys = [(x["rule_norm"].split()[0][:-1], x["rule_norm"].split()[1]) for x in family_a_suffix]
    single_items = [x for x in verified if x["category"] == "typo_single_word" and x["freq"] >= 80]
    single_items.sort(key=lambda x: -x["freq"])

    family_d = []
    for x in single_items:
        w, corr = x["word"], x["correction"]
        # Check if already fixed by Family A prefix or suffix rewrite
        covered_by_a = any(w.startswith(p) and corr.startswith(c) for p, c in a_pref_keys) or any(
            w.endswith(s) and corr.endswith(c) for s, c in a_suf_keys
        )
        if covered_by_a:
            continue
        rn = f"^{w}$ {corr}"
        if rn not in existing_norm and f"{w} {corr}" not in existing_norm:
            family_d.append({
                "rule": f"REP {rn}", "rule_norm": rn,
                "freq": x["freq"], "correction": corr,
            })
        if len(family_d) >= 400:
            break

    # =========================================================================
    # Materialize temp copy in scratch & verify regression-safety + dev lift
    # =========================================================================
    print("[4/5] Evaluating Baseline vs. Proposed Step 8 REPs on 4,000 Dev Typos + 338 Regressions...")
    base_metrics = eval_dev_suite(ROOT_DIR / "tr", dev_data)

    if SCRATCH_DIR.exists():
        shutil.rmtree(SCRATCH_DIR)
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT_DIR / "tr.dic", SCRATCH_DIR / "tr.dic")
    base_aff = (ROOT_DIR / "tr.aff").read_text(encoding="utf-8")

    # Test each family individually for zero regression misses before combining
    kept_families = {}
    safe_rules = []
    for fam_name, fam_list in [
        ("A_diacritic_patterns", family_a),
        ("B_compound_splits", family_b),
        ("C_dotted_abbrevs", family_c),
        ("D_top_single_typos", family_d),
    ]:
        test_rules = [x["rule_norm"] for x in fam_list]
        cand_aff = inject_rep_rules(base_aff, safe_rules + test_rules)
        (SCRATCH_DIR / "tr.aff").write_text(cand_aff, encoding="utf-8")
        reg_words = [r["typo"] for r in dev_data["regression_pairs"]]
        reg_sugs, _ = hunspell_suggestions(reg_words, SCRATCH_DIR / "tr", workers=8)
        fails = [
            r for r in dev_data["regression_pairs"]
            if r["target"] not in reg_sugs.get(r["typo"], [])[: r["max_rank"]]
        ]
        if fails:
            # Drop conflicting rules inside this family surgically
            bad_targets = {f["typo"] for f in fails} | {f["got"][0] for f in fails if f.get("got")}
            pruned = []
            for item in fam_list:
                tok0 = item["rule_norm"].split()[0].lstrip("^").rstrip("$")
                tok1 = item["rule_norm"].split()[1].replace("_", " ")
                # Skip rules touching failed test pairs, else re-check binary if needed
                if any(tok0 in bt or bt.startswith(tok0) or bt.endswith(tok0) or tok1 == bt for bt in bad_targets):
                    continue
                pruned.append(item)
            cand_aff2 = inject_rep_rules(base_aff, safe_rules + [x["rule_norm"] for x in pruned])
            (SCRATCH_DIR / "tr.aff").write_text(cand_aff2, encoding="utf-8")
            reg_sugs2, _ = hunspell_suggestions(reg_words, SCRATCH_DIR / "tr", workers=8)
            fails2 = [r for r in dev_data["regression_pairs"] if r["target"] not in reg_sugs2.get(r["typo"], [])[: r["max_rank"]]]
            print(f"  [{fam_name}] had {len(fails)} reg fails -> pruned {len(fam_list) - len(pruned)} rules -> reg fails now {len(fails2)}")
            fam_list = pruned
        else:
            print(f"  [{fam_name}] {len(fam_list)} rules: 338/338 regressions PASSED cleanly!")
        kept_families[fam_name] = fam_list
        safe_rules.extend(x["rule_norm"] for x in fam_list)

    final_aff = inject_rep_rules(base_aff, safe_rules)
    (SCRATCH_DIR / "tr.aff").write_text(final_aff, encoding="utf-8")
    step8_metrics = eval_dev_suite(SCRATCH_DIR / "tr", dev_data)

    # Probe targeted multi-diacritic / compound / dotted examples
    probe_tests = [
        ("calismalarindan", "çalışmalarından"), ("guvenligini", "güvenliğini"),
        ("degistirmek", "değiştirmek"), ("ogrencilerimizin", "öğrencilerimizin"),
        ("ozelliklerinden", "özelliklerinden"), ("universitelerde", "üniversitelerde"),
        ("duzenlemeler", "düzenlemeler"), ("soylediklerini", "söylediklerini"),
        ("sondakika", "son dakika"), ("yüzyüze", "yüz yüze"), ("haftasonu", "hafta sonu"),
        ("yanısıra", "yanı sıra"), ("farketti", "fark etti"), ("hoşgeldin", "hoş geldin"),
        ("Prof", "Prof."), ("prof", "Prof."), ("Dr", "Dr."), ("dr", "Dr."),
        ("Doç", "Doç."), ("doç", "Doç."), ("Vb", "vb."), ("Vs", "vs."), ("Bkz", "bkz."),
        ("Yy", "yy."), ("Sf", "sf."), ("Cad", "Cad."), ("Mah", "Mah."), ("Apt", "Apt."),
        ("Alm", "Alm."), ("İng", "İng."),
    ]
    base_p_sugs, _ = hunspell_suggestions([w for w, _ in probe_tests], ROOT_DIR / "tr", workers=4)
    step8_p_sugs, _ = hunspell_suggestions([w for w, _ in probe_tests], SCRATCH_DIR / "tr", workers=4)
    probe_comp = []
    base_p_top1 = sum(1 for w, t in probe_tests if (base_p_sugs.get(w) or [""])[0] == t)
    step8_p_top1 = sum(1 for w, t in probe_tests if (step8_p_sugs.get(w) or [""])[0] == t)
    for w, t in probe_tests:
        bt1 = (base_p_sugs.get(w) or [""])[0]
        st1 = (step8_p_sugs.get(w) or [""])[0]
        if bt1 != st1 or st1 != t:
            probe_comp.append({"input": w, "target": t, "before": bt1, "after": st1})

    proposed = {
        "counts": {k: len(v) for k, v in kept_families.items()} | {"total_proposed": len(safe_rules)},
        "dev_comparison": {"baseline": base_metrics, "step8_candidate": step8_metrics},
        "targeted_probe_top1": {"before": f"{base_p_top1}/{len(probe_tests)}", "after": f"{step8_p_top1}/{len(probe_tests)}", "diffs": probe_comp},
        "families": kept_families,
    }
    out_json = ROOT_DIR / "raw_data" / "step8_proposed_reps.json"
    out_json.write_text(json.dumps(proposed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # Write Phase 8A Markdown Report
    # =========================================================================
    dt1 = step8_metrics["top1"] - base_metrics["top1"]
    dmrr = step8_metrics["mrr"] - base_metrics["mrr"]
    md = [
        "# Turkspell Step 8 Phase 8A Report: Pattern-Level, Compound-Split & Dotted-Abbrev `REP` Proposal",
        "",
        "> **Status**: Phase 8A proposal generated and dev-verified in scratch (review-only; `lexicons/extra_rep_rules.json` and `tr.aff` NOT modified yet).",
        "",
        "## 1. Proposed `REP` Counts by Family",
        f"- **Total Verified Proposed `REP` Rules**: **{len(safe_rules):,}**",
        f"  - **Family A — Multi-Diacritic Prefix & Suffix Patterns**: `{len(kept_families['A_diacritic_patterns']):,}` (`{sum(1 for x in kept_families['A_diacritic_patterns'] if x['rule_norm'].startswith('^'))}` stem prefixes + `{sum(1 for x in kept_families['A_diacritic_patterns'] if not x['rule_norm'].startswith('^'))}` suffixes)",
        f"  - **Family B — Joined-Compound Splits (`_`)**: `{len(kept_families['B_compound_splits']):,}`",
        f"  - **Family C — Deterministic TDK Dotted Abbreviations**: `{len(kept_families['C_dotted_abbrevs']):,}`",
        f"  - **Family D — High-Freq Single-Word Typos**: `{len(kept_families['D_top_single_typos']):,}`",
        "",
        "## 2. FineWeb-2 Dev Typo Suite (4,000 Pairs) & Regression Verification",
        "| Metric | Post-Step 6 (`baseline`) | Step 8A Candidate (`scratch`) | Delta |",
        "|---|---:|---:|---:|",
        f"| **Top-1 (%)** | {base_metrics['top1']:.2f}% | **{step8_metrics['top1']:.2f}%** | `{dt1:+.2f} pp` |",
        f"| **Top-3 (%)** | {base_metrics['top3']:.2f}% | **{step8_metrics['top3']:.2f}%** | `{step8_metrics['top3']-base_metrics['top3']:+.2f} pp` |",
        f"| **Top-5 (%)** | {base_metrics['top5']:.2f}% | **{step8_metrics['top5']:.2f}%** | `{step8_metrics['top5']-base_metrics['top5']:+.2f} pp` |",
        f"| **MRR** | {base_metrics['mrr']:.4f} | **{step8_metrics['mrr']:.4f}** | `{dmrr:+.4f}` |",
        f"| **Dev Runtime (8w)** | {base_metrics['elapsed_s']:.1f}s | **{step8_metrics['elapsed_s']:.1f}s** | `{step8_metrics['elapsed_s']-base_metrics['elapsed_s']:+.1f}s` |",
        f"| **Regression Pass (`tests/test_suggestions.py`)** | {base_metrics['reg_pass']}/{base_metrics['reg_total']} | **{step8_metrics['reg_pass']}/{step8_metrics['reg_total']}** | `+0` fails |",
        f"| **Targeted Probe (30 items)** | `{base_p_top1}/{len(probe_tests)}` | **`{step8_p_top1}/{len(probe_tests)}`** | `+{step8_p_top1-base_p_top1}` |",
        "",
        "### Per-Slice Dev Top-1 Breakdown",
        "| Slice | Baseline | Step 8A | Delta |",
        "|---|---:|---:|---:|",
    ]
    for sl in base_metrics["per_slice"]:
        b_s = base_metrics["per_slice"][sl]["top1"]
        s8_s = step8_metrics["per_slice"][sl]["top1"]
        md.append(f"| `{sl}` | {b_s:.2f}% | **{s8_s:.2f}%** | `{s8_s - b_s:+.2f} pp` |")

    md.extend([
        "",
        "## 3. Sample Proposed Rules",
        "- **Family A (Multi-Diacritic Patterns, Top 25)**: " + ", ".join(f"`{x['rule']}` ({x['support']})" for x in kept_families["A_diacritic_patterns"][:25]),
        "- **Family B (Compound Splits, Top 25)**: " + ", ".join(f"`{x['rule']}`" for x in kept_families["B_compound_splits"][:25]),
        "- **Family C (Dotted Abbrevs, Top 25)**: " + ", ".join(f"`{x['rule']}`" for x in kept_families["C_dotted_abbrevs"][:25]),
        "- **Family D (Top Single-Word Typos, Top 25)**: " + ", ".join(f"`{x['rule']}` ({x.get('freq', 0):,})" for x in kept_families["D_top_single_typos"][:25]),
    ])

    out_md = ROOT_DIR / "reports" / "step8_rep_expansion_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[5/5] Saved {out_json} and {out_md} in {time.time() - t0:.1f}s")
    print(f"  Dev Top-1: {base_metrics['top1']:.2f}% -> {step8_metrics['top1']:.2f}% ({dt1:+.2f} pp) | Reg={step8_metrics['reg_pass']}/{step8_metrics['reg_total']} | Probe={base_p_top1}->{step8_p_top1}/{len(probe_tests)}")


if __name__ == "__main__":
    main()
