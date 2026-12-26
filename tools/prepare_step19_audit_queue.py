"""
tools/prepare_step19_audit_queue.py
===================================
Step 19 Phase 19A — Step 1:
Builds zero-leakage combined audit queue:
  - Track 1: TDK Circumflex & Nispet (â/î/û) Completeness
      * 1A: missing_hatted_tdk (rejected in TDK/Universal)
      * 1B: leaked_unhatted_tdk (unhatted non-TDK twins & FW2 inflections accepted + hunspell -m)
      * 1C: missing_circumflex_reps (rejected unhatted forms where hatted gold != Top-1)
  - Track 2: TDK Dotted Abbreviations & Multi-Dot Acronyms
      * 2A: missing_tdk_abbrevs (official TDK abbreviations rejected)
      * 2B: dotted_abbrev_rep_gaps (missing-dot, wrong-case, ALL-CAPS leak, false-apos)
      * 2C: multidot_acronym_rep_gaps (X.Y.Z. -> XYZ where XYZ != Top-1)

Does NOT read c:\\gemini\\turkspell-benchmarks.
Does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.

Saves raw_data/step19_queue.json.
Usage:
  python tools/prepare_step19_audit_queue.py
"""
from __future__ import annotations

import gzip
import json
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
UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")
TDK_DICT = str(ROOT / "dist" / "turkspell-tdk" / "tr")
OUT_PATH = ROOT / "raw_data" / "step19_queue.json"

HATS = set("âîûÂÎÛ")
DEHAT = str.maketrans("âîûÂÎÛ", "aiuAIU")
TR_UPPER = str.maketrans("iı", "İI")


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_upper(s: str) -> str:
    return s.translate(TR_UPPER).upper()


def tr_title(s: str) -> str:
    if not s:
        return s
    return tr_upper(s[0]) + tr_lower(s[1:])


def has_hat(s: str) -> bool:
    return any(c in HATS for c in s)


