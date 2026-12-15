"""
tools/modal_step7_nosuggest_sweep.py
====================================
Step 7 Phase 7A (Review-Only):
Category-aware NOSUGGEST (∰) sweep & Suggestion-Spoiler attribution across
the 4,000-pair FineWeb-2 Dev Typo Suite + 338 regression pairs on Modal CPU.

Categories tested:
  - abbrevs (custom_abbreviations.json)
  - names (custom_names.json)
  - bilim_sanat (bilim_sanat_lexicon.json)
  - lower_short (len <= 6 lowercase non-X alpha stems)
  - lower_all (all lowercase non-X alpha stems)

Saves:
  - raw_data/step7_nosuggest_sweep_results.json
  - reports/step7_nosuggest_sweep_report.md

Does NOT modify tools/build.py, tr.dic, tr.aff, or lexicons/.
Usage:
  modal run tools/modal_step7_nosuggest_sweep.py
"""

import gzip
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step7-nosuggest-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("tr.aff", "/root/tr.aff")
    .add_local_file("tr.dic", "/root/tr.dic")
    .add_local_file("raw_data/fineweb2_full_vocab_freq.json.gz", "/root/fineweb2_full_vocab_freq.json.gz")
    .add_local_file("raw_data/step2_dev_typos.json", "/root/step2_dev_typos.json")
    .add_local_file("lexicons/custom_abbreviations.json", "/root/custom_abbreviations.json")
    .add_local_file("lexicons/custom_names.json", "/root/custom_names.json")
    .add_local_file("lexicons/bilim_sanat_lexicon.json", "/root/bilim_sanat_lexicon.json")
)

VALID_TR_LOWER_RE = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
VOICING_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}

PARADIGM_NOMINAL_SUFFIXES = (
    "a", "e", "ı", "i", "u", "ü",
    "da", "de", "ta", "te",
    "dan", "den", "tan", "ten",
    "lar", "ler", "ları", "leri", "ların", "lerin", "larda", "lerde", "lardan", "lerden",
    "ın", "in", "un", "ün", "nın", "nin", "nun", "nün",
    "sı", "si", "su", "sü", "yı", "yi", "yu", "yü",
    "lık", "lik", "luk", "lük", "lı", "li", "lu", "lü",
    "cı", "ci", "cu", "cü", "sız", "siz", "suz", "süz",
)

PARADIGM_VERBAL_SUFFIXES = (
    "dı", "di", "du", "dü", "tı", "ti", "tu", "tü",
    "ıyor", "iyor", "uyor", "üyor", "yor",
    "mış", "miş", "muş", "müş",
    "acak", "ecek", "mak", "mek", "ma", "me",
    "ar", "er", "ır", "ir", "ur", "ür",
)

CORE_UNIT_PROTECTED = {
    "cm", "mm", "km", "dm", "nm", "ml", "cl", "dl", "hl", "lt", "sn",
    "kg", "gr", "mg", "dg", "cg", "dk", "yy", "kr", "krş", "tl",
    "vb", "vs", "dr", "prof", "doç", "av", "vb.", "dr.", "prof.",
}


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def _parse_hunspell_a(stdout: str, query_words: list[str]) -> dict[str, list[str]]:
    sugs = {w: [] for w in query_words}
    query_set = set(query_words)
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("&"):
            parts = line.split(":", 1)
            header = parts[0].split()
            if len(header) >= 2:
                w = header[1]
                if w in query_set and len(parts) > 1:
                    sugs[w] = [s.strip() for s in parts[1].split(",") if s.strip()]
        elif line.startswith("#"):
            parts = line.split()
            if len(parts) >= 2 and parts[1] in query_set:
                sugs[parts[1]] = []
    return sugs


