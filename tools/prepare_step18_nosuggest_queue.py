"""
tools/prepare_step18_nosuggest_queue.py
=======================================
Step 18 Phase 18A — Step 1:
Builds zero-leakage dev suite & multi-track NoSuggest / typo-stem audit queue
exclusively from repository data & FineWeb-2 (1.12B tokens).

Does NOT read c:\\gemini\\turkspell-benchmarks.
Does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.

Saves:
  - raw_data/step18_dev_suite.json
  - raw_data/step18_queue.json

Usage:
  python tools/prepare_step18_nosuggest_queue.py
"""
from __future__ import annotations

import gzip
import json
import random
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
UNIV_DICT = str(ROOT / "dist" / "turkspell-universal" / "tr")
TDK_DICT = str(ROOT / "dist" / "turkspell-tdk" / "tr")

DEV_OUT = ROOT / "raw_data" / "step18_dev_suite.json"
QUEUE_OUT = ROOT / "raw_data" / "step18_queue.json"

NS_CHAR = "∰"
HATS = set("âîûÂÎÛ")
DEHAT = str.maketrans("âîûÂÎÛ", "aiuAIU")
DIACRITIC_DROP = str.maketrans("çğıöşü", "cgiosu")

# Turkish-Q keyboard adjacency map (lowercase)
TRQ_ADJ = {
    "q": "wa", "w": "qes", "e": "wrd", "r": "etf", "t": "ryg", "y": "tuh",
    "u": "yıj", "ı": "uok", "o": "ıpl", "p": "oğş", "ğ": "püi", "ü": "ği",
    "a": "qwsz", "s": "awedxz", "d": "serfcx", "f": "drtgvc", "g": "ftyhbv",
    "h": "gyujnb", "j": "huıkm", "k": "jıolöm", "l": "kopşçö", "ş": "lpğiç",
    "i": "ğş",
    "z": "asx", "x": "zsdc", "c": "xdfv", "v": "cfgb", "b": "vghn",
    "n": "bhjm", "m": "njkö", "ö": "mklç", "ç": "ölş",
}


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def has_hat(s: str) -> bool:
    return any(c in HATS for c in s)


def hunspell_rejects(dict_path: str, words: list[str]) -> set[str]:
    if not words:
        return set()
    rej: set[str] = set()
    chunk = 5000
    for i in range(0, len(words), chunk):
        batch = words[i : i + chunk]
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


def hunspell_suggest_batched(dict_path: str, words: list[str], chunk_size: int = 500) -> dict[str, list[str]]:
    sugs: dict[str, list[str]] = {}
    unique_words = list(dict.fromkeys(words))
    for i in range(0, len(unique_words), chunk_size):
        batch = unique_words[i : i + chunk_size]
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
                if key and key not in sugs:
                    sugs[key] = [s.strip() for s in parts[1].split(",") if s.strip()] if len(parts) > 1 else []
            elif line.startswith(("#", "?")):
                hdr = line.split()
                key = cur if cur is not None else (hdr[1] if len(hdr) > 1 else "")
                if key and key not in sugs:
                    sugs[key] = []
            elif line.startswith(("*", "+", "-")):
                if cur and cur not in sugs:
                    sugs[cur] = ["__ACCEPTED__"]
        for w in batch:
            sugs.setdefault(w, [])
    return sugs


