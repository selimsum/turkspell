"""
tools/prepare_step13_queues.py
==============================
Step 13 Phase 13A:
Builds zero-leakage CompoundP3sg (-sI possessive compound) audit queues across
Turkspell's dictionaries and lexicons, plus minimal-pair sentences for
BILGEM-AI/Bilge-9B-base and structured candidate payloads for Qwen4-35B.

Strictly zero benchmark leakage: reads ONLY tr.dic, lexicons/*, and
raw_data/fineweb2_full_vocab_freq.json.gz (never turkspell-benchmarks or trwiki).

Outputs:
  raw_data/step13_queue.json
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
from build_common import tr_lower
from utf8_flag_mapping import LONG_TO_UTF8, UTF8_TO_LONG

C_CHARS = {LONG_TO_UTF8[f] for f in ("C1", "C2", "C3", "C4")}
DEVOICE_MAP = {"b": "p", "c": "ç", "d": "t", "ğ": "k"}
VOICE_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}

# Compound tails where final -lı/-cı actually belongs to a noun root (e.g. anaokulu, amberağacı, başucu)
LI_COMPOUND_TAILS = ("yolu", "okulu", "gülü", "teli", "eli", "dili", "kolu", "kulu")
CI_COMPOUND_TAILS = (
    "ağacı", "saçı", "ucu", "ilacı", "gücü", "kırlangıcı", "bacı", "tacı", "burcu", "harcı",
    "gümeci",
)


def is_productive_deriv_to_skip(w: str, dic_map: dict[str, str]) -> bool:
    """Return True for unambiguous productive non-compound -lı/-cı/-msı/-ıcı/-ntı stems."""
    if w.endswith(("msı", "msi", "msu", "msü", "ımsı", "imsi", "umsu", "ümsü")):
        return True
    if w.endswith(("ntı", "nti", "ntu", "ntü")):
        return True
    if w.endswith(("ıcı", "ici", "ucu", "ücü")) and not w.endswith(CI_COMPOUND_TAILS):
        return True
    if w.endswith(("lı", "li", "lu", "lü")):
        if w.endswith(LI_COMPOUND_TAILS):
            return False
        s = w[:-2]
        if s in dic_map:
            return True
        if len(s) >= 2 and s[-1] in DEVOICE_MAP and (s[:-1] + DEVOICE_MAP[s[-1]]) in dic_map:
            return True
    if w.endswith(("cı", "ci", "cu", "cü", "çı", "çi", "çu", "çü")):
        if w.endswith(CI_COMPOUND_TAILS):
            return False
        s = w[:-2]
        if s in dic_map:
            return True
        if len(s) >= 2 and s[-1] in DEVOICE_MAP and (s[:-1] + DEVOICE_MAP[s[-1]]) in dic_map:
            return True
        if len(s) >= 2 and s[-1] in VOICE_MAP and (s[:-1] + VOICE_MAP[s[-1]]) in dic_map:
            return True
    return False


def has_standalone_base(w: str, dic_map: dict[str, str]) -> bool:
    """True if stripping final vowel (and -s- or voicing) yields an existing dictionary headword."""
    if w[:-1] in dic_map:
        return True
    if len(w) >= 3 and w[-2] == "s" and w[:-2] in dic_map:
        return True
    if len(w) >= 3 and w[-2] in DEVOICE_MAP and (w[:-2] + DEVOICE_MAP[w[-2]]) in dic_map:
        return True
    return False


def build_forms(w: str) -> dict[str, str | None]:
    """Generate CompoundP3sg (C) vs regular vowel-stem (B) inflection forms + plural variants."""
    v = w[-1]
    is_back = v in ("ı", "u")
    pl_end = "ları" if is_back else "leri"
    b_pl_end = "lar" if is_back else "ler"
    loc = "a" if is_back else "e"

    # Base C plural form (following current C1..C4 affix rules)
    pl_c_keep = w[:-1] + pl_end
    pl_c_dev = None
    if len(w) >= 3 and w[-2] == "s":
        pl_c = w[:-2] + pl_end
    elif len(w) >= 3 and w[-2] in DEVOICE_MAP:
        pl_c_dev = w[:-2] + DEVOICE_MAP[w[-2]] + pl_end
        # Special keep cases in C1: adı, [ybd]ağı
        if w.endswith("adı") or (len(w) >= 4 and w[-4:] in ("yağı", "bağı", "dağı")):
            pl_c = pl_c_keep
        else:
            pl_c = pl_c_dev
    else:
        pl_c = pl_c_keep

    sg_c_loc = f"{w}nd{loc}"
    sg_c_abl = f"{w}nd{loc}n"
    sg_c_acc = f"{w}n{v}"
    sg_c_dat = f"{w}n{loc}"

    pl_b = f"{w}{b_pl_end}"
    sg_b_loc = f"{w}d{loc}"
    sg_b_abl = f"{w}d{loc}n"
    sg_b_acc = f"{w}y{v}"
    sg_b_dat = f"{w}y{loc}"
    sg_b_p3 = f"{w}s{v}"
    sg_b_p3_acc = f"{w}s{v}n{v}"

    return {
        "pl_c": pl_c,
        "pl_c_keep": pl_c_keep if pl_c_dev is not None else None,
        "pl_c_dev": pl_c_dev,
        "pl_b": pl_b,
        "sg_c_loc": sg_c_loc,
        "sg_c_abl": sg_c_abl,
        "sg_c_acc": sg_c_acc,
        "sg_c_dat": sg_c_dat,
        "sg_b_loc": sg_b_loc,
        "sg_b_abl": sg_b_abl,
        "sg_b_acc": sg_b_acc,
        "sg_b_dat": sg_b_dat,
        "sg_b_p3": sg_b_p3,
        "sg_b_p3_acc": sg_b_p3_acc,
    }


def make_sentences(w: str, forms: dict[str, str | None]) -> dict[str, str | None]:
    s_pl_c_keep = None
    s_pl_c_dev = None
    if forms["pl_c_dev"] is not None:
        s_pl_c_dev = f"Çeşitli {forms['pl_c_dev']} dikkat çekti."
        s_pl_c_keep = f"Çeşitli {forms['pl_c_keep']} dikkat çekti."
    return {
        "pl_c": f"Çeşitli {forms['pl_c']} dikkat çekti.",
        "pl_b": f"Çeşitli {forms['pl_b']} dikkat çekti.",
        "loc_c": f"İlgili {forms['sg_c_loc']} değişiklik yapıldı.",
        "loc_b": f"İlgili {forms['sg_b_loc']} değişiklik yapıldı.",
        "p3_c": f"Söz konusu {forms['sg_c_acc']} kimse görmedi.",
        "p3_b": f"Söz konusu {forms['sg_b_p3_acc']} kimse görmedi.",
        "pl_c_dev": s_pl_c_dev,
        "pl_c_keep": s_pl_c_keep,
    }


def main():
    print("[*] Loading Turkspell dictionaries, lexicons, and FineWeb-2 frequencies...")
    dic_lines = (ROOT / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
    dic_map: dict[str, str] = {}
    for ln in dic_lines:
        w, fl = (ln.split("/", 1) + [""])[:2]
        if "X" not in fl:
            dic_map[w] = dic_map.get(w, "") + fl

    tdk_dic = {
        ln.split("/")[0]
        for ln in (ROOT / "dist" / "turkspell-tdk" / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
        if ln.strip()
    }
    dd_dic = {
        ln.split("/")[0]
        for ln in (ROOT / "dist" / "turkspell-dd" / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
        if ln.strip()
    }

    with open(ROOT / "lexicons" / "authority_pos_completed.json", encoding="utf-8") as f:
        auth_map = {tr_lower(x["lemma"]): x for x in json.load(f) if x.get("lemma")}
    with open(ROOT / "lexicons" / "zemberek_lexicon.json", encoding="utf-8") as f:
        zem_map = {tr_lower(x["lemma"]): x for x in json.load(f) if x.get("lemma")}
    with open(ROOT / "lexicons" / "bilim_sanat_lexicon.json", encoding="utf-8") as f:
        bs_map = {tr_lower(x["lemma"]): x for x in json.load(f) if x.get("lemma")}
    with open(ROOT / "lexicons" / "modern_turkish_lexicon.json", encoding="utf-8") as f:
        mod_map = {tr_lower(x["lemma"]): x for x in json.load(f) if x.get("lemma")}

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)["vocab_ge5"]

    items = []
    unique_sentences: dict[str, int] = {}

    def _add_sent(s: str | None) -> int | None:
        if not s:
            return None
        if s not in unique_sentences:
            unique_sentences[s] = len(unique_sentences)
        return unique_sentences[s]

    def _provenance(w: str) -> dict:
        sources = []
        pos = None
        if w in auth_map:
            sources.append("auth")
            pos = auth_map[w].get("pos")
        if w in zem_map:
            sources.append("zem")
            pos = pos or zem_map[w].get("pos")
        if w in bs_map:
            sources.append("bs")
            pos = pos or bs_map[w].get("pos")
        if w in mod_map:
            sources.append("mod")
            pos = pos or mod_map[w].get("pos")
        return {
            "in_tdk_prof": w in tdk_dic,
            "in_dd_prof": w in dd_dic,
            "sources": sources,
            "pos": pos or "Noun",
        }

    # Queue 1: Existing C1..C4 entries (both valid vowel-final and non-ıiuü bugs)
    existing_items = []
    non_vowel_bugs = []
    for w, fl in sorted(dic_map.items()):
        if not any(c in C_CHARS for c in fl):
            continue
        c_flags = sorted(UTF8_TO_LONG[c] for c in fl if c in C_CHARS)
        prov = _provenance(tr_lower(w))
        if not w.isalpha() or not w.islower() or len(w) < 4 or w[-1] not in "ıiuü":
            non_vowel_bugs.append({"word": w, "c_flags": c_flags, **prov})
            continue
        forms = build_forms(w)
        sents = make_sentences(w, forms)
        sent_ids = {k: _add_sent(v) for k, v in sents.items()}
        c_freq = sum(fw.get(forms[k], 0) for k in ("pl_c", "sg_c_loc", "sg_c_abl", "sg_c_acc", "sg_c_dat"))
        b_freq = sum(fw.get(forms[k], 0) for k in ("pl_b", "sg_b_loc", "sg_b_abl", "sg_b_acc", "sg_b_dat", "sg_b_p3"))
        existing_items.append({
            "word": w,
            "queue": "existing_c",
            "c_flags": c_flags,
            "has_base_root": has_standalone_base(w, dic_map),
            "fw_base": fw.get(w, 0),
            "fw_c": c_freq,
            "fw_b": b_freq,
            "fw_pl_c": fw.get(forms["pl_c"], 0),
            "fw_pl_b": fw.get(forms["pl_b"], 0),
            "forms": forms,
            "sent_ids": sent_ids,
            **prov,
        })

    # Queue 2: Non-C1..C4 lowercase alpha stems len >= 5 ending in ı/i/u/ü
    candidate_items = []
    for w, fl in sorted(dic_map.items()):
        if any(c in C_CHARS for c in fl):
            continue
        if not w.isalpha() or not w.islower() or len(w) < 5 or w[-1] not in "ıiuü":
            continue
        if is_productive_deriv_to_skip(w, dic_map):
            continue
        prov = _provenance(w)
        forms = build_forms(w)
        sents = make_sentences(w, forms)
        sent_ids = {k: _add_sent(v) for k, v in sents.items()}
        c_freq = sum(fw.get(forms[k], 0) for k in ("pl_c", "sg_c_loc", "sg_c_abl", "sg_c_acc", "sg_c_dat"))
        b_freq = sum(fw.get(forms[k], 0) for k in ("pl_b", "sg_b_loc", "sg_b_abl", "sg_b_acc", "sg_b_dat", "sg_b_p3"))
        candidate_items.append({
            "word": w,
            "queue": "add_candidate",
            "c_flags": [],
            "has_base_root": has_standalone_base(w, dic_map),
            "fw_base": fw.get(w, 0),
            "fw_c": c_freq,
            "fw_b": b_freq,
            "fw_pl_c": fw.get(forms["pl_c"], 0),
            "fw_pl_b": fw.get(forms["pl_b"], 0),
            "forms": forms,
            "sent_ids": sent_ids,
            **prov,
        })

    items = existing_items + candidate_items
    sent_list = [""] * len(unique_sentences)
    for s, idx in unique_sentences.items():
        sent_list[idx] = s

    out = {
        "stats": {
            "existing_c_alpha": len(existing_items),
            "non_vowel_bugs": len(non_vowel_bugs),
            "add_candidates": len(candidate_items),
            "total_qwen4_items": len(items),
            "unique_bilge_sentences": len(sent_list),
            "no_base_add_candidates": sum(1 for x in candidate_items if not x["has_base_root"]),
            "has_base_add_candidates": sum(1 for x in candidate_items if x["has_base_root"]),
        },
        "non_vowel_bugs": non_vowel_bugs,
        "items": items,
        "sentences": sent_list,
    }
    out_path = ROOT / "raw_data" / "step13_queue.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Wrote {out_path} ({out_path.stat().st_size / 1e6:.2f} MB)")
    print("Stats:", json.dumps(out["stats"], ensure_ascii=False, indent=2))
    print("Non-vowel C1..C4 bugs:", [x["word"] for x in non_vowel_bugs])


if __name__ == "__main__":
    main()
