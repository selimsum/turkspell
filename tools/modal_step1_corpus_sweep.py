"""
tools/modal_step1_corpus_sweep.py
=================================
Phase 1A of Turkspell Step 1:
Full 30-shard distributed Modal CPU map-reduce sweep over HuggingFaceFW/fineweb-2
(tur_Latn/train, language_score >= 0.99).

Extracts:
  1. raw_data/fineweb2_full_vocab_freq.json.gz
     - Exact global Turkish word frequencies (freq >= 5), exact counts for all active tr.dic stems,
       and global Turkish character frequencies (for Step 2 TRY & NOSUGGEST optimization).
  2. raw_data/step1_corpus_inflection_evidence.json
     - Corpus inflection counts + current Hunspell acceptance for active tr.dic stems across:
       voicing (p/ç/t/k), inverse_harmony (palatal-'l' & loanwords), compound_p3sg, and abbreviations.
  3. raw_data/step1_mined_entities_abbrevs.json
     - Hunspell-rejected capitalized apostrophe proper nouns and abbreviations (for Step 4).
  4. raw_data/step1_unrecognized_with_context.json
     - Top 25,000 Hunspell-rejected lowercase tokens (freq >= 10) with up to 3 sentence snippets (for Step 3).

Usage:
  modal run tools/modal_step1_corpus_sweep.py
  modal run tools/modal_step1_corpus_sweep.py --max-shards 2   # quick smoke test
"""

import gzip
import itertools
import json
import os
import pickle
import re
import subprocess
import sys
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step1-corpus-sweep")

miner_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .pip_install("pyarrow", "huggingface-hub>=0.30.0")
    .env({
        "HF_HOME": "/tmp/hf",
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
    .add_local_file("tr.aff", "/root/tr.aff")
    .add_local_file("tr.dic", "/root/tr.dic")
    .add_local_file("lexicons/custom_abbreviations.json", "/root/custom_abbreviations.json")
    .add_local_file("raw_data/tdk_kisaltmalar_2026.json", "/root/tdk_kisaltmalar_2026.json")
    .add_local_file("raw_data/triage/colab_ambiguous_candidates.json", "/root/colab_ambiguous_candidates.json")
)

VOWELS = "aeıioöuüâîû"
BACK_VOWELS = "aıouâû"
FRONT_VOWELS = "eiöüî"

NOUN_ENDS_EXCL = {
    "parmak", "ırmak", "ekmek", "yemek", "çakmak", "tokmak", "yaşmak",
    "kaymak", "ilmek", "basamak", "mercimek", "damak", "yumak", "oymak",
    "yamak", "hamak", "sumak", "kaçamak", "kuymak", "ramak", "somak",
    "tomak", "emek", "ahmak", "çomak", "madımak", "tutamak", "başmak",
}

TRIVIAL_VOICING_SUFFIXES = (
    "lık", "lik", "luk", "lük",
    "cık", "cik", "cuk", "cük",
    "çık", "çik", "çuk", "çük",
)

VOICING_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}

TOKEN_RE = re.compile(
    r"[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]{1,25}'[a-zçğıöşü]{1,15}"
    r"|[A-Za-zÇĞİÖŞÜçğıöşü]{1,6}(?:\.[A-Za-zÇĞİÖŞÜçğıöşü]{1,6})*\.[a-zçğıöşü]{1,10}"
    r"|[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+"
)
VALID_TR_LOWER_RE = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
UPPER_ABBREV_RE = re.compile(r"^[A-ZÇĞİÖŞÜ]{2,10}$")


_TR_MAP = {chr(c): chr(c).lower() for c in range(ord("A"), ord("Z") + 1)}
_TR_MAP.update({
    "I": "ı", "Ç": "ç", "Ğ": "ğ", "İ": "i", "Ö": "ö",
    "Ş": "ş", "Ü": "ü", "Â": "â", "Î": "î", "Û": "û",
})
TR_LOWER_TABLE = str.maketrans(_TR_MAP)


def tr_lower(s: str) -> str:
    return s.translate(TR_LOWER_TABLE)


