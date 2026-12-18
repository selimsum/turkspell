"""
tools/modal_step15b_verify.py
=============================
Step 15 Phase 15B — Step 2:
Pre-application Modal CPU verification of Option A across 3 configs on the
8,645-pair zero-leakage Step 14 Dev Suite + 338 regression pairs:
  1. baseline
  2. option_a_no_reps
  3. option_a_with_reps

Does NOT modify any workspace dictionary, build script, lexicon, or test file.
Saves raw_data/step15b_modal_verify_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step15b_verify.py
"""
from __future__ import annotations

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

app = modal.App("turkspell-step15b-verify")

verify_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/tr.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/tr.dic")
    .add_local_file("raw_data/step14_dev_suite.json", "/root/step14_dev_suite.json")
    .add_local_file("lexicons/custom_names.json", "/root/custom_names.json")
    .add_local_file("lexicons/custom_abbreviations.json", "/root/custom_abbreviations.json")
    .add_local_file("raw_data/step15_option_a_reps.json", "/root/step15_option_a_reps.json")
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


def _append_reps_to_aff(aff_text: str, add_reps: list[str]) -> str:
    if not add_reps:
        return aff_text
    lines = aff_text.splitlines()
    out_lines: list[str] = []
    existing_reps: set[str] = set()
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("REP ") and re.match(r"^REP\s+\d+\s*$", l):
            i += 1
            rep_body: list[str] = []
            while i < len(lines) and lines[i].startswith("REP "):
                rep_body.append(lines[i])
                existing_reps.add(lines[i])
                i += 1
            extra = [r for r in add_reps if r not in existing_reps]
            out_lines.append(f"REP {len(rep_body) + len(extra)}")
            out_lines.extend(rep_body)
            out_lines.extend(extra)
            continue
        out_lines.append(l)
        i += 1
    return "\n".join(out_lines) + "\n"


def _apply_option_a_dic(
    dic_lines: list[str],
    aff_text: str,
    custom_exact: set[str],
    custom_folded: set[str],
) -> tuple[str, dict]:
    body = [raw.rstrip("\r\n") for raw in dic_lines[1:] if raw.strip()]
    all_heads = {l.split("\t", 1)[0].split("/", 1)[0] for l in body}
    single_heads = {h for h in all_heads if " " not in h}

    rep_multi_targets: set[str] = set()
    for line in aff_text.splitlines():
        if line.startswith("REP "):
            parts = line.split()
            if len(parts) == 3 and "_" in parts[2]:
                rep_multi_targets.add(parts[2].replace("_", " "))

    rep_keep_multi = {
        h for h in rep_multi_targets
        if h in all_heads and any(tok not in single_heads for tok in h.split())
    }

    kept_body: list[str] = []
    kept_rep_multi = 0
    kept_custom_multi = 0
    pruned_multi = 0

    for l in body:
        main_part, tab_sep, morph_part = l.partition("\t")
        if "/" in main_part:
            stem, flags = main_part.split("/", 1)
        else:
            stem, flags = main_part, ""

        if " " not in stem:
            kept_body.append(l)
            continue

        if stem in rep_keep_multi:
            kept_rep_multi += 1
            kept_body.append(l)
        elif stem in custom_exact or _tr_lower(stem) in custom_folded:
            kept_custom_multi += 1
            if "∰" not in flags and "X" not in flags:
                flags = flags + "∰"
            rebuilt = f"{stem}/{flags}" if flags else stem
            if tab_sep:
                rebuilt = f"{rebuilt}\t{morph_part}"
            kept_body.append(rebuilt)
        else:
            pruned_multi += 1

    content = "\n".join([str(len(kept_body))] + kept_body) + "\n"
    return content, {
        "dic_entries": len(kept_body),
        "kept_rep_multi": kept_rep_multi,
        "kept_custom_multi": kept_custom_multi,
        "pruned_multi": pruned_multi,
    }


