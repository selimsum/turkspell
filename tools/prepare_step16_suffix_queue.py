"""
tools/prepare_step16_suffix_queue.py
====================================
Step 16 Phase 16A — Step 1 (Zero Benchmark Leakage):
Dual-track FineWeb-2 morphotactic gap miner reading ONLY
`dist/turkspell-universal/tr.{dic,aff}` and `raw_data/fineweb2_full_vocab_freq.json.gz`.

  - Track A: Structured Turkish suffix-chain paradigm families across ALL
             verbs and nouns in FineWeb-2 (`vocab_ge5`), plus 3 negative
             controls (`ctrl_arakten`, `ctrl_maga`, `ctrl_ilabilinir`).
  - Track B: Open-discovery clean residual harmonic suffix miner with strict
             1-/2-char diacritic typo removal, joined-clitic removal, and
             proper/spam/colloquial tail filtering.

Builds both the Qwen4-35B adjudication queue and the Bilge-9B-base minimal-pair
log-probability sentence queue.

Saves raw_data/step16_suffix_queue.json.
"""
from __future__ import annotations

import gzip
import itertools
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
from build_common import find_hunspell

TR_ALPHA = set("abcçdefgğhıijklmnoöprsştuüvyzâîû")
V_BACK = set("aıouâû")
V_FRONT = set("eiöüî")
DIAC_RESTORE = {"c": "ç", "g": "ğ", "i": "ı", "o": "ö", "s": "ş", "u": "ü"}

BAD_TAILS = (
    "oğlu", "oglu", "köy", "koy", "tepe", "spor", "han", "kaya", "taş", "tas",
    "dere", "park", "bahis", "casino", "haber", "hane", "zade", "bet", "tv",
    "ıcam", "icem", "acam", "ecem", "ıcak", "icek", "ıyo", "iyo", "miyo", "mıyo",
    "yoz", "yom", "yon", "başı", "basi", "altı", "alti", "türk", "turk", "name",
    "matik", "abet", "leride", "larıda", "side", "de", "da", "te", "ta",
)


def _tr_title(s: str) -> str:
    if not s:
        return s
    c = s[0]
    u = "İ" if c == "i" else ("I" if c == "ı" else c.upper())
    return u + s[1:]


def _last_v_class(s: str) -> str:
    for ch in reversed(s):
        if ch in V_BACK:
            return "B"
        if ch in V_FRONT:
            return "F"
    return ""


def _suf_harmonic(stem: str, suf: str) -> bool:
    lv = _last_v_class(stem)
    if not lv:
        return False
    fv = ""
    for ch in suf:
        if ch in V_BACK:
            fv = "B"
            break
        if ch in V_FRONT:
            fv = "F"
            break
    if not fv:
        return False
    if lv != fv and not suf.startswith((
        "ken", "ki", "iyor", "ıyor", "uyor", "üyor",
        "ebil", "abil", "iver", "ıver", "gil",
    )):
        return False
    return True


def _gen_diacritic_restores(word: str) -> list[str]:
    """Generate 1-char and 2-char Turkish diacritic restorations (capped at <=10 positions)."""
    pos = [(i, DIAC_RESTORE[ch]) for i, ch in enumerate(word) if ch in DIAC_RESTORE]
    if not pos:
        return []
    if len(pos) > 10:
        pos = pos[-10:]  # prioritize suffix positions where missing diacritics cluster
    out: list[str] = []
    # 1-char restores
    for idx, repl in pos:
        out.append(word[:idx] + repl + word[idx + 1 :])
    # 2-char restores
    for (i1, r1), (i2, r2) in itertools.combinations(pos, 2):
        out.append(word[:i1] + r1 + word[i1 + 1 : i2] + r2 + word[i2 + 1 :])
    return out