def last_vowel(w: str) -> str:
    for c in reversed(w):
        if c in VOWELS:
            return c
    return ""


def _harmony_vowels(lv: str) -> tuple[str, str, str, str]:
    """Returns (acc, dat, gen, loc_v) for a Turkish last vowel."""
    if lv in ("a", "ı", "â"):
        return "ı", "a", "ın", "a"
    if lv in ("e", "i", "î"):
        return "i", "e", "in", "e"
    if lv in ("o", "u", "û"):
        return "u", "a", "un", "a"
    return "ü", "e", "ün", "e"


def _build_watch_candidates() -> dict:
    """Builds exact active tr.dic stems, inflection watch-sets, and abbreviation sets."""
    active_stems = set()
    active_lower_stems = set()

    with open("/root/tr.dic", encoding="utf-8") as f:
        first_line = f.readline()
        if not first_line.strip().isdigit():
            stem = first_line.strip().split("/")[0].split("\t")[0]
            if stem:
                active_stems.add(stem)
                ls = tr_lower(stem)
                if VALID_TR_LOWER_RE.match(ls):
                    active_lower_stems.add(ls)
        for line in f:
            stem = line.strip().split("/")[0].split("\t")[0]
            if not stem:
                continue
            active_stems.add(stem)
            ls = tr_lower(stem)
            if VALID_TR_LOWER_RE.match(ls):
                active_lower_stems.add(ls)

    with open("/root/colab_ambiguous_candidates.json", encoding="utf-8") as f:
        colab_ambig = json.load(f)
    colab_voicing = {tr_lower(w) for w in colab_ambig.get("voicing_candidates", [])} & active_lower_stems
    colab_palatal = {tr_lower(w) for w in colab_ambig.get("palatal_l_candidates", [])} & active_lower_stems
    colab_p3sg = {tr_lower(w) for w in colab_ambig.get("compound_p3sg_candidates", [])} & active_lower_stems

    with open("/root/custom_abbreviations.json", encoding="utf-8") as f:
        custom_abbrevs = json.load(f)
    with open("/root/tdk_kisaltmalar_2026.json", encoding="utf-8") as f:
        tdk_kisaltmalar = json.load(f)

    abbrev_set = set()
    tdk_abbrev_set = set()
    for item in custom_abbrevs:
        lem = (item.get("lemma") or "").strip()
        if lem:
            abbrev_set.add(lem)
    for item in tdk_kisaltmalar.get("kayitlar", []):
        k = (item.get("kisaltma") or "").strip()
        if k:
            abbrev_set.add(k)
            tdk_abbrev_set.add(k)

    # 1. Voicing candidates (active lowercase stems ending in p/ç/t/k)
    voicing_items = []
    alpha_stems = sorted(w for w in active_lower_stems if len(w) >= 3)
    for w in alpha_stems:
        if w[-1] not in VOICING_MAP:
            continue
        if w not in colab_voicing:
            if w.endswith(TRIVIAL_VOICING_SUFFIXES):
                continue
            if (w.endswith("mak") or w.endswith("mek")) and w not in NOUN_ENDS_EXCL:
                continue
        lv = last_vowel(w)
        if not lv:
            continue
        acc, dat, gen, _ = _harmony_vowels(lv)
        if w.endswith("nk"):
            voiced_stem = w[:-1] + "g"
        else:
            voiced_stem = w[:-1] + VOICING_MAP[w[-1]]
        forms_a = [voiced_stem + acc, voiced_stem + dat, voiced_stem + gen]
        forms_b = [w + acc, w + dat, w + gen]
        voicing_items.append({
            "stem": w,
            "in_colab": w in colab_voicing,
            "forms_A": forms_a,
            "forms_B": forms_b,
        })

    # 2. InverseHarmony candidates (back-vowel stems ending in l, or loanword consonants, or colab_palatal)
    inverse_items = []
    for w in alpha_stems:
        lv = last_vowel(w)
        if lv not in BACK_VOWELS:
            continue
        is_back_l = w.endswith("l")
        is_loan_cand = (len(w) >= 4 and w[-1] in "tkrbpfns" and lv in ("a", "o", "u", "â", "û"))
        if not (is_back_l or is_loan_cand or w in colab_palatal):
            continue
        # Skip obvious verbs ending in -mak
        if w.endswith("mak") and w not in NOUN_ENDS_EXCL:
            continue
        if lv in ("a", "ı", "â"):
            f_acc, f_dat, f_gen, f_loc = "i", "e", "in", "e"
            b_acc, b_dat, b_gen, b_loc = "ı", "a", "ın", "a"
        else:
            f_acc, f_dat, f_gen, f_loc = "ü", "e", "ün", "e"
            b_acc, b_dat, b_gen, b_loc = "u", "a", "un", "a"

        loc_c = "t" if w[-1] in "fstkçşhp" else "d"
        forms_a = [w + f_acc, w + f_dat, w + f_gen, w + loc_c + f_loc]
        forms_b = [w + b_acc, w + b_dat, w + b_gen, w + loc_c + b_loc]
        if w[-1] in VOICING_MAP:
            vs = (w[:-1] + "g") if w.endswith("nk") else (w[:-1] + VOICING_MAP[w[-1]])
            forms_a.extend([vs + f_acc, vs + f_dat, vs + f_gen])
            forms_b.extend([vs + b_acc, vs + b_dat, vs + b_gen])

        inverse_items.append({
            "stem": w,
            "is_back_l": is_back_l,
            "in_colab": w in colab_palatal,
            "forms_A": forms_a,
            "forms_B": forms_b,
        })

    # 3. CompoundP3sg candidates (active stems len >= 6 ending in ı/i/u/ü)
    p3sg_items = []
    for w in alpha_stems:
        if len(w) < 6 and w not in colab_p3sg:
            continue
        if w[-1] not in "ıiuü":
            continue
        if w[-1] in ("ı", "u"):
            forms_a = [w + "nda", w + "ndan", w + "n" + w[-1], w + "na"]
            forms_b = [w + "da", w + "dan", w + "y" + w[-1], w + "ya"]
        else:
            forms_a = [w + "nde", w + "nden", w + "n" + w[-1], w + "ne"]
            forms_b = [w + "de", w + "den", w + "y" + w[-1], w + "ye"]
        p3sg_items.append({
            "stem": w,
            "in_colab": w in colab_p3sg,
            "forms_A": forms_a,
            "forms_B": forms_b,
        })

    watch_words = set(active_lower_stems)
    for group in (voicing_items, inverse_items, p3sg_items):
        for item in group:
            watch_words.update(item["forms_A"])
            watch_words.update(item["forms_B"])

    return {
        "active_stems": active_stems,
        "active_lower_stems": active_lower_stems,
        "abbrev_set": abbrev_set,
        "tdk_abbrev_set": tdk_abbrev_set,
        "voicing_items": voicing_items,
        "inverse_items": inverse_items,
        "p3sg_items": p3sg_items,
        "watch_words": watch_words,
    }