def _paradigm_freq(w: str, cutoff: int, stem_freqs: dict, vocab_ge5: dict) -> int:
    wl = tr_lower(w)
    tot = max(stem_freqs.get(w, 0), stem_freqs.get(wl, 0), vocab_ge5.get(wl, 0))
    if tot >= cutoff:
        return tot
    for suf in PARADIGM_NOMINAL_SUFFIXES:
        tot += vocab_ge5.get(wl + suf, 0)
        if tot >= cutoff:
            return tot
    if wl.endswith(("mak", "mek")):
        root = wl[:-3]
        for suf in PARADIGM_VERBAL_SUFFIXES:
            tot += vocab_ge5.get(root + suf, 0)
            if tot >= cutoff:
                return tot
    else:
        for suf in PARADIGM_VERBAL_SUFFIXES[:6]:
            tot += vocab_ge5.get(wl + suf, 0)
            if tot >= cutoff:
                return tot
    if wl and wl[-1] in VOICING_MAP:
        vs = (wl[:-1] + "g") if wl.endswith("nk") else (wl[:-1] + VOICING_MAP[wl[-1]])
        for suf in ("a", "e", "ı", "i", "u", "ü", "ın", "in", "un", "ün", "ım", "im", "um", "üm"):
            tot += vocab_ge5.get(vs + suf, 0)
            if tot >= cutoff:
                return tot
    return tot