def _make_foil(word: str, suffix: str) -> str:
    """Create a matched ungrammatical Turkish vowel-harmony foil on the suffix."""
    flip_final = {
        "a": "e", "e": "a", "ı": "i", "i": "ı", "o": "ö", "ö": "o", "u": "ü", "ü": "u",
    }
    stem_len = len(word) - len(suffix)
    suf_chars = list(suffix)
    # Flip the last vowel inside the suffix
    for i in range(len(suf_chars) - 1, -1, -1):
        if suf_chars[i] in flip_final:
            suf_chars[i] = flip_final[suf_chars[i]]
            foil = word[:stem_len] + "".join(suf_chars)
            if foil != word:
                return foil
    # Fallback: flip last vowel anywhere in word
    wchars = list(word)
    for i in range(len(wchars) - 1, -1, -1):
        if wchars[i] in flip_final:
            wchars[i] = flip_final[wchars[i]]
            return "".join(wchars)
    return word + "e"


def _make_carrier(word: str, family: str, suffix: str) -> tuple[str, str]:
    """Return neutral Turkish (candidate_sentence, foil_sentence) matching slot syntax."""
    foil = _make_foil(word, suffix)
    if family in ("verb_kenki",):
        tmpl = "O dönemde {w} hâli herkesin dikkatini çekmişti."
    elif family in ("verb_an_instr_ki",):
        if suffix.endswith(("la", "le")):
            tmpl = "Toplantıda bu işi {w} birlikte görüştük."
        elif suffix.endswith(("ndır", "ndir", "dır", "dir", "z")):
            tmpl = "Bu süreçte asıl öne çıkan {w}."
        else:
            tmpl = "Listede {w} kayıtların yeniden incelenmesi gerekiyor."
    elif family in ("verb_dik_dandir_ki", "noun_daki_ext"):
        if suffix.endswith(("dır", "dir", "dur", "dür")):
            tmpl = "Bu durumun böyle sürmesi tamamen {w}."
        elif suffix.endswith(("ki", "kiler", "kini", "kine", "kinde", "kinden")):
            tmpl = "Raporun {w} bölümünde önemli ayrıntılar yer alıyor."
        else:
            tmpl = "Son toplantıda {w} konu yeniden gündeme geldi."
    elif family in ("verb_mis_poss_case",):
        if suffix.endswith(("larım", "lerim", "larımız", "lerimiz")):
            tmpl = "Geçmişte {w} hâlâ aklımdan çıkmıyor."
        else:
            tmpl = "Uzmanlar, eski {w} dikkatle inceledi."
    elif family in ("verb_amayis",):
        tmpl = "Ekibin zamanında {w} projeyi birkaç hafta geciktirdi."
    elif family in ("verb_maz_poss",):
        tmpl = "Günlük hayatta bu kural benim en büyük {w}."
    elif family in ("verb_acak_poss_ki",):
        tmpl = "Önümüzdeki yıl {w} hedefler yönetimce onaylandı."
    elif family in ("noun_kinship_gil",):
        tmpl = "Hafta sonu akşam yemeğinde {w} bize gelecek."
    elif family in ("ctrl_arakten",):
        tmpl = "Bu konuda dikkatli {w} hareket etmek gerekir."
    elif family in ("ctrl_maga",):
        tmpl = "Çalışmaya erken saatlerde {w} karar verdiler."
    elif family in ("ctrl_ilabilinir",):
        tmpl = "Bu yöntem doğru uygulandığında kolayca {w}."
    else:
        tmpl = "Günlük kullanımda {w} ifadesi sıkça karşımıza çıkıyor."
    return tmpl.format(w=word), tmpl.format(w=foil)


