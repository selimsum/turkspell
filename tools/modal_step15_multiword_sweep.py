"""
tools/modal_step15_multiword_sweep.py
=====================================
Step 15 Phase 15A (Review-Only):
Runs parallel Modal CPU ablation sweeps over the 8,645-pair zero-leakage
Step 14 Dev Suite + 338 regression pairs across 7 multi-word .dic hygiene
and MAXNGRAMSUGS configurations:
  1. baseline
  2. nosuggest_all_multi
  3. prune_compositional_only
  4. prune_all_multi_keep_custom
  5. prune_all_multi
  6. nosuggest_all_multi_ngram4
  7. prune_all_multi_ngram4

Does NOT modify any workspace dictionary, build script, lexicon, or test file.
Saves raw_data/step15_multiword_sweep_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step15_multiword_sweep.py
"""
from __future__ import annotations

import json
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

app = modal.App("turkspell-step15-multiword-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/tr.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/tr.dic")
    .add_local_file("raw_data/step14_dev_suite.json", "/root/step14_dev_suite.json")
    .add_local_file("lexicons/custom_names.json", "/root/custom_names.json")
    .add_local_file("lexicons/custom_abbreviations.json", "/root/custom_abbreviations.json")
)


def _tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def _parse_hunspell_a(stdout: str, query_words: list[str]) -> dict[str, list[str]]:
    sugs: dict[str, list[str]] = {w: [] for w in query_words}
    word_idx = 0
    num_words = len(query_words)
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            word_idx += 1
            continue
        if line.startswith("@"):
            continue
        cur = query_words[word_idx] if word_idx < num_words else None
        if line.startswith("&"):
            parts = line.split(":", 1)
            hdr = parts[0].split()
            orig = hdr[1] if len(hdr) > 1 else cur
            key = cur if cur in sugs else orig
            if key and not sugs.get(key) and len(parts) > 1:
                sugs[key] = [s.strip() for s in parts[1].split(",") if s.strip()]
        elif line.startswith(("#", "?")):
            hdr = line.split()
            orig = hdr[1] if len(hdr) > 1 else cur
            key = cur if cur in sugs else orig
            if key and key not in sugs:
                sugs[key] = []
    return sugs


def _mutate_aff(aff_text: str, maxngramsugs: int | None) -> str:
    if maxngramsugs is None:
        return aff_text
    out_lines: list[str] = []
    for line in aff_text.splitlines():
        if line.startswith("MAXNGRAMSUGS "):
            out_lines.append(f"MAXNGRAMSUGS {maxngramsugs}")
        else:
            out_lines.append(line)
    return "\n".join(out_lines) + "\n"


