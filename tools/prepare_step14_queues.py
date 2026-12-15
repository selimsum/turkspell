#!/usr/bin/env python3
"""
tools/prepare_step14_queues.py
==============================
Step 14 Phase 14A:
Builds zero-leakage audit queues and an expanded Step 14 Dev Suite strictly from
FineWeb-2, tr.dic/tr.aff, custom_abbreviations.json, modern_turkish_lexicon.json,
bilim_sanat_lexicon.json, tdk_kisaltmalar_2026.json, and prior Step 8/11 Qwen4 logs:

  1. raw_data/step14_dev_suite.json
       - Original 5,995 Step 12 dev pairs + 338 regression pairs
       - +1,000 `clean_modern_ed1` (held-out modern/scientific typos)
       - +1,000 `clean_common_ed1` (held-out Top-5k common Turkish Ed-1 typos)
       - +400   `clean_colloquial_loan` (held-out FineWeb-2 spoken/loanword OOV typos)
       - +250   `abbreviations_guard` (clean TDK/common acronym & dotted-abbrev guards)
  2. raw_data/step14_typo_queue.json
       - Up to 12,000 unjudged FineWeb-2 OOVs (freq >= 10) for Qwen4-35B-A3B-FP8:
         * `colloquial_spoken` reductions (-cam/-cem/-yom/-yon/-yoz/biş/nap/nol/diil...)
         * `loanword_phonetic` confusables (Edit-1/2/phonetic match to modern & top FW2)
         * `general_high_freq` unjudged OOV typos (freq >= 35)
  3. raw_data/step14_spoiler_queue.json
       - Up to 4,500 obscure lowercase rank-stealers (`len 2..14`, `FW2_head <= 10`,
         paradigm max `<= 15`, Edit-1/ASCII/phonetic neighbor of Top-12k or Modern words)
       - All colliding ALL-CAPS & dotted abbreviation NoSuggest candidates
       - Cleaned Step 8+11 reusable Qwen4 REPs + generalized colloquial suffix patterns
         (strictly zero overlap with `step14_dev_suite.json`) for Bilge-9B verification.
"""
from __future__ import annotations

import gzip
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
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

TR_ALPHA = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
TR_VOWELS = set("aeıioöuüâîû")
ASCII_FOLD = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")
PHON_FOLD = str.maketrans("çğşıöüâîûcqwx", "cgsiüüaiukkvs".replace("üü", "ou"))  # fixed cleanly below

Q_KEY_NEIGHBORS = {
    "a": "sqw", "b": "vgn", "c": "xvd", "ç": "ö", "d": "sfce", "e": "wrd",
    "f": "dgv", "g": "fhbt", "ğ": "pü", "h": "gjyn", "ı": "uoj", "i": "şl",
    "j": "hkın", "k": "jlm", "l": "kiş", "m": "nö", "n": "bm", "o": "ıp",
    "ö": "mç", "p": "oğ", "r": "etf", "s": "adw", "ş": "li", "t": "ryg",
    "u": "yıj", "ü": "ği", "v": "cfb", "y": "tuğ", "z": "xs",
}

PHON_MAP = str.maketrans({
    "ç": "c", "ğ": "g", "ş": "s", "ı": "i", "ö": "o", "ü": "u",
    "â": "a", "î": "i", "û": "u",
    "c": "k", "q": "k", "w": "v", "z": "s",
})

COLLOQ_SUFFIXES = (
    "cam", "cem", "cak", "cek", "caz", "cez",
    "yom", "yon", "yoz", "yolar", "yodum", "yoduk", "yodu", "yolar",
)

COLLOQ_HINT_RE = re.compile(
    r"(?:cam$|cem$|yom$|yon$|yoz$|yolar$|yodum$|yoduk$|yodu$|"
    r"^biş|^birş|^herş|^hiçbirş|^nap|^nol|^diil|^deil|"
    r"yanl[ıi]z|herke[zs]|orjinal|profosyon|komun|dokum|ekzer|"
    r"egzo|şöf|süpriz|kırav|eşort|kılim|entellek|insiyatif|"
    r"algort|simul|konfig|tmm|saol)"
)