def _build_track_a_specs() -> dict[str, dict]:
    """Exact suffix lists for Track A structured morphotactic families + 3 controls."""
    ki_tail = ["", "ler", "ni", "ne", "nde", "nden", "nin", "yle"]
    ken_bases = [
        "rkenki", "ırkenki", "irkenki", "urkenki", "ürkenki",
        "yorkenki", "mışkenki", "mişkenki", "muşkenki", "müşkenki",
        "acakkenki", "ecekkenki",
    ]
    ken_sufs = sorted({b + t for b in ken_bases for t in ki_tail})

    an_bases = [
        "anla", "enle", "yanla", "yenle",
        "andaki", "endeki", "yandaki", "yendeki",
        "andakiler", "endekiler", "yandakiler", "yendekiler",
        "anlardaki", "enlerdeki", "yanlardaki", "yenlerdeki",
        "anlarındaki", "enlerindeki", "yanlarındaki", "yenlerindeki",
        "andandır", "endendir", "yandandır", "yendendir",
        "anız", "eniz", "yanız", "yeniz",
    ]
    an_sufs = sorted({pfx + b for pfx in ("", "m", "m", "ıl", "il", "ul", "ül", "abil", "ebil", "amay", "emey", "ılabil", "ilebil", "ılamay", "ilemey") for b in an_bases if not (pfx.endswith("y") and b.startswith("y"))})
    # Clean exact suffixes for Track A matching (no accidental duplicate prefix combos)
    an_clean = sorted({
        b for b in an_bases
    } | {
        pfx + b
        for pfx in ("m", "ıl", "il", "ul", "ül", "n", "abil", "ebil", "amay", "emey")
        for b in ("anla", "enle", "andaki", "endeki", "anlardaki", "enlerdeki", "andakiler", "endekiler", "andandır", "endendir")
    })

    dik_sufs = sorted({
        "dığındandır", "diğindendir", "duğundandır", "düğündendir",
        "tığındandır", "tiğindendir", "tuğundandır", "tüğündendir",
        "dığımdandır", "diğimdendir", "duğumdandır", "düğündendir",
        "dıklarımızdandır", "diklerimizdendir", "duklarımızdandır", "düklerimizdendir",
        "dıklarımızdaki", "diklerimizdeki", "duklarımızdaki", "düklerimizdeki",
        "dıklarındaki", "diklerindeki", "duklarındaki", "düklerindeki",
        "dığımızdaki", "diğimizdeki", "duğumuzdaki", "düğümüzdeki",
        "tığımızdaki", "tiğimizdeki",
        "madığındandır", "mediğindendir", "amadığındandır", "emediğindendir",
    })

    mis_endings = [
        "ını", "ini", "unu", "ünü", "ına", "ine", "una", "üne",
        "ında", "inde", "unda", "ünde", "ından", "inden", "undan", "ünden",
        "ının", "inin", "unun", "ünün", "ıyla", "iyle", "uyla", "üyle",
        "larını", "lerini", "larına", "lerine", "larından", "lerinden",
        "larım", "lerim", "larımız", "lerimiz",
    ]
    mis_sufs = sorted({
        p + m + e
        for p in ("", "ıl", "il", "ul", "ül", "n", "ma", "me")
        for m in ("mış", "miş", "muş", "müş")
        for e in mis_endings
        if (m == "mış" and e[0] in ("ı", "l")) or (m == "miş" and e[0] in ("i", "l"))
        or (m == "muş" and e[0] in ("u", "l")) or (m == "müş" and e[0] in ("ü", "l"))
    })

    amayis_sufs = sorted({
        b + e
        for b in ("amayış", "emeyiş")
        for e in ("", "ı", "i", "ını", "ini", "ına", "ine", "ında", "inde", "ından", "inden", "ının", "inin", "ıyla", "iyle", "ım", "im", "ımız", "imiz")
        if (b == "amayış" and (e == "" or e[0] == "ı")) or (b == "emeyiş" and (e == "" or e[0] == "i"))
    })

    maz_sufs = sorted({
        "mazım", "mezim", "mazımız", "mezimiz", "mazlarım", "mezlerim",
        "mazlarımız", "mezlerimiz", "ılmazım", "ilmezim", "ılmazımız", "ilmezimiz",
        "ulmazım", "ülmezim", "ılmazlarım", "ilmezlerim", "ılmazlarımız", "ilmezlerimiz",
    })

    acak_sufs = sorted({
        "acaklarımdaki", "eceklerimdeki", "acaklarımızdaki", "eceklerimizdeki",
        "acaklarındaki", "eceklerindeki", "yacaklarımdaki", "yeceklerimdeki",
        "yacaklarımızdaki", "yeceklerimizdeki", "yacaklarındaki", "yeceklerindeki",
    })

    noun_daki_sufs = sorted({
        "dakindendir", "dekindendir", "takindendir", "tekindendir",
        "dakilerdendir", "dekilerdendir", "takilerdendir", "tekilerdendir",
        "dakilerimiz", "dekilerimiz", "dakilerimizi", "dekilerimizi",
        "dakimiz", "dekimiz", "takimiz", "tekimiz",
        "ndakindendir", "ndekindendir", "ndakilerdendir", "ndekilerdendir",
    })

    kin_sufs = sorted({
        "mgil", "mgiller", "mgile", "mgilde", "mgilden", "mgilin",
        "ımgi", "imgil", "ımgil", "umgil", "ümgil",
        "ımgiller", "imgiller", "umgiller", "ümgiller",
        "ımgile", "imgile", "ımgilde", "imgilde", "ımgilden", "imgilden",
    })

    return {
        "verb_kenki": {"kind": "verb", "sufs": ken_sufs, "is_ctrl": False, "max_samples": 30},
        "verb_an_instr_ki": {"kind": "verb", "sufs": an_clean, "is_ctrl": False, "max_samples": 30},
        "verb_dik_dandir_ki": {"kind": "verb", "sufs": dik_sufs, "is_ctrl": False, "max_samples": 30},
        "verb_mis_poss_case": {"kind": "verb", "sufs": mis_sufs, "is_ctrl": False, "max_samples": 30},
        "verb_amayis": {"kind": "verb", "sufs": amayis_sufs, "is_ctrl": False, "max_samples": 30},
        "verb_maz_poss": {"kind": "verb", "sufs": maz_sufs, "is_ctrl": False, "max_samples": 30},
        "verb_acak_poss_ki": {"kind": "verb", "sufs": acak_sufs, "is_ctrl": False, "max_samples": 30},
        "noun_daki_ext": {"kind": "noun", "sufs": noun_daki_sufs, "is_ctrl": False, "max_samples": 30},
        "noun_kinship_gil": {"kind": "noun", "sufs": kin_sufs, "is_ctrl": False, "max_samples": 30},
        "ctrl_arakten": {"kind": "verb", "sufs": ["araktan", "erekten", "yaraktan", "yerekten"], "is_ctrl": True, "max_samples": 20},
        "ctrl_maga": {"kind": "verb", "sufs": ["mağa", "meğe"], "is_ctrl": True, "max_samples": 20},
        "ctrl_ilabilinir": {"kind": "verb", "sufs": ["ılabilinir", "ilebilinir", "ulabilinir", "ülebilinir", "abilinir", "ebilinir"], "is_ctrl": True, "max_samples": 20},
    }


