#!/usr/bin/env python3
"""Step 9 Phase 9A: Prepare Morphological Attribute Audit Queue across TDK|DD Core.

Builds raw_data/step9_morph_queue.json covering 4 morphological categories across
TDK ∪ Dil Derneği lowercase single-word non-infinitive lemmas:
  1. voicing          (final p, ç, t, k, g; all eligible ~6.2k stems)
  2. inverse_harmony  (back last vowel + consonant; all -l + high-freq/suspect non-l)
  3. vowel_drop       (V + C + [ıiuü] + C; FW2 >= 5 OR Hunspell dropped accepted OR TDK 'e')
  4. doubling         (len 2-5, V + C; FW2 >= 5 OR Hunspell doubled accepted OR TDK 'e';
                       uses collision-free genitive/3sg-poss+dative frames + single_voiced)

Uses allomorph-aware Hunspell `-m` stem matching (`st:sahib`, `st:örneğ`, `st:sedd`, etc.)
and 2 diagnostic sentence frames per form.

Usage:
  python tools/prepare_step9_morph_queue.py
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell, tr_lower

HUNSPELL_BIN = find_hunspell() or "hunspell"
DICT_PATH = ROOT_DIR / "tr"

VOWELS = set("aeıioöuüâîû")
BACK_VOWELS = set("aıouâû")
FRONT_VOWELS = set("eiöüî")
FSTKCSHP = set("fstkçşhp")

HIGH_BACK = {"a": "ı", "ı": "ı", "â": "ı", "o": "u", "u": "u", "û": "u"}
HIGH_FRONT = {"a": "i", "ı": "i", "â": "i", "e": "i", "i": "i", "î": "i", "o": "ü", "u": "ü", "û": "ü", "ö": "ü", "ü": "ü"}

PROD_K_SUFS = ("lık", "lik", "luk", "lük", "cık", "cik", "cuk", "cük", "çık", "çik", "çuk", "çük")
PROD_VD_SUFS = (
    "lık", "lik", "luk", "lük",
    "sız", "siz", "suz", "süz",
    "cık", "cik", "cuk", "cük",
    "çık", "çik", "çuk", "çük",
    "mış", "miş", "muş", "müş",
    "tır", "tir", "tur", "tür",
    "dır", "dir", "dur", "dür",
    "cılık", "cilik", "çılık", "çilik",
)


def last_vowel(w: str) -> str | None:
    for ch in reversed(w):
        if ch in VOWELS:
            return ch
    return None


def voice_stem(w: str) -> str:
    c = w[-1]
    if c == "k":
        return w[:-1] + ("g" if w.endswith("nk") else "ğ")
    if c in "pçtg":
        return w[:-1] + {"p": "b", "ç": "c", "t": "d", "g": "ğ"}[c]
    return w


def high_vowel(lv: str, front_override: bool = False) -> str:
    if front_override:
        return HIGH_FRONT[lv]
    return HIGH_BACK[lv] if lv in HIGH_BACK else HIGH_FRONT[lv]


def low_vowel(lv: str, front_override: bool = False) -> str:
    if front_override or lv in FRONT_VOWELS:
        return "e"
    return "a"


def loc_suffix(w: str, front: bool) -> str:
    cons = "t" if w[-1] in FSTKCSHP else "d"
    return cons + ("e" if front else "a")


def parse_tdk_e_hints() -> dict[str, list[str]]:
    path = ROOT_DIR / "raw_data" / "tdk_dizin_2026.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    hints: dict[str, list[str]] = {}
    for row in data:
        if "e" not in row or "m" not in row:
            continue
        m = row["m"].strip()
        if " " in m or "-" in m or "/" in m:
            continue
        ml = tr_lower(m)
        if ml != m or not ml.isalpha():
            continue
        raw_e = row["e"].strip()
        parts = []
        for seg in raw_e.split(","):
            seg = seg.strip()
            if not seg:
                continue
            tok = seg.split()[0].lstrip("-").replace("'", "").strip()
            if tok:
                parts.append(tok)
        if parts:
            hints[ml] = parts
    return hints


def _hunspell_m_chunk(words: list[str]) -> dict[str, list[str]]:
    p = subprocess.run(
        [HUNSPELL_BIN, "-d", str(DICT_PATH), "-m"],
        input="\n".join(words) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out: dict[str, set[str]] = {}
    for line in p.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        surf = line.split(None, 1)[0]
        if surf not in out:
            out[surf] = set()
        for st in re.findall(r"\bst:(\S+)", line):
            out[surf].add(st)
    return {k: sorted(v) for k, v in out.items()}


def run_hunspell_m_parallel(words: list[str], workers: int = 8) -> dict[str, list[str]]:
    uniq = sorted(set(words))
    chunks = [uniq[i : i + 5000] for i in range(0, len(uniq), 5000)]
    res: dict[str, list[str]] = {}
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=min(workers, max(1, len(chunks)))) as ex:
        for idx, part in enumerate(ex.map(_hunspell_m_chunk, chunks), 1):
            res.update(part)
            if idx % 10 == 0 or idx == len(chunks):
                print(f"  [hunspell -m] chunk {idx}/{len(chunks)} ({time.perf_counter()-t0:.1f}s)", flush=True)
    return res


def main() -> None:
    t0 = time.time()
    print("[1/4] Loading TDK|DD authority lemmas, TDK 2026 'e' hints, and FineWeb-2 vocab...")

    tdk_lemmas = set()
    dd_lemmas = set()
    all_raw_lemmas = set()
    for fname, target in [("tdk_words.txt", tdk_lemmas), ("dil_dernegi_words.txt", dd_lemmas)]:
        with open(ROOT_DIR / "raw_data" / fname, "r", encoding="utf-8") as f:
            for ln in f:
                w = ln.strip()
                if not w:
                    continue
                all_raw_lemmas.add(tr_lower(w))
                if any(ch in w for ch in " -/'"):
                    continue
                wl = tr_lower(w)
                if wl == w and wl.isalpha() and len(wl) >= 2:
                    target.add(wl)

    lemmas = sorted(tdk_lemmas | dd_lemmas)
    non_verbs = [w for w in lemmas if not (len(w) >= 5 and (w.endswith("mak") or w.endswith("mek")))]
    tdk_hints = parse_tdk_e_hints()

    with gzip.open(ROOT_DIR / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab = fw.get("vocab_ge5", fw.get("vocab", {}))

    print(f"  Authority lemmas: {len(lemmas):,} (non-verbs: {len(non_verbs):,}); TDK 'e' hints: {len(tdk_hints):,}")
    print("[2/4] Probing candidate surface forms via parallel hunspell -d tr -m...")
    probe_words: set[str] = set()

    prelim_voicing = []
    for w in non_verbs:
        lv = last_vowel(w)
        if not lv:
            continue
        c = w[-1]
        if c not in "pçtkg":
            continue
        if c == "k" and (any(w.endswith(s) for s in PROD_K_SUFS) or (len(w) >= 2 and w[-2] not in VOWELS and w[-2] != "n")):
            continue
        prelim_voicing.append(w)
        probe_words.update([w + "ler", w + "lar"])
        vs = voice_stem(w)
        for front in ([False, True] if lv in BACK_VOWELS else [True]):
            hv = high_vowel(lv, front_override=front)
            probe_words.update([w + hv, vs + hv, w + hv + "n", vs + hv + "n"])

    prelim_ih = []
    for w in non_verbs:
        lv = last_vowel(w)
        if lv not in BACK_VOWELS or w[-1] in VOWELS:
            continue
        pl_b, pl_f = w + "lar", w + "ler"
        loc_b, loc_f = w + loc_suffix(w, False), w + loc_suffix(w, True)
        prelim_ih.append((w, pl_b, pl_f, loc_b, loc_f))
        probe_words.add(pl_f)
        if w.endswith("l") or vocab.get(w, 0) >= 20 or vocab.get(pl_f, 0) >= 3 or w in tdk_hints:
            probe_words.update([pl_b, pl_f, loc_b, loc_f])

    # Fix 2: require V + C + [ıiuü] + C (w[-4] in VOWELS)
    prelim_vd = []
    for w in non_verbs:
        if len(w) >= 4 and w[-4] in VOWELS and w[-3] not in VOWELS and w[-2] in "ıiuü" and w[-1] not in VOWELS:
            if any(w.endswith(s) for s in PROD_VD_SUFS):
                continue
            lv = w[-2]
            vs = voice_stem(w)
            drop_base = w[:-2] + w[-1]
            drop_v = voice_stem(drop_base) if w[-1] in "pçtkg" else drop_base
            prelim_vd.append((w, lv, vs, drop_base, drop_v))
            probe_words.update([w + "ler", w + "lar"])
            for front in ([False, True] if lv in BACK_VOWELS else [True]):
                hv = high_vowel(lv, front_override=front)
                lw = low_vowel(lv, front_override=front)
                probe_words.update([w + hv, w + lw, drop_base + hv, drop_base + lw])
                if vs != w:
                    probe_words.update([vs + hv, vs + lw])
                if drop_v != drop_base:
                    probe_words.update([drop_v + hv, drop_v + lw])

    # Fix 3: doubling probes with genitive (+hv+"n") and 3sg-poss+dat (+hv+"n"+lw)
    prelim_dbl = []
    for w in non_verbs:
        if 2 <= len(w) <= 5 and w[-1] in "ptkçbdfgmnrszlv" and w[-2] in VOWELS:
            lv = last_vowel(w)
            if not lv:
                continue
            prelim_dbl.append((w, lv))
            probe_words.update([w + "ler", w + "lar"])
            c = w[-1]
            vs = voice_stem(w)
            dbl_u = w + c
            vc = {"p": "b", "ç": "c", "t": "d", "k": "g"}.get(c, "")
            dbl_v = (w[:-1] + vc + vc) if vc else dbl_u
            for front in ([False, True] if lv in BACK_VOWELS else [True]):
                hv = high_vowel(lv, front_override=front)
                lw = low_vowel(lv, front_override=front)
                probe_words.update([w + hv + "n", w + hv + "n" + lw, dbl_u + hv + "n", dbl_u + hv + "n" + lw])
                if vs != w:
                    probe_words.update([vs + hv + "n", vs + hv + "n" + lw])
                if dbl_v != dbl_u:
                    probe_words.update([dbl_v + hv + "n", dbl_v + hv + "n" + lw])

    m_map = run_hunspell_m_parallel(sorted(probe_words), workers=8)

    def _accepted(form: str) -> bool:
        return bool(m_map.get(form))

    # Fix 1: allomorph-aware stem check
    def _from_any_stem(form: str, valid_stems: set[str]) -> bool:
        stems = m_map.get(form, ())
        return any(st in valid_stems for st in stems)

    def _detect_front_for_back(w: str) -> bool:
        eh = tdk_hints.get(w, [])
        for tok in eh:
            for ch in tok:
                if ch in FRONT_VOWELS:
                    return True
                if ch in BACK_VOWELS:
                    return False
        if _from_any_stem(w + "ler", {w}) and not _from_any_stem(w + "lar", {w}):
            return True
        if vocab.get(w + "ler", 0) >= 10 and vocab.get(w + "ler", 0) > vocab.get(w + "lar", 0) * 2:
            return True
        return False

    def _cand_entry(forms: list[str], frames: list[str], valid_stems: set[str]) -> dict:
        return {
            "forms": forms,
            "frames": frames,
            "ok": [_accepted(forms[0]), _accepted(forms[1])],
            "from_self": [_from_any_stem(forms[0], valid_stems), _from_any_stem(forms[1], valid_stems)],
            "stems": [m_map.get(forms[0], []), m_map.get(forms[1], [])],
            "standalone": [forms[0] in all_raw_lemmas, forms[1] in all_raw_lemmas],
            "fw2": [vocab.get(forms[0], 0), vocab.get(forms[1], 0)],
        }

    print("[3/4] Building minimal-pair sentence items per category...")
    items: list[dict] = []
    unique_sentences: list[str] = []
    sent_seen: set[str] = set()

    def add_sent(s: str) -> str:
        if s not in sent_seen:
            sent_seen.add(s)
            unique_sentences.append(s)
        return s

    def src_tag(w: str) -> str:
        if w in tdk_lemmas and w in dd_lemmas:
            return "TDK+DD"
        return "TDK" if w in tdk_lemmas else "DD"

    cat_counts = {"voicing": 0, "inverse_harmony": 0, "vowel_drop": 0, "doubling": 0}

    # --- Category 1: Voicing ---
    for w in prelim_voicing:
        lv = last_vowel(w)
        front_ov = (lv in BACK_VOWELS) and _detect_front_for_back(w)
        hv = high_vowel(lv, front_override=front_ov)
        vs = voice_stem(w)
        unv_acc, unv_gen = w + hv, w + hv + "n"
        voi_acc, voi_gen = vs + hv, vs + hv + "n"
        if unv_acc == voi_acc:
            continue
        f_unv = [add_sent(f"Bu {unv_acc} inceledik."), add_sent(f"Bu {unv_gen} etkisi büyük.")]
        f_voi = [add_sent(f"Bu {voi_acc} inceledik."), add_sent(f"Bu {voi_gen} etkisi büyük.")]
        items.append({
            "cat": "voicing",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "candidates": {
                "unvoiced": _cand_entry([unv_acc, unv_gen], f_unv, {w}),
                "voiced": _cand_entry([voi_acc, voi_gen], f_voi, {w, vs}),
            },
        })
        cat_counts["voicing"] += 1

    # --- Category 2: Inverse Harmony ---
    for w, pl_b, pl_f, loc_b, loc_f in prelim_ih:
        in_scope = (
            w.endswith("l")
            or vocab.get(w, 0) >= 20
            or vocab.get(pl_f, 0) >= 3
            or _accepted(pl_f)
            or w in tdk_hints
        )
        if not in_scope:
            continue
        f_back = [add_sent(f"Bu {pl_b} çok dikkat çekti."), add_sent(f"Bu {loc_b} önemli bir detay var.")]
        f_front = [add_sent(f"Bu {pl_f} çok dikkat çekti."), add_sent(f"Bu {loc_f} önemli bir detay var.")]
        items.append({
            "cat": "inverse_harmony",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "candidates": {
                "back": _cand_entry([pl_b, loc_b], f_back, {w}),
                "front": _cand_entry([pl_f, loc_f], f_front, {w}),
            },
        })
        cat_counts["inverse_harmony"] += 1

    # --- Category 3: Vowel Drop ---
    for w, lv, vs, drop_base, drop_v in prelim_vd:
        front_ov = (lv in BACK_VOWELS) and _detect_front_for_back(w)
        hv = high_vowel(lv, front_override=front_ov)
        lw = low_vowel(lv, front_override=front_ov)
        ku_acc, ku_dat = w + hv, w + lw
        kv_acc, kv_dat = vs + hv, vs + lw
        du_acc, du_dat = drop_base + hv, drop_base + lw
        dv_acc, dv_dat = drop_v + hv, drop_v + lw
        has_kv = vs != w
        has_dv = drop_v != drop_base

        in_scope = (
            vocab.get(w, 0) >= 5
            or _accepted(du_acc)
            or _accepted(du_dat)
            or (has_dv and (_accepted(dv_acc) or _accepted(dv_dat)))
            or w in tdk_hints
            or max(vocab.get(du_acc, 0), vocab.get(du_dat, 0), vocab.get(dv_acc, 0), vocab.get(dv_dat, 0)) >= 5
        )
        if not in_scope:
            continue

        cands = {
            "kept_unvoiced": _cand_entry(
                [ku_acc, ku_dat],
                [add_sent(f"Onun {ku_acc} herkesi etkiledi."), add_sent(f"Bu {ku_dat} dikkat etmek gerekir.")],
                {w},
            ),
            "drop_unvoiced": _cand_entry(
                [du_acc, du_dat],
                [add_sent(f"Onun {du_acc} herkesi etkiledi."), add_sent(f"Bu {du_dat} dikkat etmek gerekir.")],
                {w, drop_base},
            ),
        }
        if has_kv:
            cands["kept_voiced"] = _cand_entry(
                [kv_acc, kv_dat],
                [add_sent(f"Onun {kv_acc} herkesi etkiledi."), add_sent(f"Bu {kv_dat} dikkat etmek gerekir.")],
                {w, vs},
            )
        if has_dv:
            cands["drop_voiced"] = _cand_entry(
                [dv_acc, dv_dat],
                [add_sent(f"Onun {dv_acc} herkesi etkiledi."), add_sent(f"Bu {dv_dat} dikkat etmek gerekir.")],
                {w, drop_v},
            )
        items.append({
            "cat": "vowel_drop",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "candidates": cands,
        })
        cat_counts["vowel_drop"] += 1

    # --- Category 4: Consonant Doubling ---
    for w, lv in prelim_dbl:
        front_ov = (lv in BACK_VOWELS) and _detect_front_for_back(w)
        hv = high_vowel(lv, front_override=front_ov)
        lw = low_vowel(lv, front_override=front_ov)
        c = w[-1]
        vs = voice_stem(w)
        dbl_u = w + c
        has_sv = vs != w
        has_dv = c in "pçtk"
        vc = {"p": "b", "ç": "c", "t": "d", "k": "g"}.get(c, "")
        dbl_v = (w[:-1] + vc + vc) if has_dv else dbl_u

        su_gen, su_p3dat = w + hv + "n", w + hv + "n" + lw
        sv_gen, sv_p3dat = vs + hv + "n", vs + hv + "n" + lw
        du_gen, du_p3dat = dbl_u + hv + "n", dbl_u + hv + "n" + lw
        dv_gen, dv_p3dat = dbl_v + hv + "n", dbl_v + hv + "n" + lw

        in_scope = (
            vocab.get(w, 0) >= 5
            or _accepted(du_gen)
            or _accepted(du_p3dat)
            or (has_dv and (_accepted(dv_gen) or _accepted(dv_p3dat)))
            or w in tdk_hints
            or max(vocab.get(du_gen, 0), vocab.get(du_p3dat, 0), vocab.get(dv_gen, 0), vocab.get(dv_p3dat, 0)) >= 5
        )
        if not in_scope:
            continue

        cands = {
            "single_unvoiced": _cand_entry(
                [su_gen, su_p3dat],
                [add_sent(f"Bu {su_gen} etkisi büyük."), add_sent(f"Bu {su_p3dat} dikkat etmek gerekir.")],
                {w},
            ),
            "double_unvoiced": _cand_entry(
                [du_gen, du_p3dat],
                [add_sent(f"Bu {du_gen} etkisi büyük."), add_sent(f"Bu {du_p3dat} dikkat etmek gerekir.")],
                {w, dbl_u},
            ),
        }
        if has_sv:
            cands["single_voiced"] = _cand_entry(
                [sv_gen, sv_p3dat],
                [add_sent(f"Bu {sv_gen} etkisi büyük."), add_sent(f"Bu {sv_p3dat} dikkat etmek gerekir.")],
                {w, vs},
            )
        if has_dv:
            cands["double_voiced"] = _cand_entry(
                [dv_gen, dv_p3dat],
                [add_sent(f"Bu {dv_gen} etkisi büyük."), add_sent(f"Bu {dv_p3dat} dikkat etmek gerekir.")],
                {w, dbl_v},
            )
        items.append({
            "cat": "doubling",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "candidates": cands,
        })
        cat_counts["doubling"] += 1

    print("[4/4] Writing raw_data/step9_morph_queue.json...")
    payload = {
        "meta": {
            "total_authority_lemmas": len(lemmas),
            "non_verb_lemmas": len(non_verbs),
            "category_stem_counts": cat_counts,
            "total_items": len(items),
            "unique_sentences": len(unique_sentences),
        },
        "unique_sentences": unique_sentences,
        "items": items,
    }
    out_path = ROOT_DIR / "raw_data" / "step9_morph_queue.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    # Check how many unique sentences are already cached
    scores_path = ROOT_DIR / "raw_data" / "step9_bilge_scores.json"
    uncached = len(unique_sentences)
    if scores_path.exists():
        cached = json.loads(scores_path.read_text(encoding="utf-8")).get("sentence_scores", {})
        uncached = sum(1 for s in unique_sentences if s not in cached)

    print(f"Done in {time.time()-t0:.1f}s!")
    print(json.dumps(payload["meta"] | {"uncached_sentences": uncached}, indent=2))


if __name__ == "__main__":
    main()
