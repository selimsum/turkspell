"""
tools/prepare_step25_queue.py
=============================
Step 25 — Phase 25A (Review-Only, Zero Benchmark Leakage):
Builds raw_data/step25_queue.json across 4 tracks:
  - Track 1: Complete static + Hunspell audit of all 7,848 rules in lexicons/extra_rep_rules.json
             (duplicates, invalid targets, valid-source no-ops, shadowed exact ^word$ rules).
  - Track 2: Proper nouns, missing apostrophes & TDK vs Universal parity
             (flag diffs, Univ-only caps, p/ç/t/k voicing parity, non-derived common-case flag leaks,
             and high-freq missing-apostrophe false-negative scan).
  - Track 3: Dotted abbreviations from raw_data/tdk_kisaltmalar_2026.json + custom_abbreviations.json
             (missing dotted heads, zero-affix dotted heads, bare undotted forms accepted in TDK,
             missing Rank-1 bare->dotted REPs, and dotted+'+suffix trap probes).
  - Track 4: Top 500 real-world FineWeb-2 OOV lowercase purely-Turkish words (freq >= 300)
             rejected by Universal.

Review-only: does NOT edit lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/prepare_step25_queue.py
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
from utf8_flag_mapping import LONG_TO_UTF8, UTF8_TO_LONG  # noqa: E402

UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")
TDK_DICT = str(ROOT / "dist" / "turkspell-tdk" / "tr")

NS_CHAR = "∰"
FB_CHAR = "⋌"
VOICE_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}
LOWER_TR_RE = re.compile(r"^[a-zçğıöşüâîû]{4,24}$")
DERIVED_RE = re.compile(r"(lı|li|lu|lü|ca|ce|ça|çe|lık|lik|luk|lük|cı|ci|cu|cü|çı|çi|çu|çü)$")

COMMON_CASE_LONG = {
    "AC", "DA", "LO", "AB", "GE", "IN", "EQ",
    "B1", "B2", "B3", "B4", "F1", "F2", "F3", "F4",
    "V1", "V2", "V3", "V4", "D1", "D2", "D3", "D4",
    "C1", "C2", "C3", "C4", "G1", "G2", "G3", "G4",
}
COMMON_CASE_UTF8 = {LONG_TO_UTF8[k] for k in COMMON_CASE_LONG if k in LONG_TO_UTF8}


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def load_dic(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        h, fl = line.split("/", 1) if "/" in line else (line, "")
        if h:
            out[h] = fl
    return out


def hunspell_rejected(dict_path: str, words: list[str], chunk_size: int = 8000) -> set[str]:
    uniq = list(dict.fromkeys(w for w in words if w))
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


def hunspell_sugs(dict_path: str, words: list[str], chunk_size: int = 1000) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(w for w in words if w))
    out: dict[str, list[str]] = {}
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            ["hunspell", "-d", dict_path, "-a"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        idx = 0
        for raw in p.stdout.splitlines():
            line = raw.strip()
            if not line:
                idx += 1
                continue
            if line.startswith("@"):
                continue
            cur = batch[idx] if idx < len(batch) else None
            if line.startswith("&"):
                parts = line.split(":", 1)
                hdr = parts[0].split()
                key = cur if cur is not None else (hdr[1] if len(hdr) > 1 else "")
                if key and key not in out:
                    out[key] = [s.strip() for s in parts[1].split(",") if s.strip()] if len(parts) > 1 else []
            elif line.startswith(("#", "?")):
                hdr = line.split()
                key = cur if cur is not None else (hdr[1] if len(hdr) > 1 else "")
                if key and key not in out:
                    out[key] = []
            elif line.startswith(("*", "+", "-")):
                if cur and cur not in out:
                    out[cur] = []
        for w in batch:
            out.setdefault(w, [])
    return out


def main() -> None:
    t0 = time.time()
    print("[*] Loading dictionaries, lexicons, TDK 2026 abbreviations, and FineWeb-2 frequencies...")
    u_dic = load_dic(Path(UNIV_DICT + ".dic"))
    t_dic = load_dic(Path(TDK_DICT + ".dic"))
    reps: list[str] = json.loads((ROOT / "lexicons" / "extra_rep_rules.json").read_text(encoding="utf-8"))
    custom_names_raw = json.loads((ROOT / "lexicons" / "custom_names.json").read_text(encoding="utf-8"))
    custom_abbrevs_raw = json.loads((ROOT / "lexicons" / "custom_abbreviations.json").read_text(encoding="utf-8"))
    bad_stems_raw = json.loads((ROOT / "lexicons" / "bad_stems.json").read_text(encoding="utf-8"))
    kis = json.loads((ROOT / "raw_data" / "tdk_kisaltmalar_2026.json").read_text(encoding="utf-8"))

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab: dict[str, int] = fw["vocab_ge5"]

    # ── TRACK 1: Complete extra_rep_rules.json (7,848 rules) audit ───────────
    print(f"[*] Track 1: Auditing all {len(reps):,} extra_rep_rules.json entries...")
    parsed_reps = []
    lhs_counter: Counter[str] = Counter()
    all_targets: set[str] = set()
    all_sources: set[str] = set()
    anchored_srcs: list[str] = []
    anchored_lhs_bare: set[str] = set()

    for i, r in enumerate(reps):
        parts = r.split()
        if len(parts) != 3 or parts[0] != "REP":
            continue
        lhs, rhs = parts[1], parts[2]
        lhs_counter[lhs] += 1
        if lhs.startswith("^") and lhs.endswith("$"):
            kind = "anchored"
            src = lhs[1:-1]
            all_sources.add(src)
            anchored_srcs.append(src)
            anchored_lhs_bare.add(tr_lower(src))
            for tok in rhs.replace("_", " ").split():
                all_targets.add(tok)
        elif lhs.startswith("^"):
            kind = "prefix"
        elif lhs.endswith("$"):
            kind = "suffix"
        else:
            kind = "substring"
        parsed_reps.append((i, r, kind, lhs, rhs))

    bad_tgt_u = hunspell_rejected(UNIV_DICT, sorted(all_targets))
    bad_tgt_t = hunspell_rejected(TDK_DICT, sorted(all_targets))
    bad_src_u = hunspell_rejected(UNIV_DICT, sorted(all_sources))
    bad_src_t = hunspell_rejected(TDK_DICT, sorted(all_sources))

    print(f"    Running hunspell -a on {len(set(anchored_srcs)):,} anchored ^word$ inputs (Univ + TDK)...")
    sugs_u = hunspell_sugs(UNIV_DICT, anchored_srcs, chunk_size=1000)
    sugs_t = hunspell_sugs(TDK_DICT, anchored_srcs, chunk_size=1000)

    track1_items = []
    dup_lhs = sorted([(k, v) for k, v in lhs_counter.items() if v > 1], key=lambda x: (-x[1], x[0]))
    t1_stats = Counter()
    for i, r, kind, lhs, rhs in parsed_reps:
        tgt_text = rhs.replace("_", " ")
        tgt_toks = tgt_text.split()
        item = {
            "id": f"rep:{i}",
            "index": i,
            "rule": r,
            "kind": kind,
            "lhs": lhs,
            "rhs": rhs,
            "dup_lhs": lhs_counter[lhs] > 1,
            "target_valid_u": None,
            "target_valid_t": None,
            "source_valid_u": None,
            "source_valid_t": None,
            "shadowed_u": False,
            "shadowed_t": False,
            "rank_u": None,
            "rank_t": None,
            "cur_top3_u": [],
            "cur_top3_t": [],
        }
        t1_stats[f"kind:{kind}"] += 1
        if kind == "anchored":
            src = lhs[1:-1]
            tv_u = all(t not in bad_tgt_u for t in tgt_toks)
            tv_t = all(t not in bad_tgt_t for t in tgt_toks)
            sv_u = src not in bad_src_u
            sv_t = src not in bad_src_t
            su = sugs_u.get(src, [])
            st = sugs_t.get(src, [])
            ru = (su.index(tgt_text) + 1) if tgt_text in su else 0
            rt = (st.index(tgt_text) + 1) if tgt_text in st else 0
            item.update({
                "target_valid_u": tv_u,
                "target_valid_t": tv_t,
                "source_valid_u": sv_u,
                "source_valid_t": sv_t,
                "shadowed_u": (not sv_u) and (ru != 1),
                "shadowed_t": (not sv_t) and (rt != 1),
                "rank_u": ru,
                "rank_t": rt,
                "cur_top3_u": su[:3],
                "cur_top3_t": st[:3],
            })
            if not tv_u:
                t1_stats["invalid_target_u"] += 1
            if not tv_t:
                t1_stats["invalid_target_t"] += 1
            if sv_u and sv_t:
                t1_stats["valid_source_both"] += 1
            if item["shadowed_u"]:
                t1_stats["shadowed_u"] += 1
            if item["shadowed_t"]:
                t1_stats["shadowed_t"] += 1
        track1_items.append(item)
    print(f"    Track 1 stats: {dict(t1_stats)} | dup_lhs={len(dup_lhs)}")

    # ── TRACK 2: Proper Nouns, Missing Apostrophes & TDK Parity ──────────────
    print("[*] Track 2: Auditing TDK vs Univ proper-noun parity, voicing & missing apostrophes...")
    u_cap = {h: fl for h, fl in u_dic.items() if h and h[0].isupper() and FB_CHAR not in fl}
    t_cap = {h: fl for h, fl in t_dic.items() if h and h[0].isupper() and FB_CHAR not in fl}
    only_u_cap = sorted(set(u_cap) - set(t_cap))

    flag_diffs = []
    u_only_flag_cnt: Counter[str] = Counter()
    t_only_flag_cnt: Counter[str] = Counter()
    for h in sorted(set(u_cap) & set(t_cap)):
        uf = set(u_cap[h]) - {NS_CHAR}
        tf = set(t_cap[h]) - {NS_CHAR}
        if uf != tf:
            uo = sorted(UTF8_TO_LONG.get(c, c) for c in (uf - tf))
            to = sorted(UTF8_TO_LONG.get(c, c) for c in (tf - uf))
            for f_ in uo:
                u_only_flag_cnt[f_] += 1
            for f_ in to:
                t_only_flag_cnt[f_] += 1
            flag_diffs.append({"lemma": h, "univ_only": uo, "tdk_only": to})

    name_lemmas = sorted({x["lemma"].strip() for x in custom_names_raw if x.get("lemma")})

    # 2A: Voicing parity probe on all custom_names ending in p/ç/t/k
    pctk_names = [
        n for n in name_lemmas
        if " " not in n and "." not in n and "'" not in n and n[-1] in VOICE_MAP and n[0].isupper()
    ]
    voicing_probes = []
    probe_words_v = []
    for n in pctk_names:
        v_stem = n[:-1] + VOICE_MAP[n[-1]]
        for suf in ("'a", "'ı", "'ın", "'e", "'i", "'in"):
            probe_words_v.append(n + suf)
            probe_words_v.append(v_stem + suf)
    rej_v_u = hunspell_rejected(UNIV_DICT, probe_words_v)
    rej_v_t = hunspell_rejected(TDK_DICT, probe_words_v)
    voicing_diffs = []
    for n in pctk_names:
        v_stem = n[:-1] + VOICE_MAP[n[-1]]
        for suf in ("'a", "'ı", "'ın", "'e", "'i", "'in"):
            for form, kind in ((n + suf, "unvoiced"), (v_stem + suf, "voiced")):
                acc_u = form not in rej_v_u
                acc_t = form not in rej_v_t
                if acc_u != acc_t:
                    voicing_diffs.append({"name": n, "form": form, "kind": kind, "acc_u": acc_u, "acc_t": acc_t})

    # 2B: Common-case flag leaks on custom_names (separate derived vs suspicious non-derived)
    suspicious_common_case = []
    derived_common_case_count = 0
    for n in name_lemmas:
        if n in u_cap and " " not in n and not n.endswith("."):
            leak = sorted(UTF8_TO_LONG.get(c, c) for c in (set(u_cap[n]) & COMMON_CASE_UTF8))
            if leak:
                if DERIVED_RE.search(n):
                    derived_common_case_count += 1
                else:
                    suspicious_common_case.append({
                        "id": f"t2:{n}",
                        "track": "track2_proper",
                        "token": n,
                        "freq": vocab.get(tr_lower(n), 0),
                        "leaked_flags": leak,
                        "in_tdk": n in t_cap,
                        "lower_in_tdk": tr_lower(n) in t_dic,
                    })
    suspicious_common_case.sort(key=lambda x: (-x["freq"], x["token"]))

    # 2B: Missing-apostrophe false-negative scan on top 2,000 custom_names by FineWeb-2 freq
    single_upper_names = [
        n for n in name_lemmas
        if n in t_cap and " " not in n and "." not in n and "'" not in n and n[0].isupper() and not DERIVED_RE.search(n)
    ]
    single_upper_names.sort(key=lambda n: (-vocab.get(tr_lower(n), 0), n))
    top2k_names = single_upper_names[:2000]
    miss_probes = []
    miss_map = []
    for n in top2k_names:
        for suf in ("da", "de", "ta", "te", "a", "e", "ın", "in"):
            fw_tok = n + suf
            miss_probes.append(fw_tok)
            miss_map.append((n, suf, fw_tok))
    rej_miss_t = hunspell_rejected(TDK_DICT, miss_probes)
    missing_apos_leaks = []
    for n, suf, tok in miss_map:
        if tok not in rej_miss_t:
            missing_apos_leaks.append({
                "name": n,
                "form": tok,
                "suf": suf,
                "lower_freq": vocab.get(tr_lower(n), 0),
                "has_common_case_in_t": bool(set(t_cap[n]) & COMMON_CASE_UTF8),
                "lower_in_t": tr_lower(n) in t_dic,
            })
    print(
        f"    Track 2: univ_only_cap={len(only_u_cap)}, flag_diffs={len(flag_diffs)}, "
        f"pctk_voicing_diffs={len(voicing_diffs)}, derived_cc={derived_common_case_count}, "
        f"suspicious_cc={len(suspicious_common_case)}, missing_apos_accepted_tdk={len(missing_apos_leaks)}"
    )

    # ── TRACK 3: Dotted Abbreviations (TDK 2026 + custom_abbreviations) ──────
    print("[*] Track 3: Auditing dotted abbreviations vs TDK 2026...")
    kis_meaning: dict[str, str] = {}
    for rec in kis["kayitlar"]:
        k = (rec.get("kisaltma") or "").strip()
        ans = "; ".join((a.get("tr") or "") for a in rec.get("anlamlar", []) if a.get("tr"))
        if k:
            kis_meaning[k] = ans[:120]

    all_kis = sorted(kis_meaning.keys())
    single_dotted = [k for k in all_kis if "." in k and " " not in k]
    custom_dotted = sorted({
        (x.get("lemma") or "").strip()
        for x in custom_abbrevs_raw
        if "." in (x.get("lemma") or "") and " " not in (x.get("lemma") or "")
    })
    union_dotted = sorted(set(single_dotted) | set(custom_dotted))

    missing_dotted_tdk = [k for k in single_dotted if k not in t_dic or FB_CHAR in t_dic[k]]
    missing_custom_dotted_tdk = [k for k in custom_dotted if k not in t_dic or FB_CHAR in t_dic[k]]
    zero_affix_dotted_tdk = [
        k for k in union_dotted
        if k in t_dic and FB_CHAR not in t_dic[k] and not (set(t_dic[k]) - {NS_CHAR, "X"})
    ]

    # Probe bare undotted forms for ALL union_dotted single-dot entries
    bare_candidates = []
    bare_to_dotted: dict[str, list[str]] = {}
    for k in union_dotted:
        if k.endswith(".") and k.count(".") == 1 and len(k) >= 2:
            bare = k[:-1]
            bare_candidates.append(bare)
            bare_to_dotted.setdefault(bare, []).append(k)
    rej_bare_t = hunspell_rejected(TDK_DICT, bare_candidates)
    sugs_bare_t = hunspell_sugs(TDK_DICT, sorted(rej_bare_t), chunk_size=500)

    track3_undotted_items = []
    missing_bare_to_dotted_rep = []
    for bare in sorted(bare_to_dotted.keys()):
        dotted_list = bare_to_dotted[bare]
        meanings = [kis_meaning.get(d, "") for d in dotted_list if kis_meaning.get(d)]
        if bare not in rej_bare_t:
            track3_undotted_items.append({
                "id": f"t3:{bare}",
                "track": "track3_undotted_abbrev",
                "token": bare,
                "dotted": dotted_list,
                "tdk_meaning": " | ".join(meanings)[:160],
                "freq": vocab.get(tr_lower(bare), 0),
                "in_tdk_as_lower": bare.islower() or (tr_lower(bare) in t_dic),
                "in_custom_abbrevs": bare in {x.get("lemma", "").strip() for x in custom_abbrevs_raw},
            })
        else:
            su = sugs_bare_t.get(bare, [])
            top1_ok = any(su and su[0] == d for d in dotted_list)
            if not top1_ok:
                missing_bare_to_dotted_rep.append({
                    "bare": bare,
                    "expected": dotted_list[0],
                    "all_dotted": dotted_list,
                    "cur_top3": su[:3],
                    "freq": vocab.get(tr_lower(bare), 0),
                    "tdk_meaning": " | ".join(meanings)[:120],
                })

    # Probe dotted+'+suffix false-negative leaks on single_dotted
    apos_probes = []
    for k in single_dotted:
        if k.endswith("."):
            for suf in ("'leri", "'da", "'de", "'a", "'e", "'ın", "'in"):
                apos_probes.append(k + suf)
    rej_apos_t = hunspell_rejected(TDK_DICT, apos_probes)
    dotted_apos_leaks = sorted(set(apos_probes) - rej_apos_t)

    print(
        f"    Track 3: single_dotted={len(single_dotted)}, union_dotted={len(union_dotted)}, "
        f"missing_tdk={len(missing_dotted_tdk)}, zero_affix={len(zero_affix_dotted_tdk)}, "
        f"bare_accepted={len(track3_undotted_items)}, missing_bare_rep={len(missing_bare_to_dotted_rep)}, "
        f"dotted_apos_leaks={len(dotted_apos_leaks)}"
    )

    # ── TRACK 4: Real-World FineWeb-2 OOV Precision Audit ────────────────────
    print("[*] Track 4: Scanning FineWeb-2 top OOV lowercase tokens rejected by Universal...")
    bad_stem_set = {tr_lower(x.get("lemma", x) if isinstance(x, dict) else str(x)) for x in bad_stems_raw}
    s24_skip: set[str] = set()
    s24_q_path = ROOT / "raw_data" / "step24_queue.json"
    if s24_q_path.exists():
        s24_q = json.loads(s24_q_path.read_text(encoding="utf-8"))
        for it in s24_q.get("colloquial_and_compound_reps", []):
            s24_skip.add(tr_lower(it["token"]))

    fw_pool = [
        (tok, vf) for tok, vf in vocab.items()
        if vf >= 300 and LOWER_TR_RE.match(tok)
        and tok not in bad_stem_set
        and tok not in anchored_lhs_bare
        and tok not in s24_skip
    ]
    fw_pool.sort(key=lambda x: (-x[1], x[0]))
    # Check top 8,000 candidates to get 500 rejected ones cleanly
    cand_toks = [t for t, _ in fw_pool[:8000]]
    rej_fw_u = hunspell_rejected(UNIV_DICT, cand_toks)
    top500_oov = [(t, vf) for t, vf in fw_pool[:8000] if t in rej_fw_u][:500]
    oov_sugs = hunspell_sugs(UNIV_DICT, [t for t, _ in top500_oov], chunk_size=500)
    track4_items = [
        {
            "id": f"t4:{tok}",
            "track": "track4_oov",
            "token": tok,
            "freq": vf,
            "cur_top3": oov_sugs.get(tok, [])[:3],
        }
        for tok, vf in top500_oov
    ]
    print(f"    Track 4: scanned={len(cand_toks):,}, rejected={len(rej_fw_u):,}, kept_top={len(track4_items)}")

    out = ROOT / "raw_data" / "step25_queue.json"
    payload = {
        "meta": {
            "step": "25A",
            "zero_benchmark_leakage": True,
            "elapsed_s": round(time.time() - t0, 1),
            "counts": {
                "track1_total_reps": len(track1_items),
                "track1_anchored": t1_stats["kind:anchored"],
                "track1_dup_lhs": len(dup_lhs),
                "track1_invalid_target_u": t1_stats["invalid_target_u"],
                "track1_invalid_target_t": t1_stats["invalid_target_t"],
                "track1_valid_source_both": t1_stats["valid_source_both"],
                "track1_shadowed_u": t1_stats["shadowed_u"],
                "track1_shadowed_t": t1_stats["shadowed_t"],
                "track2_univ_only_cap": len(only_u_cap),
                "track2_flag_diffs": len(flag_diffs),
                "track2_voicing_diffs": len(voicing_diffs),
                "track2_suspicious_cc": len(suspicious_common_case),
                "track2_missing_apos_leaks": len(missing_apos_leaks),
                "track3_bare_accepted": len(track3_undotted_items),
                "track3_missing_bare_rep": len(missing_bare_to_dotted_rep),
                "track3_dotted_apos_leaks": len(dotted_apos_leaks),
                "track4_oov": len(track4_items),
            },
        },
        "track1_dup_lhs": dup_lhs,
        "track1_rep_items": track1_items,
        "track2": {
            "univ_only_cap": only_u_cap,
            "u_only_flag_counts": dict(u_only_flag_cnt.most_common()),
            "t_only_flag_counts": dict(t_only_flag_cnt.most_common()),
            "flag_diffs": flag_diffs,
            "voicing_diffs": voicing_diffs,
            "derived_common_case_count": derived_common_case_count,
            "suspicious_common_case": suspicious_common_case,
            "missing_apos_leaks": missing_apos_leaks,
        },
        "track3": {
            "missing_dotted_tdk": missing_dotted_tdk,
            "missing_custom_dotted_tdk": missing_custom_dotted_tdk,
            "zero_affix_dotted_tdk": zero_affix_dotted_tdk,
            "undotted_accepted_items": track3_undotted_items,
            "missing_bare_to_dotted_rep": missing_bare_to_dotted_rep,
            "dotted_apos_leaks": dotted_apos_leaks,
        },
        "track4_oov_items": track4_items,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
