"""
tools/apply_step18.py
=====================
Applies Step 18 Phase 18B (Option 1 — Surgical Hygiene Only):
  1. Purges indisputable non-TDK/non-DD OCR typos & lowercase foreign/tech brand
     leaks (strictly excluding single letters, µ-units, and valid Turkish/scientific
     words) from bilim_sanat_lexicon.json, custom_abbreviations.json, and adds
     them to bad_stems.json.
  2. Writes ~175 surgical Bilge-verified NoSuggest stems (135 TDK/DD OCR-collision
     stems with Bilge Δ >= 10 + 40 Track 3 archaic/rare spoilers with wins >= 1
     or Bilge Δ >= 10; strictly excluding â/î/û, NEEDAFFIX X, and
     step14_protected_stems.json homographs) to build_wordlists.json::step18_nosuggest_stems.

Idempotent: safe to re-run.
Usage:
  python tools/apply_step18.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent

# Indisputable non-TDK/non-DD OCR typos & stray lowercase tech/foreign brands from Step 18A
# (Excludes single letters, µ-units, and real Turkish/scientific words like anerjik, ihlalci,
# metinlik, laciverdi, perforans, periant, sekester, cistik, distik, tevkii, yuhla, cetik, etc.)
PURGE_OCR_AND_STRAY = sorted({
    # Clear OCR/typo corruptions
    "apityalizm", "asarsör", "asimlasyon", "colesterol", "diraktör", "façizm",
    "fırsant", "geneetik", "hasansör", "hirıse", "isemik", "kbapt", "kilumetre",
    "kulometre", "mekenizma", "millimetr", "otomofil", "pirasit", "planlanılmak",
    "radiatör", "taraktör", "taşırılmak", "telefizyon", "gayrimilli",
    # Stray lowercase foreign/tech brands & acronyms (not Turkish common nouns)
    "aptx", "bcta", "besys", "bfarm", "btnet", "btuh", "comex", "cordiax", "crni",
    "cıarb", "diatek", "dicom", "diseqc", "divx", "dpühaber", "draas", "drmos",
    "ebiz", "ectd", "epmp", "eugh", "eıdas", "fnac", "fmax", "fow", "gaalas",
    "gige", "glulam", "gsmart", "gtu", "göjen", "hdbaset", "lonworks", "mercomm",
    "mobikob", "mvmk", "nicr", "niti", "nitso", "pcmag", "pcoıp", "pgware", "pno",
    "psexec", "pspice", "pvac", "pzero", "pıckit", "qradar", "quizcv", "rfi",
    "stoxx", "stpo", "stvo", "tbit", "tnfa", "tritech", "trsoft", "ttmu", "vmax",
    "vutek", "wpforms", "xbee", "xfce", "xmind", "xpress", "xvid", "yücita",
    "zepsi", "zkteco", "zyxel", "ımfin", "ımpex", "ınnotech", "ınsar", "ıqnet",
})

HATS = set("âîûÂÎÛ")


def main() -> None:
    findings = json.loads((ROOT / "raw_data" / "step18_findings.json").read_text(encoding="utf-8"))
    prot = set(json.loads((ROOT / "raw_data" / "step14_protected_stems.json").read_text(encoding="utf-8")))
    purge_set = set(PURGE_OCR_AND_STRAY)

    # 1. Remove from lexicons/bilim_sanat_lexicon.json
    p_bs = ROOT / "lexicons" / "bilim_sanat_lexicon.json"
    bs = json.loads(p_bs.read_text(encoding="utf-8"))
    bs_before = len(bs)
    bs_removed = [e.get("lemma") for e in bs if e.get("lemma", "").strip() in purge_set]
    bs_new = [e for e in bs if e.get("lemma", "").strip() not in purge_set]
    with p_bs.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(bs_new, ensure_ascii=False, indent=2) + "\n")
    print(f"bilim_sanat_lexicon.json: {bs_before} -> {len(bs_new)} (removed {len(bs_removed)}: {bs_removed})")

    # 2. Remove lowercase stray entries from lexicons/custom_abbreviations.json
    p_ca = ROOT / "lexicons" / "custom_abbreviations.json"
    ca = json.loads(p_ca.read_text(encoding="utf-8"))
    ca_before = len(ca)
    ca_removed = [e.get("lemma") for e in ca if e.get("lemma", "").strip() in purge_set]
    ca_new = [e for e in ca if e.get("lemma", "").strip() not in purge_set]
    with p_ca.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(ca_new, ensure_ascii=False, indent=2) + "\n")
    print(f"custom_abbreviations.json: {ca_before} -> {len(ca_new)} (removed {len(ca_removed)})")

    # 3. Add to lexicons/bad_stems.json (keep sorted, LF)
    p_bad = ROOT / "lexicons" / "bad_stems.json"
    bad = json.loads(p_bad.read_text(encoding="utf-8"))
    bad_before = len(bad)
    # Only lowercase pure-alpha items >= 2 chars (never single letters or µ-units)
    bad_add = {w for w in purge_set if len(w) >= 2 and w.islower() and "µ" not in w}
    bad_new = sorted(set(bad) | bad_add)
    with p_bad.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(bad_new, ensure_ascii=False, indent=2) + "\n")
    print(f"bad_stems.json: {bad_before} -> {len(bad_new)} (added {len(bad_new) - bad_before})")

    # 4. Build surgical step18_nosuggest_stems
    tdk_ocr_10 = {
        x["stem"] for x in findings["track1_ocr_or_stray"]
        if (x.get("in_tdk") or x.get("in_dd"))
        and (x.get("bilge_gap") or 0) >= 10.0
        and x["stem"] not in prot
        and x["stem"] not in purge_set
        and not any(c in HATS for c in x["stem"])
    }
    t3_surg = {
        x["stem"] for x in findings["track3_safe_spoilers"]
        if (x.get("wins", 0) >= 1 or (x.get("bilge_gap") or 0) >= 10.0)
        and x["stem"] not in prot
        and x["stem"] not in purge_set
        and not any(c in HATS for c in x["stem"])
    }
    step18_ns = sorted(tdk_ocr_10 | t3_surg)

    p_bw = ROOT / "lexicons" / "build_wordlists.json"
    bw = json.loads(p_bw.read_text(encoding="utf-8"))
    bw["step18_nosuggest_stems"] = step18_ns
    with p_bw.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(bw, ensure_ascii=False, indent=2) + "\n")
    print(f"build_wordlists.json::step18_nosuggest_stems = {len(step18_ns)} (tdk_ocr_10={len(tdk_ocr_10)}, t3_surg={len(t3_surg)})")


if __name__ == "__main__":
    main()