def hunspell_morph_stems(dict_path: str, words: list[str]) -> dict[str, list[str]]:
    stems: dict[str, list[str]] = {}
    unique_words = list(dict.fromkeys(words))
    for i in range(0, len(unique_words), 2000):
        batch = unique_words[i : i + 2000]
        proc = subprocess.run(
            ["hunspell", "-d", dict_path, "-m"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            toks = line.split()
            w = toks[0]
            st_list = stems.setdefault(w, [])
            for t in toks[1:]:
                if t.startswith("st:"):
                    st = t[3:]
                    if st not in st_list:
                        st_list.append(st)
    return stems


def build_ed1_neighbors(low_stems: list[str], high_stems: dict[str, int]) -> dict[str, tuple[str, int]]:
    """Fast deletion-index Levenshtein distance-1 lookup against high-freq stems."""
    # Exact-length deletion index for substitutions & deletions/insertions
    exact_set = high_stems
    del_index: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for w, f in high_stems.items():
        if len(w) < 2:
            continue
        for i in range(len(w)):
            key = w[:i] + w[i + 1 :]
            del_index[key].append((w, f))
    # Keep top 3 highest-freq per bucket for speed
    for k in list(del_index.keys()):
        if len(del_index[k]) > 3:
            del_index[k].sort(key=lambda x: -x[1])
            del_index[k] = del_index[k][:3]

    best: dict[str, tuple[str, int]] = {}
    for w in low_stems:
        n = len(w)
        if n < 2:
            continue
        top: tuple[str, int] | None = None

        # Case 1: w is deletion of a high-freq word (len(high) == n + 1) -> lookup w in del_index
        for cand, cf in del_index.get(w, ()):
            if cand != w and (top is None or cf > top[1]):
                top = (cand, cf)

        # Case 2: w has 1 extra char vs high-freq word (len(high) == n - 1) OR 1 sub (len(high) == n)
        for i in range(n):
            d = w[:i] + w[i + 1 :]
            cf = exact_set.get(d)
            if cf is not None and d != w and (top is None or cf > top[1]):
                top = (d, cf)
            for cand, cf2 in del_index.get(d, ()):
                if cand != w and (top is None or cf2 > top[1]):
                    top = (cand, cf2)

        # Case 3: adjacent transposition
        for i in range(n - 1):
            if w[i] == w[i + 1]:
                continue
            tr = w[:i] + w[i + 1] + w[i] + w[i + 2 :]
            cf = exact_set.get(tr)
            if cf is not None and tr != w and (top is None or cf > top[1]):
                top = (tr, cf)

        if top is not None:
            best[w] = top
    return best


def main() -> None:
    t0 = time.time()
    rng = random.Random(20261225)

    print("[*] Loading FineWeb-2 freq, authority sets, and Step 14 artifacts...")
    fw2_data = json.loads(gzip.open(ROOT / "raw_data" / "fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8").read())
    stem_freqs: dict[str, int] = fw2_data["stem_freqs"]
    vocab_ge5: dict[str, int] = fw2_data["vocab_ge5"]
    cap_ge5: dict[str, int] = fw2_data.get("cap_ge5", {})

    def get_fw2(w: str) -> int:
        wl = tr_lower(w)
        return max(stem_freqs.get(w, 0), stem_freqs.get(wl, 0), vocab_ge5.get(wl, 0))

    tdk_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "tdk_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}
    dd_words = {tr_lower(w.strip()) for w in (ROOT / "raw_data" / "dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines() if w.strip()}
    bs_lex = json.loads((ROOT / "lexicons" / "bilim_sanat_lexicon.json").read_text(encoding="utf-8"))
    bs_words = {tr_lower(e.get("lemma", "")) for e in bs_lex if e.get("lemma")}
    ca_lex = json.loads((ROOT / "lexicons" / "custom_abbreviations.json").read_text(encoding="utf-8"))
    ca_lower = {tr_lower(e.get("lemma", "")) for e in ca_lex if e.get("lemma")}
    cn_lex = json.loads((ROOT / "lexicons" / "custom_names.json").read_text(encoding="utf-8"))
    prot_stems: set[str] = set(json.loads((ROOT / "raw_data" / "step14_protected_stems.json").read_text(encoding="utf-8")))

    # Parse universal tr.dic
    dic_lines = (ROOT / "dist" / "turkspell-universal" / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
    dic_map: dict[str, str] = {}
    for l in dic_lines:
        if not l.strip():
            continue
        h, fl = (l.split("/", 1) + [""])[:2]
        dic_map[h] = fl

    # 1. Build raw_data/step18_dev_suite.json
    print("[*] Building raw_data/step18_dev_suite.json...")
    s14 = json.loads((ROOT / "raw_data" / "step14_dev_suite.json").read_text(encoding="utf-8"))
    dev_pairs = list(s14["pairs"])
    reg_pairs = list(s14["regression_pairs"])
    seen_typos = {p["typo"] for p in dev_pairs}

    # New slice A: clean_fw2_ed1_natural (1,500 pairs from Top-5,000 FW2 common lowercase words)
    top_fw2_candidates = [
        (w, f) for w, f in vocab_ge5.items()
        if f >= 1000 and 4 <= len(w) <= 12 and w.islower() and w.isalpha() and w in dic_map and not has_hat(w)
    ]
    top_fw2_candidates.sort(key=lambda x: -x[1])
    top_fw2_candidates = top_fw2_candidates[:5000]
    rng.shuffle(top_fw2_candidates)

    cand_typos: list[tuple[str, str, int]] = []
    seen_cand = set(seen_typos)
    for target, freq in top_fw2_candidates:
        if len(cand_typos) >= 6000:
            break
        modes = ["adj", "del", "trans"]
        if any(c in "çğıöşü" for c in target):
            modes.append("diac")
        mode = rng.choice(modes)
        typo = None
        if mode == "diac":
            t = target.translate(DIACRITIC_DROP)
            if t != target:
                typo = t
        elif mode == "del" and len(target) >= 5:
            pos = rng.randrange(1, len(target))
            typo = target[:pos] + target[pos + 1 :]
        elif mode == "trans" and len(target) >= 4:
            pos = rng.randrange(0, len(target) - 1)
            if target[pos] != target[pos + 1]:
                typo = target[:pos] + target[pos + 1] + target[pos] + target[pos + 2 :]
        else:
            adj_positions = [i for i, ch in enumerate(target) if ch in TRQ_ADJ]
            if adj_positions:
                pos = rng.choice(adj_positions)
                rep = rng.choice(TRQ_ADJ[target[pos]])
                typo = target[:pos] + rep + target[pos + 1 :]
        if typo and typo != target and typo not in seen_cand and typo.isalpha():
            seen_cand.add(typo)
            cand_typos.append((typo, target, freq))

    rej_nat = hunspell_rejects(UNIV_DICT, [t for t, _, _ in cand_typos])
    nat_slice: list[dict] = []
    for typo, target, freq in cand_typos:
        if typo in rej_nat:
            nat_slice.append({"typo": typo, "target": target, "slice": "clean_fw2_ed1_natural", "freq": freq})
            seen_typos.add(typo)
            if len(nat_slice) >= 1500:
                break

    # New slice B: tdk_circumflex_compound_guard (500 pairs from raw_data/tdk_words.txt)
    tdk_hat_cands = []
    for w in sorted(tdk_words):
        if " " not in w and w.isalpha() and has_hat(w):
            u = w.translate(DEHAT)
            if u != w and u not in tdk_words and u not in seen_typos:
                tdk_hat_cands.append((u, w))
    acc_hat_set = set(w for _, w in tdk_hat_cands) - hunspell_rejects(TDK_DICT, [w for _, w in tdk_hat_cands])
    rej_unhat_set = hunspell_rejects(TDK_DICT, [u for u, _ in tdk_hat_cands])
    hat_guard = [(u, w) for u, w in tdk_hat_cands if w in acc_hat_set and u in rej_unhat_set]
    rng.shuffle(hat_guard)
    hat_guard = hat_guard[:250]

    tdk_two_word = []
    for w in sorted(tdk_words):
        parts = w.split()
        if len(parts) == 2 and all(p.isalpha() and len(p) >= 2 for p in parts):
            joined = parts[0] + parts[1]
            if joined not in tdk_words and joined not in dd_words and joined not in seen_typos:
                tdk_two_word.append((joined, w))
    rng.shuffle(tdk_two_word)
    tdk_two_word_sub = tdk_two_word[:2000]
    rej_joined = hunspell_rejects(UNIV_DICT, [j for j, _ in tdk_two_word_sub])
    comp_parts = list({p for _, w in tdk_two_word_sub for p in w.split()})
    rej_comp_parts = hunspell_rejects(UNIV_DICT, comp_parts)
    comp_guard = [
        (j, w) for j, w in tdk_two_word_sub
        if j in rej_joined and all(p not in rej_comp_parts for p in w.split())
    ][:250]

    guard_slice: list[dict] = []
    for typo, target in hat_guard:
        guard_slice.append({"typo": typo, "target": target, "slice": "tdk_circumflex_compound_guard", "sub": "circumflex", "freq": get_fw2(target)})
        seen_typos.add(typo)
    for typo, target in comp_guard:
        guard_slice.append({"typo": typo, "target": target, "slice": "tdk_circumflex_compound_guard", "sub": "compound", "freq": get_fw2(target)})
        seen_typos.add(typo)

    all_dev_pairs = dev_pairs + nat_slice + guard_slice
    slice_counts = Counter(p["slice"] for p in all_dev_pairs)
    dev_payload = {
        "meta": {
            "total_pairs": len(all_dev_pairs),
            "slices": dict(slice_counts),
            "guard_circumflex": len(hat_guard),
            "guard_compound": len(comp_guard),
            "regression_pairs": len(reg_pairs),
        },
        "pairs": all_dev_pairs,
        "regression_pairs": reg_pairs,
    }
    DEV_OUT.write_text(json.dumps(dev_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  Saved {DEV_OUT.name}: {len(all_dev_pairs):,} pairs, slices={dict(slice_counts)}")

    # 2. Baseline Hunspell run on non-guard Universal slices to collect empirical Rank-#1 spoilers
    print("[*] Running local baseline Hunspell on dev suite to collect empirical Rank-#1 spoilers...")
    univ_pairs = [p for p in all_dev_pairs if p["slice"] != "tdk_circumflex_compound_guard"]
    sugs = hunspell_suggest_batched(UNIV_DICT, [p["typo"] for p in univ_pairs], chunk_size=500)
    spoiler_wins: Counter[str] = Counter()
    spoiler_examples: dict[str, list[dict]] = defaultdict(list)
    for p in univ_pairs:
        sl = sugs.get(p["typo"], [])
        if not sl or sl[0] == "__ACCEPTED__":
            continue
        tgt = p["target"]
        if tgt in sl[1:10] and sl[0] != tgt:
            win = sl[0]
            if " " in win:
                continue
            spoiler_wins[win] += 1
            if len(spoiler_examples[win]) < 2:
                spoiler_examples[win].append({"typo": p["typo"], "spoiler": win, "gold": tgt, "slice": p["slice"]})

    stem_map = hunspell_morph_stems(UNIV_DICT, list(spoiler_wins.keys()))
    emp_stem_wins: Counter[str] = Counter()
    emp_stem_examples: dict[str, list[dict]] = defaultdict(list)
    for win, cnt in spoiler_wins.items():
        for st in stem_map.get(win, [win]):
            emp_stem_wins[st] += cnt
            for ex in spoiler_examples[win]:
                if len(emp_stem_examples[st]) < 2:
                    emp_stem_examples[st].append(ex)
    print(f"  Empirical non-space Rank-#1 spoilers: {len(spoiler_wins):,} surfaces -> {len(emp_stem_wins):,} stems")

    # 3. Build candidate tracks (all strictly excluding hatted, X, already-NS, protected)
    print("[*] Building deletion-index edit-1 collisions across universal tr.dic...")
    high_stems: dict[str, int] = {}
    low_stems_fw5: list[str] = []
    short_2_5_cands: list[tuple[str, int]] = []
    stray_non_auth: list[tuple[str, int]] = []
    bs_non_tdk: list[dict] = []

    for h, fl in dic_map.items():
        if " " in h or not h.isalpha() or not h.islower():
            continue
        if "X" in fl or NS_CHAR in fl or has_hat(h):
            continue
        fw = get_fw2(h)
        if fw >= 500:
            high_stems[h] = fw
        if h in prot_stems:
            continue
        if h in bs_words and h not in tdk_words:
            bs_non_tdk.append({"stem": h, "fw2": fw})
        if h not in tdk_words and h not in dd_words and h not in bs_words and fw <= 50:
            stray_non_auth.append((h, fw))
        if fw <= 5:
            low_stems_fw5.append(h)
        if 2 <= len(h) <= 5 and fw < 50000:
            short_2_5_cands.append((h, fw))

    t1_neighbors = build_ed1_neighbors(low_stems_fw5, high_stems)
    t3_short_neighbors = build_ed1_neighbors([w for w, _ in short_2_5_cands], high_stems)

    # Track 1: typo_stem_collision (cap to top 700, keeping all in_bs/in_ca/!in_tdk first + top TDK/DD)
    t1_all: list[dict] = []
    for w, (nb, nbfw) in t1_neighbors.items():
        fw = get_fw2(w)
        in_tdk = w in tdk_words
        in_dd = w in dd_words
        in_bs = w in bs_words
        in_ca = w in ca_lower
        prio = 1 if (in_bs or in_ca or not in_tdk) else 0
        t1_all.append({
            "stem": w, "fw2": fw, "neighbor": nb, "neighbor_fw2": nbfw,
            "in_tdk": in_tdk, "in_dd": in_dd, "in_bs": in_bs, "in_ca": in_ca,
            "_prio": prio,
        })
    t1_all.sort(key=lambda x: (-x["_prio"], -x["neighbor_fw2"], x["fw2"]))
    # Always include top 450 priority (bs/ca/non-tdk) + top 250 TDK/DD collisions (up to 700 total)
    t1_prio = [x for x in t1_all if x["_prio"] == 1][:450]
    t1_tdk = [x for x in t1_all if x["_prio"] == 0][:250]
    t1_items = t1_prio + t1_tdk
    # Fill up to 700 if one bucket is smaller
    used_t1 = {x["stem"] for x in t1_items}
    if len(t1_items) < 700:
        for x in t1_all:
            if x["stem"] not in used_t1:
                t1_items.append(x)
                used_t1.add(x["stem"])
                if len(t1_items) >= 700:
                    break
    for x in t1_items:
        x.pop("_prio", None)

    # Track 2: stray_non_authority_lower
    t2_items = []
    for w, fw in sorted(stray_non_auth, key=lambda x: (x[1], x[0])):
        nb_info = t1_neighbors.get(w) or t3_short_neighbors.get(w)
        t2_items.append({
            "stem": w, "fw2": fw,
            "neighbor": nb_info[0] if nb_info else "",
            "neighbor_fw2": nb_info[1] if nb_info else 0,
            "in_tdk": False, "in_dd": False, "in_bs": False, "in_ca": w in ca_lower,
        })

    # Track 3: empirical_short_spoilers
    t3_seen: set[str] = set()
    t3_items: list[dict] = []
    for st, wins in emp_stem_wins.most_common():
        if not st.isalpha() or not st.islower() or has_hat(st) or st in prot_stems:
            continue
        fl = dic_map.get(st, "")
        if not fl or "X" in fl or NS_CHAR in fl:
            continue
        fw = get_fw2(st)
        if fw >= 50000:
            continue
        exs = emp_stem_examples.get(st, [])
        nb = exs[0]["gold"] if exs and " " not in exs[0]["gold"] and exs[0]["gold"] != st else ""
        if not nb and st in t3_short_neighbors:
            nb = t3_short_neighbors[st][0]
        nbfw = get_fw2(nb) if nb else 0
        t3_items.append({
            "stem": st, "fw2": fw, "wins": wins, "source": "empirical_spoiler",
            "neighbor": nb, "neighbor_fw2": nbfw,
            "examples": exs, "in_tdk": st in tdk_words, "in_dd": st in dd_words, "in_bs": st in bs_words,
        })
        t3_seen.add(st)

    short_ratio_cands = []
    for w, fw in short_2_5_cands:
        if w in t3_seen or w not in t3_short_neighbors:
            continue
        nb, nbfw = t3_short_neighbors[w]
        if nbfw >= max(500, 50 * max(1, fw)):
            short_ratio_cands.append((nbfw / max(1, fw), -nbfw, w, fw, nb, nbfw))
    short_ratio_cands.sort(key=lambda x: (-x[0], x[1]))
    for _, _, w, fw, nb, nbfw in short_ratio_cands[:400]:
        t3_items.append({
            "stem": w, "fw2": fw, "wins": 0, "source": "short_50x_ratio",
            "neighbor": nb, "neighbor_fw2": nbfw,
            "examples": [], "in_tdk": w in tdk_words, "in_dd": w in dd_words, "in_bs": w in bs_words,
        })
        t3_seen.add(w)

    # Track 4: non_tdk_buckets (no LLM needed)
    custom_names_non_ns = []
    for e in cn_lex:
        lem = e.get("lemma", "").strip()
        if not lem or "NoSuggest" in e.get("attributes", []) or has_hat(lem) or lem in prot_stems:
            continue
        fw = max(cap_ge5.get(lem, 0), vocab_ge5.get(tr_lower(lem), 0), stem_freqs.get(tr_lower(lem), 0))
        custom_names_non_ns.append({"lemma": lem, "fw2": fw})

    # Deduplicated qwen_items & Bilge-9B-base minimal-pair carrier sentences
    qwen_items: list[dict] = []
    bilge_sents: set[str] = set()
    seen_q: set[str] = set()

    def add_q_item(track: str, rec: dict) -> None:
        st = rec["stem"]
        key = f"{track}:{st}"
        if key in seen_q:
            return
        seen_q.add(key)
        ctx = {
            "fw2": rec["fw2"],
            "neighbor": rec.get("neighbor", ""),
            "neighbor_fw2": rec.get("neighbor_fw2", 0),
            "in_tdk": rec.get("in_tdk", False),
            "in_dd": rec.get("in_dd", False),
            "in_bs": rec.get("in_bs", False),
            "in_ca": rec.get("in_ca", False),
            "wins": rec.get("wins", 0),
        }
        qwen_items.append({"id": key, "track": track, "token": st, "context": ctx})
        # Neutral length-matched carrier sentence frame
        bilge_sents.add(f"Türkçede {st} kelimesi kullanılır.")
        if rec.get("neighbor"):
            bilge_sents.add(f"Türkçede {rec['neighbor']} kelimesi kullanılır.")

    for r in t1_items:
        add_q_item("typo_stem_collision", r)
    for r in t2_items:
        add_q_item("stray_non_authority_lower", r)
    for r in t3_items:
        add_q_item("empirical_short_spoilers", r)

    queue_payload = {
        "meta": {
            "track1_typo_stem_collision": len(t1_items),
            "track2_stray_non_authority_lower": len(t2_items),
            "track3_empirical_short_spoilers": len(t3_items),
            "track3_empirical_only": sum(1 for x in t3_items if x["source"] == "empirical_spoiler"),
            "track3_short50x_only": sum(1 for x in t3_items if x["source"] == "short_50x_ratio"),
            "track4_bs_non_tdk": len(bs_non_tdk),
            "track4_custom_names_non_ns": len(custom_names_non_ns),
            "qwen_items": len(qwen_items),
            "bilge_sentences": len(bilge_sents),
            "elapsed_s": round(time.time() - t0, 1),
        },
        "track1_typo_stem_collision": t1_items,
        "track2_stray_non_authority_lower": t2_items,
        "track3_empirical_short_spoilers": t3_items,
        "track4_non_tdk_buckets": {
            "bilim_sanat_non_tdk": bs_non_tdk,
            "custom_names_non_ns": custom_names_non_ns,
        },
        "qwen_items": qwen_items,
        "bilge_sentences": sorted(bilge_sents),
    }
    QUEUE_OUT.write_text(json.dumps(queue_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {QUEUE_OUT.name}: {json.dumps(queue_payload['meta'], ensure_ascii=False)}")


if __name__ == "__main__":
    main()
