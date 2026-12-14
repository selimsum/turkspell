"""
tools/modal_step12_aff_rep_sweep.py
===================================
Step 12 Phase 12A (Review-Only):
Runs parallel Modal CPU ablation sweeps over the 5,995-pair zero-leakage
Step 12 Dev Suite + 338 regression pairs across 3 tracks:
  - Track A: Surgical Bilge-verified rare-spoiler NoSuggest (∰) sweep (8 configs)
  - Track B: Generalized multi-diacritic ^prefix / suffix$ / mid REP sweep (12 configs)
  - Track C: Post-Step-11 .aff parameter re-tuning (MAXNGRAMSUGS, MAXDIFF, ONLYMAXDIFF, TRY, MAP) (~14 configs)
Then runs Stage 2: combined winner(s) + marginal-impact diff audit.

Does NOT modify any workspace dictionary, build script, or lexicon files.
Saves raw_data/step12_modal_sweep_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step12_aff_rep_sweep.py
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

app = modal.App("turkspell-step12-aff-rep-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/tr.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/tr.dic")
    .add_local_file("raw_data/step12_dev_suite.json", "/root/step12_dev_suite.json")
    .add_local_file("raw_data/step12_bilge_scores.json", "/root/step12_bilge_scores.json")
)


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower() if s else ""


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


def _apply_aff_mutations(aff_text: str, cfg: dict) -> str:
    lines = aff_text.splitlines()
    out_lines: list[str] = []

    new_try = cfg.get("try")
    new_maxngram = cfg.get("maxngramsugs")
    new_maxdiff = cfg.get("maxdiff")
    onlymaxdiff = cfg.get("onlymaxdiff")
    new_map = cfg.get("map_lines")
    add_reps = cfg.get("add_reps") or []

    existing_reps_set: set[str] = set()
    i = 0
    has_onlymaxdiff = any(l.startswith("ONLYMAXDIFF") for l in lines)
    inserted_onlymaxdiff = False

    while i < len(lines):
        l = lines[i]
        if l.startswith("TRY ") and new_try:
            out_lines.append(f"TRY {new_try}")
            i += 1
            continue
        if l.startswith("MAXNGRAMSUGS ") and new_maxngram is not None:
            out_lines.append(f"MAXNGRAMSUGS {new_maxngram}")
            i += 1
            continue
        if l.startswith("MAXDIFF ") and new_maxdiff is not None:
            out_lines.append(f"MAXDIFF {new_maxdiff}")
            if onlymaxdiff is True and not has_onlymaxdiff and not inserted_onlymaxdiff:
                out_lines.append("ONLYMAXDIFF")
                inserted_onlymaxdiff = True
            i += 1
            continue
        if l.startswith("ONLYMAXDIFF"):
            if onlymaxdiff is False:
                i += 1
                continue
            out_lines.append(l)
            i += 1
            continue
        if l.startswith("MAP ") and new_map is not None:
            # Skip old MAP block
            i += 1
            while i < len(lines) and lines[i].startswith("MAP "):
                i += 1
            out_lines.append(f"MAP {len(new_map)}")
            for ml in new_map:
                out_lines.append(f"MAP {ml}")
            continue
        if l.startswith("REP ") and re.match(r"^REP\s+\d+\s*$", l):
            # Collect full REP block
            i += 1
            rep_body = []
            while i < len(lines) and lines[i].startswith("REP "):
                rep_body.append(lines[i])
                existing_reps_set.add(lines[i])
                i += 1
            extra = [r for r in add_reps if r not in existing_reps_set]
            out_lines.append(f"REP {len(rep_body) + len(extra)}")
            out_lines.extend(rep_body)
            out_lines.extend(extra)
            continue
        out_lines.append(l)
        i += 1

    return "\n".join(out_lines) + "\n"


def _apply_dic_nosuggest(dic_lines: list[str], spoiler_set: set[str]) -> list[str]:
    if not spoiler_set:
        return dic_lines
    out = [dic_lines[0]]
    for raw_line in dic_lines[1:]:
        line = raw_line.rstrip("\r\n")
        if not line:
            out.append(raw_line)
            continue
        main_part, tab_sep, morph_part = line.partition("\t")
        if "/" in main_part:
            stem, flags = main_part.split("/", 1)
        else:
            stem, flags = main_part, ""
        if stem in spoiler_set and "∰" not in flags and "X" not in flags:
            flags = flags + "∰"
            rebuilt = f"{stem}/{flags}"
            if tab_sep:
                rebuilt = f"{rebuilt}\t{morph_part}"
            out.append(rebuilt + "\n")
        else:
            out.append(raw_line)
    return out


@app.function(
    image=sweep_image,
    cpu=4.0,
    memory=2048,
    timeout=1200,
)
def evaluate_step12_config(cfg: dict) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    t_start = time.time()
    work_dir = Path("/tmp/work_step12")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    aff_text = Path("/root/tr.aff").read_text(encoding="utf-8")
    dic_lines = Path("/root/tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)
    dev_data = json.loads(Path("/root/step12_dev_suite.json").read_text(encoding="utf-8"))
    bilge_data = json.loads(Path("/root/step12_bilge_scores.json").read_text(encoding="utf-8"))

    dev_pairs = dev_data["pairs"]
    reg_pairs = dev_data["regression_pairs"]

    # Build spoiler set if requested
    spoiler_set: set[str] = set()
    sp_min_gap = cfg.get("spoiler_min_gap")
    if sp_min_gap is not None:
        sp_max_len = cfg.get("spoiler_max_len", 7)
        sp_max_pfw2 = cfg.get("spoiler_max_pfw2", 5)
        for it in bilge_data["spoiler_scores"]:
            if (
                it["bilge_obscurity_gap"] >= sp_min_gap
                and len(it["rare"]) <= sp_max_len
                and it["rare_paradigm_fw2"] <= sp_max_pfw2
            ):
                spoiler_set.add(it["rare"])

    # Build REP list if requested
    add_reps: list[str] = list(cfg.get("add_reps") or [])
    if cfg.get("use_rep_counts"):
        counts = cfg["use_rep_counts"]  # {"prefix": N, "suffix": N, "mid": N}
        by_kind = {"prefix": [], "suffix": [], "mid": []}
        for r in bilge_data["rep_scores"]:
            if r["bilge_delta"] > 0:
                by_kind[r["kind"]].append(r["rule"])
        for kind, lim in counts.items():
            add_reps.extend(by_kind[kind][:lim])

    mutated_aff = _apply_aff_mutations(aff_text, {**cfg, "add_reps": add_reps})
    mutated_dic = _apply_dic_nosuggest(dic_lines, spoiler_set)

    aff_out = work_dir / "tr.aff"
    dic_out = work_dir / "tr.dic"
    aff_out.write_text(mutated_aff, encoding="utf-8")
    dic_out.write_text("".join(mutated_dic), encoding="utf-8")

    dict_prefix = str(work_dir / "tr")

    # Query unique words with hunspell -a across 4 dedicated vCPUs in 250-word chunks
    all_queries = list(dict.fromkeys([p["typo"] for p in dev_pairs] + [r["typo"] for r in reg_pairs]))
    chunks = [all_queries[i : i + 250] for i in range(0, len(all_queries), 250)]

    def _run_chunk(chunk):
        try:
            p = subprocess.run(
                ["hunspell", "-d", dict_prefix, "-i", "UTF-8", "-a"],
                input="\n".join(chunk) + "\n",
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, check=True,
            )
            return _parse_hunspell_a(p.stdout, chunk)
        except subprocess.TimeoutExpired:
            return {w: [] for w in chunk}

    sugs_all: dict[str, list[str]] = {}
    t_hun = time.time()
    with ThreadPoolExecutor(max_workers=4) as ex:
        for part in ex.map(_run_chunk, chunks):
            sugs_all.update(part)
    sug_time = round(time.time() - t_hun, 2)

    def _norm(s: str) -> str:
        return " ".join(s.replace("\u2019", "'").strip().split())

    slice_stats = {}
    t1 = t3 = t5 = 0
    mrr_sum = 0.0
    per_pair_t1 = []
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
            t1 += 1; ss["t1"] += 1
        if rank and rank <= 3:
            t3 += 1; ss["t3"] += 1
        if rank and rank <= 5:
            t5 += 1; ss["t5"] += 1
        if rank:
            rr = 1.0 / rank
            mrr_sum += rr; ss["mrr"] += rr
        per_pair_t1.append((rank == 1, rank))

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
        "track": cfg["track"],
        "spoilers_added": len(spoiler_set),
        "reps_added": len(add_reps),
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
        "reg_fails": reg_fails[:10],
        "sug_time_s": sug_time,
        "wall_time_s": round(time.time() - t_start, 2),
    }
    if cfg.get("return_ranks"):
        res["ranks"] = [r for _, r in per_pair_t1]
    return res


TRY_BASE = "aeinrlıkdtmsyuobüzşgvhcçğpöfjâîû'’AEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ"
TRY_DIAC_EARLY = "aeinrlıdkçşüğöıtmsyuobzgvhcpfjâîû'’AEİRLIKÇŞÜĞÖDTMSYUOBZGVHCPFJÂÎÛ"
TRY_APOS_EARLY = "aeinrlık'’dtmsyuobüzşgvhcçğpöfjâîûAEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ"

MAP_BASE = ["aâAÂ", "uûUÛ", "uüUÜ", "iîİÎ", "ıiIİ", "oöOÖ", "cçCÇ", "gğGĞ", "sşSŞ", "'’‘"]
MAP_MERGE_UI = ["aâAÂ", "uüûUÜÛ", "iıîİIÎ", "oöOÖ", "cçCÇ", "gğGĞ", "sşSŞ", "'’‘"]
MAP_ADD_E = MAP_BASE + ["eêEÊ"]


@app.local_entrypoint()
def main():
    root = Path(__file__).resolve().parent.parent
    bilge_data = json.loads((root / "raw_data/step12_bilge_scores.json").read_text(encoding="utf-8"))
    dev_pairs = json.loads((root / "raw_data/step12_dev_suite.json").read_text(encoding="utf-8"))["pairs"]

    configs = [
        {"name": "baseline", "track": "Base", "return_ranks": True},
        # Track A: Surgical rare-spoiler NoSuggest
        {"name": "spoilers_gap8", "track": "A", "spoiler_min_gap": 8.0},
        {"name": "spoilers_gap6", "track": "A", "spoiler_min_gap": 6.0},
        {"name": "spoilers_gap5", "track": "A", "spoiler_min_gap": 5.0},
        {"name": "spoilers_gap4", "track": "A", "spoiler_min_gap": 4.0},
        {"name": "spoilers_gap3", "track": "A", "spoiler_min_gap": 3.0},
        {"name": "spoilers_gap4_len5", "track": "A", "spoiler_min_gap": 4.0, "spoiler_max_len": 5},
        {"name": "spoilers_all_p0", "track": "A", "spoiler_min_gap": 2.0, "spoiler_max_pfw2": 0},
        # Track B: Generalized multi-diacritic REP patterns
        {"name": "rep_P100", "track": "B", "use_rep_counts": {"prefix": 100}},
        {"name": "rep_P250", "track": "B", "use_rep_counts": {"prefix": 250}},
        {"name": "rep_P400", "track": "B", "use_rep_counts": {"prefix": 400}},
        {"name": "rep_S100", "track": "B", "use_rep_counts": {"suffix": 100}},
        {"name": "rep_S200", "track": "B", "use_rep_counts": {"suffix": 200}},
        {"name": "rep_S300", "track": "B", "use_rep_counts": {"suffix": 300}},
        {"name": "rep_M50", "track": "B", "use_rep_counts": {"mid": 50}},
        {"name": "rep_M100", "track": "B", "use_rep_counts": {"mid": 100}},
        {"name": "rep_P150_S100_M50", "track": "B", "use_rep_counts": {"prefix": 150, "suffix": 100, "mid": 50}},
        {"name": "rep_P250_S150_M50", "track": "B", "use_rep_counts": {"prefix": 250, "suffix": 150, "mid": 50}},
        {"name": "rep_P300_S200_M75", "track": "B", "use_rep_counts": {"prefix": 300, "suffix": 200, "mid": 75}},
        {"name": "rep_P400_S250_M100", "track": "B", "use_rep_counts": {"prefix": 400, "suffix": 250, "mid": 100}},
        # Track C: Post-Step-11 .aff parameter sweep
        {"name": "ngram_4", "track": "C", "maxngramsugs": 4},
        {"name": "ngram_6", "track": "C", "maxngramsugs": 6},
        {"name": "ngram_10", "track": "C", "maxngramsugs": 10},
        {"name": "ngram_12", "track": "C", "maxngramsugs": 12},
        {"name": "maxdiff_6", "track": "C", "maxdiff": 6},
        {"name": "maxdiff_8", "track": "C", "maxdiff": 8},
        {"name": "maxdiff_9", "track": "C", "maxdiff": 9},
        {"name": "onlymaxdiff_on", "track": "C", "onlymaxdiff": True},
        {"name": "try_diac_early", "track": "C", "try": TRY_DIAC_EARLY},
        {"name": "try_apos_early", "track": "C", "try": TRY_APOS_EARLY},
        {"name": "map_merge_ui", "track": "C", "map_lines": MAP_MERGE_UI},
        {"name": "map_add_e", "track": "C", "map_lines": MAP_ADD_E},
    ]

    print("=" * 88)
    print(f"TURKSPELL STEP 12A: STAGE 1 MODAL CPU SWEEP ({len(configs)} configs x 5,995 pairs)")
    print("=" * 88)
    t_wall = time.time()
    raw_stage1 = list(evaluate_step12_config.map(configs, return_exceptions=True))
    stage1_results = []
    for c, r in zip(configs, raw_stage1):
        if isinstance(r, dict) and "overall" in r:
            stage1_results.append(r)
        else:
            print(f"[WARN] Config {c['name']} failed/timed out: {r}")

    base = next(r for r in stage1_results if r["name"] == "baseline")
    base_ranks = base.pop("ranks")

    for r in stage1_results:
        ov = r["overall"]
        dt1 = ov["top1"] - base["overall"]["top1"]
        c_dt1 = r["slices"]["circumflex_guard"]["top1"] - base["slices"]["circumflex_guard"]["top1"]
        g_dt1 = r["slices"]["compound_guard"]["top1"] - base["slices"]["compound_guard"]["top1"]
        a_dt1 = r["slices"]["ascii_stripped"]["top1"] - base["slices"]["ascii_stripped"]["top1"]
        print(
            f"[{r['track']}] {r['name']:22s} T1={ov['top1']:.2f}({dt1:+.2f}) T5={ov['top5']:.2f} MRR={ov['mrr']:.4f} | "
            f"asc={a_dt1:+.2f} cir={c_dt1:+.2f} cmp={g_dt1:+.2f} | reg={r['reg_pass']}/{r['reg_total']} t={r['sug_time_s']}s"
        )

    # Pick Stage 1 Track winners respecting zero guard regression
    def _guard_ok(r):
        return (
            r["slices"]["circumflex_guard"]["top1"] >= base["slices"]["circumflex_guard"]["top1"] - 0.1
            and r["slices"]["compound_guard"]["top1"] >= base["slices"]["compound_guard"]["top1"] - 0.1
            and r["reg_pass"] >= base["reg_pass"]
        )

    best_a = max([r for r in stage1_results if r["track"] == "A" and _guard_ok(r)], key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]), default=None)
    best_b = max([r for r in stage1_results if r["track"] == "B" and _guard_ok(r)], key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]), default=None)
    # Pick best Track C winner per parameter family
    c_cands = [r for r in stage1_results if r["track"] == "C" and _guard_ok(r) and r["overall"]["top1"] > base["overall"]["top1"] and r["sug_time_s"] <= base["sug_time_s"] * 1.5]
    best_c_by_param = {}
    for rc in c_cands:
        cc = next(c for c in configs if c["name"] == rc["name"])
        pkey = next(k for k in ("maxngramsugs", "maxdiff", "onlymaxdiff", "try", "map_lines") if k in cc)
        if pkey not in best_c_by_param or rc["overall"]["top1"] > best_c_by_param[pkey][0]["overall"]["top1"]:
            best_c_by_param[pkey] = (rc, cc)
    best_c = [pair[0] for pair in best_c_by_param.values()]

    cfg_map = {c["name"]: c for c in configs}
    stage2_configs = []

    if best_b:
        # Combined A + B, and B + any winning C params
        b_counts = cfg_map[best_b["name"]]["use_rep_counts"]
        stage2_configs.append({"name": f"stage2_{best_b['name']}_ranks", "track": "S2", "use_rep_counts": b_counts, "return_ranks": True})
        if best_a and best_a["overall"]["top1"] > base["overall"]["top1"]:
            a_cfg = cfg_map[best_a["name"]]
            combo_ab = {"name": f"combo_{best_a['name']}_{best_b['name']}", "track": "S2", "use_rep_counts": b_counts, "return_ranks": True}
            for k in ("spoiler_min_gap", "spoiler_max_len", "spoiler_max_pfw2"):
                if k in a_cfg:
                    combo_ab[k] = a_cfg[k]
            stage2_configs.append(combo_ab)
        if best_c:
            combo_bc = {"name": f"combo_{best_b['name']}_Cwin", "track": "S2", "use_rep_counts": b_counts}
            for rc in best_c:
                cc = cfg_map[rc["name"]]
                for k in ("maxngramsugs", "maxdiff", "onlymaxdiff", "try", "map_lines"):
                    if k in cc:
                        combo_bc[k] = cc[k]
            stage2_configs.append(combo_bc)
            if best_a and best_a["overall"]["top1"] > base["overall"]["top1"]:
                combo_abc = {**combo_ab, "name": f"combo_ABC_all"}
                for rc in best_c:
                    cc = cfg_map[rc["name"]]
                    for k in ("maxngramsugs", "maxdiff", "onlymaxdiff", "try", "map_lines"):
                        if k in cc:
                            combo_abc[k] = cc[k]
                stage2_configs.append(combo_abc)

    stage2_results = []
    marginal_diff = {"improved_count": 0, "regressed_count": 0, "regressed_sample": []}
    if stage2_configs:
        print(f"\n>>> Running Stage 2 ({len(stage2_configs)} combined configs)...")
        stage2_results = list(evaluate_step12_config.map(stage2_configs))
        for r in stage2_results:
            ranks = r.pop("ranks", None)
            ov = r["overall"]
            dt1 = ov["top1"] - base["overall"]["top1"]
            print(f"  [S2] {r['name']:28s} T1={ov['top1']:.2f}({dt1:+.2f}) T5={ov['top5']:.2f} MRR={ov['mrr']:.4f} t={r['sug_time_s']}s")
            if ranks and r["name"].startswith(f"stage2_{best_b['name']}"):
                imp = []
                reg = []
                for idx_p, (rb, rn) in enumerate(zip(base_ranks, ranks)):
                    if rb != 1 and rn == 1:
                        imp.append(dev_pairs[idx_p])
                    elif rb == 1 and rn != 1:
                        reg.append({**dev_pairs[idx_p], "base_rank": rb, "new_rank": rn})
                marginal_diff = {
                    "improved_count": len(imp),
                    "regressed_count": len(reg),
                    "improved_by_slice": dict(Counter(x["slice"] for x in imp)),
                    "regressed_by_slice": dict(Counter(x["slice"] for x in reg)),
                    "regressed_items": reg[:50],
                    "improved_sample": imp[:30],
                }

    wall_s = round(time.time() - t_wall, 1)
    # Sum container seconds cleanly for accurate CPU cost est ($0.000038/cpu-s ~ $0.00008/2cpu-s)
    total_cpu_s = sum(r["wall_time_s"] for r in stage1_results + stage2_results)
    est_cost = round(total_cpu_s * 4 * (0.047 / 3600.0) + len(stage1_results + stage2_results) * 0.0005, 4)

    out_path = root / "raw_data/step12_modal_sweep_results.json"
    out_path.write_text(
        json.dumps(
            {
                "wall_time_s": wall_s,
                "total_container_s": round(total_cpu_s, 1),
                "est_cost_usd": est_cost,
                "baseline": base,
                "stage1": stage1_results,
                "stage2": stage2_results,
                "marginal_diff": marginal_diff,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\n[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.4f} Modal CPU)")
    if marginal_diff["improved_count"] or marginal_diff["regressed_count"]:
        print("  Marginal Track B diff vs baseline:", {k: v for k, v in marginal_diff.items() if k != "regressed_items" and k != "improved_sample"})