PARADIGM_SUFFIXES = (
    "a", "e", "ı", "i", "u", "ü",
    "da", "de", "ta", "te", "dan", "den", "tan", "ten",
    "lar", "ler", "ları", "leri", "ların", "lerin", "larda", "lerde", "lardan", "lerden",
    "ın", "in", "un", "ün", "nın", "nin", "nun", "nün",
    "sı", "si", "su", "sü", "yı", "yi", "yu", "yü",
    "lık", "lik", "luk", "lük", "lı", "li", "lu", "lü",
    "cı", "ci", "cu", "cü", "dı", "di", "du", "dü", "tı", "ti", "tu", "tü",
    "yor", "ıyor", "iyor", "uyor", "üyor", "mak", "mek", "ma", "me",
)

CORE_ABBREV_KEEP = {
    "TBMM", "TDK", "NATO", "MİT", "AB", "ABD", "TC", "T.C.", "TSK", "THY", "PTT",
    "TRT", "MEB", "YÖK", "ÖSYM", "TÜBİTAK", "SGK", "SPK", "RTÜK", "AFAD", "KKTC",
    "BM", "UNESCO", "WHO", "IMF", "UEFA", "FIFA", "NBA", "FIBA", "CHP", "AKP",
    "MHP", "İYİ", "DEM", "TL", "USD", "EUR", "GBP", "KWh", "MB", "GB", "TB",
    "Hz", "MHz", "GHz", "PC", "TV", "DVD", "CD", "USB", "AI", "API", "URL",
    "HTML", "CSS", "SQL", "PDF", "JPG", "PNG", "GPS", "VPN", "QR", "KVK", "KVKK",
    "SSK", "BAĞ-KUR", "ASELSAN", "HAVELSAN", "ROKETSAN", "TUSAŞ", "BİM", "ŞOK", "A101",
    "vb.", "vs.", "vd.", "bkz.", "sf.", "yy.", "Dr.", "Prof.", "Doç.", "Yrd.",
    "Av.", "Alb.", "Bnb.", "Yzb.", "Ütğm.", "Tğm.", "Org.", "Gen.", "No.",
    "Tel.", "Apt.", "Mh.", "Sk.", "Cd.", "Bul.", "km.", "cm.", "mm.", "kg.",
    "gr.", "lt.", "ml.", "sa.", "dk.", "sn.", "s.", "kr.",
}


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def phon_key(w: str) -> str:
    s = w.replace("ph", "f").replace("sh", "s").replace("ch", "c").replace("ks", "k").replace("x", "k")
    s = s.translate(PHON_MAP)
    # Collapse consecutive duplicate consonants/vowels
    out = []
    for ch in s:
        if not out or out[-1] != ch:
            out.append(ch)
    return "".join(out)


def hunspell_accepted(words: list[str]) -> set[str]:
    uniq = sorted({w for w in words if w and "\n" not in w})
    acc: set[str] = set()
    for i in range(0, len(uniq), 40000):
        batch = uniq[i : i + 40000]
        p = subprocess.run(
            [HUNSPELL_BIN, "-d", str(DICT_PATH), "-i", "UTF-8", "-G"],
            input="\n".join(batch) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        )
        acc.update(ln for ln in p.stdout.splitlines() if ln)
    return acc


def deletes_1(w: str) -> set[str]:
    return {w[:i] + w[i + 1 :] for i in range(len(w))}


