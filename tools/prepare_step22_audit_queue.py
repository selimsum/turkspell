"""
tools/prepare_step22_audit_queue.py
===================================
Step 22 Phase 22A — Step 1:
Builds raw_data/step22_queue.json across 6 clean zero-benchmark-leakage tracks:
  1. missing_proper_nouns     (cap_ge5>=500, ratio>=0.80, non-Eng, TitleCase rejected, not acronym/archaic-hat/missing-apos)
  2. titlecase_acronym_reps   (cap_ge5>=100, TitleCase rejected, ALL-CAPS accepted & in tr.dic, Top-1 != ALL-CAPS)
  3. missing_modern_sci_words (Step 20 944 valid_word_missing_lexicon + top freq>=150 rejected lowercase Turkish)
  4. tdk_dual_hatted_pairs    (all 62 unhatted/hatted pairs present in raw_data/tdk_words.txt)
  5. tdk_inflected_circumflex_leaks (unhatted inflections of 805 TDK hatted lemmas accepted on TDK)
  6. archaic_hat_typos        (freq>=50 tokens containing âîû whose unhatted form is TDK-valid, incl. İslâm)

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/prepare_step22_audit_queue.py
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
HATS = set("âîûÂÎÛ")
STRIP_HAT_TRANS = str.maketrans("âîûÂÎÛ", "aiuAIU")

APOS_SUFFIXES = (
    "nın", "nin", "nun", "nün", "ın", "in", "un", "ün",
    "dan", "den", "tan", "ten", "da", "de", "ta", "te",
    "ya", "ye", "yı", "yi", "yu", "yü", "a", "e", "ı", "i", "u", "ü",
)
INFL_BACK = ("ı", "a", "da", "dan", "ta", "tan", "lar", "lık", "sı", "ın", "nın", "ca", "cı", "lı", "sız")
INFL_FRONT = ("i", "e", "de", "den", "te", "ten", "ler", "lik", "si", "in", "nin", "ce", "ci", "li", "siz")
INFL_ROUND_B = ("u", "a", "da", "dan", "ta", "tan", "lar", "luk", "su", "un", "nun", "ca", "cu", "lu", "suz")
INFL_ROUND_F = ("ü", "e", "de", "den", "te", "ten", "ler", "lük", "sü", "ün", "nün", "ce", "cü", "lü", "süz")


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_title(s: str) -> str:
    if not s:
        return s
    c = s[0]
    up = "İ" if c == "i" else ("I" if c == "ı" else c.upper())
    return up + s[1:]


def strip_hats(s: str) -> str:
    return s.translate(STRIP_HAT_TRANS)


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


def hunspell_morph(dict_path: str, words: list[str], chunk_size: int = 2000) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(words))
    out: dict[str, list[str]] = defaultdict(list)
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        p = subprocess.run(
            ["hunspell", "-d", dict_path, "-m"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        for raw in p.stdout.splitlines():
            s = raw.strip()
            if not s:
                continue
            tok = s.split()[0]
            if len(out[tok]) < 3:
                out[tok].append(s[len(tok):].strip())
    return dict(out)


def main() -> None:
    t0 = time.time()
    print("[*] Loading authority lists, FineWeb-2 frequencies, and dictionaries...")
    tdk_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "tdk_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}
    dd_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}
    eng_set = {w.strip().lower() for w in (ROOT / "raw_data" / "english_words_large.txt").read_text(encoding="utf-8", errors="ignore").splitlines() if w.strip()}

    d26_raw = json.loads((ROOT / "raw_data" / "tdk_dizin_2026.json").read_text(encoding="utf-8"))
    tdk26_meta: dict[str, dict] = {}
    for entry in (d26_raw if isinstance(d26_raw, list) else d26_raw.values()):
        if isinstance(entry, dict) and entry.get("madde"):
            k = tr_lower(entry["madde"])
            tdk26_meta[k] = {
                "madde": entry["madde"],
                "pos": entry.get("pos") or entry.get("tur") or entry.get("ozellikler") or "",
            }

    bw = json.loads((ROOT / "lexicons" / "build_wordlists.json").read_text(encoding="utf-8"))
    step19_fb = set(bw.get("step19_forbidden_unhatted_both", [])) | set(bw.get("step19_forbidden_unhatted_tdk", []))

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab: dict[str, int] = fw["vocab_ge5"]
    cap: dict[str, int] = fw["cap_ge5"]

    proper_flags = {LONG_TO_UTF8[k] for k in LONG_TO_UTF8 if k.startswith("p")}
    u_dic_lines = (ROOT / "dist" / "turkspell-universal" / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
    t_dic_lines = (ROOT / "dist" / "turkspell-tdk" / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]

    u_allcaps = set()
    u_proper_stems = set()
    for l in u_dic_lines:
        h, fl = l.split("/", 1) if "/" in l else (l, "")
        if not h or " " in h:
            continue
        if h.isupper() and len(h) >= 2:
            u_allcaps.add(h)
        if any(c in proper_flags for c in fl) and h[0].isupper() and len(h) >= 3:
            u_proper_stems.add(h)
    t_heads = {l.split("/", 1)[0] for l in t_dic_lines if l and " " not in l.split("/", 1)[0]}

    qwen_items: list[dict] = []

    # ── Track 1A-i: missing_proper_nouns + Track 1A-ii: titlecase_acronym_reps ──
    print("[*] Track 1A: Scanning missing proper nouns & Title-case acronym REPs...")
    p_cands = []
    acro_cands = []
    for tok, vf in vocab.items():
        cf = cap.get(tok, 0)
        if cf < 100 or not LOWER_TR_RE.match(tok):
            continue
        if 3 <= len(tok) <= 10 and tr_upper(tok) in u_allcaps and tok not in eng_set:
            acro_cands.append((cf, tr_title(tok), tr_upper(tok), tok))
        if cf >= 500 and cf / vf >= 0.80 and 4 <= len(tok) <= 20 and tok not in eng_set:
            p_cands.append((cf, vf, cf / vf, tr_title(tok), tok))
    p_cands.sort(reverse=True)
    acro_cands.sort(reverse=True)

    rej_p = hunspell_rejected(UNIV_DICT, [w for _, _, _, w, _ in p_cands], chunk_size=10000)
    rej_a = hunspell_rejected(UNIV_DICT, [w for _, w, _, _ in acro_cands], chunk_size=10000)

    # Check unhatted title-case & missing-apostrophe exclusions on rejected proper nouns
    check_unhat = [strip_hats(w) for _, _, _, w, _ in p_cands if w in rej_p and any(c in HATS for c in w)]
    rej_unhat = hunspell_rejected(UNIV_DICT, check_unhat) if check_unhat else set()

    apos_good_candidates = []
    apos_map = {}
    for _, _, _, w, lo in p_cands:
        if w not in rej_p:
            continue
        for suf in APOS_SUFFIXES:
            if lo.endswith(suf) and len(lo) - len(suf) >= 3:
                stem = tr_title(lo[:-len(suf)])
                if stem in u_proper_stems:
                    good = f"{stem}'{suf}"
                    apos_map[w] = good
                    apos_good_candidates.append(good)
                    break
    rej_apos_good = hunspell_rejected(UNIV_DICT, apos_good_candidates) if apos_good_candidates else set()

    t1a_proper = []
    for cf, vf, ratio, w, lo in p_cands:
        if w not in rej_p:
            continue
        if tr_upper(lo) in u_allcaps:
            continue
        if any(c in HATS for c in w) and strip_hats(w) not in rej_unhat:
            continue
        if w in apos_map and apos_map[w] not in rej_apos_good:
            continue
        t1a_proper.append({
            "id": f"1ap:{w}",
            "track": "missing_proper_nouns",
            "token": w,
            "context": {"cap_freq": cf, "total_freq": vf, "cap_ratio": round(ratio, 3)},
        })
        if len(t1a_proper) >= 900:
            break

    acro_rej_list = [(cf, tw, up, lo) for cf, tw, up, lo in acro_cands if tw in rej_a][:600]
    acro_sugs = hunspell_sugs(UNIV_DICT, [tw for _, tw, _, _ in acro_rej_list], chunk_size=1000)
    t1a_acro = []
    for cf, tw, up, lo in acro_rej_list:
        sugs = acro_sugs.get(tw, [])[:3]
        if sugs and sugs[0] == up:
            continue
        t1a_acro.append({
            "id": f"1aa:{tw}>{up}",
            "track": "titlecase_acronym_reps",
            "token": tw,
            "context": {"target": up, "cap_freq": cf, "top3": sugs},
        })
        if len(t1a_acro) >= 250:
            break

    print(f"    missing_proper_nouns={len(t1a_proper)}, titlecase_acronym_reps={len(t1a_acro)}")
    qwen_items.extend(t1a_proper)
    qwen_items.extend(t1a_acro)

    # ── Track 1B: missing_modern_sci_words ──
    print("[*] Track 1B: Gathering missing modern/scientific Turkish vocabulary...")
    q20 = json.loads((ROOT / "raw_data" / "step20_queue.json").read_text(encoding="utf-8"))
    q20_tokens = {it["token"] for it in q20["qwen_items"]}
    q20_map = {it["id"]: it for it in q20["qwen_items"]}
    qw20 = json.loads((ROOT / "raw_data" / "step20_qwen4_audit.json").read_text(encoding="utf-8"))
    s20_miss = []
    for r in qw20["results"]:
        if r.get("verdict") == "valid_word_missing_lexicon":
            it = q20_map.get(r["id"])
            if it:
                s20_miss.append((it["context"].get("freq", 0), it["token"]))
    s20_miss.sort(reverse=True)
    rej_s20 = hunspell_rejected(UNIV_DICT, [t for _, t in s20_miss], chunk_size=2000)

    seen_1b = set()
    cand_1b = []
    for f, tok in s20_miss:
        if tok in rej_s20 and tok not in seen_1b:
            seen_1b.add(tok)
            cand_1b.append((f, tok, "step20_miss"))

    extra_pool = [
        (f, tok)
        for tok, f in vocab.items()
        if f >= 150 and 4 <= len(tok) <= 22 and LOWER_TR_RE.match(tok)
        and cap.get(tok, 0) / f < 0.65 and tok not in eng_set
        and tok not in q20_tokens and tok not in seen_1b
    ]
    extra_pool.sort(reverse=True)
    rej_extra_1b = hunspell_rejected(UNIV_DICT, [t for _, t in extra_pool[:40000]], chunk_size=10000)
    for f, tok in extra_pool[:40000]:
        if tok in rej_extra_1b:
            cand_1b.append((f, tok, "fw2_ge150"))
            if len(cand_1b) >= 1400:
                break

    sugs_1b = hunspell_sugs(UNIV_DICT, [t for _, t, _ in cand_1b], chunk_size=1000)
    t1b_items = []
    for f, tok, src in cand_1b:
        t1b_items.append({
            "id": f"1b:{tok}",
            "track": "missing_modern_sci_words",
            "token": tok,
            "context": {
                "freq": f,
                "source": src,
                "in_tdk_2026": tok in tdk26_meta,
                "in_tdk_words": tok in tdk_words,
                "in_dd_words": tok in dd_words,
                "top3": sugs_1b.get(tok, [])[:3],
            },
        })
    print(f"    missing_modern_sci_words={len(t1b_items)}")
    qwen_items.extend(t1b_items)

    # ── Track 2A: All 62 TDK dual-hatted pairs ──
    print("[*] Track 2A: Collecting all dual-hatted pairs in raw_data/tdk_words.txt...")
    dual_pairs = sorted((strip_hats(w), w) for w in tdk_words if any(c in HATS for c in w) and strip_hats(w) in tdk_words)
    t2a_items = []
    for u, h in dual_pairs:
        t2a_items.append({
            "id": f"2a:{u}>{h}",
            "track": "tdk_dual_hatted_pairs",
            "token": u,
            "context": {
                "hatted": h,
                "unhatted_in_tdk2026": u in tdk26_meta,
                "hatted_in_tdk2026": h in tdk26_meta,
                "unhatted_in_dd": u in dd_words,
                "hatted_in_dd": h in dd_words,
                "unhatted_in_tdk_dic": u in t_heads,
                "unhatted_pos": tdk26_meta.get(u, {}).get("pos", ""),
                "hatted_pos": tdk26_meta.get(h, {}).get("pos", ""),
            },
        })
    print(f"    tdk_dual_hatted_pairs={len(t2a_items)}")
    qwen_items.extend(t2a_items)

    # ── Track 2B: TDK inflected circumflex leaks ──
    print("[*] Track 2B: Generating & probing inflected forms of all TDK hatted lemmas...")
    dual_unhatted = {u for u, _ in dual_pairs}
    hatted_lemmas = sorted(
        w for w in tdk_words
        if any(c in "âîû" for c in w) and len(w) >= 3 and " " not in w
        and strip_hats(w) not in dual_unhatted and strip_hats(w) not in step19_fb
    )
    infl_pairs = []
    for h in hatted_lemmas:
        u = strip_hats(h)
        lv = next((ch for ch in reversed(u) if ch in "aıoueiöü"), "a")
        sufs = INFL_ROUND_B if lv in "ou" else (INFL_ROUND_F if lv in "öü" else (INFL_BACK if lv in "aı" else INFL_FRONT))
        for suf in sufs:
            infl_pairs.append((h, u + suf, h + suf))

    rej_u_t = hunspell_rejected(TDK_DICT, [ui for _, ui, _ in infl_pairs], chunk_size=10000)
    rej_h_t = hunspell_rejected(TDK_DICT, [hi for _, _, hi in infl_pairs], chunk_size=10000)

    leaks_by_stem: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for h, ui, hi in infl_pairs:
        if ui in step19_fb:
            continue
        if ui not in rej_u_t and hi not in rej_h_t:
            leaks_by_stem[h].append((vocab.get(ui, 0), ui, hi))

    rep_leaks = []
    for h, rows in leaks_by_stem.items():
        rows.sort(reverse=True)
        for f, ui, hi in rows[:2]:
            rep_leaks.append((f, h, ui, hi))
    rep_leaks.sort(reverse=True)
    rep_leaks = rep_leaks[:500]
    morph_2b = hunspell_morph(TDK_DICT, [ui for _, _, ui, _ in rep_leaks], chunk_size=1000)

    t2b_items = []
    for f, h, ui, hi in rep_leaks:
        t2b_items.append({
            "id": f"2b:{ui}>{hi}",
            "track": "tdk_inflected_circumflex_leaks",
            "token": ui,
            "context": {
                "hatted": hi,
                "hatted_stem": h,
                "freq": f,
                "in_dd": ui in dd_words,
                "morph_tdk": morph_2b.get(ui, []),
            },
        })
    print(f"    tdk_inflected_circumflex_leaks={len(t2b_items)} (from {len(leaks_by_stem)} stems)")
    qwen_items.extend(t2b_items)

    # ── Track 2C: Archaic non-TDK hat typos (incl. İslâm -> İslam) ──
    print("[*] Track 2C: Mining archaic non-TDK circumflex typos (incl. İslâm)...")
    arch_cands = []
    for tok, f in vocab.items():
        if f < 50 or not any(c in "âîû" for c in tok) or not LOWER_TR_RE.match(tok):
            continue
        unh = strip_hats(tok)
        arch_cands.append((f, tok, unh))
        if cap.get(tok, 0) >= 50:
            arch_cands.append((cap[tok], tr_title(tok), tr_title(unh)))
    # Ensure İslâm is explicitly included
    arch_cands.append((cap.get("islâm", 25322), "İslâm", "İslam"))
    arch_cands.sort(reverse=True)

    rej_arch = hunspell_rejected(TDK_DICT, [t for _, t, _ in arch_cands], chunk_size=5000)
    rej_arch_unh = hunspell_rejected(TDK_DICT, [u for _, _, u in arch_cands], chunk_size=5000)
    arch_filtered = []
    seen_arch = set()
    for f, t, u in arch_cands:
        if t in seen_arch:
            continue
        if t in rej_arch and u not in rej_arch_unh:
            seen_arch.add(t)
            arch_filtered.append((f, t, u))
        if len(arch_filtered) >= 250:
            break

    sugs_arch = hunspell_sugs(TDK_DICT, [t for _, t, _ in arch_filtered], chunk_size=1000)
    t2c_items = []
    for f, t, u in arch_filtered:
        sugs = sugs_arch.get(t, [])[:3]
        if t != "İslâm" and sugs and sugs[0] == u:
            continue
        t2c_items.append({
            "id": f"2c:{t}>{u}",
            "track": "archaic_hat_typos",
            "token": t,
            "context": {
                "target": u,
                "freq": f,
                "target_in_tdk_words": tr_lower(u) in tdk_words,
                "top3": sugs,
            },
        })
        if len(t2c_items) >= 150:
            break
    print(f"    archaic_hat_typos={len(t2c_items)} (İslâm included={any(x['token']=='İslâm' for x in t2c_items)})")
    qwen_items.extend(t2c_items)

    out = {
        "meta": {
            "created_s": round(time.time() - t0, 1),
            "total_qwen_items": len(qwen_items),
            "track_counts": dict(Counter(it["track"] for it in qwen_items)),
        },
        "qwen_items": qwen_items,
    }
    out_path = ROOT / "raw_data" / "step22_queue.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out_path} in {out['meta']['created_s']}s | total={len(qwen_items):,} | counts={out['meta']['track_counts']}")


if __name__ == "__main__":
    main()
