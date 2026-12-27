"""
tools/prepare_step24_queue.py
=============================
Step 24 Phase 24A — Step 1 (Review-Only, Zero Benchmark Leakage):
Builds:
  - raw_data/step24_queue.json:
      * Track 1: Dead/ultra-rare real TDK lowercase stems (family_freq < 50)
                 with ED<=1 collision graph vs everyday Turkish (fam_freq >= 500)
                 + empirical FineWeb-2 TRY string.
      * Track 2: Missing spoken-contraction suffix REPs + FineWeb-2 OOV spoken
                 contractions & fused 2-word open compounds (freq >= 100/150).
  - raw_data/step24_dev_guards.json:
      * rare_word_guard (500 rare-but-real stems, 10 <= family_freq < 100, 1-char typos)
      * spoken_compound_dev (up to 200 Track 2 candidates for quick CPU ablation)

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Usage:
  python tools/prepare_step24_queue.py
"""
from __future__ import annotations

import gzip
import json
import random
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
TDK_DICT = str(ROOT / "dist" / "turkspell-tdk" / "tr")
UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")

NS_CHAR = "∰"
FB_CHAR = "⋌"
NE_CHAR = "X"
LOWER_RE = re.compile(r"^[a-zçğıöşüâîû]+$")
VOICE_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}

VERB_SUFS = (
    "ıyor", "iyor", "uyor", "üyor",
    "ar", "er", "ır", "ir", "ur", "ür",
    "dı", "di", "du", "dü", "tı", "ti", "tu", "tü",
    "mış", "miş", "muş", "müş",
    "acak", "ecek", "an", "en", "ma", "me", "mak", "mek",
    "ıp", "ip", "up", "üp", "ınca", "ince", "arak", "erek",
)
NOUN_SUFS = (
    "lar", "ler", "ı", "i", "u", "ü", "a", "e",
    "da", "de", "ta", "te", "dan", "den", "tan", "ten",
    "ın", "in", "un", "ün", "lı", "li", "lu", "lü",
    "lık", "lik", "luk", "lük", "sız", "siz", "suz", "süz",
    "sı", "si", "su", "sü", "yı", "yi", "ya", "ye", "nın", "nin", "nun", "nün",
)

SPOKEN_SUFFIX_REPS = [
    ("iyon$", "iyorsun"), ("ıyon$", "ıyorsun"), ("uyon$", "uyorsun"), ("üyon$", "üyorsun"),
    ("iyoz$", "iyoruz"), ("ıyoz$", "ıyoruz"), ("uyoz$", "uyoruz"), ("üyoz$", "üyoruz"),
    ("iyom$", "iyorum"), ("ıyom$", "ıyorum"), ("uyom$", "uyorum"), ("üyom$", "üyorum"),
    ("yom$", "yorum"), ("yon$", "yorsun"), ("yoz$", "yoruz"),
    ("ıcan$", "acaksın"), ("icen$", "eceksin"), ("ucan$", "acaksın"), ("ücen$", "eceksin"),
    ("ıcam$", "acağım"), ("icem$", "eceğim"), ("ucam$", "acağım"), ("ücem$", "eceğim"),
    ("ıcaz$", "acağız"), ("icez$", "eceğiz"), ("ucaz$", "acağız"), ("ücez$", "eceğiz"),
]

COLLOQ_END_RE = re.compile(
    r"(iyon|ıyon|uyon|üyon|iyom|ıyom|uyom|üyom|iyoz|ıyoz|uyoz|üyoz|"
    r"ıcam|icem|ucam|ücem|ıcaz|icez|ucaz|ücez|ıcan|icen|ucan|ücan|"
    r"ıyo|iyo|uyo|üyo|cak|cek|cam|cem|caz|cez)$"
)
EXPLICIT_SPOKEN = [
    "napıyon", "nolur", "bişey", "bişeyler", "bisey", "biseyler", "naber",
    "napcam", "napcaz", "napıcaz", "napıcam", "napiyon", "napıyosun", "nehaber",
    "değilmi", "dimi", "degilmi", "gelicem", "gidicem", "olucam", "olcak",
    "olucak", "gelcek", "gitcek", "yapcam", "yapcaz", "bilmiyom", "istiyom",
    "geliyom", "gidiyom", "diyon", "diyosun", "yapıyosun", "geliyosun",
    "gidiyosun", "biliyosun", "oluyosun", "görüyosun", "ediyosun",
]