def main() -> None:
    rng = random.Random(1401)
    print("[*] Loading corpus vocab, tr.dic/tr.aff, lexicons, and prior logs...")

    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw: dict[str, int] = json.load(f)["vocab_ge5"]

    aff_txt = (ROOT_DIR / "dist/turkspell-universal/tr.aff").read_text(encoding="utf-8")
    ns_flag = re.search(r"^NOSUGGEST\s+(\S+)", aff_txt, re.MULTILINE).group(1)
    na_flag = re.search(r"^NEEDAFFIX\s+(\S+)", aff_txt, re.MULTILINE).group(1)

    dic_heads: dict[str, str] = {}
    with open(ROOT_DIR / "dist/turkspell-universal/tr.dic", encoding="utf-8") as fh:
        next(fh, None)
        for ln in fh:
            parts = ln.rstrip("\n").split("/", 1)
            h = parts[0]
            fl = parts[1] if len(parts) > 1 else ""
            if h not in dic_heads:
                dic_heads[h] = fl

    step12 = json.loads((ROOT_DIR / "raw_data/step12_dev_suite.json").read_text(encoding="utf-8"))
    s12_pairs = step12["pairs"]
    s12_reg = step12.get("regression_pairs", [])
    used_typos = {p["typo"] for p in s12_pairs}
    used_targets = {p["target"] for p in s12_pairs}

    mod_lex = json.loads((ROOT_DIR / "lexicons/modern_turkish_lexicon.json").read_text(encoding="utf-8"))
    bil_lex = json.loads((ROOT_DIR / "lexicons/bilim_sanat_lexicon.json").read_text(encoding="utf-8"))
    ab_lex = json.loads((ROOT_DIR / "lexicons/custom_abbreviations.json").read_text(encoding="utf-8"))
    tdk_ab_json = json.loads((ROOT_DIR / "raw_data/tdk_kisaltmalar_2026.json").read_text(encoding="utf-8"))
    existing_reps = set(json.loads((ROOT_DIR / "lexicons/extra_rep_rules.json").read_text(encoding="utf-8")))

    existing_rep_lhs = set()
    for r in existing_reps:
        sp = r.split()
        if len(sp) >= 3:
            existing_rep_lhs.add(sp[1].lstrip("^").rstrip("$"))

    s8_raw = json.loads((ROOT_DIR / "raw_data/step8_qwen4_reps.json").read_text(encoding="utf-8"))["results"]
    s11_raw = json.loads((ROOT_DIR / "raw_data/step11_qwen4_results.json").read_text(encoding="utf-8"))["queue_b_results"]
    already_qwen_judged = {x["word"] for x in s8_raw} | {x["word"] for x in s11_raw}

    # Build clean reusable Qwen4 pairs from Step 8 & 11 (drop multi-capitalized web-scrape artifacts)
    unused_reusable = []
    seen_reusable_lhs = set()
    for src_name, items in (("step8", s8_raw), ("step11", s11_raw)):
        for it in items:
            cat = it.get("category", "")
            if cat not in ("typo_single_word", "typo_compound_split", "missed_typo_or_compound_split"):
                continue
            if it.get("confidence") != "high" or not it.get("correction"):
                continue
            w = it["word"].strip()
            corr = " ".join(it["correction"].strip().split())
            if not w or not corr or w == corr or w in existing_rep_lhs or w in seen_reusable_lhs:
                continue
            if not TR_ALPHA.fullmatch(w):
                continue
            if any(tok[0].isupper() for tok in corr.split()) and "_" not in corr and " " in corr:
                # Avoid random web-page spacing artifacts with proper names like "şubesi Akbank"
                continue
            if len(corr.split()) > 2:
                continue
            seen_reusable_lhs.add(w)
            unused_reusable.append({
                "word": w,
                "correction": corr,
                "fw_freq": int(fw.get(w, it.get("freq", 0))),
                "source": src_name,
            })

    reusable_lhs_acc = hunspell_accepted([x["word"] for x in unused_reusable])
    reusable_rhs_acc = hunspell_accepted([t for x in unused_reusable for t in x["correction"].split()])
    valid_reusable = [
        x for x in unused_reusable
        if x["word"] not in reusable_lhs_acc and all(t in reusable_rhs_acc for t in x["correction"].split())
    ]
    print(f"Cleaned reusable Step 8+11 Qwen4 pairs: {len(valid_reusable):,}")

    # =========================================================================
    # 1. Build Step 14 Extended Zero-Leakage Dev Suite
    # =========================================================================
    # 1A. clean_colloquial_loan (400 held-out high-freq colloquial/loan pairs from valid_reusable)
    colloq_loan_pool = [
        x for x in valid_reusable
        if COLLOQ_HINT_RE.search(x["word"]) or x["fw_freq"] >= 60
    ]
    rng.shuffle(colloq_loan_pool)
    clean_colloq_dev = []
    dev_reserved_lhs = set(used_typos)
    dev_reserved_targets = set(used_targets)
    for x in colloq_loan_pool:
        if x["word"] in dev_reserved_lhs:
            continue
        clean_colloq_dev.append({
            "typo": x["word"],
            "target": x["correction"],
            "slice": "clean_colloquial_loan",
            "freq": x["fw_freq"],
        })
        dev_reserved_lhs.add(x["word"])
        dev_reserved_targets.add(x["correction"])
        if len(clean_colloq_dev) >= 400:
            break

    # Remove dev-reserved items from reusable pool!
    valid_reusable = [x for x in valid_reusable if x["word"] not in dev_reserved_lhs]

    # 1B. clean_modern_ed1 (1,000 realistic typos on active non-NoSuggest modern/loanword stems & inflections)
    modern_pool: list[str] = []
    for it in mod_lex:
        if it.get("tdk_compatible", True) and not it.get("nosuggest"):
            modern_pool.append(it["lemma"])
    for it in bil_lex:
        w = it["lemma"]
        fl = dic_heads.get(w, "")
        if fw.get(w, 0) >= 80 and ns_flag not in fl and na_flag not in fl and not it.get("nosuggest"):
            modern_pool.append(w)
    # Also add high-freq loanword/technical stems ending in modern suffixes from FW2
    mod_suf_re = re.compile(r"(syon|loji|graf|gram|metri|terapi|teknik|tik|izm|ist|asyon)$")
    for w, c in fw.items():
        if c >= 400 and w.islower() and 6 <= len(w) <= 16 and TR_ALPHA.fullmatch(w):
            if mod_suf_re.search(w) and w in dic_heads and ns_flag not in dic_heads[w] and na_flag not in dic_heads[w]:
                modern_pool.append(w)
    modern_pool = [w for w in dict.fromkeys(modern_pool) if w not in dev_reserved_targets and len(w) >= 4]
    rng.shuffle(modern_pool)

    # Expand with some valid inflections
    mod_cand_forms = list(modern_pool[:1200])
    for w in modern_pool[:400]:
        for s in ("lar", "ler", "yı", "yi", "ı", "i", "da", "de", "lık", "lik"):
            mod_cand_forms.append(w + s)
    mod_acc_forms = hunspell_accepted(mod_cand_forms)
    mod_targets = [w for w in mod_cand_forms if w in mod_acc_forms and 5 <= len(w) <= 18 and w not in dev_reserved_targets]
    rng.shuffle(mod_targets)

    raw_mod_typos = []
    for g in mod_targets[:2500]:
        pos = rng.randrange(1, len(g) - 1)
        kind = rng.choice(["del", "trans", "key", "phon"])
        tp = None
        if kind == "del":
            tp = g[:pos] + g[pos + 1 :]
        elif kind == "trans" and g[pos] != g[pos + 1]:
            tp = g[:pos] + g[pos + 1] + g[pos] + g[pos + 2 :]
        elif kind == "key" and g[pos] in Q_KEY_NEIGHBORS:
            tp = g[:pos] + rng.choice(Q_KEY_NEIGHBORS[g[pos]]) + g[pos + 1 :]
        else:
            # realistic loan/vowel slip
            swaps = {"ü": "u", "ö": "o", "ı": "i", "ş": "s", "ç": "c", "ğ": "g", "j": "z", "k": "c", "v": "w"}
            for idx, ch in enumerate(g):
                if ch in swaps:
                    tp = g[:idx] + swaps[ch] + g[idx + 1 :]
                    break
            if not tp:
                tp = g[:pos] + g[pos + 1 :]
        if tp and tp != g and tp not in dev_reserved_lhs and len(tp) >= 4:
            raw_mod_typos.append((tp, g))

    mod_tp_acc = hunspell_accepted([t for t, _ in raw_mod_typos])
    clean_modern_dev = []
    for t, g in raw_mod_typos:
        if t not in mod_tp_acc and t not in dev_reserved_lhs:
            clean_modern_dev.append({"typo": t, "target": g, "slice": "clean_modern_ed1", "freq": fw.get(g, 50)})
            dev_reserved_lhs.add(t)
            dev_reserved_targets.add(g)
            if len(clean_modern_dev) >= 1000:
                break

    # 1C. clean_common_ed1 (1,000 realistic Ed-1 typos on Top-6k FW2 everyday words)
    common_pool = [
        w for w, c in sorted(fw.items(), key=lambda x: -x[1])
        if c >= 1000 and w.islower() and 4 <= len(w) <= 14 and TR_ALPHA.fullmatch(w) and w not in dev_reserved_targets
    ][:6000]
    common_acc = hunspell_accepted(common_pool)
    common_valid = [w for w in common_pool if w in common_acc and ns_flag not in dic_heads.get(w, "")]
    rng.shuffle(common_valid)

    raw_common_typos = []
    for g in common_valid[:2600]:
        pos = rng.randrange(1, len(g) - 1)
        kind = rng.choice(["del", "trans", "key"])
        tp = None
        if kind == "del":
            tp = g[:pos] + g[pos + 1 :]
        elif kind == "trans" and g[pos] != g[pos + 1]:
            tp = g[:pos] + g[pos + 1] + g[pos] + g[pos + 2 :]
        elif g[pos] in Q_KEY_NEIGHBORS:
            tp = g[:pos] + rng.choice(Q_KEY_NEIGHBORS[g[pos]]) + g[pos + 1 :]
        if tp and tp != g and tp not in dev_reserved_lhs:
            raw_common_typos.append((tp, g))
    common_tp_acc = hunspell_accepted([t for t, _ in raw_common_typos])
    clean_common_dev = []
    for t, g in raw_common_typos:
        if t not in common_tp_acc and t not in dev_reserved_lhs:
            clean_common_dev.append({"typo": t, "target": g, "slice": "clean_common_ed1", "freq": fw.get(g, 1000)})
            dev_reserved_lhs.add(t)
            dev_reserved_targets.add(g)
            if len(clean_common_dev) >= 1000:
                break

    # 1D. abbreviations_guard (250 clean core TDK acronym & dotted-abbrev pairs)
    tdk_acrs = set()
    for k in tdk_ab_json.get("kavramlar", []):
        for a in k.get("kisaltmalar", []):
            lem = (a.get("kisaltma") or "").strip()
            if lem:
                tdk_acrs.add(lem)
    core_list = sorted(a for a in (CORE_ABBREV_KEEP | tdk_acrs) if len(a) >= 2)
    core_acc = hunspell_accepted(core_list)
    guard_cands = []
    for a in core_list:
        if a not in core_acc or ns_flag in dic_heads.get(a, ""):
            continue
        if a.endswith("."):
            no_dot = a[:-1]
            if no_dot != a and len(no_dot) >= 2:
                guard_cands.append((no_dot, a))
        elif a.isupper() and len(a) >= 3:
            low = tr_lower(a)
            if low != a:
                guard_cands.append((low, a))
    guard_lhs_acc = hunspell_accepted([t for t, _ in guard_cands])
    abbrev_guard = []
    for t, g in guard_cands:
        if t not in guard_lhs_acc and t not in dev_reserved_lhs:
            abbrev_guard.append({"typo": t, "target": g, "slice": "abbreviations_guard", "freq": 100})
            dev_reserved_lhs.add(t)
            if len(abbrev_guard) >= 250:
                break

    s14_pairs = s12_pairs + clean_modern_dev + clean_common_dev + clean_colloq_dev + abbrev_guard
    s14_counts = Counter(p["slice"] for p in s14_pairs)
    (ROOT_DIR / "raw_data/step14_dev_suite.json").write_text(
        json.dumps({
            "meta": {"total_pairs": len(s14_pairs), "slices": dict(s14_counts), "regression_pairs": len(s12_reg)},
            "pairs": s14_pairs,
            "regression_pairs": s12_reg,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Saved step14_dev_suite.json: {len(s14_pairs):,} pairs -> {dict(s14_counts)}")

    # =========================================================================
    # 2. Build Step 14 Qwen4 Typo Queue (Colloquial, Loanword-Phonetic, Unjudged High-Freq)
    # =========================================================================
    print("[*] Scanning FineWeb-2 (freq >= 10) for unjudged colloquial & loanword typos...")
    fw_alpha_ge10 = [
        w for w, c in fw.items()
        if c >= 10 and 3 <= len(w) <= 22 and TR_ALPHA.fullmatch(w)
        and w not in dev_reserved_lhs and w not in existing_rep_lhs and w not in already_qwen_judged
    ]
    fw_acc_ge10 = hunspell_accepted(fw_alpha_ge10)
    oov_ge10 = [(fw[w], w) for w in fw_alpha_ge10 if w not in fw_acc_ge10]
    oov_ge10.sort(reverse=True)

    # Index accepted modern & common words by delete-1 & phon_key for fast loanword-typo matching
    ref_words = set(modern_pool)
    for it in bil_lex:
        ref_words.add(it["lemma"])
    for w, c in fw.items():
        if c >= 250 and w.islower() and 4 <= len(w) <= 20 and TR_ALPHA.fullmatch(w):
            ref_words.add(w)
    ref_acc = hunspell_accepted(list(ref_words))
    phon_index: dict[str, list[str]] = defaultdict(list)
    del1_index: dict[str, list[str]] = defaultdict(list)
    for w in ref_acc:
        if ns_flag in dic_heads.get(w, ""):
            continue
        pk = phon_key(w)
        phon_index[pk].append(w)
        for d in deletes_1(w):
            if len(del1_index[d]) < 3:
                del1_index[d].append(w)

    q_colloq = []
    q_loan = []
    q_general = []
    seen_q = set()

    for c, w in oov_ge10:
        if w in seen_q:
            continue
        pk = phon_key(w)
        phon_hits = phon_index.get(pk, [])
        d_hits = []
        if not phon_hits:
            if w in del1_index:
                d_hits = del1_index[w]
            else:
                for d in deletes_1(w):
                    if d in ref_acc:
                        d_hits.append(d)
                        break
                    if d in del1_index:
                        d_hits.extend(del1_index[d][:2])
                        break

        if COLLOQ_HINT_RE.search(w) or any(w.endswith(s) for s in COLLOQ_SUFFIXES):
            hint = phon_hits[0] if phon_hits else (d_hits[0] if d_hits else None)
            q_colloq.append({"word": w, "freq": c, "bucket": "colloquial_spoken", "hint": hint})
            seen_q.add(w)
        elif phon_hits or (d_hits and c >= 15):
            hint = phon_hits[0] if phon_hits else d_hits[0]
            if hint != w:
                q_loan.append({"word": w, "freq": c, "bucket": "loanword_phonetic", "hint": hint})
                seen_q.add(w)
        elif c >= 40:
            q_general.append({"word": w, "freq": c, "bucket": "general_high_freq", "hint": None})
            seen_q.add(w)

    qwen_queue = q_colloq[:4500] + q_loan[:4500] + q_general[:3000]
    (ROOT_DIR / "raw_data/step14_typo_queue.json").write_text(
        json.dumps({
            "meta": {
                "total": len(qwen_queue),
                "colloquial_spoken": len(q_colloq[:4500]),
                "loanword_phonetic": len(q_loan[:4500]),
                "general_high_freq": len(q_general[:3000]),
                "available_colloq": len(q_colloq),
                "available_loan": len(q_loan),
                "available_general": len(q_general),
            },
            "items": qwen_queue,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Saved step14_typo_queue.json: {len(qwen_queue):,} items "
          f"(colloq={len(q_colloq[:4500])}/{len(q_colloq)}, loan={len(q_loan[:4500])}/{len(q_loan)}, gen={len(q_general[:3000])}/{len(q_general)})")

    # =========================================================================
    # 3. Build Deep Rank-Stealer (NoSuggest) & Reusable REP Verification Queue for Bilge-9B
    # =========================================================================
    print("[*] Mining obscure lowercase rank-stealers (len 2..14) & acronym/dotted collisions...")
    # Index Top-12k common + active modern words by delete-1, ascii, phon_key
    top_common = sorted(
        [(c, w) for w, c in fw.items() if c >= 300 and w.islower() and 3 <= len(w) <= 16 and TR_ALPHA.fullmatch(w)],
        reverse=True,
    )[:12000]
    target_pool = {w: c for c, w in top_common}
    for w in modern_pool:
        target_pool.setdefault(w, max(fw.get(w, 0), 500))

    target_del1: dict[str, list[tuple[int, str]]] = defaultdict(list)
    target_exact: dict[str, int] = dict(target_pool)
    target_ascii: dict[str, list[tuple[int, str]]] = defaultdict(list)
    target_phon: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for w, c in target_pool.items():
        target_ascii[w.translate(ASCII_FOLD)].append((c, w))
        target_phon[phon_key(w)].append((c, w))
        for d in deletes_1(w):
            target_del1[d].append((c, w))

    low_stems = [
        h for h, fl in dic_heads.items()
        if h.islower() and 2 <= len(h) <= 14 and TR_ALPHA.fullmatch(h)
        and ns_flag not in fl and na_flag not in fl
        and fw.get(h, 0) <= 10
        and h not in target_pool
    ]

    candidate_spoilers = []
    # For matching stems, check paradigm max freq against fw
    for h in low_stems:
        neighbors: list[tuple[int, str]] = []
        af = h.translate(ASCII_FOLD)
        if af in target_ascii:
            neighbors.extend(target_ascii[af])
        if h in target_del1:
            neighbors.extend(target_del1[h])
        for d in deletes_1(h):
            if d in target_exact:
                neighbors.append((target_exact[d], d))
            if d in target_del1:
                neighbors.extend(target_del1[d])
        # Transpose check
        for i in range(len(h) - 1):
            if h[i] != h[i + 1]:
                trp = h[:i] + h[i + 1] + h[i] + h[i + 2 :]
                if trp in target_exact:
                    neighbors.append((target_exact[trp], trp))
        pk = phon_key(h)
        if pk in target_phon:
            neighbors.extend(target_phon[pk])

        # Filter neighbors distinct from h, pick highest FW2 neighbor
        uniq_n = {}
        for nc, nw in neighbors:
            if nw != h and nw not in dic_heads.get(h, "") and abs(len(nw) - len(h)) <= 1:
                uniq_n[nw] = max(uniq_n.get(nw, 0), nc)
        if not uniq_n:
            continue
        top_nw, top_nc = max(uniq_n.items(), key=lambda kv: kv[1])
        # Compute paradigm FW2 quickly from dict lookup
        p_fw = fw.get(h, 0) + sum(fw.get(h + suf, 0) for suf in PARADIGM_SUFFIXES)
        if p_fw <= 20:
            candidate_spoilers.append({
                "rare": h,
                "rare_head_fw2": fw.get(h, 0),
                "rare_paradigm_fw2": p_fw,
                "top_neighbor": top_nw,
                "neighbor_fw2": top_nc,
                "neighbors_top3": sorted(uniq_n.items(), key=lambda kv: -kv[1])[:3],
            })

    candidate_spoilers.sort(key=lambda x: (x["rare_paradigm_fw2"], -x["neighbor_fw2"]))
    candidate_spoilers = candidate_spoilers[:4500]

    # Identify colliding / non-core ALLCAPS acronyms and dotted abbreviations
    ab_freq_map = {x["lemma"]: x.get("freq", 0) for x in ab_lex}
    colliding_acronyms = []
    noncore_acronyms = []
    for h, fl in dic_heads.items():
        if ns_flag in fl:
            continue
        if h.isupper() and len(h) >= 2 and re.fullmatch(r"[A-ZÇĞİÖŞÜÂÎÛ]+", h):
            if h in CORE_ABBREV_KEEP or h in tdk_acrs:
                continue
            low_tr = tr_lower(h)
            low_asc = low_tr.translate(ASCII_FOLD)
            coll_fw = max(
                fw.get(low_tr, 0),
                max((c for c, _ in target_ascii.get(low_asc, [])), default=0),
                max((c for c, _ in target_del1.get(low_tr, [])), default=0),
            )
            if coll_fw >= 200:
                colliding_acronyms.append({"lemma": h, "coll_fw2": coll_fw, "ab_freq": ab_freq_map.get(h, 0)})
            else:
                noncore_acronyms.append({"lemma": h, "coll_fw2": coll_fw, "ab_freq": ab_freq_map.get(h, 0)})

    colliding_dotted = []
    noncore_dotted = []
    for h, fl in dic_heads.items():
        if ns_flag in fl or "." not in h or not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", h):
            continue
        if h in CORE_ABBREV_KEEP:
            continue
        bare = tr_lower(h.rstrip("."))
        coll_fw = max(fw.get(bare, 0), max((c for c, _ in target_ascii.get(bare.translate(ASCII_FOLD), [])), default=0))
        if coll_fw >= 200 or bare in dic_heads:
            colliding_dotted.append({"lemma": h, "bare_fw2": coll_fw})
        else:
            noncore_dotted.append({"lemma": h, "bare_fw2": coll_fw})

    # Clean valid_reusable ranked by FineWeb-2 freq & colloquial hint
    valid_reusable.sort(key=lambda x: (-(1 if COLLOQ_HINT_RE.search(x["word"]) else 0), -x["fw_freq"], x["word"]))
    reusable_top = valid_reusable[:2500]

    (ROOT_DIR / "raw_data/step14_spoiler_queue.json").write_text(
        json.dumps({
            "meta": {
                "lowercase_stealers": len(candidate_spoilers),
                "colliding_acronyms": len(colliding_acronyms),
                "noncore_acronyms": len(noncore_acronyms),
                "colliding_dotted": len(colliding_dotted),
                "noncore_dotted": len(noncore_dotted),
                "reusable_reps_top": len(reusable_top),
            },
            "lowercase_stealers": candidate_spoilers,
            "colliding_acronyms": colliding_acronyms,
            "noncore_acronyms": noncore_acronyms,
            "colliding_dotted": colliding_dotted,
            "noncore_dotted": noncore_dotted,
            "reusable_reps": reusable_top,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Saved step14_spoiler_queue.json: lower_stealers={len(candidate_spoilers):,}, "
          f"colliding_acronyms={len(colliding_acronyms):,}, noncore_acronyms={len(noncore_acronyms):,}, "
          f"colliding_dotted={len(colliding_dotted):,}, reusable_reps={len(reusable_top):,}")


if __name__ == "__main__":
    main()
