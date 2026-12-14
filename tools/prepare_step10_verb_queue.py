#!/usr/bin/env python3
"""Step 10 Phase 10A: Prepare Complete Verb Morphology Audit Queue across TDK|DD Core.

Audits all ~11,481 lowercase single-word TDK ∪ Dil Derneği `-mak`/`-mek` lemmas across 4 categories:
  1. aorist              (-ar/-er vs -ır/-ir/-ur/-ür on all consonant-ending roots)
  2. verb_voicing        (-t -> -d vs -t before vowel suffixes on all -tmak/-tmek roots)
  3. non_verb_mak        (suspect pure nouns ending in -mak/-mek conjugated as verbs)
  4. verb_passive_raising (passive -l vs -n on vowel/-l roots; progressive -yor raising on -a/-e roots)

Uses allomorph-aware Hunspell `-m` stem matching and 2 diagnostic sentence frames per form.

Usage:
  python tools/prepare_step10_verb_queue.py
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

HIGH_MAP = {
    "a": "ı", "ı": "ı", "â": "ı",
    "o": "u", "u": "u", "û": "u",
    "e": "i", "i": "i", "î": "i",
    "ö": "ü", "ü": "ü",
}


def last_vowel(w: str) -> str | None:
    for ch in reversed(w):
        if ch in VOWELS:
            return ch
    return None


def high_v(v: str) -> str:
    return HIGH_MAP[v]


def low_v(back: bool) -> str:
    return "a" if back else "e"


def parse_tdk_verb_hints() -> dict[str, list[str]]:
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
        if ml != m or not ml.isalpha() or not ml.endswith(("mak", "mek")):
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
    print("[1/4] Loading TDK|DD -mak/-mek lemmas, Zemberek/TDK labels & FineWeb-2 vocab...")

    tdk_verbs: set[str] = set()
    dd_verbs: set[str] = set()
    all_raw_lemmas: set[str] = set()
    for fname, target in [("tdk_words.txt", tdk_verbs), ("dil_dernegi_words.txt", dd_verbs)]:
        with open(ROOT_DIR / "raw_data" / fname, "r", encoding="utf-8") as f:
            for ln in f:
                w = ln.strip()
                if not w:
                    continue
                all_raw_lemmas.add(tr_lower(w))
                if any(ch in w for ch in " -/'"):
                    continue
                wl = tr_lower(w)
                if wl == w and wl.isalpha() and len(wl) >= 5 and wl.endswith(("mak", "mek")):
                    target.add(wl)

    all_mak = sorted(tdk_verbs | dd_verbs)
    tdk_hints = parse_tdk_verb_hints()

    with open(ROOT_DIR / "lexicons" / "zemberek_lexicon.json", "r", encoding="utf-8") as f:
        z_data = json.load(f)
    z_by_lemma: dict[str, list[tuple[str, list[str]]]] = {}
    for it in z_data:
        if it.get("lemma"):
            z_by_lemma.setdefault(tr_lower(it["lemma"]), []).append(
                (it.get("pos", ""), it.get("attributes", []))
            )

    with open(ROOT_DIR / "lexicons" / "authority_pos_completed.json", "r", encoding="utf-8") as f:
        comp_list = json.load(f)
    comp_map = {
        tr_lower(it["lemma"]): it
        for it in comp_list
        if isinstance(it, dict) and it.get("lemma")
    }

    with gzip.open(ROOT_DIR / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        vocab = json.load(f).get("vocab_ge5", {})

    print(f"  Total -mak/-mek lemmas: {len(all_mak):,} (TDK hints: {len(tdk_hints):,})")
    print("[2/4] Probing candidate verb & nominal surface forms via parallel hunspell -d tr -m...")

    probe_words: set[str] = set()
    pre_aorist = []
    pre_voicing = []
    pre_nonverb = []
    pre_passive = []
    pre_raising = []

    for w in all_mak:
        r = w[:-3]
        if not r:
            continue
        is_back = w.endswith("mak")
        lw = low_v(is_back)
        lv = last_vowel(r)
        if not lv:
            continue
        hv = high_v(lv)
        z_entries = z_by_lemma.get(w, [])
        z_poses = {p for p, _ in z_entries}
        z_attrs: set[str] = set()
        for p, a in z_entries:
            if p == "Verb":
                z_attrs.update(a)
        c_pos = comp_map.get(w, {}).get("pos")
        past_c = "t" if r[-1] in FSTKCSHP else "d"
        past3 = r + past_c + hv
        past1 = past3 + "m"

        # 1. Aorist (all consonant-ending stems; include both unvoiced and voiced forms for -t stems)
        if r[-1] not in VOWELS:
            aor_u_a = r + lw + "r"
            aor_u_i = r + hv + "r"
            probe_words.update([aor_u_a, aor_u_i])
            if r[-1] == "t":
                vr = r[:-1] + "d"
                aor_v_a = vr + lw + "r"
                aor_v_i = vr + hv + "r"
                probe_words.update([aor_v_a, aor_v_i])
            else:
                vr = r
                aor_v_a, aor_v_i = aor_u_a, aor_u_i
            pre_aorist.append((w, r, vr, lv, is_back, aor_u_a, aor_u_i, aor_v_a, aor_v_i))

        # 2. Verb voicing (all -t stems)
        if r[-1] == "t":
            vr = r[:-1] + "d"
            unv_yor = r + hv + "yor"
            voi_yor = vr + hv + "yor"
            unv_fut = r + lw + "c" + lw + "k"
            voi_fut = vr + lw + "c" + lw + "k"
            probe_words.update([unv_yor, voi_yor, unv_fut, voi_fut])
            pre_voicing.append((w, r, vr, unv_yor, voi_yor, unv_fut, voi_fut))

        # 3. Non-verb -mak/-mek check
        nom_acc = w[:-1] + ("ğı" if is_back else "ği")
        nom_dat = w[:-1] + ("ğa" if is_back else "ğe")
        if r[-1] in VOWELS:
            prev_v = next((c for c in reversed(r[:-1]) if c in VOWELS), "a" if is_back else "e")
            hv_y = high_v(prev_v)
            yor3 = (r[0] + "iyor") if w in ("demek", "yemek") else (r[:-1] + hv_y + "yor" if r[-1] in "ae" else r + "yor")
        else:
            vr_y = (r[:-1] + "d") if r[-1] == "t" else r
            yor3 = vr_y + hv + "yor"
        probe_words.update([past3, past1, yor3, nom_acc, nom_dat])
        z_nonv = bool(z_entries and "Verb" not in z_poses)
        c_nonv = bool(c_pos and c_pos != "Verb")
        tdk_nom = any(tok in ("ğı", "ği", "kı", "ki") for tok in tdk_hints.get(w, []))
        if z_nonv or c_nonv or tdk_nom or vocab.get(nom_acc, 0) >= 1 or vocab.get(nom_dat, 0) >= 1:
            pre_nonverb.append((w, r, past3, past1, yor3, nom_acc, nom_dat, z_nonv, c_nonv, tdk_nom))

        # 4a. Passive -l vs -n (vowel-ending or -l-ending stems)
        if r[-1] in VOWELS:
            pas_n_aor = r + "n" + hv + "r"
            pas_l_aor = r + "l" + hv + "r"
            pas_n_pst = r + "nd" + hv
            pas_l_pst = r + "ld" + hv
            probe_words.update([pas_n_aor, pas_l_aor, pas_n_pst, pas_l_pst])
            pre_passive.append((w, r, pas_n_aor, pas_l_aor, pas_n_pst, pas_l_pst, "vowel"))
        elif r[-1] == "l":
            pas_n_aor = r + hv + "n" + hv + "r"
            pas_l_aor = r + hv + "l" + hv + "r"
            pas_n_pst = r + hv + "nd" + hv
            pas_l_pst = r + hv + "ld" + hv
            probe_words.update([pas_n_aor, pas_l_aor, pas_n_pst, pas_l_pst])
            pre_passive.append((w, r, pas_n_aor, pas_l_aor, pas_n_pst, pas_l_pst, "l_stem"))

        # 4b. Progressive -yor raising (-a / -e stems)
        if r[-1] in "ae":
            prev_v = next((c for c in reversed(r[:-1]) if c in VOWELS), "a" if is_back else "e")
            hv_y = high_v(prev_v)
            raised_yor = (r[0] + "iyor") if w in ("demek", "yemek") else (r[:-1] + hv_y + "yor")
            unraised_yor = r + "yor"
            raised_yor1 = raised_yor + "um"
            unraised_yor1 = unraised_yor + "um"
            probe_words.update([raised_yor, unraised_yor, raised_yor1, unraised_yor1])
            pre_raising.append((w, r, raised_yor, unraised_yor, raised_yor1, unraised_yor1))

    m_map = run_hunspell_m_parallel(sorted(probe_words), workers=8)

    def _accepted(form: str) -> bool:
        return bool(m_map.get(form))

    def _from_any_stem(form: str, valid_stems: set[str]) -> bool:
        return any(st in valid_stems for st in m_map.get(form, ()))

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

    def src_tag(w: str) -> str:
        if w in tdk_verbs and w in dd_verbs:
            return "TDK+DD"
        return "TDK" if w in tdk_verbs else "DD"

    def z_label(w: str) -> dict:
        zes = z_by_lemma.get(w, [])
        v_attrs = sorted({a for p, ats in zes if p == "Verb" for a in ats})
        poses = sorted({p for p, _ in zes})
        return {"poses": poses, "verb_attrs": v_attrs, "comp_pos": comp_map.get(w, {}).get("pos")}

    print("[3/4] Building minimal-pair diagnostic sentences across all 4 categories...")
    items: list[dict] = []
    unique_sentences: list[str] = []
    sent_seen: set[str] = set()

    def add_sent(s: str) -> str:
        if s not in sent_seen:
            sent_seen.add(s)
            unique_sentences.append(s)
        return s

    cat_counts = {
        "aorist": 0,
        "verb_voicing": 0,
        "non_verb_mak": 0,
        "passive_ln": 0,
        "prog_raising": 0,
    }

    # --- Cat 1: Aorist (-ar/-er vs -ır/-ir/-ur/-ür) ---
    for w, r, vr, lv, is_back, ua, ui, va, vi in pre_aorist:
        zinfo = z_label(w)
        # Skip known pure nouns only if they have NO Verb POS in Zemberek & NO Hunspell verb acceptance
        past_c = "t" if r[-1] in FSTKCSHP else "d"
        is_t_voiced = False
        if r[-1] == "t":
            tdk_v_hint = any("d" in tok for tok in tdk_hints.get(w, []))
            self_v = _from_any_stem(va, {w, r, vr}) or _from_any_stem(vi, {w, r, vr})
            if "Voicing" in zinfo["verb_attrs"] or tdk_v_hint or (self_v and not (_from_any_stem(ua, {w, r}) or _from_any_stem(ui, {w, r}))):
                is_t_voiced = True
        use_r = vr if is_t_voiced else r
        cand_a = va if is_t_voiced else ua
        cand_i = vi if is_t_voiced else ui
        if cand_a == cand_i:
            continue
        valid_stems = {w, r, use_r}
        f_a = [add_sent(f"Bazen böyle {cand_a}."), add_sent(f"Zamanla bu şekilde {cand_a}.")]
        f_i = [add_sent(f"Bazen böyle {cand_i}."), add_sent(f"Zamanla bu şekilde {cand_i}.")]
        items.append({
            "cat": "aorist",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "z_info": zinfo,
            "used_voiced_root": is_t_voiced,
            "candidates": {
                "aorist_a": _cand_entry([cand_a, cand_a], f_a, valid_stems),
                "aorist_i": _cand_entry([cand_i, cand_i], f_i, valid_stems),
            },
        })
        cat_counts["aorist"] += 1

    # --- Cat 2: Verb Voicing (-t vs -d in -ıyor/-ecek) ---
    for w, r, vr, uy, vy, uf, vf in pre_voicing:
        f_unv = [add_sent(f"Şu anda hızla {uy}."), add_sent(f"Yakında bu şekilde {uf}.")]
        f_voi = [add_sent(f"Şu anda hızla {vy}."), add_sent(f"Yakında bu şekilde {vf}.")]
        items.append({
            "cat": "verb_voicing",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "z_info": z_label(w),
            "candidates": {
                "unvoiced": _cand_entry([uy, uf], f_unv, {w, r}),
                "voiced": _cand_entry([vy, vf], f_voi, {w, r, vr}),
            },
        })
        cat_counts["verb_voicing"] += 1

    # --- Cat 3: Non-verb -mak/-mek nouns conjugated as Verbs ---
    for w, r, past3, past1, yor3, nom_acc, nom_dat, z_nonv, c_nonv, tdk_nom in pre_nonverb:
        if not (_from_any_stem(past3, {w, r}) or _from_any_stem(past1, {w, r}) or _from_any_stem(yor3, {w, r})):
            continue
        f_nom = [add_sent(f"Bunun {nom_acc} görünüyor."), add_sent(f"O {nom_dat} yakından baktı.")]
        f_vrb = [add_sent(f"Bunu dikkatle {past3}."), add_sent(f"O şimdi bunu {yor3}.")]
        items.append({
            "cat": "non_verb_mak",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "z_info": z_label(w),
            "signals": {"z_nonv": z_nonv, "c_nonv": c_nonv, "tdk_nom": tdk_nom},
            "candidates": {
                "nominal": _cand_entry([nom_acc, nom_dat], f_nom, {w, w[:-1] + "ğ"}),
                "verbal": _cand_entry([past3, yor3], f_vrb, {w, r, (r[:-1] + "d") if r[-1] == "t" else r}),
            },
        })
        cat_counts["non_verb_mak"] += 1

    # --- Cat 4a: Passive -l vs -n (queue discrepancies, suspect leaks, or high-freq controls >= 100) ---
    for w, r, pn_a, pl_a, pn_p, pl_p, stem_kind in pre_passive:
        n_ok = _from_any_stem(pn_a, {w, r}) or _from_any_stem(pn_p, {w, r})
        l_leak = _from_any_stem(pl_a, {w, r}) or _from_any_stem(pl_p, {w, r})
        # Exclude true non-verb nouns from passive checks if they lack verb conjugation completely
        has_verb_base = n_ok or l_leak or vocab.get(w, 0) >= 100
        if not has_verb_base:
            continue
        # Audit all Hunspell discrepancies / leaks + high-frequency (FW2 >= 100) vowel/-l verbs
        if not ((not n_ok) or l_leak or vocab.get(w, 0) >= 100):
            continue
        f_n = [add_sent(f"Genellikle bu {pn_a}."), add_sent(f"Dün hemen bu {pn_p}.")]
        f_l = [add_sent(f"Genellikle bu {pl_a}."), add_sent(f"Dün hemen bu {pl_p}.")]
        items.append({
            "cat": "passive_ln",
            "lemma": w,
            "source": src_tag(w),
            "stem_kind": stem_kind,
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "z_info": z_label(w),
            "candidates": {
                "passive_n": _cand_entry([pn_a, pn_p], f_n, {w, r}),
                "passive_l": _cand_entry([pl_a, pl_p], f_l, {w, r}),
            },
        })
        cat_counts["passive_ln"] += 1

    # --- Cat 4b: Progressive -yor Raising (-a/-e roots) ---
    for w, r, ry, uy, ry1, uy1 in pre_raising:
        r_ok = _accepted(ry) or _accepted(ry1)
        u_leak = _accepted(uy) or _accepted(uy1)
        if not ((not r_ok) or u_leak or vocab.get(w, 0) >= 50):
            continue
        f_r = [add_sent(f"Şimdi bunu {ry}."), add_sent(f"Ben de bunu {ry1}.")]
        f_u = [add_sent(f"Şimdi bunu {uy}."), add_sent(f"Ben de bunu {uy1}.")]
        valid_r = {w, r, r[0] + "i"} if w in ("demek", "yemek") else {w, r, r[:-1] + ry[-4]}
        items.append({
            "cat": "prog_raising",
            "lemma": w,
            "source": src_tag(w),
            "fw2_lemma": vocab.get(w, 0),
            "tdk_e": tdk_hints.get(w, []),
            "z_info": z_label(w),
            "candidates": {
                "raised": _cand_entry([ry, ry1], f_r, valid_r),
                "unraised": _cand_entry([uy, uy1], f_u, {w, r}),
            },
        })
        cat_counts["prog_raising"] += 1

    print("[4/4] Writing raw_data/step10_verb_queue.json...")
    payload = {
        "meta": {
            "total_mak_mek_lemmas": len(all_mak),
            "category_stem_counts": cat_counts,
            "total_items": len(items),
            "unique_sentences": len(unique_sentences),
        },
        "unique_sentences": unique_sentences,
        "items": items,
    }
    out_path = ROOT_DIR / "raw_data" / "step10_verb_queue.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    print(f"Done in {time.time()-t0:.1f}s!")
    print(json.dumps(payload["meta"], indent=2))


if __name__ == "__main__":
    main()