OPEN_COMPOUND_PREFIXES = (
    "bir", "her", "hiç", "bu", "şu", "o", "ne", "en", "pek", "çok", "az",
    "ya", "ve", "de", "da", "fark", "terk", "hak", "arz", "vaat", "söz",
    "yanı", "peşi", "art", "ön", "arka", "alt", "üst", "iç", "dış", "sağ",
    "hoş", "el", "göz", "baş", "yer", "yüz", "gün", "yıl", "iki", "üç",
    "dört", "beş", "on", "bin", "hiçbir", "herhangi", "birtakım", "birçok",
    "birkaç", "bunun", "onun", "şunun",
)

# Simple Turkish keyboard neighbor map for rare_word_guard typos
KB_NEIGHBORS = {
    "a": "se", "b": "vn", "c": "xv", "ç": "öc", "d": "sf", "e": "rw",
    "f": "dg", "g": "fh", "ğ": "pü", "h": "gj", "ı": "ou", "i": "şo",
    "j": "hk", "k": "jl", "l": "kş", "m": "nö", "n": "bm", "o": "ıp",
    "ö": "mç", "p": "oğ", "r": "et", "s": "ad", "ş": "li", "t": "ry",
    "u": "yı", "ü": "ği", "v": "cb", "y": "tu", "z": "xa",
}


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def load_dic(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        h, fl = line.split("/", 1) if "/" in line else (line, "")
        if h:
            out[h] = fl
    return out


def deletes1(w: str) -> list[str]:
    return [w[:i] + w[i + 1 :] for i in range(len(w))]


def hunspell_check_rejected(dict_path: str, words: list[str], chunk_size: int = 10000) -> set[str]:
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
        for l in p.stdout.splitlines():
            w = l.strip()
            if w:
                rej.add(w)
    return rej


def hunspell_top1(dict_path: str, words: list[str], chunk_size: int = 1000) -> dict[str, list[str]]:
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


def main() -> None:
    t0 = time.time()
    print("[*] Loading dictionaries, affixes, tests, and FineWeb-2 frequencies...")
    tdk_dic = load_dic(Path(TDK_DICT + ".dic"))
    univ_dic = load_dic(Path(UNIV_DICT + ".dic"))
    tdk_aff = Path(TDK_DICT + ".aff").read_text(encoding="utf-8").splitlines()
    univ_aff = Path(UNIV_DICT + ".aff").read_text(encoding="utf-8").splitlines()

    with gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab: dict[str, int] = fw["vocab_ge5"]

    # Safety protected sets: REP targets + quoted words in test_suggestions.py & test_morphology.py
    protected: set[str] = set()
    existing_rep_pairs: set[tuple[str, str]] = set()
    for aff_lines in (tdk_aff, univ_aff):
        for l in aff_lines:
            if l.startswith("REP "):
                parts = l.split()
                if len(parts) >= 3:
                    existing_rep_pairs.add((parts[1], parts[2]))
                    tgt = parts[2].replace("_", " ")
                    for tok in tgt.split():
                        protected.add(tr_lower(tok))

    for tf in ("tests/test_suggestions.py", "tests/test_morphology.py"):
        txt = (ROOT / tf).read_text(encoding="utf-8")
        for m in re.findall(r'"([a-zçğıöşüâîûA-ZÇĞİÖŞÜÂÎÛ\s]+)"', txt):
            for tok in m.split():
                protected.add(tr_lower(tok))

    print(f"  Protected tokens (REP targets + test words): {len(protected):,}")

    # ── Track 1: Stem-family frequency + ED<=1 collision graph ───────────────
    print("[*] Track 1: Computing stem-family frequencies & ED<=1 collision graph...")
    def fam_freq(h: str) -> int:
        tot = vocab.get(h, 0)
        if h.endswith(("mak", "mek")) and len(h) >= 5:
            root = h[:-3]
            for s in VERB_SUFS:
                tot += vocab.get(root + s, 0)
        else:
            stems = [h]
            if h[-1] in VOICE_MAP:
                stems.append(h[:-1] + VOICE_MAP[h[-1]])
            for st in stems:
                for s in NOUN_SUFS:
                    tot += vocab.get(st + s, 0)
        return tot

    real_stems = sorted({
        h for dic in (tdk_dic, univ_dic) for h, fl in dic.items()
        if LOWER_RE.match(h) and len(h) >= 2 and NS_CHAR not in fl and FB_CHAR not in fl and NE_CHAR not in fl
    })
    stem_ff: dict[str, int] = {h: fam_freq(h) for h in real_stems}

    # Everyday Turkish stems (family_freq >= 500, len 2..10)
    common_stems = {h for h, ff in stem_ff.items() if ff >= 500 and 2 <= len(h) <= 10}
    del_to_common: dict[str, list[str]] = {}
    for w in common_stems:
        for d in deletes1(w):
            del_to_common.setdefault(d, []).append(w)

    candidates = []
    rare_guard_pool = []
    for h in real_stems:
        ff = stem_ff[h]
        if h in protected or len(h) <= 2:
            if 10 <= ff < 100 and 4 <= len(h) <= 10:
                pass
            continue
        if 10 <= ff < 100 and 4 <= len(h) <= 10 and h in tdk_dic:
            rare_guard_pool.append((h, ff))
        if ff >= 50:
            continue
        # ED<=1 against common_stems
        best_n = ""
        best_nf = 0
        ncnt = 0
        if len(h) <= 11:
            nbrs = set()
            for d in deletes1(h):
                if d in common_stems:
                    nbrs.add(d)
                nbrs.update(del_to_common.get(d, ()))
            if h in del_to_common:
                nbrs.update(del_to_common[h])
            nbrs.discard(h)
            ncnt = len(nbrs)
            if nbrs:
                best_n = max(nbrs, key=lambda x: stem_ff[x])
                best_nf = stem_ff[best_n]
        candidates.append({
            "lemma": h,
            "len": len(h),
            "family_freq": ff,
            "bare_freq": vocab.get(h, 0),
            "in_tdk": h in tdk_dic,
            "in_univ": h in univ_dic,
            "ed1_best_neighbor": best_n,
            "ed1_best_neighbor_freq": best_nf,
            "ed1_neighbor_count": ncnt,
        })

    print(
        f"  Real stems={len(real_stems):,} | common(ff>=500)={len(common_stems):,} "
        f"| candidates(ff<50, unprotected)={len(candidates):,}"
    )
    print(
        f"  ff==0 len<=8 ED<=1: {sum(1 for c in candidates if c['family_freq']==0 and c['len']<=8 and c['ed1_neighbor_count']>0):,} | "
        f"ff==0 len<=10 ED<=1: {sum(1 for c in candidates if c['family_freq']==0 and c['len']<=10 and c['ed1_neighbor_count']>0):,} | "
        f"ff==0 ALL: {sum(1 for c in candidates if c['family_freq']==0):,} | "
        f"ff<20 len<=8 ED<=1: {sum(1 for c in candidates if c['family_freq']<20 and c['len']<=8 and c['ed1_neighbor_count']>0):,}"
    )

    # Empirical FineWeb-2 TRY string
    char_counts: Counter[str] = Counter()
    for tok, vf in vocab.items():
        if vf >= 10 and LOWER_RE.match(tok):
            for ch in tok:
                char_counts[ch] += vf
    cur_try_line = next((l for l in tdk_aff if l.startswith("TRY ")), "")
    cur_try = cur_try_line.split(" ", 1)[1] if " " in cur_try_line else ""
    fw_lower_try = "".join(ch for ch, _ in char_counts.most_common() if ch in "abcçdefgğhıijklmnoöprsştuüvyzâîû")
    for ch in "abcçdefgğhıijklmnoöprsştuüvyzâîû":
        if ch not in fw_lower_try:
            fw_lower_try += ch
    # Preserve uppercase & apostrophe tail from current TRY
    tail = "".join(ch for ch in cur_try if ch not in fw_lower_try)
    fw_try = fw_lower_try + tail
    print(f"  CUR TRY: {cur_try}")
    print(f"  FW2 TRY: {fw_try}")

    # ── Track 2: Missing spoken suffix REPs + OOV spoken & fused compounds ───
    print("[*] Track 2: Scanning spoken-contraction suffix REPs & OOV words/fused compounds...")
    missing_spoken_suffix_reps = [
        [p, r] for p, r in SPOKEN_SUFFIX_REPS if (p, r) not in existing_rep_pairs
    ]
    print(f"  Missing spoken suffix REPs: {len(missing_spoken_suffix_reps)} / {len(SPOKEN_SUFFIX_REPS)}")

    # Spoken word candidates
    spoken_pool = [
        tok for tok, vf in vocab.items()
        if vf >= 100 and LOWER_RE.match(tok) and 4 <= len(tok) <= 18 and COLLOQ_END_RE.search(tok)
    ]
    for w in EXPLICIT_SPOKEN:
        if w not in spoken_pool:
            spoken_pool.append(w)

    # Fused 2-word open compounds (freq >= 150)
    fused_map: dict[str, tuple[int, str]] = {}
    prefix_set = sorted(set(OPEN_COMPOUND_PREFIXES), key=len, reverse=True)
    for tok, vf in vocab.items():
        if vf < 150 or not LOWER_RE.match(tok) or not (5 <= len(tok) <= 20):
            continue
        if tok in tdk_dic:
            continue
        for pref in prefix_set:
            if tok.startswith(pref) and len(tok) - len(pref) >= 2:
                rest = tok[len(pref) :]
                if vocab.get(rest, 0) >= 500 and rest in tdk_dic:
                    fused_map[tok] = (vf, f"{pref} {rest}")
                    break

    rej_spoken = hunspell_check_rejected(TDK_DICT, spoken_pool)
    rej_fused = hunspell_check_rejected(TDK_DICT, list(fused_map.keys()))

    # Filter out obvious noise/false hits (already Top-1 or valid)
    check_sugs_words = sorted(rej_spoken | rej_fused)
    top_sugs = hunspell_top1(TDK_DICT, check_sugs_words)

    spoken_cands = []
    for tok in sorted(rej_spoken, key=lambda w: -vocab.get(w, 0)):
        sugs = top_sugs.get(tok, [])
        # Skip proper-like or -acak/-ecek/-cam words that are already clearly fixed by proper names
        if sugs and sugs[0][0].isupper():
            continue
        spoken_cands.append({
            "id": f"sp:{tok}",
            "track": "spoken_contraction",
            "token": tok,
            "freq": vocab.get(tok, 0),
            "cur_top3": sugs[:3],
            "guess": "",
        })
    # Keep top 250 spoken candidates (plus all explicit ones)
    exp_set = set(EXPLICIT_SPOKEN)
    spoken_kept = [c for c in spoken_cands if c["token"] in exp_set]
    seen_sp = {c["token"] for c in spoken_kept}
    for c in spoken_cands:
        if len(spoken_kept) >= 260:
            break
        if c["token"] not in seen_sp:
            spoken_kept.append(c)
            seen_sp.add(c["token"])

    fused_cands = []
    for tok in sorted(rej_fused, key=lambda w: -fused_map[w][0]):
        vf, guess = fused_map[tok]
        sugs = top_sugs.get(tok, [])
        if sugs and sugs[0] == guess:
            continue
        fused_cands.append({
            "id": f"fc:{tok}",
            "track": "fused_open_compound",
            "token": tok,
            "freq": vf,
            "cur_top3": sugs[:3],
            "guess": guess,
        })
    fused_kept = fused_cands[:340]
    print(f"  Track 2 kept: spoken={len(spoken_kept)} (from {len(rej_spoken)} rej), fused={len(fused_kept)} (from {len(fused_cands)} missing top1)")

    # ── Track 3: Zero-leakage rare-word & spoken/compound dev guards ─────────
    rng = random.Random(24)
    rare_guard_pool.sort()
    rng.shuffle(rare_guard_pool)
    rare_word_guard = []
    for w, ff in rare_guard_pool:
        if len(rare_word_guard) >= 500:
            break
        pos = rng.randrange(1, len(w))
        ch = w[pos]
        if pos % 2 == 0 and ch in KB_NEIGHBORS:
            repl = KB_NEIGHBORS[ch][0]
            typo = w[:pos] + repl + w[pos + 1 :]
        else:
            typo = w[:pos] + w[pos + 1 :]
        if typo != w and typo not in tdk_dic:
            rare_word_guard.append({"typo": typo, "target": w, "slice": "rare_real_word", "family_freq": ff})

    # Verify rare typos are rejected
    rej_rare = hunspell_check_rejected(TDK_DICT, [r["typo"] for r in rare_word_guard])
    rare_word_guard = [r for r in rare_word_guard if r["typo"] in rej_rare][:500]

    # Sample up to 200 spoken/compound items (using explicit targets for spoken sanity check)
    spoken_sample = [
        {"typo": c["token"], "target": c["guess"], "slice": "fused_compound"}
        for c in fused_kept[:150]
    ]
    explicit_pairs = [
        ("napıyon", "ne yapıyorsun"), ("geliyom", "geliyorum"), ("gidiyom", "gidiyorum"),
        ("bilmiyom", "bilmiyorum"), ("istiyom", "istiyorum"), ("yapıyoz", "yapıyoruz"),
        ("geliyon", "geliyorsun"), ("diyon", "diyorsun"), ("yapıcam", "yapacağım"),
        ("alıcam", "alacağım"), ("edicem", "edeceğim"), ("vericem", "vereceğim"),
        ("gelicem", "geleceğim"), ("gidicem", "gideceğim"), ("olucam", "olacağım"),
        ("oluyo", "oluyor"), ("geliyo", "geliyor"), ("diyo", "diyor"), ("ediyo", "ediyor"),
        ("olmuyo", "olmuyor"), ("yapıyo", "yapıyor"), ("olucak", "olacak"), ("olcak", "olacak"),
        ("gelicek", "gelecek"), ("bişey", "bir şey"), ("değilmi", "değil mi"),
        ("noldu", "ne oldu"), ("nolur", "ne olur"), ("oyüzden", "o yüzden"),
        ("buyüzden", "bu yüzden"), ("şuanda", "şu anda"), ("pekçok", "pek çok"),
        ("sözkonusu", "söz konusu"), ("yanısıra", "yanı sıra"), ("hiçbirşey", "hiçbir şey"),
        ("farketmek", "fark etmek"), ("terketmek", "terk etmek"), ("haketmek", "hak etmek"),
        ("yapıyosun", "yapıyorsun"), ("geliyosun", "geliyorsun"), ("gidiyosun", "gidiyorsun"),
        ("biliyosun", "biliyorsun"), ("oluyosun", "oluyorsun"), ("görüyosun", "görüyorsun"),
        ("ediyosun", "ediyorsun"), ("diyosun", "diyorsun"), ("gidicez", "gideceğiz"),
        ("yapcaz", "yapacağız"), ("yapcam", "yapacağım"), ("napcam", "ne yapacağım"),
    ]
    for tp, tg in explicit_pairs:
        spoken_sample.append({"typo": tp, "target": tg, "slice": "spoken_explicit"})

    queue_out = ROOT / "raw_data" / "step24_queue.json"
    queue_out.write_text(
        json.dumps(
            {
                "meta": {
                    "step": "24A",
                    "created_s": round(time.time() - t0, 1),
                    "zero_benchmark_leakage": True,
                    "cur_try": cur_try,
                    "fw_try": fw_try,
                    "counts": {
                        "nosuggest_candidates_ff_lt50": len(candidates),
                        "missing_spoken_suffix_reps": len(missing_spoken_suffix_reps),
                        "spoken_word_cands": len(spoken_kept),
                        "fused_compound_cands": len(fused_kept),
                    },
                },
                "nosuggest_candidates": candidates,
                "missing_spoken_suffix_reps": missing_spoken_suffix_reps,
                "colloquial_and_compound_reps": spoken_kept + fused_kept,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    guards_out = ROOT / "raw_data" / "step24_dev_guards.json"
    guards_out.write_text(
        json.dumps(
            {
                "rare_word_guard": rare_word_guard,
                "spoken_compound_dev": spoken_sample,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[+] Saved {queue_out} and {guards_out} in {time.time() - t0:.1f}s (rare_guard={len(rare_word_guard)}, spoken_dev={len(spoken_sample)})")


if __name__ == "__main__":
    main()