def _hunspell_rejected(words: list[str], dict_path: str = "/root/tr") -> set[str]:
    """Runs hunspell -l in batches and returns the set of rejected tokens."""
    rejected = set()
    batch_size = 50000
    for i in range(0, len(words), batch_size):
        batch = words[i : i + batch_size]
        proc = subprocess.run(
            ["hunspell", "-d", dict_path, "-l"],
            input="\n".join(batch) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout.splitlines():
            w = line.strip()
            if w:
                rejected.add(w)
    return rejected


@app.function(
    image=miner_image,
    cpu=2.0,
    memory=8192,
    timeout=600,
    secrets=[modal.Secret.from_name("huggingface")],
)
def mine_full_shard(shard_path: str, max_docs_per_shard: int = 100000) -> bytes:
    """Scans up to max_docs_per_shard clean Turkish docs from one FineWeb-2 tur_Latn parquet shard."""
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download

    t0 = time.time()
    watch = _build_watch_candidates()
    active_lower = watch["active_lower_stems"]
    abbrev_set = watch["abbrev_set"]
    watch_words = watch["watch_words"]

    local_file = hf_hub_download(
        repo_id="HuggingFaceFW/fineweb-2",
        filename=shard_path,
        repo_type="dataset",
    )
    pf = pq.ParquetFile(local_file)

    lower_counts = Counter()
    cap_counts = Counter()
    abbrev_inflections = Counter()
    proper_inflections = Counter()
    snippets = defaultdict(list)

    docs_scanned = 0
    docs_kept = 0
    total_tokens = 0
    max_snippet_keys = 100000
    snippet_doc_limit = min(15000, max_docs_per_shard)
    combining_marks = ("\u0307", "\u0302", "\u0308", "\u0327", "\u0306")

    for batch in pf.iter_batches(batch_size=10000, columns=["text", "language_score"]):
        texts = batch.column("text").to_pylist()
        scores = batch.column("language_score").to_pylist()
        for text, score in zip(texts, scores):
            docs_scanned += 1
            if score is not None and score < 0.99:
                continue
            if not text:
                continue
            docs_kept += 1

            if any(cm in text for cm in combining_marks):
                text = unicodedata.normalize("NFC", text)
                if "\u0307" in text:
                    text = text.replace("\u0307", "")
            if "’" in text or "‘" in text:
                text = text.replace("’", "'").replace("‘", "'")

            if docs_kept <= snippet_doc_limit:
                for m in TOKEN_RE.finditer(text):
                    tok = m.group(0)
                    if "'" in tok:
                        prefix = tok.split("'", 1)[0]
                        if prefix in abbrev_set or UPPER_ABBREV_RE.match(prefix):
                            abbrev_inflections[tok] += 1
                        elif len(prefix) >= 2 and prefix[0].isupper():
                            proper_inflections[tok] += 1
                        total_tokens += 1
                        continue
                    if "." in tok:
                        abbrev_inflections[tok] += 1
                        total_tokens += 1
                        continue
                    tlen = len(tok)
                    if tlen < 2 or tlen > 32:
                        continue
                    lt = tok.translate(TR_LOWER_TABLE)
                    lower_counts[lt] += 1
                    total_tokens += 1
                    if tok[0].isupper():
                        cap_counts[lt] += 1
                    if tok in abbrev_set:
                        abbrev_inflections[tok] += 1
                    if tlen >= 4 and lt not in active_lower:
                        if lt in snippets:
                            if len(snippets[lt]) < 2:
                                s_ctx = text[max(0, m.start() - 70) : min(len(text), m.end() + 70)]
                                snippets[lt].append(" ".join(s_ctx.split()))
                        elif len(snippets) < max_snippet_keys:
                            s_ctx = text[max(0, m.start() - 70) : min(len(text), m.end() + 70)]
                            snippets[lt].append(" ".join(s_ctx.split()))
            else:
                for tok in TOKEN_RE.findall(text):
                    if "'" in tok:
                        prefix = tok.split("'", 1)[0]
                        if prefix in abbrev_set or UPPER_ABBREV_RE.match(prefix):
                            abbrev_inflections[tok] += 1
                        elif len(prefix) >= 2 and prefix[0].isupper():
                            proper_inflections[tok] += 1
                        total_tokens += 1
                        continue
                    if "." in tok:
                        abbrev_inflections[tok] += 1
                        total_tokens += 1
                        continue
                    tlen = len(tok)
                    if tlen < 2 or tlen > 32:
                        continue
                    lt = tok.translate(TR_LOWER_TABLE)
                    lower_counts[lt] += 1
                    total_tokens += 1
                    if tok[0].isupper():
                        cap_counts[lt] += 1
                    if tok in abbrev_set:
                        abbrev_inflections[tok] += 1

            if docs_kept % 25000 == 0:
                print(f"  [{shard_path}] {docs_kept:,}/{max_docs_per_shard:,} docs ({total_tokens:,} tokens, {time.time() - t0:.1f}s)")
            if docs_kept >= max_docs_per_shard:
                break
        if docs_kept >= max_docs_per_shard:
            break

    try:
        os.remove(local_file)
    except OSError:
        pass

    # Filter unique keys once at shard end
    valid_lower = Counter()
    for w, c in lower_counts.items():
        if not VALID_TR_LOWER_RE.match(w):
            continue
        if len(w) >= 3 and any(w[i] == w[i + 1] == w[i + 2] for i in range(len(w) - 2)):
            continue
        valid_lower[w] = c

    char_counts = Counter()
    for w, c in valid_lower.items():
        for ch in w:
            char_counts[ch] += c

    watch_counts = {w: valid_lower[w] for w in watch_words if w in valid_lower}
    kept_lower = {w: c for w, c in valid_lower.items() if c >= 3}
    kept_caps = {w: cap_counts[w] for w in kept_lower if w in cap_counts}
    kept_abbrevs = {w: c for w, c in abbrev_inflections.items() if c >= 2}
    kept_propers = {
        w: c for w, c in proper_inflections.most_common(80000) if c >= 3
    }

    # Keep snippets for words with shard count >= 5 (top 10,000 by freq)
    top_unrec = sorted(
        ((w, valid_lower[w]) for w in snippets if valid_lower.get(w, 0) >= 5),
        key=lambda x: x[1],
        reverse=True,
    )[:10000]
    kept_snippets = {w: snippets[w] for w, _ in top_unrec}

    elapsed = time.time() - t0
    print(
        f"[OK] {shard_path}: {docs_kept:,}/{docs_scanned:,} docs | "
        f"{total_tokens:,} tokens | {len(kept_lower):,} lower(>=3) in {elapsed:.1f}s"
    )

    payload = {
        "shard_path": shard_path,
        "docs_scanned": docs_scanned,
        "docs_kept": docs_kept,
        "total_tokens": total_tokens,
        "char_counts": dict(char_counts),
        "watch_counts": watch_counts,
        "lower_counts": kept_lower,
        "cap_counts": kept_caps,
        "abbrev_inflections": kept_abbrevs,
        "proper_inflections": kept_propers,
        "snippets": kept_snippets,
    }
    return gzip.compress(pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL), compresslevel=5)


