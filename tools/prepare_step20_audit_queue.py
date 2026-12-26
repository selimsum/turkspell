"""
tools/prepare_step20_audit_queue.py
===================================
Step 20 Phase 20A — Step 1:
Builds the zero-benchmark-leakage audit queue raw_data/step20_queue.json across
5 tracks (Option 1 + Option 2):
  - Track 1A (rep_shadowing): audits Universal & TDK tr.aff REP ordering for
    exact anchored ^word$ rules shadowed by earlier broad suffix/prefix/substring rules.
  - Track 1B (fw2_typos + gen_stem_reps): mines FineWeb-2 freq >= 25 rejected
    lowercase tokens not yet adjudicated in Steps 3/8/14 where Top-1 is empty,
    outranked in Top-5 by a higher-freq word, or freq >= 50 with low-freq/dist>1 Top-1;
    plus candidate generalized stem-prefix ^badstem -> goodstem REPs.
  - Track 2A (proper_flag_leaks): audits TitleCase entries carrying BOTH proper
    and plain case flags (58) + non-derivative plain-only TitleCase entries.
  - Track 2B (tdk_proper_precision): audits TitleCase derived proper nouns and
    p/ç/t/k consonant-voicing proper nouns where Universal and TDK disagree.
  - Track 2C (apostrophe_reps): mines high-freq missing-apostrophe proper-noun
    tokens (Ankarada -> Ankara'da) and false-apostrophe derived-proper traps
    (Türkçe'de -> Türkçede) where Hunspell does not already rank the gold form #1.

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/prepare_step20_audit_queue.py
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
sys.path.insert(0, str(ROOT / "build"))
from utf8_flag_mapping import LONG_TO_UTF8  # noqa: E402

UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")
TDK_DICT = str(ROOT / "dist" / "turkspell-tdk" / "tr")

LOWER_TR_RE = re.compile(r"^[a-zçğıöşüâîû]+$")
DERIV_SUFFIX_RE = re.compile(
    r"(lı|li|lu|lü|lık|lik|luk|lük|ca|ce|ça|çe|cı|ci|cu|cü|sız|siz|suz|süz|gil|lar|ler)$"
)


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def tr_title(s: str) -> str:
    if not s:
        return s
    first = s[0]
    if first == "i":
        up = "İ"
    elif first == "ı":
        up = "I"
    else:
        up = first.upper()
    return up + s[1:]


def edit_dist_le2(a: str, b: str) -> int:
    """Fast Levenshtein distance capped at 3."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        row_min = i
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            cur[j] = v
            if v < row_min:
                row_min = v
        if row_min > 2:
            return 3
        prev = cur
    return min(prev[-1], 3)


def hunspell_rejected(dict_path: str, words: list[str], chunk_size: int = 5000) -> set[str]:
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


def hunspell_sugs(dict_path: str, words: list[str], chunk_size: int = 1000) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(words))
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
            timeout=240,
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


def extract_seen_tokens() -> set[str]:
    seen: set[str] = set()
    for fn in ("step3_qwen4_adjudicated.json", "step8_qwen4_reps.json", "step14_qwen4_typos.json"):
        p = ROOT / "raw_data" / fn
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        res = data.get("results", []) if isinstance(data, dict) else data
        if isinstance(res, list):
            for rec in res:
                if not isinstance(rec, dict):
                    continue
                for k in ("word", "token", "typo", "probe", "bad", "input"):
                    v = rec.get(k)
                    if isinstance(v, str) and v:
                        seen.add(tr_lower(v))
        elif isinstance(res, dict):
            for k in res:
                if isinstance(k, str) and k:
                    seen.add(tr_lower(k))
    return seen