def hunspell_rejects(dict_path: str, words: list[str]) -> set[str]:
    uniq = list(dict.fromkeys(w for w in words if w))
    rej: set[str] = set()
    for i in range(0, len(uniq), 5000):
        batch = uniq[i : i + 5000]
        proc = subprocess.run(
            ["hunspell", "-d", dict_path, "-l"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout.splitlines():
            w = line.strip()
            if w:
                rej.add(w)
    return rej


def hunspell_morph(dict_path: str, words: list[str]) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(w for w in words if w))
    out: dict[str, list[str]] = {}
    for i in range(0, len(uniq), 1000):
        batch = uniq[i : i + 1000]
        proc = subprocess.run(
            ["hunspell", "-d", dict_path, "-m"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout.splitlines():
            s = line.strip()
            if not s:
                continue
            toks = s.split()
            w = toks[0]
            info = " ".join(toks[1:])
            lst = out.setdefault(w, [])
            if info and info not in lst:
                lst.append(info)
    return out


def hunspell_suggest(dict_path: str, words: list[str], chunk_size: int = 300) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(w for w in words if w))
    out: dict[str, list[str]] = {}
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        proc = subprocess.run(
            ["hunspell", "-d", dict_path, "-a"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        idx = 0
        for raw in proc.stdout.splitlines():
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
                    out[cur] = ["__ACCEPTED__"]
        for w in batch:
            out.setdefault(w, [])
    return out


def load_existing_reps() -> set[tuple[str, str]]:
    reps = json.loads((ROOT / "lexicons" / "extra_rep_rules.json").read_text(encoding="utf-8"))
    pairs: set[tuple[str, str]] = set()
    for r in reps:
        parts = r.strip().split()
        if len(parts) == 3 and parts[0] == "REP":
            pairs.add((parts[1], parts[2]))
    return pairs


def load_tdk_abbrevs() -> tuple[list[dict], list[str], list[str]]:
    tk = json.loads((ROOT / "raw_data" / "tdk_kisaltmalar_2026.json").read_text(encoding="utf-8"))
    records: list[dict] = []
    all_set: set[str] = set()
    for r in tk.get("kayitlar", []):
        k = r.get("kisaltma", "").strip()
        if not k or k in all_set:
            continue
        all_set.add(k)
        meanings = [m.get("tr", "") for m in r.get("anlamlar", []) if m.get("tr")]
        records.append({"kisaltma": k, "anlam": "; ".join(meanings)[:120]})
    dotted = sorted(k for k in all_set if "." in k)
    acros = sorted(k for k in all_set if "." not in k and k.isupper() and k.isalpha() and len(k) >= 2)
    return records, dotted, acros


def main() -> None:
    t0 = time.time()
    print("[*] Loading authority files, FineWeb-2 freq, and existing REPs...")
    tdk_raw = [w.strip() for w in (ROOT / "raw_data" / "tdk_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()]
    tdk_words = {tr_lower(w) for w in tdk_raw}
    dd_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}

    dizin = json.loads((ROOT / "raw_data" / "tdk_dizin_2026.json").read_text(encoding="utf-8"))
    dizin_hatted: dict[str, dict] = {}
    if isinstance(dizin, dict):
        entries = dizin.get("entries") or dizin.get("kayitlar") or dizin.get("words") or []
        if isinstance(entries, dict):
            entries = [{"lemma": k, **(v if isinstance(v, dict) else {})} for k, v in entries.items()]
        elif not entries:
            entries = [{"lemma": k, **(v if isinstance(v, dict) else {})} for k, v in dizin.items() if isinstance(k, str) and has_hat(k)]
    else:
        entries = dizin if isinstance(dizin, list) else []
    for e in entries:
        if isinstance(e, dict):
            lem = (e.get("lemma") or e.get("word") or e.get("madde") or "").strip()
            if lem and " " not in lem and has_hat(lem) and lem.isalpha():
                dizin_hatted[tr_lower(lem)] = e

    fw2 = json.loads(gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8").read())
    stem_freqs: dict[str, int] = fw2["stem_freqs"]
    vocab_ge5: dict[str, int] = fw2["vocab_ge5"]

    def get_fw2(w: str) -> int:
        wl = tr_lower(w)
        return max(stem_freqs.get(w, 0), stem_freqs.get(wl, 0), vocab_ge5.get(wl, 0))

    existing_reps = load_existing_reps()
    bw = json.loads((ROOT / "lexicons" / "build_wordlists.json").read_text(encoding="utf-8"))
    dotted_flags = dict(bw.get("dotted_abbrev_flags", {}))
    ca_lex = json.loads((ROOT / "lexicons" / "custom_abbreviations.json").read_text(encoding="utf-8"))

    # ============================================================
    # TRACK 1: TDK Circumflex & Nispet (â / î / û)
    # ============================================================
    print("[*] Track 1A/1B: Auditing TDK hatted lemmas and unhatted twins...")
    tdk_hatted = sorted({tr_lower(w) for w in tdk_raw if " " not in w and w.isalpha() and has_hat(w)} | set(dizin_hatted.keys()))
    tdk_hatted_titles = [tr_title(w) for w in tdk_hatted]

    rej_hat_tdk_lo = hunspell_rejects(TDK_DICT, tdk_hatted)
    rej_hat_tdk_ti = hunspell_rejects(TDK_DICT, tdk_hatted_titles)
    rej_hat_univ_lo = hunspell_rejects(UNIV_DICT, tdk_hatted)
    rej_hat_univ_ti = hunspell_rejects(UNIV_DICT, tdk_hatted_titles)

    t1a_missing: list[dict] = []
    for w in tdk_hatted:
        ti = tr_title(w)
        miss_tdk = (w in rej_hat_tdk_lo) and (ti in rej_hat_tdk_ti)
        miss_univ = (w in rej_hat_univ_lo) and (ti in rej_hat_univ_ti)
        if miss_tdk or miss_univ:
            t1a_missing.append({
                "lemma": w,
                "title": ti,
                "miss_tdk": miss_tdk,
                "miss_univ": miss_univ,
                "in_tdk_words": w in tdk_words,
                "in_dizin": w in dizin_hatted,
                "in_dd": w in dd_words,
                "fw2": get_fw2(w),
            })

    # 1B: Unhatted twins NOT in tdk_words
    twin_pairs: list[tuple[str, str]] = []
    seen_u: set[str] = set()
    for w in tdk_hatted:
        u = w.translate(DEHAT)
        if u != w and u not in tdk_words and u not in seen_u:
            seen_u.add(u)
            twin_pairs.append((u, w))
    # Also check top unhatted inflections from FW2 (freq >= 20)
    infl_sufs = ("a", "e", "ı", "i", "u", "ü", "da", "de", "dan", "den", "lar", "ler", "lık", "lik", "sız", "siz", "lı", "li", "ca", "ce", "laşmak", "leşmek")
    infl_cands: list[tuple[str, str, int]] = []
    for u, w in twin_pairs:
        for suf in infl_sufs:
            ui = u + suf
            wi = w + suf
            f = vocab_ge5.get(ui, 0)
            if f >= 20 and ui not in tdk_words and ui not in seen_u:
                seen_u.add(ui)
                infl_cands.append((ui, wi, f))
    infl_cands.sort(key=lambda x: -x[2])
    infl_cands = infl_cands[:600]

    rej_u_tdk = hunspell_rejects(TDK_DICT, [u for u, _ in twin_pairs] + [u for u, _, _ in infl_cands])
    rej_u_univ = hunspell_rejects(UNIV_DICT, [u for u, _ in twin_pairs])

    leaked_tdk_words = [u for u, _ in twin_pairs if u not in rej_u_tdk]
    leaked_infl_tdk = [(u, w, f) for u, w, f in infl_cands if u not in rej_u_tdk]
    morph_tdk = hunspell_morph(TDK_DICT, leaked_tdk_words + [u for u, _, _ in leaked_infl_tdk])

    t1b_leaked: list[dict] = []
    for u, w in twin_pairs:
        if u not in rej_u_tdk:
            in_dd = u in dd_words
            leaked_univ = (u not in rej_u_univ) and (not in_dd)
            t1b_leaked.append({
                "unhatted": u,
                "hatted": w,
                "kind": "lemma_twin",
                "in_dd": in_dd,
                "leaked_tdk": True,
                "leaked_univ_non_dd": leaked_univ,
                "fw2": get_fw2(u),
                "hatted_fw2": get_fw2(w),
                "morph_tdk": morph_tdk.get(u, []),
            })
    for u, w, f in leaked_infl_tdk[:200]:
        t1b_leaked.append({
            "unhatted": u,
            "hatted": w,
            "kind": "fw2_inflection",
            "in_dd": u in dd_words,
            "leaked_tdk": True,
            "leaked_univ_non_dd": u not in dd_words,
            "fw2": f,
            "hatted_fw2": get_fw2(w),
            "morph_tdk": morph_tdk.get(u, []),
        })

    # 1C: Rejected unhatted twins & inflections on TDK where hatted gold != Top-1
    print("[*] Track 1C: Checking circumflex REP gaps on TDK profile...")
    rej_twin_cands = [(u, w, get_fw2(u) + get_fw2(w)) for u, w in twin_pairs if u in rej_u_tdk]
    rej_infl_cands = [(u, w, f) for u, w, f in infl_cands if u in rej_u_tdk and f >= 50]
    rej_hat_all = rej_twin_cands + rej_infl_cands
    rej_hat_all.sort(key=lambda x: -x[2])
    sugs_1c = hunspell_suggest(TDK_DICT, [u for u, _, _ in rej_hat_all], chunk_size=300)
    t1c_rep_gaps: list[dict] = []
    for u, w, f in rej_hat_all:
        sl = sugs_1c.get(u, [])
        if sl and sl[0] == "__ACCEPTED__":
            continue
        top1 = sl[0] if sl else ""
        if top1 != w and (u, w) not in existing_reps and (f"^{u}$", w) not in existing_reps:
            t1c_rep_gaps.append({
                "unhatted": u,
                "hatted": w,
                "fw2": f,
                "top1": top1,
                "top5": sl[:5],
                "gold_rank": (sl.index(w) + 1) if w in sl else 0,
            })

    # ============================================================
    # TRACK 2: TDK Dotted Abbreviations & Multi-Dot Acronyms
    # ============================================================
    print("[*] Track 2A/2B/2C: Auditing 1,043 official TDK abbreviations...")
    tdk_abbrevs, tdk_dotted, tdk_acros = load_tdk_abbrevs()
    abbr_meaning = {r["kisaltma"]: r["anlam"] for r in tdk_abbrevs}

    rej_2a_univ = hunspell_rejects(UNIV_DICT, [r["kisaltma"] for r in tdk_abbrevs])
    rej_2a_tdk = hunspell_rejects(TDK_DICT, [r["kisaltma"] for r in tdk_abbrevs])
    t2a_missing = [
        {
            "abbrev": r["kisaltma"],
            "anlam": r["anlam"],
            "miss_univ": r["kisaltma"] in rej_2a_univ,
            "miss_tdk": r["kisaltma"] in rej_2a_tdk,
            "is_multiword": " " in r["kisaltma"],
            "fw2": get_fw2(r["kisaltma"].rstrip(".")),
        }
        for r in tdk_abbrevs
        if r["kisaltma"] in rej_2a_univ or r["kisaltma"] in rej_2a_tdk
    ]

    # 2B: Single-token dotted abbreviations
    single_dotted = sorted({k for k in tdk_dotted if " " not in k and len(k) >= 2} | {k for k in dotted_flags if " " not in k and k.endswith(".") and len(k) >= 2})
    probe_2b_raw: list[tuple[str, str, str]] = []  # (probe, target, kind)
    allcaps_leak_candidates: list[tuple[str, str]] = []
    for ab in single_dotted:
        stem = ab[:-1]
        if stem and not stem.endswith("."):
            probe_2b_raw.append((stem, ab, "missing_dot"))
        if ab != tr_lower(ab):
            probe_2b_raw.append((tr_lower(ab), ab, "wrong_lower"))
        up = tr_upper(ab)
        if up != ab:
            if ab.islower():
                allcaps_leak_candidates.append((up, ab))
            else:
                probe_2b_raw.append((up, ab, "wrong_upper"))

    # Check which probes are rejected vs accepted on Universal
    all_2b_words = [p for p, _, _ in probe_2b_raw] + [u for u, _ in allcaps_leak_candidates]
    rej_2b = hunspell_rejects(UNIV_DICT, all_2b_words)
    allcaps_leaks_2b = [
        {"allcaps": u, "target": ab, "anlam": abbr_meaning.get(ab, "")}
        for u, ab in allcaps_leak_candidates
        if u not in rej_2b
    ]
    active_2b_probes = [(p, ab, kind) for p, ab, kind in probe_2b_raw if p in rej_2b]
    sugs_2b = hunspell_suggest(UNIV_DICT, [p for p, _, _ in active_2b_probes], chunk_size=300)

    t2b_gaps: list[dict] = []
    seen_2b: set[tuple[str, str]] = set()
    for p, ab, kind in active_2b_probes:
        if (p, ab) in seen_2b:
            continue
        seen_2b.add((p, ab))
        sl = sugs_2b.get(p, [])
        top1 = sl[0] if sl else ""
        has_rep = (p, ab) in existing_reps or (f"^{p}$", ab) in existing_reps
        if top1 != ab and not has_rep:
            t2b_gaps.append({
                "probe": p,
                "target": ab,
                "kind": kind,
                "anlam": abbr_meaning.get(ab, ""),
                "top1": top1,
                "top5": sl[:5],
                "gold_rank": (sl.index(ab) + 1) if ab in sl else 0,
                "fw2": get_fw2(p),
            })

    # 2C: Multi-dot acronyms (X.Y.Z. -> XYZ)
    high_ca_acros = {
        e["lemma"] for e in ca_lex
        if e.get("lemma", "").isupper() and e.get("lemma", "").isalpha()
        and 2 <= len(e.get("lemma", "")) <= 10
        and "NoSuggest" not in e.get("attributes", [])
        and get_fw2(e["lemma"]) >= 200
    }
    acro_targets = sorted((set(tdk_acros) | high_ca_acros) - {"TC", "T.C."})
    acro_targets = [a for a in acro_targets if 2 <= len(a) <= 10 and a.isalpha() and a.isupper()]
    # Test dotted forms A.B.C. (and A.B.C for len>=3)
    dot_probes: list[tuple[str, str, int, bool]] = []
    for a in acro_targets:
        in_tdk_ab = a in set(tdk_acros)
        fw = get_fw2(a)
        dotted_form = ".".join(a) + "."
        dot_probes.append((dotted_form, a, fw, in_tdk_ab))

    rej_2c = hunspell_rejects(UNIV_DICT, [p for p, _, _, _ in dot_probes])
    active_2c = [(p, a, fw, it) for p, a, fw, it in dot_probes if p in rej_2c]
    # Run suggest on all active_2c (usually ~700-850 short strings; fast in chunks of 300)
    sugs_2c = hunspell_suggest(UNIV_DICT, [p for p, _, _, _ in active_2c], chunk_size=300)
    t2c_gaps: list[dict] = []
    for p, a, fw, it in active_2c:
        sl = sugs_2c.get(p, [])
        top1 = sl[0] if sl else ""
        has_rep = (p, a) in existing_reps or (f"^{p}$", a) in existing_reps
        if top1 != a and not has_rep:
            t2c_gaps.append({
                "probe": p,
                "target": a,
                "fw2": fw,
                "in_tdk_abbrevs": it,
                "top1": top1,
                "top5": sl[:5],
                "gold_rank": (sl.index(a) + 1) if a in sl else 0,
            })
    t2c_gaps.sort(key=lambda x: (-int(x["in_tdk_abbrevs"]), -x["fw2"], x["target"]))

    # ============================================================
    # Assemble qwen_items & bilge_sentences
    # ============================================================
    qwen_items: list[dict] = []
    bilge_sents: set[str] = set()

    for x in t1a_missing:
        qwen_items.append({
            "id": f"1a:{x['lemma']}",
            "track": "missing_hatted_tdk",
            "token": x["lemma"],
            "context": {k: x[k] for k in ("miss_tdk", "miss_univ", "in_tdk_words", "in_dizin", "in_dd", "fw2")},
        })
        bilge_sents.add(f"Metinde geçen {x['lemma']} kelimesi doğrudur.")
        bilge_sents.add(f"Metinde geçen {x['lemma'].translate(DEHAT)} kelimesi doğrudur.")

    for x in t1b_leaked:
        qwen_items.append({
            "id": f"1b:{x['unhatted']}",
            "track": "leaked_unhatted_tdk",
            "token": x["unhatted"],
            "context": {
                "hatted": x["hatted"],
                "kind": x["kind"],
                "in_dd": x["in_dd"],
                "fw2": x["fw2"],
                "hatted_fw2": x["hatted_fw2"],
                "morph_tdk": x["morph_tdk"][:3],
            },
        })
        bilge_sents.add(f"Metinde geçen {x['unhatted']} kelimesi doğrudur.")
        bilge_sents.add(f"Metinde geçen {x['hatted']} kelimesi doğrudur.")

    for x in t1c_rep_gaps[:250]:
        bilge_sents.add(f"Metinde geçen {x['unhatted']} kelimesi doğrudur.")
        bilge_sents.add(f"Metinde geçen {x['hatted']} kelimesi doğrudur.")

    for x in t2a_missing:
        qwen_items.append({
            "id": f"2a:{x['abbrev']}",
            "track": "missing_tdk_abbrev",
            "token": x["abbrev"],
            "context": {"anlam": x["anlam"], "is_multiword": x["is_multiword"], "miss_univ": x["miss_univ"], "miss_tdk": x["miss_tdk"]},
        })

    for x in t2b_gaps:
        qwen_items.append({
            "id": f"2b:{x['probe']}>{x['target']}",
            "track": "dotted_rep_collision",
            "token": x["probe"],
            "context": {"target": x["target"], "kind": x["kind"], "top1": x["top1"], "anlam": x["anlam"], "fw2": x["fw2"]},
        })
        bilge_sents.add(f"Resmî metinde {x['target']} kısaltması yer alır.")
        if x["top1"]:
            bilge_sents.add(f"Resmî metinde {x['top1']} kısaltması yer alır.")

    meta = {
        "tdk_hatted_scanned": len(tdk_hatted),
        "t1a_missing_hatted": len(t1a_missing),
        "t1b_leaked_unhatted": len(t1b_leaked),
        "t1c_circumflex_rep_gaps": len(t1c_rep_gaps),
        "t2a_missing_tdk_abbrevs": len(t2a_missing),
        "t2b_dotted_rep_gaps": len(t2b_gaps),
        "t2b_allcaps_leaks": len(allcaps_leaks_2b),
        "t2c_multidot_acronym_rep_gaps": len(t2c_gaps),
        "qwen_items": len(qwen_items),
        "bilge_sentences": len(bilge_sents),
        "elapsed_s": round(time.time() - t0, 1),
    }

    payload = {
        "meta": meta,
        "track1a_missing_hatted": t1a_missing,
        "track1b_leaked_unhatted": t1b_leaked,
        "track1c_circumflex_rep_gaps": t1c_rep_gaps,
        "track2a_missing_tdk_abbrevs": t2a_missing,
        "track2b_dotted_rep_gaps": t2b_gaps,
        "track2b_allcaps_leaks": allcaps_leaks_2b,
        "track2c_multidot_acronym_rep_gaps": t2c_gaps,
        "qwen_items": qwen_items,
        "bilge_sentences": sorted(bilge_sents),
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {OUT_PATH.name}: {json.dumps(meta, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
