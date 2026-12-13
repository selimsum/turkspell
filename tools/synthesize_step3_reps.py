"""
tools/synthesize_step3_reps.py
==============================
Phase 3C of Turkspell Step 3:
Synthesizes verified generalizable suffix REP rules (false-apostrophe derivational,
ASCII-folded Turkish suffixes, colloquial contractions) + top high-frequency Top-1
word REP fixes from raw_data/step3_qwen4_adjudicated.json.

Ablates rule groups against tests/test_suggestions.py + step2_dev_typos.json,
materializes into scratch/step3_candidate/, and runs out-of-sample Clean benchmarks.
Does NOT modify repo tr.aff / tr.dic / lexicons/extra_rep_rules.json.

Usage:
  python tools/synthesize_step3_reps.py
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
BENCH_DIR = ROOT_DIR.parent / "turkspell-benchmarks"
SCRATCH_CAND_DIR = Path(
    r"C:\Users\selim\.gemini\antigravity\brain\91957ee9-75d0-4f34-9b3a-7c14a9741b8d\scratch\step3_candidate"
)

sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell

FALSE_APOS_REPS = [
    "'ca$ ca", "'ce$ ce", "'ça$ ça", "'çe$ çe",
    "'lı$ lı", "'li$ li", "'lu$ lu", "'lü$ lü",
    "'sız$ sız", "'siz$ siz", "'suz$ suz", "'süz$ süz",
    "'lık$ lık", "'lik$ lik", "'luk$ luk", "'lük$ lük",
    "'lar$ lar", "'ler$ ler",
]

CURATED_ASCII_REPS = [
    "mis$ mış", "mus$ muş", "mıs$ mış",
    "acagini$ acağını", "ecegini$ eceğini",
    "acagim$ acağım", "ecegim$ eceğim",
    "acagiz$ acağız", "ecegiz$ eceğiz",
    "irsiniz$ ırsınız", "asini$ asını",
    "lari$ ları", "larin$ ların", "larina$ larına", "larini$ larını", "larni$ larını",
    "ici$ ıcı", "sini$ sını", "sinda$ sında", "sindan$ sından", "sinin$ sının",
    "ligi$ liği", "lugu$ luğu", "cilik$ çilik",
    "agini$ ağını", "egini$ eğini", "igini$ iğini", "ugunu$ uğunu",
    "mayacagini$ mayacağını", "meyecegini$ meyeceğini",
]


def hunspell_rejected(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    rejected = set()
    for i in range(0, len(words), 50000):
        batch = words[i : i + 50000]
        proc = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-l"],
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


def _run_hunspell_a_chunk(args: tuple[list[str], str, str]) -> dict[str, list[str]]:
    batch, hunspell_bin, dict_str = args
    qset = set(batch)
    out = {}
    proc = subprocess.run(
        [hunspell_bin, "-d", dict_str, "-a"],
        input="\n".join(batch) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("&"):
            parts = line.split(":", 1)
            hdr = parts[0].split()
            if len(hdr) >= 2 and hdr[1] in qset and len(parts) > 1:
                out[hdr[1]] = [s.strip() for s in parts[1].split(",") if s.strip()]
    return out


def hunspell_suggestions(words: list[str], hunspell_bin: str, dict_path: Path, workers: int = 8) -> tuple[dict[str, list[str]], float]:
    res = {w: [] for w in words}
    uniq = list(dict.fromkeys(words))
    dict_str = str(dict_path)
    chunks = [(uniq[i : i + 500], hunspell_bin, dict_str) for i in range(0, len(uniq), 500)]
    t0 = time.perf_counter()
    if len(chunks) <= 1 or workers <= 1:
        for ch in chunks:
            res.update(_run_hunspell_a_chunk(ch))
    else:
        with ThreadPoolExecutor(max_workers=min(workers, len(chunks))) as ex:
            for part in ex.map(_run_hunspell_a_chunk, chunks):
                res.update(part)
    elapsed = time.perf_counter() - t0
    return res, elapsed


def inject_rep_rules(aff_text: str, new_rules: list[str]) -> str:
    """Prepends new_rules cleanly to the REP block of aff_text without duplicates."""
    existing = []
    for line in aff_text.splitlines():
        if line.startswith("REP "):
            parts = line[4:].strip().split()
            if len(parts) >= 2:
                existing.append(" ".join(parts[:2]))
    existing_set = set(existing)
    clean_new = []
    for r in new_rules:
        r_norm = " ".join(r.replace("REP ", "", 1).strip().split())
        if r_norm and r_norm not in existing_set:
            parts = r_norm.split()
            if len(parts) == 2 and parts[0] != parts[1]:
                clean_new.append(r_norm)
                existing_set.add(r_norm)

    all_rep = clean_new + existing
    rep_block = f"REP {len(all_rep)}\n" + "\n".join(f"REP {r}" for r in all_rep) + "\n"
    cleaned_aff = re.sub(r"^REP.*$\n?", "", aff_text, flags=re.MULTILINE)
    return re.sub(
        r"(MAXNGRAMSUGS \d+)\n+",
        lambda m: f"{m.group(1)}\n\n{rep_block}\n",
        cleaned_aff,
        count=1,
    )


def eval_dev_and_reg(dict_path: Path, hunspell_bin: str, dev_data: dict) -> dict:
    reg_pairs = dev_data["regression_pairs"]
    dev_pairs = dev_data["pairs"]
    reg_sugs, _ = hunspell_suggestions([r["typo"] for r in reg_pairs], hunspell_bin, dict_path)
    reg_fails = [r for r in reg_pairs if r["target"] not in reg_sugs.get(r["typo"], [])[: r["max_rank"]]]

    dev_sugs, elapsed_s = hunspell_suggestions([p["typo"] for p in dev_pairs], hunspell_bin, dict_path)
    top1 = top3 = top5 = 0
    mrr = 0.0
    for p in dev_pairs:
        cands = dev_sugs.get(p["typo"], [])
        if p["target"] in cands:
            rank = cands.index(p["target"]) + 1
            mrr += 1.0 / rank
            if rank == 1:
                top1 += 1
            if rank <= 3:
                top3 += 1
            if rank <= 5:
                top5 += 1
    n = len(dev_pairs)
    return {
        "reg_pass": len(reg_pairs) - len(reg_fails),
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails,
        "top1": round(top1 / n * 100, 2),
        "top3": round(top3 / n * 100, 2),
        "top5": round(top5 / n * 100, 2),
        "mrr": round(mrr / n, 4),
        "elapsed_s": round(elapsed_s, 2),
    }


def main():
    hunspell_bin = find_hunspell()
    if not hunspell_bin:
        raise RuntimeError("hunspell binary not found")

    uni_dict = ROOT_DIR / "tr"
    tdk_dict = ROOT_DIR / "dist/turkspell-tdk/tr"
    aff_base = (ROOT_DIR / "tr.aff").read_text(encoding="utf-8")

    with open(ROOT_DIR / "raw_data/step3_qwen4_queue.json", encoding="utf-8") as f:
        queue_by_word = {it["word"]: it for it in json.load(f)["items"]}
    with open(ROOT_DIR / "raw_data/step3_qwen4_adjudicated.json", encoding="utf-8") as f:
        adj_data = json.load(f)
    with open(ROOT_DIR / "raw_data/step2_dev_typos.json", encoding="utf-8") as f:
        dev_data = json.load(f)

    adj_results = adj_data["results"]
    cat_counts = Counter(r.get("category") for r in adj_results)
    print("[*] Qwen4 Adjudication Category Counts:", dict(cat_counts.most_common()))

    # 1. Verify high-confidence corrections against Hunspell
    fix_cats = {"typo", "ascii_diacritic", "circumflex", "merged_clitic", "merged_compound", "colloquial"}
    raw_cands = []
    for r in adj_results:
        cat = r.get("category")
        corr = (r.get("correction") or "").strip()
        w = (r.get("word") or "").strip()
        if cat not in fix_cats or r.get("confidence") != "high" or not corr or w == corr:
            continue
        qinfo = queue_by_word.get(w, {})
        raw_cands.append({
            "word": w,
            "correction": " ".join(corr.split()),
            "category": cat,
            "freq": qinfo.get("freq", 0),
        })

    all_words = [c["word"] for c in raw_cands]
    all_corr_toks = sorted({t for c in raw_cands for t in c["correction"].split()})
    rej_words_uni = hunspell_rejected(all_words, hunspell_bin, uni_dict)
    rej_toks_uni = hunspell_rejected(all_corr_toks, hunspell_bin, uni_dict)
    rej_toks_tdk = hunspell_rejected(all_corr_toks, hunspell_bin, tdk_dict) if Path(f"{tdk_dict}.dic").exists() else set()

    verified = []
    tdk_incompatible = []
    for c in raw_cands:
        if c["word"] not in rej_words_uni:
            continue
        toks = c["correction"].split()
        if not toks or any(t in rej_toks_uni for t in toks):
            continue
        c["tdk_valid"] = not any(t in rej_toks_tdk for t in toks)
        verified.append(c)
        if not c["tdk_valid"]:
            tdk_incompatible.append(c)

    print(f"[*] Verified high-confidence corrections: {len(verified):,} (tdk_valid={len(verified)-len(tdk_incompatible):,})")

    # 2. Mine generalizable suffix REPs from ascii_diacritic & colloquial
    def _mine_suffix_rules(cat_name: str, min_support: int = 3, ascii_only: bool = True) -> list[tuple[str, int]]:
        support = Counter()
        for c in verified:
            if c["category"] != cat_name or " " in c["correction"]:
                continue
            w, dst = c["word"], c["correction"]
            lcp = 0
            while lcp < len(w) and lcp < len(dst) and w[lcp] == dst[lcp]:
                lcp += 1
            src_suf, dst_suf = w[lcp:], dst[lcp:]
            if not (3 <= len(src_suf) <= 12) or not dst_suf or src_suf == dst_suf:
                continue
            if ascii_only and not src_suf.isascii():
                continue
            support[f"{src_suf}$ {dst_suf}"] += 1
        return [(rule, cnt) for rule, cnt in support.most_common() if cnt >= min_support]

    mined_ascii = _mine_suffix_rules("ascii_diacritic", min_support=3, ascii_only=True)
    mined_colloq = _mine_suffix_rules("colloquial", min_support=3, ascii_only=False)
    print(f"[*] Auto-mined suffix rules (>=3 support): ascii={len(mined_ascii)}, colloquial={len(mined_colloq)}")

    ascii_rules = list(dict.fromkeys(CURATED_ASCII_REPS + [r for r, _ in mined_ascii]))
    colloq_rules = [r for r, _ in mined_colloq]

    # 3. Ablate suffix groups on Dev + Regression suite in temp dir
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_path = Path(tmpd)
        shutil.copy2(ROOT_DIR / "tr.dic", tmp_path / "tr.dic")
        shutil.copy2(ROOT_DIR / "tr.aff", tmp_path / "tr.aff")
        base_metrics = eval_dev_and_reg(tmp_path / "tr", hunspell_bin, dev_data)
        print(f"[*] Dev Baseline: Top1={base_metrics['top1']}% MRR={base_metrics['mrr']} Reg={base_metrics['reg_pass']}/{base_metrics['reg_total']} ({base_metrics['elapsed_s']}s)")

        accepted_suffix_rules = []
        for gname, g_rules in [
            ("false_apostrophe", FALSE_APOS_REPS),
            ("ascii_suffixes", ascii_rules),
            ("colloquial_suffixes", colloq_rules),
        ]:
            if not g_rules:
                continue
            cand_aff = inject_rep_rules(aff_base, accepted_suffix_rules + g_rules)
            (tmp_path / "tr.aff").write_text(cand_aff, encoding="utf-8")
            m = eval_dev_and_reg(tmp_path / "tr", hunspell_bin, dev_data)
            print(f"  [Group +{gname} ({len(g_rules)})] Top1={m['top1']}% MRR={m['mrr']} Reg={m['reg_pass']}/{m['reg_total']} ({m['elapsed_s']}s)")
            if m["reg_pass"] >= base_metrics["reg_pass"]:
                accepted_suffix_rules.extend(g_rules)
            else:
                # Filter out individual offending rules using only the 338 regression pairs
                reg_pairs = dev_data["regression_pairs"]
                reg_words = [r["typo"] for r in reg_pairs]
                for rule in g_rules:
                    t_aff = inject_rep_rules(aff_base, accepted_suffix_rules + [rule])
                    (tmp_path / "tr.aff").write_text(t_aff, encoding="utf-8")
                    rs, _ = hunspell_suggestions(reg_words, hunspell_bin, tmp_path / "tr")
                    rpass = sum(1 for r in reg_pairs if r["target"] in rs.get(r["typo"], [])[: r["max_rank"]])
                    if rpass >= base_metrics["reg_pass"]:
                        accepted_suffix_rules.append(rule)
                    else:
                        print(f"    [DROPPED offending suffix REP] {rule}", flush=True)

        # 4. Find remaining Top-1 misses among verified Qwen4 pairs (freq >= 20) -> up to 400 word REPs
        suffix_aff = inject_rep_rules(aff_base, accepted_suffix_rules)
        (tmp_path / "tr.aff").write_text(suffix_aff, encoding="utf-8")
        ver_ge20 = [c for c in sorted(verified, key=lambda x: -x["freq"]) if c["freq"] >= 20]
        ver_sugs, _ = hunspell_suggestions([c["word"] for c in ver_ge20], hunspell_bin, tmp_path / "tr")

        word_reps_uni = []
        word_reps_tdk_safe = []
        word_reps_dropped_solved = 0
        for c in ver_ge20:
            top1_sug = (ver_sugs.get(c["word"], []) or [""])[0]
            if top1_sug == c["correction"]:
                word_reps_dropped_solved += 1
                continue
            rep_str = f"{c['word']} {c['correction'].replace(' ', '_')}"
            if len(word_reps_uni) < 400:
                word_reps_uni.append(rep_str)
                if c["tdk_valid"]:
                    word_reps_tdk_safe.append(rep_str)

        print(f"[*] Word-level Top-1 misses (freq>=20): {len(word_reps_uni)} added (skipped {word_reps_dropped_solved} already Top-1 solved)")

        # Materialize candidate in SCRATCH_CAND_DIR
        if SCRATCH_CAND_DIR.exists():
            shutil.rmtree(SCRATCH_CAND_DIR)
        SCRATCH_CAND_DIR.mkdir(parents=True, exist_ok=True)
        final_aff = inject_rep_rules(aff_base, accepted_suffix_rules + word_reps_uni)
        (SCRATCH_CAND_DIR / "tr.aff").write_text(final_aff, encoding="utf-8")
        shutil.copy2(ROOT_DIR / "tr.dic", SCRATCH_CAND_DIR / "tr.dic")

        cand_metrics = eval_dev_and_reg(SCRATCH_CAND_DIR / "tr", hunspell_bin, dev_data)
        print(f"[*] Dev Step3 Candidate: Top1={cand_metrics['top1']}% MRR={cand_metrics['mrr']} Reg={cand_metrics['reg_pass']}/{cand_metrics['reg_total']} ({cand_metrics['elapsed_s']}s)")

    # 5. Run pytest tests/test_suggestions.py against SCRATCH_CAND_DIR
    env = dict(os.environ)
    env["TURKSPELL_DICT"] = str(SCRATCH_CAND_DIR / "tr")
    py_res = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_suggestions.py"],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print("\n--- pytest tests/test_suggestions.py on step3_candidate ---")
    print(py_res.stdout[-600:])
    if py_res.returncode != 0:
        print(py_res.stderr)

    # 6. Out-of-sample Clean benchmark comparison (Current tr vs step3_candidate)
    bench_comparison = {}
    if BENCH_DIR.exists():
        sys.path.insert(0, str(BENCH_DIR))
        from benchmark.config import DATASETS
        from benchmark.runner import evaluate_spellchecker
        from benchmark.suites import get_suite
        from benchmark.suites.base import load_csv_pairs
        from benchmark.reporter import format_results_table

        dicts = {
            "Current (Step2 tr)": str(uni_dict),
            "Step3 Candidate": str(SCRATCH_CAND_DIR / "tr"),
        }
        subsets = {
            "Mukayese V1 (Clean)": load_csv_pairs(DATASETS["mukayese_v1_clean"]),
            "Mukayese V2 (Clean)": load_csv_pairs(DATASETS["mukayese_v2_clean"]),
            "Deep Affixation": load_csv_pairs(DATASETS["curated_deep_affix"]),
            "Proper Nouns (Combined)": get_suite("proper_nouns").get_subsets()["Proper Nouns & Apostrophe (Combined)"],
        }
        v3_subs = get_suite("v3").get_subsets()
        for k in v3_subs:
            if "Flagship TDK" in k or "Dual-Standard" in k:
                subsets[k] = v3_subs[k]

        for sname, rows in subsets.items():
            bench_comparison[sname] = {}
            for dname, dbase in dicts.items():
                res = evaluate_spellchecker(dict_base=dbase, rows=rows, sample_size=1000, seed=42, evaluate_suggestions=True)
                bench_comparison[sname][dname] = res
            print(format_results_table(bench_comparison[sname], sname))

    # 7. Save proposed REPs & report
    proposed_path = ROOT_DIR / "raw_data/step3_proposed_reps.json"
    with open(proposed_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "category_counts": dict(cat_counts),
                "verified_count": len(verified),
                "suffix_reps": [f"REP {r}" for r in accepted_suffix_rules],
                "word_reps_tdk_safe": [f"REP {r}" for r in word_reps_tdk_safe],
                "word_reps_universal_all": [f"REP {r}" for r in word_reps_uni],
                "dev_baseline": base_metrics,
                "dev_step3": cand_metrics,
                "benchmarks": {
                    s: {dn: dv.get("metrics", dv) for dn, dv in dm.items()}
                    for s, dm in bench_comparison.items()
                },
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    Path(ROOT_DIR / "reports").mkdir(parents=True, exist_ok=True)
    md_lines = [
        "# Turkspell Step 3 Report: Qwen4 Typo Adjudication & Compact `REP` Synthesis",
        "",
        "## 1. Qwen4-35B-A3B-FP8 Adjudication Summary",
        f"- **Queue Adjudicated**: {len(adj_results):,} / {len(queue_by_word):,}",
        f"- **Verified High-Confidence Corrections**: {len(verified):,}",
        f"- **Category Breakdown**: " + ", ".join(f"`{k}`: {v:,}" for k, v in cat_counts.most_common()),
        "",
        "## 2. Synthesized `REP` Rules",
        f"- **Generalizable Suffix `REP`s**: {len(accepted_suffix_rules)} (false-apostrophe, ASCII-folded suffixes, colloquial)",
        f"- **High-Frequency Word `REP`s (Top-1 misses, freq >= 20)**: {len(word_reps_uni)} (`{len(word_reps_tdk_safe)}` TDK-safe)",
        "",
        "## 3. Dev Typo Suite (4,000 Pairs)",
        f"- **Baseline (post-Step 2)**: Top-1 `{base_metrics['top1']}%` | Top-5 `{base_metrics['top5']}%` | MRR `{base_metrics['mrr']}` | Reg `{base_metrics['reg_pass']}/{base_metrics['reg_total']}` | Time `{base_metrics['elapsed_s']}s`",
        f"- **Step 3 Candidate**: Top-1 **`{cand_metrics['top1']}%`** | Top-5 **`{cand_metrics['top5']}%`** | MRR **`{cand_metrics['mrr']}`** | Reg `{cand_metrics['reg_pass']}/{cand_metrics['reg_total']}` | Time `{cand_metrics['elapsed_s']}s`",
        "",
        "## 4. Out-of-Sample Clean Benchmarks (Current Step2 `tr` → Step3 Candidate)",
        "| Benchmark | Metric | Current (`tr`) | Step3 Candidate | Delta |",
        "|---|---|---:|---:|---:|",
    ]
    for sname, dm in bench_comparison.items():
        m0 = dm["Current (Step2 tr)"]["metrics"]
        m1 = dm["Step3 Candidate"]["metrics"]
        md_lines.append(
            f"| **{sname}** | Top-1 / Top-5 / MRR | "
            f"`{m0.get('top1', 0):.2f}%` / `{m0.get('top5', 0):.2f}%` / `{m0.get('mrr', 0):.3f}` | "
            f"**`{m1.get('top1', 0):.2f}%` / `{m1.get('top5', 0):.2f}%` / `{m1.get('mrr', 0):.3f}`** | "
            f"`{m1.get('top1', 0)-m0.get('top1', 0):+.2f}` / `{m1.get('top5', 0)-m0.get('top5', 0):+.2f} pp` / `{m1.get('mrr', 0)-m0.get('mrr', 0):+.3f}` |"
        )
    md_lines.append("")
    (ROOT_DIR / "reports/step3_qwen4_typo_and_rep_report.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"[DONE] Saved {proposed_path} and reports/step3_qwen4_typo_and_rep_report.md")


if __name__ == "__main__":
    main()