def audit_rep_shadowing(aff_path: Path) -> dict:
    lines = aff_path.read_text(encoding="utf-8").splitlines()
    reps = []
    for i, l in enumerate(lines, 1):
        if l.startswith("REP "):
            p = l.split()
            if len(p) == 3:
                reps.append((i, p[1], p[2]))
    gen_before = []
    shadowed = []
    for ln, s, d in reps:
        if not (s.startswith("^") and s.endswith("$")):
            gen_before.append((ln, s, d))
        else:
            w = s[1:-1]
            for gln, gs, gd in gen_before:
                hit = False
                if gs.startswith("^"):
                    pat = gs[1:]
                    if w.startswith(pat):
                        hit = True
                elif gs.endswith("$"):
                    pat = gs[:-1]
                    if w.endswith(pat):
                        hit = True
                else:
                    if gs in w:
                        hit = True
                if hit:
                    shadowed.append({
                        "word": w,
                        "target": d,
                        "line": ln,
                        "shadowed_by": f"L{gln}: {gs} -> {gd}",
                    })
                    break
    first_gen = next((idx for idx, (_, s, _) in enumerate(reps) if not (s.startswith("^") and s.endswith("$"))), len(reps))
    anchored_after = sum(1 for _, s, _ in reps[first_gen:] if s.startswith("^") and s.endswith("$"))
    return {
        "total_rep": len(reps),
        "general_rules": len(gen_before),
        "anchored_after_first_general": anchored_after,
        "potentially_shadowed_anchored": len(shadowed),
        "examples": shadowed[:40],
    }


