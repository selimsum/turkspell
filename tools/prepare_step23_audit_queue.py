"""
tools/prepare_step23_audit_queue.py
===================================
Step 23 Phase 23A — Step 1 (Review-Only, Zero Benchmark Leakage):
Builds raw_data/step23_queue.json across 4 clean tracks:
  1. grammar_aff_audit     (deterministic inventory of pF* wildcard-dot, pB/pO [eıiEİ] hiatus,
                            COPULAS_PROP voicing bug, and BRAND_FLAG_MAP L1/L2 + dual-harmony)
  2. derived_proper_audit  (single-word capitalized non-ALL-CAPS heads carrying plain case flags
                            WITHOUT proper apostrophe flags)
  3. dual_case_proper_leaks (proper-dominant capitalized heads w/ apos flags that ALSO have a
                            lowercase twin w/ plain case flags, PLUS the 53 dual-flag cap heads)
  4. proper_harmony_audit  (existing 281 overrides + BRAND_FLAG_MAP + palatal-l + foreign/silent-e
                            proper nouns capped at 2,500 highest cap_freq)

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/prepare_step23_audit_queue.py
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

TDK_DICT = str(ROOT / "dist" / "turkspell-tdk" / "tr")
UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")

VOWELS_TR = set("aıâouûeiîöüAIÂOUÛEİÎÖÜ")
SILENT_E_RE = re.compile(r"[bcdfghjklmnpqrstvwxyz]e$", re.I)
DIGRAPH_RE = re.compile(r"(oo|ee|ea|ou|ai|au|ey|ay|ow|ph|th|ch|sh|ck|gh)", re.I)
PALATAL_L_RE = re.compile(r"(al|ol|ul|âl|ûl|il)$", re.I)

P_B = {LONG_TO_UTF8[k] for k in "pBN pBL pBR pBY pBA pBI pBP pBC".split() if k in LONG_TO_UTF8}
P_O = {LONG_TO_UTF8[k] for k in "pON pOL pOR pOY pOA pOI pOP pOC".split() if k in LONG_TO_UTF8}
P_F = {LONG_TO_UTF8[k] for k in "pFN pFL pFR pFY pFA pFI pFP pFC".split() if k in LONG_TO_UTF8}
P_U = {LONG_TO_UTF8[k] for k in "pUN pUL pUR pUY pUA pUI pUP pUC".split() if k in LONG_TO_UTF8}
ALL_PROPER_APOS = P_B | P_O | P_F | P_U

BRAND_FLAG_MAP_KEYS = {"iPhone", "iPad", "YouTube", "Google", "Apple", "Twitter", "VMware", "A101"}

PLAIN_CASE_NAMES = {
    "A1", "A2", "A3", "A4", "I1", "I2", "I3", "I4",
    "Y1", "Y2", "Y3", "Y4", "N1", "N2", "N3", "N4",
    "L1", "L2", "R1", "R2",
}
PLAIN_CASE_CHARS = {LONG_TO_UTF8[k] for k in PLAIN_CASE_NAMES if k in LONG_TO_UTF8}

NON_DERIVED_EXCEPTIONS_MATCH = re.compile(r'NON_DERIVED_PROPER_EXCEPTIONS\s*=\s*\{(.*?)\}', re.S)


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def load_dic(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        if "/" in line:
            h, fl = line.split("/", 1)
        else:
            h, fl = line, ""
        if h:
            out[h] = fl
    return out


def last_vowel(word: str) -> str:
    for ch in reversed(word):
        if ch in VOWELS_TR:
            return tr_lower(ch)
    return ""


def current_harmony(fl: str) -> str:
    fs = set(fl)
    fams = []
    if fs & P_B:
        fams.append("B")
    if fs & P_O:
        fams.append("O")
    if fs & P_F:
        fams.append("F")
    if fs & P_U:
        fams.append("U")
    if len(fams) == 0:
        return "NONE"
    if len(fams) == 1:
        return fams[0]
    return "MULTI:" + "+".join(fams)


def hunspell_check_set(dict_path: str, words: list[str], chunk_size: int = 10000) -> set[str]:
    """Return set of words REJECTED by hunspell -l."""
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


def main() -> None:
    t0 = time.time()
    print("[*] Loading dictionaries, authority lists, and FineWeb-2 frequencies...")
    tdk_dic = load_dic(Path(TDK_DICT + ".dic"))
    univ_dic = load_dic(Path(UNIV_DICT + ".dic"))
    tdk_aff = Path(TDK_DICT + ".aff").read_text(encoding="utf-8").splitlines()

    tdk_words = {
        tr_lower(w.strip())
        for w in (ROOT / "raw_data" / "tdk_words.txt").read_text(encoding="utf-8").splitlines()
        if w.strip()
    }
    dd_words = {
        tr_lower(w.strip())
        for w in (ROOT / "raw_data" / "dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines()
        if w.strip()
    }
    eng_set = {
        w.strip().lower()
        for w in (ROOT / "raw_data" / "english_words_large.txt").read_text(encoding="utf-8", errors="ignore").splitlines()
        if w.strip()
    }

    bw = json.loads((ROOT / "lexicons" / "build_wordlists.json").read_text(encoding="utf-8"))
    existing_overrides: dict[str, str] = dict(bw.get("proper_harmony_overrides", {}))

    build_py = (ROOT / "tools" / "build.py").read_text(encoding="utf-8")
    m_exc = NON_DERIVED_EXCEPTIONS_MATCH.search(build_py)
    non_derived_exc = set(re.findall(r'"([^"]+)"', m_exc.group(1))) if m_exc else set()

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab: dict[str, int] = fw["vocab_ge5"]
    cap: dict[str, int] = fw["cap_ge5"]

    def freq_stats(word: str) -> tuple[int, int, float]:
        wl = tr_lower(word)
        cf = int(cap.get(wl, 0))
        vf = int(vocab.get(wl, 0))
        lf = max(0, vf - cf)
        ratio = round(cf / (lf + 1), 2) if cf else 0.0
        return cf, lf, ratio

    # ── Track 1: Deterministic Grammar/AFF Audit ─────────────────────────────
    print("[*] Track 1: Auditing proper-noun grammar rules & BRAND_FLAG_MAP...")
    pf_wildcard_rules = {}
    for code in ("pFN", "pFY", "pFA"):
        ch = LONG_TO_UTF8[code]
        pf_wildcard_rules[code] = [l for l in tdk_aff if l.startswith(f"SFX {ch} ") and l.endswith(" .")]

    pbo_hiatus_rules = {}
    for code in ("pBN", "pBY", "pBA", "pON", "pOY", "pOA"):
        ch = LONG_TO_UTF8[code]
        pbo_hiatus_rules[code] = [l for l in tdk_aff if l.startswith(f"SFX {ch} ") and "[eıiEİ]" in l]

    copula_voicing_bugs = {}
    for code in ("pBC", "pOC", "pFC", "pUC"):
        ch = LONG_TO_UTF8[code]
        uncond_dt = [
            l for l in tdk_aff
            if l.startswith(f"SFX {ch} ")
            and re.search(r"\s'(di|dı|du|dü|ti|tı|tu|tü|dir|dır|dur|dür|tir|tır|tur|tür)\S*\s+\.$", l)
        ]
        copula_voicing_bugs[code] = {
            "count": len(uncond_dt),
            "sample": uncond_dt[:8],
        }

    # Count how many pF proper nouns exist in TDK / Univ
    tdk_pf_heads = [h for h, fl in tdk_dic.items() if h and h[0].isupper() and (set(fl) & P_F)]
    univ_pf_heads = [h for h, fl in univ_dic.items() if h and h[0].isupper() and (set(fl) & P_F)]
    tdk_pbo_i_final = [
        h for h, fl in tdk_dic.items()
        if h and h[0].isupper() and not h.isupper() and " " not in h
        and (set(fl) & (P_B | P_O)) and h[-1] in "ıiIİ"
    ]

    # Probe existing BRAND_FLAG_MAP entries + test_morphology silent-e words
    brand_audit = {}
    for b in sorted(BRAND_FLAG_MAP_KEYS):
        if b in tdk_dic:
            fls = sorted(UTF8_TO_LONG.get(c, c) for c in tdk_dic[b])
            brand_audit[b] = {
                "harmony": current_harmony(tdk_dic[b]),
                "has_L1": "L1" in fls,
                "has_L2": "L2" in fls,
                "flags": fls,
            }

    # Also check which test_morphology.py quoted proper nouns rely on pF back-vowel wildcards
    tm_text = (ROOT / "tests" / "test_morphology.py").read_text(encoding="utf-8")
    tm_apos = sorted(set(re.findall(r'"([A-ZÇĞİÖŞÜa-zçğıöşü0-9]+\'(?:a|e|ı|i|u|ü|ın|in|un|ün|ya|ye|yı|yi|yu|yü|nın|nin|nun|nün|da|de|ta|te|dan|den|tan|ten|la|le|dır|dir|dur|dür|tır|tir|tur|tür|dı|di|du|dü|tı|ti|tu|tü))"', tm_text)))

    grammar_aff_audit = {
        "pf_wildcard_dot_rules": pf_wildcard_rules,
        "pf_affected_heads_tdk": len(tdk_pf_heads),
        "pf_affected_heads_univ": len(univ_pf_heads),
        "pbo_ei_hiatus_rules": pbo_hiatus_rules,
        "pbo_i_final_heads_tdk": len(tdk_pbo_i_final),
        "pbo_i_final_sample": sorted(tdk_pbo_i_final)[:25],
        "copula_unconditional_dt_bugs": copula_voicing_bugs,
        "brand_flag_map_audit": brand_audit,
        "test_morphology_apostrophe_forms_count": len(tm_apos),
        "test_morphology_brand_silent_e_samples": [
            w for w in tm_apos if any(w.startswith(b + "'") for b in ("Google", "Apple", "iPhone", "iPad", "YouTube", "Twitter", "VMware", "OneNote", "CarPlay", "Nike", "Skype"))
        ],
    }
    print(f"  pF wildcard heads: TDK={len(tdk_pf_heads):,}, Univ={len(univ_pf_heads):,} | pB/pO ı/i-final heads: {len(tdk_pbo_i_final):,}")
    print(f"  BRAND_FLAG_MAP entries with L1/L2: {[k for k, v in brand_audit.items() if v['has_L1'] or v['has_L2']]}")

    # ── Track 2: derived_proper_audit ────────────────────────────────────────
    print("[*] Track 2: Collecting capitalized plain-case heads without proper apos flags...")
    derived_items = []
    all_cap_plain_keys = sorted(
        {h for h in (set(tdk_dic) | set(univ_dic)) if h and h[0].isupper() and not h.isupper() and " " not in h and "." not in h and h.isalpha()}
    )
    for h in all_cap_plain_keys:
        fl = tdk_dic.get(h, univ_dic.get(h, ""))
        fs = set(fl)
        if fs & ALL_PROPER_APOS:
            continue
        if not (fs & PLAIN_CASE_CHARS):
            continue
        hl = tr_lower(h)
        cf, lf, ratio = freq_stats(h)
        derived_items.append({
            "id": f"t2:{h}",
            "track": "derived_proper_audit",
            "token": h,
            "context": {
                "in_tdk": h in tdk_dic,
                "in_univ": h in univ_dic,
                "has_lower_twin": (hl in tdk_dic) or (hl in univ_dic),
                "in_tdk_words": hl in tdk_words,
                "in_non_derived_exceptions": h in non_derived_exc,
                "cap_freq": cf,
                "lower_freq": lf,
                "ratio": ratio,
            },
        })
    derived_items.sort(key=lambda x: (-x["context"]["cap_freq"], x["token"]))
    print(f"  Track 2 count: {len(derived_items):,}")

    # ── Track 3: dual_case_proper_leaks ──────────────────────────────────────
    print("[*] Track 3: Collecting proper-dominant dual-case pairs & direct dual-flag cap heads...")
    direct_dual_items = []
    dual_twin_items = []
    seen_t3 = set()

    for h in sorted(set(tdk_dic) | set(univ_dic)):
        if not h or not h[0].isupper() or h.isupper() or " " in h or "." in h:
            continue
        fl = tdk_dic.get(h, univ_dic.get(h, ""))
        fs = set(fl)
        if not (fs & ALL_PROPER_APOS):
            continue
        hl = tr_lower(h)
        cf, lf, ratio = freq_stats(h)

        # (a) Direct dual-flag capitalized head (both apos & plain case on capitalized entry itself)
        if (fs & PLAIN_CASE_CHARS) and h not in BRAND_FLAG_MAP_KEYS:
            direct_dual_items.append({
                "id": f"t3d:{h}",
                "track": "dual_case_proper_leaks",
                "token": h,
                "context": {
                    "subtype": "direct_dual_flag_cap",
                    "lower": hl,
                    "in_tdk": h in tdk_dic,
                    "has_lower_twin": hl in tdk_dic or hl in univ_dic,
                    "in_tdk_words": hl in tdk_words,
                    "in_dd_words": hl in dd_words,
                    "cap_freq": cf,
                    "lower_freq": lf,
                    "ratio": ratio,
                },
            })
            seen_t3.add(h)
            continue

        # (b) Proper-dominant lowercase twin carrying plain case flags
        if hl == h or h in seen_t3:
            continue
        low_fl = tdk_dic.get(hl, univ_dic.get(hl, ""))
        if not low_fl or not (set(low_fl) & PLAIN_CASE_CHARS):
            continue
        is_proper_dom = (cf >= 200 and (lf == 0 or ratio >= 15.0))
        is_non_tdk_lower = (hl not in tdk_words and cf >= 50) or (hl not in tdk_words and not hl.isalpha())
        if is_proper_dom or is_non_tdk_lower:
            dual_twin_items.append({
                "id": f"t3t:{h}",
                "track": "dual_case_proper_leaks",
                "token": h,
                "context": {
                    "subtype": "proper_dominant_lower_twin",
                    "lower": hl,
                    "in_tdk": h in tdk_dic,
                    "lower_in_tdk_dic": hl in tdk_dic,
                    "in_tdk_words": hl in tdk_words,
                    "in_dd_words": hl in dd_words,
                    "cap_freq": cf,
                    "lower_freq": lf,
                    "ratio": ratio,
                },
            })
            seen_t3.add(h)

    dual_twin_items.sort(key=lambda x: (x["context"]["in_tdk_words"], -x["context"]["cap_freq"], x["token"]))
    direct_dual_items.sort(key=lambda x: (-x["context"]["cap_freq"], x["token"]))
    # Cap twin items at 750 highest-signal if larger
    dual_twin_kept = dual_twin_items[:750]
    t3_items = direct_dual_items + dual_twin_kept
    print(f"  Track 3 count: direct_dual={len(direct_dual_items)}, twins_found={len(dual_twin_items)}, kept={len(dual_twin_kept)}, total={len(t3_items)}")

    # ── Track 4: proper_harmony_audit ────────────────────────────────────────
    print("[*] Track 4: Collecting harmony-override candidates (overrides + palatal-l + foreign/silent-e)...")
    t4_pool: dict[str, dict] = {}

    def add_t4(h: str, reason: str) -> None:
        if h not in univ_dic:
            return
        if not h or not h[0].isupper() or h.isupper() or " " in h or "." in h:
            return
        if any(ch.isdigit() for ch in h):
            return
        fl = univ_dic[h]
        ch_harm = current_harmony(fl)
        if ch_harm == "NONE":
            return
        cf, lf, ratio = freq_stats(h)
        if h in t4_pool:
            if reason not in t4_pool[h]["reasons"]:
                t4_pool[h]["reasons"].append(reason)
            return
        lv = last_vowel(h)
        is_vowel_final = tr_lower(h[-1]) in set("aeıioöuüâîû")
        is_silent_e_cand = bool(SILENT_E_RE.search(h))
        t4_pool[h] = {
            "id": f"t4:{h}",
            "token": h,
            "current_harmony": ch_harm,
            "existing_override": existing_overrides.get(h, ""),
            "last_vowel": lv,
            "is_vowel_final": is_vowel_final,
            "is_silent_e_cand": is_silent_e_cand,
            "cap_freq": cf,
            "lower_freq": lf,
            "in_tdk": h in tdk_dic,
            "reasons": [reason],
        }

    # Priority 1: all existing overrides + BRAND_FLAG_MAP
    for w in existing_overrides:
        add_t4(w, "existing_override")
    for w in BRAND_FLAG_MAP_KEYS:
        add_t4(w, "brand_flag_map")

    # Priority 2 & 3: palatal-l (cap>=300) and foreign/silent-e (cap>=500)
    extra_cands = []
    for h, fl in univ_dic.items():
        if not h or not h[0].isupper() or h.isupper() or " " in h or "." in h or any(c.isdigit() for c in h):
            continue
        if h in t4_pool or current_harmony(fl) == "NONE":
            continue
        cf, _, _ = freq_stats(h)
        hl = tr_lower(h)
        reasons = []
        if cf >= 300 and PALATAL_L_RE.search(h) and any(v in tr_lower(h[:-2]) for v in "aıouâû"):
            reasons.append("palatal_l")
        if cf >= 500:
            is_foreign = (
                any(c in "wxqWXQ" for c in h)
                or bool(SILENT_E_RE.search(h))
                or bool(DIGRAPH_RE.search(h))
                or any(c.isupper() for c in h[1:])
                or (hl in eng_set)
            )
            if is_foreign:
                reasons.append("foreign_or_silent_e")
        if reasons:
            extra_cands.append((cf, h, reasons))

    extra_cands.sort(reverse=True)
    cap_total = 2500
    for cf, h, reasons in extra_cands:
        if len(t4_pool) >= cap_total:
            break
        for r in reasons:
            add_t4(h, r)

    t4_items = sorted(t4_pool.values(), key=lambda x: (-x["cap_freq"], x["token"]))
    print(f"  Track 4 count: {len(t4_items):,} (extra_cands_available={len(extra_cands):,})")
    rc = Counter(r for it in t4_items for r in it["reasons"])
    print(f"  Track 4 reasons: {dict(rc)}")

    queue = {
        "meta": {
            "step": "23A",
            "created_s": round(time.time() - t0, 1),
            "zero_benchmark_leakage": True,
            "counts": {
                "track2_derived_proper": len(derived_items),
                "track3_dual_case_leaks": len(t3_items),
                "track3_direct_dual": len(direct_dual_items),
                "track3_lower_twins": len(dual_twin_kept),
                "track4_harmony_audit": len(t4_items),
            },
        },
        "grammar_aff_audit": grammar_aff_audit,
        "track2_derived_proper": derived_items,
        "track3_dual_case_leaks": t3_items,
        "track4_harmony_audit": t4_items,
    }
    out = ROOT / "raw_data" / "step23_queue.json"
    out.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