@app.function(
    image=miner_image,
    cpu=4.0,
    memory=32768,
    timeout=1800,
)
def run_full_sweep(shards: list[str], max_docs_per_shard: int = 100000) -> dict[str, bytes]:
    """Fans out all shards, merges counters, runs Hunspell checks, and returns 4 gzipped JSON blobs."""
    t0 = time.time()
    watch = _build_watch_candidates()

    total_docs_scanned = 0
    total_docs_kept = 0
    total_tokens = 0

    char_counts = Counter()
    watch_counts = Counter()
    lower_counts = Counter()
    cap_counts = Counter()
    abbrev_inflections = Counter()
    proper_inflections = Counter()
    merged_snippets = defaultdict(list)

    for idx, blob in enumerate(mine_full_shard.map(shards, itertools.repeat(max_docs_per_shard)), 1):
        data = pickle.loads(gzip.decompress(blob))
        total_docs_scanned += data["docs_scanned"]
        total_docs_kept += data["docs_kept"]
        total_tokens += data["total_tokens"]
        char_counts.update(data["char_counts"])
        watch_counts.update(data["watch_counts"])
        lower_counts.update(data["lower_counts"])
        cap_counts.update(data["cap_counts"])
        abbrev_inflections.update(data["abbrev_inflections"])
        proper_inflections.update(data["proper_inflections"])
        for w, snips in data["snippets"].items():
            if len(merged_snippets[w]) < 3:
                for s in snips:
                    if len(merged_snippets[w]) < 3 and s not in merged_snippets[w]:
                        merged_snippets[w].append(s)
        del data
        if idx % 5 == 0 or idx == len(shards):
            print(
                f"  [Merge {idx}/{len(shards)}] tokens={total_tokens:,} | "
                f"unique_lower={len(lower_counts):,} | abbrev_inf={len(abbrev_inflections):,}"
            )

    # Prune lower_counts to freq >= 5 + all active_lower_stems
    active_lower = watch["active_lower_stems"]
    freq_ge5 = {w: c for w, c in lower_counts.items() if c >= 5}
    stem_freqs = {w: watch_counts.get(w, 0) for w in active_lower}

    zero_freq_stems = sum(1 for c in stem_freqs.values() if c == 0)
    low_freq_1_2 = sum(1 for c in stem_freqs.values() if 1 <= c <= 2)
    low_freq_3_9 = sum(1 for c in stem_freqs.values() if 3 <= c <= 9)
    freq_10_plus = sum(1 for c in stem_freqs.values() if c >= 10)

    # 1. Hunspell check across all watch_set inflections
    all_watch_forms = set()
    for group_key in ("voicing_items", "inverse_items", "p3sg_items"):
        for item in watch[group_key]:
            all_watch_forms.update(item["forms_A"])
            all_watch_forms.update(item["forms_B"])

    # Also check observed abbrev inflections (count >= 3) + standard locatives for all abbrev_set
    obs_abbrev_forms = [w for w, c in abbrev_inflections.items() if c >= 3]
    abbrev_std_forms = set(obs_abbrev_forms)
    for a in watch["abbrev_set"]:
        if "." not in a and "'" not in a and len(a) >= 2:
            for suf in ("da", "de", "ta", "te", "a", "e", "ya", "ye", "ın", "in", "un", "ün", "nın", "nin", "nun", "nün"):
                abbrev_std_forms.add(f"{a}'{suf}")

    watch_forms_list = sorted(all_watch_forms | abbrev_std_forms)
    print(f"[*] Running Hunspell on {len(watch_forms_list):,} inflection watch forms...")
    rejected_watch = _hunspell_rejected(watch_forms_list)

    def _build_evidence(items, extra_keys=()):
        out = []
        for item in items:
            c_a = sum(watch_counts.get(f, 0) for f in item["forms_A"])
            c_b = sum(watch_counts.get(f, 0) for f in item["forms_B"])
            h_a = [f not in rejected_watch for f in item["forms_A"]]
            h_b = [f not in rejected_watch for f in item["forms_B"]]
            rec = {
                "stem": item["stem"],
                "stem_freq": watch_counts.get(item["stem"], 0),
                "forms_A": item["forms_A"],
                "count_A": c_a,
                "hunspell_A": h_a,
                "forms_B": item["forms_B"],
                "count_B": c_b,
                "hunspell_B": h_b,
            }
            for k in extra_keys:
                rec[k] = item[k]
            out.append(rec)
        return out

    voicing_evidence = _build_evidence(watch["voicing_items"], ("in_colab",))
    inverse_evidence = _build_evidence(watch["inverse_items"], ("is_back_l", "in_colab"))
    p3sg_evidence = _build_evidence(watch["p3sg_items"], ("in_colab",))

    # Build per-abbreviation observed suffix distribution + Hunspell status
    abbrev_by_base = defaultdict(lambda: {"bare_freq": 0, "suffix_counts": {}, "hunspell_accepted": {}})
    for tok, c in abbrev_inflections.items():
        if "'" in tok:
            base, suf = tok.split("'", 1)
            abbrev_by_base[base]["suffix_counts"][suf] = c
            abbrev_by_base[base]["hunspell_accepted"][suf] = tok not in rejected_watch
        elif "." in tok:
            idx_dot = tok.rfind(".")
            base, suf = tok[: idx_dot + 1], tok[idx_dot + 1 :]
            if suf:
                abbrev_by_base[base]["suffix_counts"][f".{suf}"] = c
                abbrev_by_base[base]["hunspell_accepted"][f".{suf}"] = tok not in rejected_watch
            else:
                abbrev_by_base[tok]["bare_freq"] += c
        else:
            abbrev_by_base[tok]["bare_freq"] += c

    # Ensure all TDK abbreviations and top custom abbreviations have locative Hunspell status recorded
    abbrev_records = []
    seen_abbrevs = set(abbrev_by_base.keys()) | watch["tdk_abbrev_set"]
    for base in sorted(seen_abbrevs):
        info = abbrev_by_base[base]
        loc_hunspell = {}
        if "." not in base and "'" not in base and len(base) >= 2:
            for suf in ("da", "de", "ta", "te"):
                loc_hunspell[suf] = f"{base}'{suf}" not in rejected_watch
        total_inf = sum(info["suffix_counts"].values())
        if base in watch["tdk_abbrev_set"] or base in watch["abbrev_set"] or total_inf >= 5:
            abbrev_records.append({
                "abbrev": base,
                "in_tdk": base in watch["tdk_abbrev_set"],
                "in_custom_abbrevs": base in watch["abbrev_set"],
                "bare_freq": info["bare_freq"],
                "total_inflected_freq": total_inf,
                "suffix_counts": dict(sorted(info["suffix_counts"].items(), key=lambda x: -x[1])[:12]),
                "hunspell_locative": loc_hunspell,
                "hunspell_observed": info["hunspell_accepted"],
            })

    # 2. Hunspell check on top lowercase words (freq >= 10) -> top 25,000 unrecognized with context
    lower_ge10 = [w for w, c in lower_counts.most_common() if c >= 10]
    print(f"[*] Running Hunspell on {len(lower_ge10):,} lowercase tokens (freq >= 10)...")
    rejected_lower = _hunspell_rejected(lower_ge10)

    unrecognized_with_context = []
    for w in lower_ge10:
        if w not in rejected_lower:
            continue
        c = lower_counts[w]
        cap_c = cap_counts.get(w, 0)
        unrecognized_with_context.append({
            "word": w,
            "freq": c,
            "cap_ratio": round(cap_c / c, 3),
            "snippets": merged_snippets.get(w, [])[:3],
        })
        if len(unrecognized_with_context) >= 25000:
            break

    # 3. Hunspell check on proper_inflections (count >= 5) & abbrev_inflections (count >= 3)
    proper_ge5 = [w for w, c in proper_inflections.most_common() if c >= 5]
    print(f"[*] Running Hunspell on {len(proper_ge5):,} proper-noun inflections & {len(obs_abbrev_forms):,} abbrev inflections...")
    rejected_proper = _hunspell_rejected(proper_ge5)

    proper_entities = defaultdict(lambda: {"total_freq": 0, "rejected_freq": 0, "suffixes": {}, "rejected_examples": []})
    for tok in proper_ge5:
        base, suf = tok.split("'", 1)
        c = proper_inflections[tok]
        ent = proper_entities[base]
        ent["total_freq"] += c
        ent["suffixes"][suf] = ent["suffixes"].get(suf, 0) + c
        if tok in rejected_proper:
            ent["rejected_freq"] += c
            if len(ent["rejected_examples"]) < 6:
                ent["rejected_examples"].append({"form": tok, "freq": c})

    rejected_proper_list = [
        {"entity": base, **info}
        for base, info in sorted(proper_entities.items(), key=lambda x: -x[1]["rejected_freq"])
        if info["rejected_freq"] >= 5
    ][:15000]

    rejected_abbrev_list = [
        {"form": tok, "freq": abbrev_inflections[tok], "in_abbrev_set": tok.split("'")[0].split(".")[0] in watch["abbrev_set"]}
        for tok in obs_abbrev_forms
        if tok in rejected_watch
    ]
    rejected_abbrev_list.sort(key=lambda x: -x["freq"])

    elapsed = time.time() - t0
    stats = {
        "shards_scanned": len(shards),
        "docs_scanned": total_docs_scanned,
        "docs_kept": total_docs_kept,
        "total_tokens": total_tokens,
        "unique_lower_ge5": len(freq_ge5),
        "active_lower_stems": len(active_lower),
        "stem_freq_buckets": {
            "zero": zero_freq_stems,
            "freq_1_2": low_freq_1_2,
            "freq_3_9": low_freq_3_9,
            "freq_10_plus": freq_10_plus,
        },
        "elapsed_s": round(elapsed, 1),
    }
    print(f"[DONE] Cloud sweep & merge completed in {elapsed:.1f}s: {json.dumps(stats)}")

    def _gz_json(obj) -> bytes:
        return gzip.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"), compresslevel=6)

    return {
        "fineweb2_full_vocab_freq.json.gz": _gz_json({
            "stats": stats,
            "char_counts": dict(char_counts.most_common()),
            "stem_freqs": stem_freqs,
            "vocab_ge5": freq_ge5,
            "cap_ge5": {w: cap_counts[w] for w in freq_ge5 if w in cap_counts},
        }),
        "step1_corpus_inflection_evidence.json": _gz_json({
            "stats": stats,
            "voicing": voicing_evidence,
            "inverse_harmony": inverse_evidence,
            "compound_p3sg": p3sg_evidence,
            "abbreviations": abbrev_records,
        }),
        "step1_mined_entities_abbrevs.json": _gz_json({
            "stats": stats,
            "rejected_proper_entities": rejected_proper_list,
            "rejected_abbrev_inflections": rejected_abbrev_list[:10000],
        }),
        "step1_unrecognized_with_context.json": _gz_json({
            "stats": stats,
            "candidates": unrecognized_with_context,
        }),
    }