def _match_track_a(word: str, stem_set: set[str], suf_set: set[str], max_len: int) -> tuple[str, str] | None:
    for slen in range(max_len, 2, -1):
        if len(word) - slen < 2:
            continue
        suf = word[-slen:]
        if suf in suf_set:
            st = word[:-slen]
            if st in stem_set and _suf_harmonic(st, suf):
                return st, suf
    return None


def main() -> None:
    hun = find_hunspell() or "hunspell"
    raw_fw2 = json.loads(gzip.open(ROOT / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8").read())
    fw2: dict[str, int] = raw_fw2["vocab_ge5"]
    cap_ge5: dict[str, int] = raw_fw2["cap_ge5"]

    uni_dict = str(ROOT / "dist/turkspell-universal/tr")
    dic_lines = (ROOT / "dist/turkspell-universal/tr.dic").read_text(encoding="utf-8").splitlines()[1:]
    verb_stems: set[str] = set()
    noun_stems: set[str] = set()
    for l in dic_lines:
        h = l.split("\t", 1)[0].split("/", 1)[0]
        if " " in h or not h.islower() or len(h) < 2:
            continue
        if h.endswith(("mak", "mek")) and len(h) >= 5:
            st = h[:-3]
            verb_stems.add(st)
            if st.endswith("t"):
                verb_stems.add(st[:-1] + "d")
        elif len(h) >= 3:
            noun_stems.add(h)

    print(f"Loaded verb_stems={len(verb_stems):,}, noun_stems={len(noun_stems):,}, vocab_ge5={len(fw2):,}")

    # Step 1: Collect all lowercase TR alphabetic FW2 >= 5 tokens (len >= 5) rejected in lowercase & title-case
    all_cands = [
        (w, int(f)) for w, f in fw2.items()
        if f >= 5 and len(w) >= 5 and all(ch in TR_ALPHA for ch in w)
    ]
    all_cands.sort(key=lambda x: -x[1])

    def batch_rejected(words: list[str]) -> set[str]:
        if not words:
            return set()
        rej: set[str] = set()
        chunk_sz = 100_000
        for i in range(0, len(words), chunk_sz):
            ch = words[i : i + chunk_sz]
            p = subprocess.run(
                [hun, "-d", uni_dict, "-i", "UTF-8", "-l"],
                input="\n".join(ch) + "\n",
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            rej.update(x.strip() for x in p.stdout.splitlines() if x.strip())
        return rej

    print(f"Checking {len(all_cands):,} lowercase TR alpha tokens (FW2>=5, len>=5) via hunspell -l...")
    rej_lc = batch_rejected([w for w, _ in all_cands])
    rej_cands = [(w, f) for w, f in all_cands if w in rej_lc]
    print(f"Rejected lowercase tokens: {len(rej_cands):,}")

    # Track A: Match against structured families BEFORE Track B filtering
    track_a_specs = _build_track_a_specs()
    track_a_hits: dict[str, list[dict]] = {k: [] for k in track_a_specs}
    track_a_words: set[str] = set()
    track_a_maxlens = {k: max(len(s) for s in sp["sufs"]) for k, sp in track_a_specs.items()}
    track_a_sets = {k: set(sp["sufs"]) for k, sp in track_a_specs.items()}

    for w, f in rej_cands:
        for fam, sp in track_a_specs.items():
            stems = verb_stems if sp["kind"] == "verb" else noun_stems
            m = _match_track_a(w, stems, track_a_sets[fam], track_a_maxlens[fam])
            if m:
                st, suf = m
                track_a_hits[fam].append({
                    "word": w, "stem": st, "suffix": suf, "fw2": f,
                    "stem_type": sp["kind"], "family": fam, "track": "A",
                    "is_ctrl": sp["is_ctrl"],
                })
                track_a_words.add(w)
                break

    # Inject canonical probe examples only for sparse Track A families (<5 FW2 hits)
    canonical_seed = {
        "verb_kenki": [("yaparkenki", "yap", "arkenki"), ("gelirkenki", "gel", "irkenki"), ("uyurkenki", "uyu", "rkenki"), ("konuşurkenki", "konuş", "urkenki"), ("yürürkenki", "yürü", "rkenki"), ("beklerkenki", "bekle", "rkenki"), ("okurkenki", "oku", "rkenki"), ("yapıyorkenki", "yap", "ıyorkenki"), ("yapmışkenki", "yap", "mışkenki"), ("olmuşkenki", "ol", "muşkenki")],
        "verb_an_instr_ki": [("yapanla", "yap", "anla"), ("gidenle", "git", "enle"), ("sevenle", "sev", "enle"), ("yapılanla", "yap", "ılanla"), ("edilenle", "et", "ilenle"), ("yapandaki", "yap", "andaki"), ("yapandakiler", "yap", "andakiler"), ("yapandandır", "yap", "andandır"), ("yapanlarındaki", "yap", "anlarındaki"), ("yapmayanlardaki", "yap", "mayanlardaki")],
        "verb_dik_dandir_ki": [("olduğundandır", "ol", "duğundandır"), ("olduğumdandır", "ol", "duğumdandır"), ("yapmadığındandır", "yap", "madığındandır"), ("bilmediğindendir", "bil", "mediğindendir"), ("yaptıklarımızdaki", "yap", "tıklarımızdaki"), ("yaptıklarımızdandır", "yap", "tıklarımızdandır"), ("gördüklerimizdeki", "gör", "düklerimizdeki")],
        "verb_mis_poss_case": [("yapılmışını", "yap", "ılmışını"), ("yapılmışına", "yap", "ılmışına"), ("yapılmışında", "yap", "ılmışında"), ("yapılmışından", "yap", "ılmışından"), ("yapılmışlarını", "yap", "ılmışlarını"), ("yapılmışlarına", "yap", "ılmışlarına"), ("yapılmışlarından", "yap", "ılmışlarından"), ("okunmuşunu", "oku", "nmuşunu"), ("görülmüşünü", "gör", "ülmüşünü"), ("yapmışlarım", "yap", "mışlarım")],
        "verb_amayis": [("yapamayış", "yap", "amayış"), ("yapamayışı", "yap", "amayışı"), ("yapamayışım", "yap", "amayışım"), ("alamayış", "al", "amayış"), ("olamayış", "ol", "amayış"), ("gidemeyiş", "git", "emeyiş"), ("gelemeyiş", "gel", "emeyiş"), ("göremeyiş", "gör", "emeyiş"), ("veremeyiş", "ver", "emeyiş"), ("yapamayışının", "yap", "amayışının")],
        "verb_maz_poss": [("vazgeçilmezim", "vazgeç", "ilmezim"), ("vazgeçilmezlerim", "vazgeç", "ilmezlerim"), ("vazgeçilmezlerimiz", "vazgeç", "ilmezlerimiz"), ("olmazlarımız", "ol", "mazlarımız"), ("olmazlarım", "ol", "mazlarım"), ("bilmezim", "bil", "mezim")],
        "verb_acak_poss_ki": [("yapacaklarımdaki", "yap", "acaklarımdaki"), ("yapacaklarımızdaki", "yap", "acaklarımızdaki"), ("yapacaklarındaki", "yap", "acaklarındaki"), ("edeceklerimdeki", "et", "eceklerimdeki"), ("göreceklerimizdeki", "gör", "eceklerimizdeki")],
        "noun_daki_ext": [("evdekindendir", "ev", "dekindendir"), ("evdekilerdendir", "ev", "dekilerdendir"), ("evdekimiz", "ev", "dekimiz"), ("evdekilerimiz", "ev", "dekilerimiz"), ("evdekilerimizi", "ev", "dekilerimizi"), ("iştekindendir", "iş", "tekindendir")],
        "noun_kinship_gil": [("annemgil", "anne", "mgil"), ("annemgiller", "anne", "mgiller"), ("annemgile", "anne", "mgile"), ("dayımgil", "dayı", "mgil"), ("teyzemgil", "teyze", "mgil"), ("amcamgil", "amca", "mgil")],
    }
    seed_words_all = sorted({w for seeds in canonical_seed.values() for w, _, _ in seeds})
    rej_seeds = batch_rejected(seed_words_all)
    for fam, seeds in canonical_seed.items():
        existing = {x["word"] for x in track_a_hits[fam]}
        if len(existing) < 10:
            for w, st, suf in seeds:
                if w in rej_seeds and w not in existing:
                    track_a_hits[fam].append({
                        "word": w, "stem": st, "suffix": suf, "fw2": int(fw2.get(w, 0)),
                        "stem_type": track_a_specs[fam]["kind"], "family": fam,
                        "track": "A_seed", "is_ctrl": False,
                    })
                    existing.add(w)
                    track_a_words.add(w)

    # Track B: Open-discovery clean residual harmonic suffix miner (FW2 >= 15, len >= 7, not heavily capitalized)
    tb_pre = [
        (w, f) for w, f in rej_cands
        if f >= 15 and len(w) >= 7 and w not in track_a_words
        and cap_ge5.get(_tr_title(w), 0) < f * 0.4
    ]
    print(f"Track B pre-candidates (FW2>=15, len>=7, non-cap, not Track A): {len(tb_pre):,}")

    # Filter 0: Title-case accepted
    titles = sorted({_tr_title(w) for w, _ in tb_pre})
    rej_titles = batch_rejected(titles)
    tb_pre = [(w, f) for w, f in tb_pre if _tr_title(w) in rej_titles]
    print(f"  after Title-case filter: {len(tb_pre):,}")

    # Filter 2 (cheap first): Joined clitic removal
    CLITICS = ("misiniz", "mısınız", "musunuz", "müsünüz", "miyim", "mıyım", "muyum", "müyüm", "misin", "mısın", "musun", "müsün", "miyiz", "mıyız", "de", "da", "te", "ta", "ki", "mı", "mi", "mu", "mü")
    clitic_prefixes = set()
    for w, _ in tb_pre:
        for cl in CLITICS:
            if w.endswith(cl) and len(w) - len(cl) >= 3:
                clitic_prefixes.add(w[: -len(cl)])
    rej_clitic_pfx = batch_rejected(sorted(clitic_prefixes))
    acc_clitic_pfx = clitic_prefixes - rej_clitic_pfx
    tb_pre = [
        (w, f) for w, f in tb_pre
        if not any(w.endswith(cl) and len(w) - len(cl) >= 3 and w[: -len(cl)] in acc_clitic_pfx for cl in CLITICS)
    ]
    print(f"  after joined-clitic filter: {len(tb_pre):,}")

    # Filter 3: Non-morphological / proper / spam / colloquial tail filter
    tb_pre = [(w, f) for w, f in tb_pre if not any(w.endswith(t) for t in BAD_TAILS)]
    print(f"  after proper/spam/colloquial tail filter: {len(tb_pre):,}")

    # Filter 1: 1-char & 2-char Turkish diacritic restoration check
    # Run in chunks so we only check variants cleanly without excessive RAM
    diac_reject_words: set[str] = set()
    cand_variants: dict[str, list[str]] = {}
    all_variants: set[str] = set()
    for w, _ in tb_pre:
        vs = _gen_diacritic_restores(w)
        if vs:
            cand_variants[w] = vs
            all_variants.update(vs)
    print(f"  checking {len(all_variants):,} unique 1-/2-char diacritic restorations via hunspell -l...")
    rej_vars = batch_rejected(sorted(all_variants))
    acc_vars = all_variants - rej_vars
    tb_clean = [
        (w, f) for w, f in tb_pre
        if not any(v in acc_vars for v in cand_variants.get(w, ()))
    ]
    print(f"  after ASCII diacritic-restoration filter: {len(tb_clean):,}")

    # Cluster clean residual tokens by harmonic suffix (len 3..16) on longest matching stem (>=3)
    v_clusters: dict[str, list[dict]] = defaultdict(list)
    n_clusters: dict[str, list[dict]] = defaultdict(list)
    for w, f in tb_clean:
        best_v = None
        for cut in range(len(w) - 3, 2, -1):
            st, suf = w[:cut], w[cut:]
            if len(suf) > 16:
                break
            if st in verb_stems and _suf_harmonic(st, suf):
                best_v = (st, suf)
                break
        best_n = None
        for cut in range(len(w) - 3, 2, -1):
            st, suf = w[:cut], w[cut:]
            if len(suf) > 16:
                break
            if st in noun_stems and _suf_harmonic(st, suf):
                best_n = (st, suf)
                break
        if best_v and (not best_n or len(best_v[0]) >= len(best_n[0])):
            v_clusters[best_v[1]].append({"word": w, "stem": best_v[0], "suffix": best_v[1], "fw2": f, "stem_type": "verb", "family": f"tb_v_{best_v[1]}", "track": "B", "is_ctrl": False})
        elif best_n:
            n_clusters[best_n[1]].append({"word": w, "stem": best_n[0], "suffix": best_n[1], "fw2": f, "stem_type": "noun", "family": f"tb_n_{best_n[1]}", "track": "B", "is_ctrl": False})

    def rank_clusters(clusters: dict[str, list[dict]], cap: int = 120) -> list[dict]:
        ranked = []
        for suf, items in clusters.items():
            uniq_stems = {x["stem"] for x in items}
            if len(uniq_stems) < 4:
                continue
            tot_fw2 = sum(x["fw2"] for x in items)
            score = len(uniq_stems) * math.log1p(tot_fw2)
            items_sorted = sorted(items, key=lambda x: -x["fw2"])[:12]
            ranked.append({
                "family": items_sorted[0]["family"],
                "suffix": suf,
                "stem_type": items_sorted[0]["stem_type"],
                "distinct_stems": len(uniq_stems),
                "total_fw2": tot_fw2,
                "score": round(score, 2),
                "items": items_sorted,
            })
        ranked.sort(key=lambda x: -x["score"])
        return ranked[:cap]

    tb_verb_top = rank_clusters(v_clusters, 120)
    tb_noun_top = rank_clusters(n_clusters, 120)

    # Assemble Qwen4 queue (all Track A sampled + Track B top 120 verb & top 120 noun)
    qwen_items: list[dict] = []
    bilge_pairs: list[dict] = []
    seen_qwen: set[str] = set()
    track_a_summary: dict[str, dict] = {}

    for fam, items in track_a_hits.items():
        items_sorted = sorted(items, key=lambda x: -x["fw2"])
        uniq_stems = len({x["stem"] for x in items_sorted})
        tot_fw2 = sum(x["fw2"] for x in items_sorted)
        sample = items_sorted[: track_a_specs[fam]["max_samples"]]
        track_a_summary[fam] = {
            "kind": track_a_specs[fam]["kind"],
            "is_ctrl": track_a_specs[fam]["is_ctrl"],
            "total_hits": len(items_sorted),
            "distinct_stems": uniq_stems,
            "total_fw2": tot_fw2,
            "sampled": len(sample),
            "examples": [x["word"] for x in sample[:6]],
        }
        for it in sample:
            if it["word"] not in seen_qwen:
                seen_qwen.add(it["word"])
                qwen_items.append(it)
            cs, fs = _make_carrier(it["word"], fam, it["suffix"])
            bilge_pairs.append({
                "word": it["word"], "family": fam, "track": it["track"],
                "cand_sent": cs, "foil_sent": fs,
            })

    tb_combined = sorted(tb_verb_top + tb_noun_top, key=lambda x: -x["score"])
    for idx_c, cl in enumerate(tb_combined):
        for it in cl["items"]:
            if it["word"] not in seen_qwen:
                seen_qwen.add(it["word"])
                qwen_items.append(it)
        if idx_c < 80:
            for it in cl["items"][:8]:
                cs, fs = _make_carrier(it["word"], cl["family"], cl["suffix"])
                bilge_pairs.append({
                    "word": it["word"], "family": cl["family"], "track": "B",
                    "cand_sent": cs, "foil_sent": fs,
                })

    unique_sents = sorted({p["cand_sent"] for p in bilge_pairs} | {p["foil_sent"] for p in bilge_pairs})

    out_obj = {
        "track_a_summary": track_a_summary,
        "track_b_verb_clusters": [{k: v for k, v in c.items() if k != "items"} | {"examples": [x["word"] for x in c["items"][:6]]} for c in tb_verb_top],
        "track_b_noun_clusters": [{k: v for k, v in c.items() if k != "items"} | {"examples": [x["word"] for x in c["items"][:6]]} for c in tb_noun_top],
        "qwen_items": qwen_items,
        "bilge_pairs": bilge_pairs,
        "unique_sentences": unique_sents,
    }
    out_path = ROOT / "raw_data/step16_suffix_queue.json"
    out_path.write_text(json.dumps(out_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n=== TRACK A PARADIGM SUMMARY ===")
    for fam, s in track_a_summary.items():
        tag = "[CTRL]" if s["is_ctrl"] else "[FAM ]"
        print(f"  {tag} {fam:20s} | hits={s['total_hits']:4d} stems={s['distinct_stems']:4d} fw2={s['total_fw2']:7,d} sampled={s['sampled']:2d} | {s['examples'][:5]}")

    print("\n=== TRACK B TOP 25 VERB CLUSTERS (clean residual) ===")
    for c in tb_verb_top[:25]:
        print(f"  -{c['suffix']:16s} | stems={c['distinct_stems']:3d} fw2={c['total_fw2']:7,d} | {[x['word'] for x in c['items'][:5]]}")

    print("\n=== TRACK B TOP 25 NOUN CLUSTERS (clean residual) ===")
    for c in tb_noun_top[:25]:
        print(f"  -{c['suffix']:16s} | stems={c['distinct_stems']:3d} fw2={c['total_fw2']:7,d} | {[x['word'] for x in c['items'][:5]]}")

    print(f"\n[DONE] Saved {out_path}")
    print(f"  Qwen4 items: {len(qwen_items):,} | Bilge pairs: {len(bilge_pairs):,} | Unique sents: {len(unique_sents):,}")


if __name__ == "__main__":
    main()