@app.function(
    image=verify_image,
    cpu=4.0,
    memory=2048,
    timeout=1200,
)
def evaluate_option_a_config(cfg: dict) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    t_start = time.time()
    work_dir = Path("/tmp/work_step15b")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    aff_text = Path("/root/tr.aff").read_text(encoding="utf-8")
    dic_lines = Path("/root/tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)
    dev_data = json.loads(Path("/root/step14_dev_suite.json").read_text(encoding="utf-8"))
    custom_names = json.loads(Path("/root/custom_names.json").read_text(encoding="utf-8"))
    custom_abbrevs = json.loads(Path("/root/custom_abbreviations.json").read_text(encoding="utf-8"))
    reps_data = json.loads(Path("/root/step15_option_a_reps.json").read_text(encoding="utf-8"))

    custom_exact = {
        e["lemma"].strip()
        for e in (custom_names + custom_abbrevs)
        if isinstance(e, dict) and e.get("lemma") and " " in e["lemma"].strip()
    }
    custom_folded = {_tr_lower(w) for w in custom_exact}

    add_reps = [r["rule"] for r in reps_data["rules"]] if cfg.get("add_reps") else []
    mutated_aff = _append_reps_to_aff(aff_text, add_reps)

    if cfg.get("prune_option_a"):
        mutated_dic_text, dic_stats = _apply_option_a_dic(
            dic_lines=dic_lines,
            aff_text=mutated_aff,
            custom_exact=custom_exact,
            custom_folded=custom_folded,
        )
    else:
        body = [raw.rstrip("\r\n") for raw in dic_lines[1:] if raw.strip()]
        mutated_dic_text = "\n".join([str(len(body))] + body) + "\n"
        dic_stats = {
            "dic_entries": len(body),
            "kept_rep_multi": 0,
            "kept_custom_multi": 0,
            "pruned_multi": 0,
        }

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
        rank = next((idx_r for idx_r, c in enumerate(cands, 1) if c == target_n), None)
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

    return {
        "name": cfg["name"],
        "reps_added": len(add_reps),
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
        "ranks": ranks,
        "top3_list": top3_list,
    }


@app.local_entrypoint()
def main():
    root = Path(__file__).resolve().parent.parent
    dev_pairs = json.loads((root / "raw_data/step14_dev_suite.json").read_text(encoding="utf-8"))["pairs"]

    configs = [
        {"name": "baseline", "prune_option_a": False, "add_reps": False},
        {"name": "option_a_no_reps", "prune_option_a": True, "add_reps": False},
        {"name": "option_a_with_reps", "prune_option_a": True, "add_reps": True},
    ]

    print("=" * 100)
    print(f"TURKSPELL STEP 15B VERIFY: OPTION A MODAL CPU CHECK ({len(configs)} configs x {len(dev_pairs):,} pairs)")
    print("=" * 100)
    t_wall = time.time()
    results = list(evaluate_option_a_config.map(configs))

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
            "improved_sample": imp[:30],
            "regressed_sample": reg[:30],
        }

    for r in results:
        ov = r["overall"]
        sl = r["slices"]
        dt1 = ov["top1"] - base["overall"]["top1"]
        dmb = r["dic_mb"] - base["dic_mb"]
        spd = (base["sug_time_s"] - r["sug_time_s"]) / base["sug_time_s"] * 100
        md = marginal_diffs.get(r["name"], {"improved_count": 0, "regressed_count": 0})
        print(
            f"{r['name']:20s} | ent={r['dic_entries']:6,} ({r['dic_mb']:.2f}MB, {dmb:+.2f}) | "
            f"T1={ov['top1']:.2f}% ({dt1:+.2f}) T5={ov['top5']:.2f}% MRR={ov['mrr']:.4f} | "
            f"emp={sl['empirical']['top1']:.2f} col={sl['clean_colloquial_loan']['top1']:.2f} "
            f"circ={sl['circumflex_guard']['top1']:.2f} comp={sl['compound_guard']['top1']:.2f} abg={sl['abbreviations_guard']['top1']:.2f} | "
            f"+{md['improved_count']}/-{md['regressed_count']} reg={r['reg_pass']}/{r['reg_total']} "
            f"t={r['sug_time_s']:.1f}s ({spd:+.1f}%)"
        )

    wall_s = round(time.time() - t_wall, 1)
    total_cpu_s = sum(r["wall_time_s"] for r in results)
    est_cost = round(total_cpu_s * 4 * (0.047 / 3600.0) + len(results) * 0.0005, 4)

    out_path = root / "raw_data/step15b_modal_verify_results.json"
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