def get_available_shards() -> list[str]:
    url = "https://huggingface.co/api/datasets/HuggingFaceFW/fineweb-2"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return sorted(
        s["rfilename"]
        for s in data.get("siblings", [])
        if "tur_Latn/train" in s.get("rfilename", "") and s.get("rfilename", "").endswith(".parquet")
    )


@app.local_entrypoint()
def main(max_shards: int = 30, max_docs_per_shard: int = 100000):
    shards = get_available_shards()[:max_shards]
    print("=" * 88)
    print(f"TURKSPELL STEP 1A: FINEWEB-2 SWEEP ({len(shards)} Shards x {max_docs_per_shard:,} docs/shard)")
    print("=" * 88)

    t0 = time.time()
    blobs = run_full_sweep.remote(shards, max_docs_per_shard=max_docs_per_shard)

    out_dir = Path("raw_data")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Save fineweb2_full_vocab_freq.json.gz directly as .gz; decompress the other 3 to .json
    gz_path = out_dir / "fineweb2_full_vocab_freq.json.gz"
    gz_path.write_bytes(blobs["fineweb2_full_vocab_freq.json.gz"])
    print(f"  Saved {gz_path} ({gz_path.stat().st_size / (1024*1024):.2f} MB)")

    summary_stats = None
    for fname in (
        "step1_corpus_inflection_evidence.json",
        "step1_mined_entities_abbrevs.json",
        "step1_unrecognized_with_context.json",
    ):
        raw_bytes = gzip.decompress(blobs[fname])
        fpath = out_dir / fname
        fpath.write_bytes(raw_bytes)
        print(f"  Saved {fpath} ({len(raw_bytes) / (1024*1024):.2f} MB)")
        if fname == "step1_corpus_inflection_evidence.json":
            parsed = json.loads(raw_bytes.decode("utf-8"))
            summary_stats = parsed["stats"]
            print(
                f"    Voicing candidates: {len(parsed['voicing']):,} | "
                f"InverseHarmony: {len(parsed['inverse_harmony']):,} | "
                f"CompoundP3sg: {len(parsed['compound_p3sg']):,} | "
                f"Abbreviations: {len(parsed['abbreviations']):,}"
            )

    if summary_stats:
        print("\n" + "-" * 88)
        print(f"Docs Kept: {summary_stats['docs_kept']:,} / {summary_stats['docs_scanned']:,}")
        print(f"Total Tokens: {summary_stats['total_tokens']:,}")
        print(f"Unique Lowercase Words (freq >= 5): {summary_stats['unique_lower_ge5']:,}")
        print(f"Active tr.dic Lowercase Stem Buckets: {summary_stats['stem_freq_buckets']}")
        print(f"Total Wall Time: {time.time() - t0:.1f}s")
        print("=" * 88)