def _mutate_dic(
    dic_lines: list[str],
    mode: str,
    aff_text: str,
    work_dir: Path,
    custom_exact: set[str],
    custom_folded: set[str],
) -> tuple[str, dict]:
    body = [raw.rstrip("\r\n") for raw in dic_lines[1:] if raw.strip()]
    if mode == "baseline":
        multi_count = sum(1 for l in body if " " in l.split("\t", 1)[0].split("/", 1)[0])
        multi_ns = sum(
            1
            for l in body
            if " " in l.split("\t", 1)[0].split("/", 1)[0]
            and "/" in l.split("\t", 1)[0]
            and "∰" in l.split("\t", 1)[0].split("/", 1)[1]
        )
        content = "\n".join([str(len(body))] + body) + "\n"
        return content, {
            "dic_entries": len(body),
            "multi_kept": multi_count,
            "multi_nosuggest": multi_ns,
            "multi_pruned": 0,
        }

    single_lines: list[str] = []
    multi_lines: list[str] = []
    for l in body:
        stem = l.split("\t", 1)[0].split("/", 1)[0]
        if " " in stem:
            multi_lines.append(l)
        else:
            single_lines.append(l)

    rejected_tokens: set[str] = set()
    if mode == "prune_compositional_only":
        comp_tokens = sorted(
            {tok for l in multi_lines for tok in l.split("\t", 1)[0].split("/", 1)[0].split()}
        )
        (work_dir / "single.aff").write_text(aff_text, encoding="utf-8")
        (work_dir / "single.dic").write_text(
            "\n".join([str(len(single_lines))] + single_lines) + "\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["hunspell", "-d", str(work_dir / "single"), "-i", "UTF-8", "-l"],
            input="\n".join(comp_tokens) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        rejected_tokens = {w.strip() for w in proc.stdout.splitlines() if w.strip()}

    def _add_nosuggest(line: str) -> tuple[str, bool]:
        main_part, tab_sep, morph_part = line.partition("\t")
        if "/" in main_part:
            stem, flags = main_part.split("/", 1)
        else:
            stem, flags = main_part, ""
        added = False
        if "∰" not in flags and "X" not in flags:
            flags = flags + "∰"
            added = True
        rebuilt = f"{stem}/{flags}" if flags else stem
        if tab_sep:
            rebuilt = f"{rebuilt}\t{morph_part}"
        return rebuilt, added

    kept_body: list[str] = []
    multi_kept = 0
    multi_ns = 0
    multi_pruned = 0

    for l in body:
        stem = l.split("\t", 1)[0].split("/", 1)[0]
        if " " not in stem:
            kept_body.append(l)
            continue

        keep = False
        if mode == "nosuggest_all_multi":
            keep = True
        elif mode == "prune_compositional_only":
            keep = any(tok in rejected_tokens for tok in stem.split())
        elif mode == "prune_all_multi_keep_custom":
            keep = stem in custom_exact or _tr_lower(stem) in custom_folded
        elif mode == "prune_all_multi":
            keep = False
        else:
            raise ValueError(f"Unknown dic mode: {mode}")

        if not keep:
            multi_pruned += 1
            continue

        multi_kept += 1
        updated, has_ns_added = _add_nosuggest(l)
        if has_ns_added or ("/" in updated.split("\t", 1)[0] and "∰" in updated.split("\t", 1)[0].split("/", 1)[1]):
            multi_ns += 1
        kept_body.append(updated)

    content = "\n".join([str(len(kept_body))] + kept_body) + "\n"
    return content, {
        "dic_entries": len(kept_body),
        "multi_kept": multi_kept,
        "multi_nosuggest": multi_ns,
        "multi_pruned": multi_pruned,
    }


@app.function(
    image=sweep_image,
    cpu=4.0,
    memory=2048,
    timeout=1200,
)
def evaluate_step15_config(cfg: dict) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    t_start = time.time()
    work_dir = Path("/tmp/work_step15")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    aff_text = Path("/root/tr.aff").read_text(encoding="utf-8")
    dic_lines = Path("/root/tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)
    dev_data = json.loads(Path("/root/step14_dev_suite.json").read_text(encoding="utf-8"))
    custom_names = json.loads(Path("/root/custom_names.json").read_text(encoding="utf-8"))
    custom_abbrevs = json.loads(Path("/root/custom_abbreviations.json").read_text(encoding="utf-8"))

    custom_exact = {
        e["lemma"].strip()
        for e in (custom_names + custom_abbrevs)
        if isinstance(e, dict) and e.get("lemma") and " " in e["lemma"].strip()
    }
    custom_folded = {_tr_lower(w) for w in custom_exact}

    mutated_aff = _mutate_aff(aff_text, cfg.get("maxngramsugs"))
    mutated_dic_text, dic_stats = _mutate_dic(
        dic_lines=dic_lines,
        mode=cfg["dic_mode"],
        aff_text=mutated_aff,
        work_dir=work_dir,
        custom_exact=custom_exact,
        custom_folded=custom_folded,
    )

    dic_bytes = len(mutated_dic_text.encode("utf-8"))
    (work_dir / "tr.aff").write_text(mutated_aff, encoding="utf-8")
    (work_dir / "tr.dic").write_text(mutated_dic_text, encoding="utf-8")
    dict_prefix = str(work_dir / "tr")

    dev_pairs = dev_data["pairs"]
    reg_pairs = dev_data["regression_pairs"]
    all_queries = list(dict.fromkeys([p["typo"] for p in dev_pairs] + [r["typo"] for r in reg_pairs]))
    chunks = [all_queries[i : i + 60] for i in range(0, len(all_queries), 60)]
    timed_out_chunks = 0

    def _run_chunk(chunk):
        try:
            p = subprocess.run(
                ["hunspell", "-d", dict_prefix, "-i", "UTF-8", "-a"],
                input="\n".join(chunk) + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
                check=True,
            )
            return _parse_hunspell_a(p.stdout, chunk), False
        except subprocess.TimeoutExpired:
            return {w: [] for w in chunk}, True

    sugs_all: dict[str, list[str]] = {}
    t_hun = time.time()
    with ThreadPoolExecutor(max_workers=2) as ex:
        for part, to in ex.map(_run_chunk, chunks):
            sugs_all.update(part)
            if to:
                timed_out_chunks += 1
    sug_time = round(time.time() - t_hun, 2)
    if timed_out_chunks:
        print(f"[WARN] {cfg['name']}: {timed_out_chunks} chunks timed out!", flush=True)

    def _norm(s: str) -> str:
        return " ".join(s.replace("\u2019", "'").strip().split())

    slice_stats = {}
    t1 = t3 = t5 = 0
    mrr_sum = 0.0
    ranks: list[int | None] = []
    top3_list: list[list[str]] = []

    for p in dev_pairs:
        slc = p["slice"]
        if slc not in slice_stats:
            slice_stats[slc] = {"n": 0, "t1": 0, "t3": 0, "t5": 0, "mrr": 0.0}
        ss = slice_stats[slc]
        ss["n"] += 1
        target_n = _norm(p["target"])
        cands = [_norm(s) for s in sugs_all.get(p["typo"], [])[:10]]
        rank = None
        for idx_r, c in enumerate(cands, 1):
            if c == target_n:
                rank = idx_r
                break
        if rank == 1:
            t1 += 1
            ss["t1"] += 1
        if rank and rank <= 3:
            t3 += 1
            ss["t3"] += 1
        if rank and rank <= 5:
            t5 += 1
            ss["t5"] += 1
        if rank:
            rr = 1.0 / rank
            mrr_sum += rr
            ss["mrr"] += rr
        ranks.append(rank)
        top3_list.append(cands[:3])

    n = len(dev_pairs)
    slices_pct = {
        slc: {
            "n": v["n"],
            "top1": round(v["t1"] / v["n"] * 100, 2),
            "top3": round(v["t3"] / v["n"] * 100, 2),
            "top5": round(v["t5"] / v["n"] * 100, 2),
            "mrr": round(v["mrr"] / v["n"], 4),
        }
        for slc, v in slice_stats.items()
    }

    reg_pass = 0
    reg_fails = []
    for r in reg_pairs:
        target_n = _norm(r["target"])
        cands = [_norm(s) for s in sugs_all.get(r["typo"], [])[:10]]
        rank = next((idx_r for idx_r, c in enumerate(cands, 1) if c == target_n), None)
        if rank and rank <= r.get("max_rank", 1):
            reg_pass += 1
        else:
            reg_fails.append({"typo": r["typo"], "target": r["target"], "got": cands[:3]})

    res = {
        "name": cfg["name"],
        "dic_mode": cfg["dic_mode"],
        "maxngramsugs": cfg.get("maxngramsugs"),
        **dic_stats,
        "dic_bytes": dic_bytes,
        "dic_mb": round(dic_bytes / 1048576, 3),
        "overall": {
            "n": n,
            "top1": round(t1 / n * 100, 2),
            "top3": round(t3 / n * 100, 2),
            "top5": round(t5 / n * 100, 2),
            "mrr": round(mrr_sum / n, 4),
        },
        "slices": slices_pct,
        "reg_pass": reg_pass,
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails[:15],
        "timed_out_chunks": timed_out_chunks,
        "sug_time_s": sug_time,
        "wall_time_s": round(time.time() - t_start, 2),
    }
    if cfg.get("return_ranks"):
        res["ranks"] = ranks
        res["top3_list"] = top3_list
    return res


@app.local_entrypoint()
def main():
    root = Path(__file__).resolve().parent.parent
    dev_pairs = json.loads((root / "raw_data/step14_dev_suite.json").read_text(encoding="utf-8"))["pairs"]

    configs = [
        {"name": "baseline", "dic_mode": "baseline", "maxngramsugs": None, "return_ranks": True},
        {"name": "nosuggest_all_multi", "dic_mode": "nosuggest_all_multi", "maxngramsugs": None, "return_ranks": True},
        {"name": "prune_compositional_only", "dic_mode": "prune_compositional_only", "maxngramsugs": None, "return_ranks": True},
        {"name": "prune_all_multi_keep_custom", "dic_mode": "prune_all_multi_keep_custom", "maxngramsugs": None, "return_ranks": True},
        {"name": "prune_all_multi", "dic_mode": "prune_all_multi", "maxngramsugs": None, "return_ranks": True},
        {"name": "nosuggest_all_multi_ngram4", "dic_mode": "nosuggest_all_multi", "maxngramsugs": 4, "return_ranks": True},
        {"name": "prune_all_multi_ngram4", "dic_mode": "prune_all_multi", "maxngramsugs": 4, "return_ranks": True},
    ]

    print("=" * 100)
    print(f"TURKSPELL STEP 15A: MULTI-WORD .DIC HYGIENE MODAL CPU SWEEP ({len(configs)} configs x {len(dev_pairs):,} pairs)")
    print("=" * 100)
    t_wall = time.time()
    raw_results = list(evaluate_step15_config.map(configs, return_exceptions=True))
    results = [r for r in raw_results if isinstance(r, dict) and "overall" in r]
    for c, r in zip(configs, raw_results):
        if not (isinstance(r, dict) and "overall" in r):
            print(f"[WARN] {c['name']} failed: {r}")

    base = next(r for r in results if r["name"] == "baseline")
    base_ranks = base.pop("ranks")
    base_top3 = base.pop("top3_list")

    marginal_diffs: dict[str, dict] = {}
    for r in results:
        if r["name"] == "baseline":
            continue
        ranks = r.pop("ranks")
        top3 = r.pop("top3_list")
        imp, reg = [], []
        for idx_p, (rb, rn) in enumerate(zip(base_ranks, ranks)):
            if rb != 1 and rn == 1:
                imp.append({
                    **dev_pairs[idx_p],
                    "base_rank": rb,
                    "base_top3": base_top3[idx_p],
                    "new_top3": top3[idx_p],
                })
            elif rb == 1 and rn != 1:
                reg.append({
                    **dev_pairs[idx_p],
                    "new_rank": rn,
                    "base_top3": base_top3[idx_p],
                    "new_top3": top3[idx_p],
                })
        marginal_diffs[r["name"]] = {
            "improved_count": len(imp),
            "regressed_count": len(reg),
            "improved_by_slice": dict(Counter(x["slice"] for x in imp)),
            "regressed_by_slice": dict(Counter(x["slice"] for x in reg)),
            "improved_sample": imp[:25],
            "regressed_sample": reg[:25],
        }

    for r in results:
        ov = r["overall"]
        sl = r["slices"]
        dt1 = ov["top1"] - base["overall"]["top1"]
        dmb = r["dic_mb"] - base["dic_mb"]
        spd = (base["sug_time_s"] - r["sug_time_s"]) / base["sug_time_s"] * 100
        md = marginal_diffs.get(r["name"], {"improved_count": 0, "regressed_count": 0})
        print(
            f"{r['name']:28s} | ent={r['dic_entries']:6,} ({r['dic_mb']:.2f}MB, {dmb:+.2f}) | "
            f"T1={ov['top1']:.2f}% ({dt1:+.2f}) T5={ov['top5']:.2f}% MRR={ov['mrr']:.4f} | "
            f"col={sl['clean_colloquial_loan']['top1']:.2f} mod={sl['clean_modern_ed1']['top1']:.2f} "
            f"com={sl['clean_common_ed1']['top1']:.2f} abg={sl['abbreviations_guard']['top1']:.2f} | "
            f"+{md['improved_count']}/-{md['regressed_count']} reg={r['reg_pass']}/{r['reg_total']} "
            f"t={r['sug_time_s']:.1f}s ({spd:+.1f}%)"
        )

    wall_s = round(time.time() - t_wall, 1)
    total_cpu_s = sum(r["wall_time_s"] for r in results)
    est_cost = round(total_cpu_s * 4 * (0.047 / 3600.0) + len(results) * 0.0005, 4)

    out_path = root / "raw_data/step15_multiword_sweep_results.json"
    out_path.write_text(
        json.dumps(
            {
                "wall_time_s": wall_s,
                "total_container_s": round(total_cpu_s, 1),
                "est_cost_usd": est_cost,
                "configs": results,
                "marginal_diffs": marginal_diffs,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\n[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.4f} Modal CPU)")