@app.function(
    image=sweep_image,
    cpu=2.0,
    memory=2048,
    timeout=600,
)
def evaluate_nosuggest_config(cfg: dict) -> dict:
    work_dir = Path("/tmp/work_step7")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    aff_text = Path("/root/tr.aff").read_text(encoding="utf-8")
    dic_lines = Path("/root/tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)

    with gzip.open("/root/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw2 = json.load(f)
    vocab_ge5: dict = fw2["vocab_ge5"]
    cap_ge5: dict = fw2["cap_ge5"]
    stem_freqs: dict = fw2["stem_freqs"]

    abbrevs_set = {x["lemma"].strip() for x in json.loads(Path("/root/custom_abbreviations.json").read_text(encoding="utf-8")) if x.get("lemma")}
    names_set = {x["lemma"].strip() for x in json.loads(Path("/root/custom_names.json").read_text(encoding="utf-8")) if x.get("lemma")}
    bilim_set = {tr_lower(x["lemma"].strip()) for x in json.loads(Path("/root/bilim_sanat_lexicon.json").read_text(encoding="utf-8")) if x.get("lemma")}

    with open("/root/step2_dev_typos.json", encoding="utf-8") as f:
        dev_data = json.load(f)
    dev_pairs = dev_data["pairs"]
    reg_pairs = dev_data["regression_pairs"]

    # Protect every stem/target appearing in regression tests & core units
    protected_tokens = set(CORE_UNIT_PROTECTED)
    for r in reg_pairs:
        for tok in r["target"].split():
            tl = tr_lower(tok)
            protected_tokens.add(tok)
            protected_tokens.add(tl)

    # Category cutoffs (None means disabled; integer means tag if freq < cutoff, where cutoff=1 == freq==0)
    abbr_lt = cfg.get("abbrevs_lt")
    name_lt = cfg.get("names_lt")
    bilim_lt = cfg.get("bilim_lt")
    lshort_lt = cfg.get("lower_short_lt")
    lall_lt = cfg.get("lower_all_lt")

    new_dic = [dic_lines[0]]
    ns_added = 0
    ns_by_cat = Counter()

    def _entity_freq(stem: str) -> int:
        sl = tr_lower(stem)
        return max(cap_ge5.get(stem, 0), vocab_ge5.get(stem, 0), vocab_ge5.get(sl, 0), stem_freqs.get(sl, 0))

    for raw_line in dic_lines[1:]:
        line = raw_line.rstrip("\r\n")
        if not line:
            new_dic.append(raw_line)
            continue
        main_part, tab_sep, morph_part = line.partition("\t")
        if "/" in main_part:
            stem, flags = main_part.split("/", 1)
        else:
            stem, flags = main_part, ""

        sl = tr_lower(stem)
        can_tag = (
            "∰" not in flags
            and "X" not in flags
            and stem not in protected_tokens
            and sl not in protected_tokens
            and not (len(stem) == 1 and stem.isupper())
            and " " not in stem
        )

        if can_tag:
            tagged_cat = None
            if abbr_lt is not None and stem in abbrevs_set:
                if _entity_freq(stem) < abbr_lt:
                    tagged_cat = "abbrevs"
            elif name_lt is not None and (stem in names_set or (stem[0:1].isupper() and sl in {tr_lower(x) for x in names_set})):
                if _entity_freq(stem) < name_lt:
                    tagged_cat = "names"
            elif bilim_lt is not None and sl in bilim_set and stem.islower():
                if _paradigm_freq(stem, bilim_lt, stem_freqs, vocab_ge5) < bilim_lt:
                    tagged_cat = "bilim"
            elif stem.islower() and VALID_TR_LOWER_RE.match(stem) and len(stem) >= 3:
                if lall_lt is not None:
                    if _paradigm_freq(stem, lall_lt, stem_freqs, vocab_ge5) < lall_lt:
                        tagged_cat = "lower_all"
                elif lshort_lt is not None and len(stem) <= 6:
                    if _paradigm_freq(stem, lshort_lt, stem_freqs, vocab_ge5) < lshort_lt:
                        tagged_cat = "lower_short"

            if tagged_cat:
                flags = flags + "∰"
                ns_added += 1
                ns_by_cat[tagged_cat] += 1

        rebuilt = f"{stem}/{flags}" if flags else stem
        if tab_sep:
            rebuilt = f"{rebuilt}\t{morph_part}"
        new_dic.append(rebuilt + "\n")

    (work_dir / "tr.aff").write_text(aff_text, encoding="utf-8")
    (work_dir / "tr.dic").write_text("".join(new_dic), encoding="utf-8")

    # 1. Benchmark 4,000 dev typos
    dev_words = [p["typo"] for p in dev_pairs]
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["hunspell", "-d", str(work_dir / "tr"), "-a"],
        input="\n".join(dev_words) + "\n",
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    elapsed_s = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"hunspell -a failed: {proc.stderr}")

    sugs = _parse_hunspell_a(proc.stdout, dev_words)

    slice_stats = {}
    top1 = top3 = top5 = 0
    mrr_sum = 0.0
    n = len(dev_pairs)
    spoilers_all = []
    near_miss_spoilers = []

    for p in dev_pairs:
        sl = p["slice"]
        st = slice_stats.setdefault(sl, {"n": 0, "top1": 0, "top3": 0, "top5": 0, "mrr_sum": 0.0})
        st["n"] += 1
        cand = sugs.get(p["typo"], [])
        target = p["target"]
        if target in cand:
            rank = cand.index(target) + 1
            rr = 1.0 / rank
            mrr_sum += rr
            st["mrr_sum"] += rr
            if rank == 1:
                top1 += 1
                st["top1"] += 1
            else:
                if cand:
                    near_miss_spoilers.append((cand[0], p["typo"], target, rank))
            if rank <= 3:
                top3 += 1
                st["top3"] += 1
            if rank <= 5:
                top5 += 1
                st["top5"] += 1
        if cand and cand[0] != target:
            spoilers_all.append((cand[0], p["typo"], target))

    per_slice = {
        sl: {
            "top1": round(st["top1"] / st["n"] * 100, 2),
            "top3": round(st["top3"] / st["n"] * 100, 2),
            "top5": round(st["top5"] / st["n"] * 100, 2),
            "mrr": round(st["mrr_sum"] / st["n"], 4),
        }
        for sl, st in slice_stats.items()
    }

    # 2. Regression pairs
    reg_words = [r["typo"] for r in reg_pairs]
    proc_reg = subprocess.run(
        ["hunspell", "-d", str(work_dir / "tr"), "-a"],
        input="\n".join(reg_words) + "\n",
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    reg_sugs = _parse_hunspell_a(proc_reg.stdout, reg_words)
    reg_pass = 0
    reg_fails = []
    for r in reg_pairs:
        cand = reg_sugs.get(r["typo"], [])
        if r["target"] in cand[: r["max_rank"]]:
            reg_pass += 1
        else:
            reg_fails.append({"typo": r["typo"], "target": r["target"], "got": cand[:3]})

    # 3. Spoiler Attribution on baseline only
    spoiler_report = None
    if cfg["name"] == "baseline":
        all_sp_words = sorted({w for w, _, _ in spoilers_all if " " not in w})
        pm = subprocess.run(
            ["hunspell", "-d", str(work_dir / "tr"), "-m"],
            input="\n".join(all_sp_words) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        word_to_stem = {}
        for l in pm.stdout.splitlines():
            parts = l.strip().split()
            if len(parts) >= 2:
                w = parts[0]
                for tok in parts[1:]:
                    if tok.startswith("st:") and w not in word_to_stem:
                        word_to_stem[w] = tok[3:]
                        break

        def _cat_stem(st: str) -> str:
            if not st:
                return "multiword_or_unattributed"
            stl = tr_lower(st)
            if st in abbrevs_set:
                return "abbrev"
            if st in names_set:
                return "name"
            if stl in bilim_set:
                return "bilim_sanat"
            fq = max(stem_freqs.get(st, 0), stem_freqs.get(stl, 0), vocab_ge5.get(stl, 0))
            if fq == 0:
                return "lower_zero_freq"
            if fq < 50:
                return "lower_lt50"
            return "lower_common"

        all_cat_cnt = Counter()
        near_cat_cnt = Counter()
        stem_wins = Counter()
        stem_examples = {}
        for sp_w, typ, tgt in spoilers_all:
            st = word_to_stem.get(sp_w, "")
            cat = _cat_stem(st)
            all_cat_cnt[cat] += 1
            key = f"{st or sp_w} [{cat}]"
            stem_wins[key] += 1
            if key not in stem_examples:
                stem_examples[key] = f"{typ} -> {sp_w} (want {tgt})"
        for sp_w, typ, tgt, rk in near_miss_spoilers:
            st = word_to_stem.get(sp_w, "")
            near_cat_cnt[_cat_stem(st)] += 1

        spoiler_report = {
            "total_rank1_misses": len(spoilers_all),
            "near_misses_rank2_to_10": len(near_miss_spoilers),
            "all_category_counts": dict(all_cat_cnt.most_common()),
            "near_miss_category_counts": dict(near_cat_cnt.most_common()),
            "top_40_spoilers": [
                {"stem_cat": k, "wins": v, "sample": stem_examples[k]}
                for k, v in stem_wins.most_common(40)
            ],
        }

    return {
        "name": cfg["name"],
        "cfg": cfg,
        "nosuggest_added": ns_added,
        "ns_by_cat": dict(ns_by_cat),
        "top1": round(top1 / n * 100, 2),
        "top3": round(top3 / n * 100, 2),
        "top5": round(top5 / n * 100, 2),
        "mrr": round(mrr_sum / n, 4),
        "elapsed_s": round(elapsed_s, 2),
        "per_slice": per_slice,
        "reg_pass": reg_pass,
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails[:10],
        "spoiler_report": spoiler_report,
    }


def build_configs() -> list[dict]:
    return [
        {"name": "baseline"},
        {"name": "abbrevs_0", "abbrevs_lt": 1},
        {"name": "abbrevs_lt50", "abbrevs_lt": 50},
        {"name": "abbrevs_lt200", "abbrevs_lt": 200},
        {"name": "names_0", "names_lt": 1},
        {"name": "names_lt50", "names_lt": 50},
        {"name": "names_lt200", "names_lt": 200},
        {"name": "bilim_0", "bilim_lt": 1},
        {"name": "bilim_lt20", "bilim_lt": 20},
        {"name": "lower_short_0", "lower_short_lt": 1},
        {"name": "lower_short_lt20", "lower_short_lt": 20},
        {"name": "lower_all_0", "lower_all_lt": 1},
        {"name": "combo_zero", "abbrevs_lt": 1, "names_lt": 1, "bilim_lt": 1, "lower_short_lt": 1},
        {"name": "combo_conservative", "abbrevs_lt": 50, "names_lt": 50, "bilim_lt": 1, "lower_short_lt": 1},
        {"name": "combo_balanced", "abbrevs_lt": 200, "names_lt": 200, "bilim_lt": 20, "lower_short_lt": 20},
        {"name": "combo_full_zero", "abbrevs_lt": 200, "names_lt": 200, "bilim_lt": 20, "lower_all_lt": 1},
    ]


@app.local_entrypoint()
def main():
    t0 = time.time()
    cfgs = build_configs()
    print(f"Launching {len(cfgs)} NOSUGGEST ablation configs on Modal CPU...")
    results = list(evaluate_nosuggest_config.map(cfgs))

    base = next(r for r in results if r["name"] == "baseline")
    spoiler = base.get("spoiler_report") or {}

    out_json = Path("raw_data/step7_nosuggest_sweep_results.json")
    out_json.write_text(json.dumps({"results": results, "spoiler_report": spoiler}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Sort leaderboard
    ranked = sorted(results, key=lambda r: (-r["top1"], -r["mrr"], -r["reg_pass"]))

    md = [
        "# Turkspell Step 7 Phase 7A Report: Category-Aware `NOSUGGEST` (`∰`) & Suggestion-Spoiler Audit",
        "",
        "> **Status**: Phase 7A evaluation complete on post-Step-6 `tr.aff` / `tr.dic` (review-only; `tools/build.py` and `lexicons/` NOT modified yet).",
        "",
        f"Evaluated **16 configurations** on Modal CPU across the **4,000-pair FineWeb-2 Dev Typo Suite** + **{base['reg_total']} regression pairs** in `{time.time() - t0:.1f}s`.",
        "",
        "## 1. Category-Aware `NOSUGGEST` Ablation Results (Ranked by Top-1)",
        "| Config | +`∰` Added | Top-1 (%) | Δ Top-1 | Top-3 (%) | Top-5 (%) | MRR | Reg Pass | Time (s) | Empirical Top-1 | EditOps Top-1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in ranked:
        dt1 = r["top1"] - base["top1"]
        emp = r["per_slice"].get("empirical", {}).get("top1", 0.0)
        ed = r["per_slice"].get("edit_ops", {}).get("top1", 0.0)
        md.append(
            f"| `{r['name']}` | {r['nosuggest_added']:,} | **{r['top1']:.2f}%** | `{dt1:+.2f}` | "
            f"{r['top3']:.2f}% | {r['top5']:.2f}% | {r['mrr']:.4f} | {r['reg_pass']}/{r['reg_total']} | "
            f"{r['elapsed_s']:.1f}s | {emp:.2f}% | {ed:.2f}% |"
        )

    md.extend([
        "",
        "## 2. Baseline Rank-#1 Suggestion-Spoiler Attribution (`baseline`)",
        f"- **Total Dev Rank-#1 Misses**: `{spoiler.get('total_rank1_misses', 0):,}` (of which near-misses where true target is rank #2–#10: **`{spoiler.get('near_misses_rank2_to_10', 0):,}`**)",
        f"- **All Rank-#1 Spoilers by Stem Category**: `{spoiler.get('all_category_counts', {})}`",
        f"- **Near-Miss (#2–#10) Spoilers by Stem Category**: `{spoiler.get('near_miss_category_counts', {})}`",
        "",
        "### Top 30 Spoiler Stems Costing Rank-#1 Slots",
        "| Rank | Stem [Category] | Rank-1 Wins | Example (`typo -> spoiler`) |",
        "|---:|---|---:|---|",
    ])
    for i, sp in enumerate(spoiler.get("top_40_spoilers", [])[:30], 1):
        md.append(f"| {i} | `{sp['stem_cat']}` | {sp['wins']} | `{sp['sample']}` |")

    out_md = Path("reports/step7_nosuggest_sweep_report.md")
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {out_json} and {out_md} in {time.time() - t0:.1f}s")
    print("\nTop 8 Configs:")
    for r in ranked[:8]:
        print(f"  {r['name']:<20} +NS={r['nosuggest_added']:6,} Top1={r['top1']:.2f}% ({r['top1']-base['top1']:+.2f}) MRR={r['mrr']:.4f} Reg={r['reg_pass']}/{r['reg_total']}")
    print("\nNear-miss spoilers by category:", spoiler.get("near_miss_category_counts", {}))