def main() -> None:
    t0 = time.time()
    print("[*] Loading authority lists, lexicons, and FineWeb-2 frequencies...")
    tdk_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "tdk_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}
    dd_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}

    custom_names_raw = json.loads((ROOT / "lexicons" / "custom_names.json").read_text(encoding="utf-8"))
    custom_names_set = {e["lemma"] for e in custom_names_raw if isinstance(e, dict) and e.get("lemma")}
    zemb_raw = json.loads((ROOT / "lexicons" / "zemberek_lexicon.json").read_text(encoding="utf-8"))
    zemb_set = {e["lemma"] for e in zemb_raw if isinstance(e, dict) and e.get("lemma")}

    extra_reps = json.loads((ROOT / "lexicons" / "extra_rep_rules.json").read_text(encoding="utf-8"))
    existing_rep_probes = set()
    for r in extra_reps:
        parts = r.split()
        if len(parts) >= 3:
            p = parts[1]
            if p.startswith("^") and p.endswith("$"):
                existing_rep_probes.add(tr_lower(p[1:-1]))
            else:
                existing_rep_probes.add(tr_lower(p))

    seen_tokens = extract_seen_tokens()
    print(f"    Existing REP probes={len(existing_rep_probes):,}, previously adjudicated tokens={len(seen_tokens):,}")

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab_ge5: dict[str, int] = fw["vocab_ge5"]
    cap_ge5: dict[str, int] = fw["cap_ge5"]
    print(f"    FineWeb-2 vocab_ge5={len(vocab_ge5):,}, cap_ge5={len(cap_ge5):,}")

    # Track 1A: REP shadowing audit
    print("[*] Track 1A: Auditing REP shadowing in Universal & TDK tr.aff...")
    rep_shadowing = {
        "universal": audit_rep_shadowing(ROOT / "dist" / "turkspell-universal" / "tr.aff"),
        "tdk": audit_rep_shadowing(ROOT / "dist" / "turkspell-tdk" / "tr.aff"),
    }
    print(f"    Universal: {rep_shadowing['universal']['potentially_shadowed_anchored']:,} shadowed anchored REPs | TDK: {rep_shadowing['tdk']['potentially_shadowed_anchored']:,}")

    # Parse Universal & TDK .dic entries
    proper_flags = {LONG_TO_UTF8[k] for k in LONG_TO_UTF8 if k.startswith("p")}
    plain_case_flags = {
        LONG_TO_UTF8[k]
        for k in ("AC", "DA", "LO", "AB", "GE", "IN", "EQ",
                  "B1", "B2", "B3", "B4", "F1", "F2", "F3", "F4",
                  "V1", "V2", "V3", "V4", "D1", "D2", "D3", "D4",
                  "C1", "C2", "C3", "C4", "G1", "G2", "G3", "G4")
        if k in LONG_TO_UTF8
    }

    def parse_dic(path: Path) -> tuple[set[str], dict[str, set[str]], set[str]]:
        lower_stems = set()
        cap_map: dict[str, set[str]] = {}
        all_stems = set()
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:
            w, fl = line.split("/", 1) if "/" in line else (line, "")
            if not w or " " in w:
                continue
            flset = set(fl)
            all_stems.add(tr_lower(w))
            if w[0].islower():
                lower_stems.add(w)
            elif w[0].isupper() and not w.isupper():
                cap_map.setdefault(w, set()).update(flset)
        return lower_stems, cap_map, all_stems

    u_lower, u_cap, u_all_lower = parse_dic(ROOT / "dist" / "turkspell-universal" / "tr.dic")
    t_lower, t_cap, _ = parse_dic(ROOT / "dist" / "turkspell-tdk" / "tr.dic")

    qwen_items: list[dict] = []

    # Track 1B: Next-tier FineWeb-2 typo mining (skip English words, scan ALL freq>=50; extend to >=25 if <6k rejected)
    print("[*] Track 1B: Loading English wordlist and filtering FineWeb-2 lowercase typo candidates...")
    eng_set = {
        w.strip().lower()
        for w in (ROOT / "raw_data" / "english_words_large.txt").read_text(encoding="utf-8", errors="ignore").splitlines()
        if w.strip()
    }
    cand_ge50 = []
    cand_25_49 = []
    for tok, freq in vocab_ge5.items():
        if freq < 25 or len(tok) < 4 or len(tok) > 22:
            continue
        if not LOWER_TR_RE.match(tok):
            continue
        if cap_ge5.get(tok, 0) / freq >= 0.65:
            continue
        if tok in eng_set or tok in existing_rep_probes or tok in seen_tokens:
            continue
        if freq >= 50:
            cand_ge50.append((freq, tok))
        else:
            cand_25_49.append((freq, tok))
    cand_ge50.sort(reverse=True)
    cand_25_49.sort(reverse=True)
    print(f"    Non-English candidate pools: freq>=50 ({len(cand_ge50):,}), freq 25..49 ({len(cand_25_49):,})")

    rej_set = hunspell_rejected(UNIV_DICT, [t for _, t in cand_ge50], chunk_size=10000)
    rej_ranked = [(f, t) for f, t in cand_ge50 if t in rej_set]
    print(f"    freq>=50 rejected: {len(rej_ranked):,}")
    if len(rej_ranked) < 6000 and cand_25_49:
        rej_set2 = hunspell_rejected(UNIV_DICT, [t for _, t in cand_25_49], chunk_size=10000)
        extra_rej = [(f, t) for f, t in cand_25_49 if t in rej_set2]
        rej_ranked.extend(extra_rej)
        print(f"    Extended with freq 25..49 -> +{len(extra_rej):,} rejected (total={len(rej_ranked):,})")

    top6k = [t for _, t in rej_ranked[:6000]]
    print(f"    Running hunspell -a on top {len(top6k):,} rejected tokens...")
    sugs_6k = hunspell_sugs(UNIV_DICT, top6k, chunk_size=1000)

    t1b_items = []
    for freq, tok in rej_ranked[:6000]:
        sugs = sugs_6k.get(tok, [])[:5]
        top1 = sugs[0] if sugs else ""
        top1_f = vocab_ge5.get(tr_lower(top1), 0) if top1 else 0
        higher_in_top5 = any(vocab_ge5.get(tr_lower(s), 0) > top1_f * 1.5 and vocab_ge5.get(tr_lower(s), 0) >= 20 for s in sugs[1:])
        dist1 = edit_dist_le2(tok, tr_lower(top1)) if top1 else 3
        reason = None
        if not top1:
            reason = "no_sug"
        elif higher_in_top5:
            reason = "outranked_in_top5"
        elif freq >= 50 and (top1_f < freq or dist1 > 1):
            reason = "freq50_weak_top1"
        if not reason:
            continue
        t1b_items.append({
            "id": f"1b:{tok}",
            "track": "fw2_typos",
            "token": tok,
            "context": {
                "freq": freq,
                "reason": reason,
                "top5": [{"s": s, "f": vocab_ge5.get(tr_lower(s), 0)} for s in sugs],
            },
        })
        if len(t1b_items) >= 3800:
            break
    print(f"    Selected {len(t1b_items):,} Track 1B fw2_typos candidates.")
    qwen_items.extend(t1b_items)

    # Track 1B generalized stem-prefix REP candidates from extra_rep_rules + t1b suggestions
    print("[*] Track 1B: Mining generalized stem-prefix REP candidates...")
    valid_prefixes = set()
    for st in u_all_lower:
        if len(st) >= 5:
            for k in range(5, min(len(st) + 1, 13)):
                valid_prefixes.add(st[:k])

    pair_sources: list[tuple[str, str]] = []
    for r in extra_reps:
        parts = r.split()
        if len(parts) == 3 and "_" not in parts[2]:
            src = parts[1].lstrip("^").rstrip("$")
            dst = parts[2]
            if LOWER_TR_RE.match(src) and LOWER_TR_RE.match(dst) and len(src) >= 6 and len(dst) >= 6 and src != dst:
                pair_sources.append((src, dst))

    # Also mine stem-prefix pairs from Track 1B's top6k where sugs[0] shares >=2 char suffix
    for tok in top6k:
        sugs = sugs_6k.get(tok, [])
        if not sugs:
            continue
        dst = tr_lower(sugs[0])
        if "_" in dst or " " in dst or dst == tok:
            continue
        if LOWER_TR_RE.match(tok) and LOWER_TR_RE.match(dst) and len(tok) >= 7 and len(dst) >= 7:
            if tok[-2:] == dst[-2:] and edit_dist_le2(tok, dst) <= 2:
                pair_sources.append((tok, dst))

    # Group by longest common substitution pair (bad_prefix, good_prefix)
    # Find shared edit prefix of length 5..12 where suffix after prefix matches identically
    stem_groups: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for src, dst in pair_sources:
        # match identical suffix
        suf_len = 0
        max_suf = min(len(src), len(dst)) - 5
        while suf_len < max_suf and src[-1 - suf_len] == dst[-1 - suf_len]:
            suf_len += 1
        if suf_len < 1:
            continue
        for sl in range(1, suf_len + 1):
            bp = src[:-sl]
            gp = dst[:-sl]
            if 5 <= len(bp) <= 12 and 5 <= len(gp) <= 12 and bp != gp and bp not in valid_prefixes:
                if abs(len(bp) - len(gp)) <= 2:
                    stem_groups[(bp, gp)].append((src, dst))
                    break

    gen_cands = []
    seen_bp = set()
    for (bp, gp), examples in sorted(stem_groups.items(), key=lambda kv: (-len(set(kv[1])), -len(kv[0][0]))):
        uniq_ex = list(dict.fromkeys(examples))
        if len(uniq_ex) < 2 or bp in seen_bp:
            continue
        if f"^{bp}" in existing_rep_probes:
            continue
        seen_bp.add(bp)
        gen_cands.append({
            "id": f"1bg:{bp}>{gp}",
            "track": "gen_stem_reps",
            "token": f"^{bp}",
            "context": {
                "target": gp,
                "count": len(uniq_ex),
                "examples": [f"{a}->{b}" for a, b in uniq_ex[:5]],
            },
        })
        if len(gen_cands) >= 250:
            break
    print(f"    Selected {len(gen_cands):,} Track 1B gen_stem_reps candidates.")
    qwen_items.extend(gen_cands)

    # Track 2A: Proper-noun flag leaks (dual-flagged 58 + non-derivative plain-only)
    print("[*] Track 2A: Auditing proper-noun flag leaks...")
    dual_entries = []
    plain_only_susp = []
    for w, flset in sorted(u_cap.items()):
        has_p = bool(flset & proper_flags)
        has_c = bool(flset & plain_case_flags)
        has_lower = tr_lower(w) in u_lower
        if has_p and has_c:
            dual_entries.append(w)
        elif has_c and not has_p and not has_lower:
            if not DERIV_SUFFIX_RE.search(tr_lower(w)):
                plain_only_susp.append(w)

    # Probe un-apostrophed <W>da / <W>de / <W>nın / <W>nin on Universal
    probe_forms = []
    for w in dual_entries:
        probe_forms.extend([f"{w}da", f"{w}de", f"{w}nın", f"{w}nin"])
    rej_dual = hunspell_rejected(UNIV_DICT, probe_forms, chunk_size=2000)

    t2a_items = []
    for w in dual_entries:
        acc_no_apos = [f for f in (f"{w}da", f"{w}de", f"{w}nın", f"{w}nin") if f not in rej_dual]
        t2a_items.append({
            "id": f"2a:dual:{w}",
            "track": "proper_flag_leaks",
            "token": w,
            "context": {
                "kind": "dual_flagged",
                "has_lower_stem": tr_lower(w) in u_lower,
                "in_tdk": tr_lower(w) in tdk_words,
                "in_dd": tr_lower(w) in dd_words,
                "in_zemberek": w in zemb_set,
                "in_custom_names": w in custom_names_set,
                "accepts_unapostrophed": acc_no_apos,
            },
        })
    for w in plain_only_susp:
        t2a_items.append({
            "id": f"2a:plain:{w}",
            "track": "proper_flag_leaks",
            "token": w,
            "context": {
                "kind": "plain_only_non_deriv",
                "has_lower_stem": False,
                "in_tdk": tr_lower(w) in tdk_words,
                "in_dd": tr_lower(w) in dd_words,
                "in_zemberek": w in zemb_set,
                "in_custom_names": w in custom_names_set,
            },
        })
    print(f"    Selected {len(t2a_items):,} Track 2A candidates (dual={len(dual_entries)}, plain_only_non_deriv={len(plain_only_susp)}).")
    qwen_items.extend(t2a_items)

    # Track 2B: TDK derived-proper & consonant-voicing precision discrepancies
    print("[*] Track 2B: Checking Universal vs TDK derived-proper & voicing discrepancies...")
    derived_univ_only = []
    for w in sorted(u_cap):
        if w in t_cap:
            continue
        if DERIV_SUFFIX_RE.search(tr_lower(w)):
            f = vocab_ge5.get(tr_lower(w), 0)
            if f >= 10:
                derived_univ_only.append((f, w))
    derived_univ_only.sort(reverse=True)

    # Voicing checks for p/ç/t/k proper nouns in custom_names / zemberek
    voice_map = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}
    voicing_probes = []
    voicing_meta = {}
    for w in sorted(custom_names_set | (set(u_cap.keys()) & zemb_set)):
        if len(w) < 4 or not w[0].isupper() or " " in w or w[-1] not in voice_map:
            continue
        vstem = w[:-1] + voice_map[w[-1]]
        cands = [f"{w}'a", f"{w}'e", f"{w}'ı", f"{w}'i", f"{w}'u", f"{w}'ü",
                 f"{vstem}'a", f"{vstem}'e", f"{vstem}'ı", f"{vstem}'i",
                 f"{vstem}a", f"{vstem}e", f"{vstem}ı", f"{vstem}i"]
        voicing_meta[w] = cands
        voicing_probes.extend(cands)

    rej_u_v = hunspell_rejected(UNIV_DICT, voicing_probes, chunk_size=5000)
    rej_t_v = hunspell_rejected(TDK_DICT, voicing_probes, chunk_size=5000)
    voicing_diffs = []
    for w, cands in voicing_meta.items():
        u_acc = [c for c in cands if c not in rej_u_v]
        t_acc = [c for c in cands if c not in rej_t_v]
        if set(u_acc) != set(t_acc):
            only_u = sorted(set(u_acc) - set(t_acc))
            only_t = sorted(set(t_acc) - set(u_acc))
            if only_u or only_t:
                f = vocab_ge5.get(tr_lower(w), 0)
                voicing_diffs.append((f, w, only_u, only_t))
    voicing_diffs.sort(reverse=True)

    t2b_items = []
    for f, w in derived_univ_only[:250]:
        t2b_items.append({
            "id": f"2b:deriv:{w}",
            "track": "tdk_proper_precision",
            "token": w,
            "context": {"kind": "derived_missing_tdk", "freq": f, "in_tdk": tr_lower(w) in tdk_words, "in_dd": tr_lower(w) in dd_words},
        })
    for f, w, only_u, only_t in voicing_diffs[:150]:
        t2b_items.append({
            "id": f"2b:voice:{w}",
            "track": "tdk_proper_precision",
            "token": w,
            "context": {"kind": "voicing_diff", "freq": f, "only_univ": only_u[:4], "only_tdk": only_t[:4]},
        })
    print(f"    Selected {len(t2b_items):,} Track 2B candidates (derived_univ_only={len(derived_univ_only)}, voicing_diffs={len(voicing_diffs)}).")
    qwen_items.extend(t2b_items)

    # Track 2C: Missing-apostrophe & false-apostrophe REP candidates
    print("[*] Track 2C: Mining missing-apostrophe & false-apostrophe REP candidates...")
    proper_stem_set = {w for w, fls in u_cap.items() if (fls & proper_flags) and len(w) >= 3}
    valid_suffixes = (
        "da", "de", "ta", "te", "dan", "den", "tan", "ten",
        "ya", "ye", "yı", "yi", "yu", "yü", "nın", "nin", "nun", "nün",
        "ın", "in", "un", "ün", "a", "e", "ı", "i", "u", "ü",
        "la", "le", "yla", "yle", "ca", "ce",
    )
    apos_cands = []
    apos_verify_bad = []
    apos_verify_good = []
    for tok, freq in vocab_ge5.items():
        if freq < 40 or len(tok) < 5 or len(tok) > 24 or not LOWER_TR_RE.match(tok):
            continue
        cf = cap_ge5.get(tok, 0)
        if cf < 30 or cf / freq < 0.65:
            continue
        tw = tr_title(tok)
        if tw in existing_rep_probes or tok in existing_rep_probes:
            continue
        for suf in valid_suffixes:
            if tok.endswith(suf) and len(tok) - len(suf) >= 3:
                stem = tr_title(tok[:-len(suf)])
                if stem in proper_stem_set:
                    good = f"{stem}'{suf}"
                    apos_cands.append((cf, tw, good, "missing_apostrophe"))
                    apos_verify_bad.append(tw)
                    apos_verify_good.append(good)
                    break

    # False-apostrophe probes strictly for plain-case-ONLY derived proper nouns (NO proper_flags)
    derived_top = sorted(
        [
            (vocab_ge5.get(tr_lower(w), 0), w)
            for w, fls in u_cap.items()
            if (fls & plain_case_flags) and not (fls & proper_flags) and DERIV_SUFFIX_RE.search(tr_lower(w)) and len(w) >= 5
        ],
        reverse=True,
    )[:300]
    for f, w in derived_top:
        if f < 20:
            continue
        for suf in ("da", "de", "ta", "te", "nın", "nin", "dan", "den", "a", "e", "ı", "i"):
            bad = f"{w}'{suf}"
            good = f"{w}{suf}"
            apos_cands.append((f, bad, good, "false_apostrophe"))
            apos_verify_bad.append(bad)
            apos_verify_good.append(good)

    apos_cands.sort(reverse=True)
    # Verify bad is rejected & good is accepted
    rej_bad = hunspell_rejected(UNIV_DICT, apos_verify_bad, chunk_size=5000)
    rej_good = hunspell_rejected(UNIV_DICT, apos_verify_good, chunk_size=5000)
    filtered_apos = []
    seen_bad = set()
    for f, bad, good, kind in apos_cands:
        if bad in seen_bad:
            continue
        if bad in rej_bad and good not in rej_good:
            seen_bad.add(bad)
            filtered_apos.append((f, bad, good, kind))
        if len(filtered_apos) >= 2000:
            break

    sugs_apos = hunspell_sugs(UNIV_DICT, [b for _, b, _, _ in filtered_apos], chunk_size=1000)
    t2c_items = []
    t2c_miss = t2c_false = 0
    for f, bad, good, kind in filtered_apos:
        sugs = sugs_apos.get(bad, [])[:5]
        if sugs and sugs[0] == good:
            continue
        if kind == "missing_apostrophe" and t2c_miss >= 550:
            continue
        if kind == "false_apostrophe" and t2c_false >= 250:
            continue
        if kind == "missing_apostrophe":
            t2c_miss += 1
        else:
            t2c_false += 1
        t2c_items.append({
            "id": f"2c:{kind[:4]}:{bad}",
            "track": "apostrophe_reps",
            "token": bad,
            "context": {
                "kind": kind,
                "target": good,
                "freq": f,
                "top5": sugs,
            },
        })
        if len(t2c_items) >= 800:
            break
    print(f"    Selected {len(t2c_items):,} Track 2C candidates (missing={t2c_miss}, false={t2c_false}).")
    qwen_items.extend(t2c_items)

    out_data = {
        "meta": {
            "created_s": round(time.time() - t0, 1),
            "total_qwen_items": len(qwen_items),
            "track_counts": dict(Counter(it["track"] for it in qwen_items)),
        },
        "rep_shadowing": rep_shadowing,
        "qwen_items": qwen_items,
    }
    out_path = ROOT / "raw_data" / "step20_queue.json"
    out_path.write_text(json.dumps(out_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out_path} in {out_data['meta']['created_s']}s | counts={out_data['meta']['track_counts']} | total={len(qwen_items):,}")


if __name__ == "__main__":
    main()
