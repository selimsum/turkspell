"""
tools/modal_step24_cpu_sweep.py
===============================
Step 24 Phase 24A — Step 2 (Review-Only, Zero Benchmark Leakage):
Evaluates 11 parallel configs on Modal CPU across BOTH `tdk` and `universal`
profiles over:
  - raw_data/step18_dev_suite.json (10,645 general dev + 338 regression guard)
  - raw_data/step24_dev_guards.json (500 rare-real-word guard + 200 spoken/compound)

Saves raw_data/step24_cpu_sweep_results.json.
Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step24_cpu_sweep.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step24-cpu-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/univ.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/univ.dic")
    .add_local_file("dist/turkspell-tdk/tr.aff", "/root/tdk.aff")
    .add_local_file("dist/turkspell-tdk/tr.dic", "/root/tdk.dic")
    .add_local_file("raw_data/step18_dev_suite.json", "/root/step18_dev_suite.json")
    .add_local_file("raw_data/step24_dev_guards.json", "/root/step24_dev_guards.json")
)

NS_CHAR = "∰"


def _parse_hunspell_a(stdout: str, batch: list[str]) -> dict[str, list[str]]:
    sugs: dict[str, list[str]] = {}
    idx = 0
    for raw in stdout.splitlines():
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
                sugs[cur] = []
    for w in batch:
        sugs.setdefault(w, [])
    return sugs


def _run_hunspell_sugs(dict_prefix: str, words: list[str], workers: int = 4) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(words))
    if not uniq:
        return {}
    n_slices = min(workers, len(uniq))
    step = (len(uniq) + n_slices - 1) // n_slices
    batches = [uniq[i : i + step] for i in range(0, len(uniq), step)]

    def _run_batch(batch: list[str]) -> dict[str, list[str]]:
        proc = subprocess.run(
            ["hunspell", "-d", dict_prefix, "-a"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=480,
        )
        return _parse_hunspell_a(proc.stdout, batch)

    out: dict[str, list[str]] = {}
    with ThreadPoolExecutor(max_workers=n_slices) as ex:
        for res in ex.map(_run_batch, batches):
            out.update(res)
    return out


def _add_ns(dic_text: str, ns_set: set[str]) -> tuple[str, int]:
    if not ns_set:
        return dic_text, 0
    lines = dic_text.splitlines()
    out = [lines[0]]
    added = 0
    for l in lines[1:]:
        if "/" in l:
            h, fl = l.split("/", 1)
            if h in ns_set and NS_CHAR not in fl:
                out.append(f"{h}/{fl}{NS_CHAR}")
                added += 1
                continue
        else:
            if l in ns_set:
                out.append(f"{l}/{NS_CHAR}")
                added += 1
                continue
        out.append(l)
    return "\n".join(out) + "\n", added


def _patch_aff(aff_text: str, new_try: str | None = None, extra_reps: list[list[str]] | None = None) -> str:
    if not new_try and not extra_reps:
        return aff_text
    lines = aff_text.splitlines()
    if new_try:
        for i, l in enumerate(lines):
            if l.startswith("TRY "):
                lines[i] = f"TRY {new_try}"
                break
    if extra_reps:
        for i, l in enumerate(lines):
            if l.startswith("REP ") and len(l.split()) == 2 and l.split()[1].isdigit():
                cnt = int(l.split()[1])
                new_lines = [f"REP {p} {r}" for p, r in extra_reps]
                lines[i] = f"REP {cnt + len(new_lines)}"
                lines[i + 1 : i + 1] = new_lines
                break
    return "\n".join(lines) + "\n"


def _score_pairs(pairs: list[dict], sugs_map: dict[str, list[str]]) -> tuple[dict, dict]:
    sl_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "t1": 0, "t3": 0, "t5": 0, "rr": 0.0})
    tn = tt1 = tt3 = tt5 = 0
    trr = 0.0
    for p in pairs:
        sl = p.get("slice", "all")
        tgt = p["target"]
        sugs = sugs_map.get(p["typo"], [])
        rank = sugs.index(tgt) + 1 if tgt in sugs else 0
        st = sl_stats[sl]
        st["n"] += 1
        tn += 1
        if rank == 1:
            st["t1"] += 1
            tt1 += 1
        if 1 <= rank <= 3:
            st["t3"] += 1
            tt3 += 1
        if 1 <= rank <= 5:
            st["t5"] += 1
            tt5 += 1
        if rank > 0:
            rr = 1.0 / rank
            st["rr"] += rr
            trr += rr
    overall = {
        "n": tn,
        "t1": round(100.0 * tt1 / tn, 2) if tn else 0.0,
        "t3": round(100.0 * tt3 / tn, 2) if tn else 0.0,
        "t5": round(100.0 * tt5 / tn, 2) if tn else 0.0,
        "mrr": round(trr / tn, 4) if tn else 0.0,
    }
    slices = {
        sl: {
            "n": st["n"],
            "t1": round(100.0 * st["t1"] / st["n"], 2),
            "t3": round(100.0 * st["t3"] / st["n"], 2),
            "t5": round(100.0 * st["t5"] / st["n"], 2),
            "mrr": round(st["rr"] / st["n"], 4),
        }
        for sl, st in sorted(sl_stats.items())
    }
    return overall, slices


@app.function(image=sweep_image, cpu=4.0, memory=4096, timeout=600)
def eval_config(cfg: dict) -> dict:
    t0 = time.time()
    name = cfg["name"]
    ns_set = set(cfg.get("ns_stems", []))
    new_try = cfg.get("new_try")
    extra_reps = cfg.get("extra_reps")

    gen_dev = json.loads(Path("/root/step18_dev_suite.json").read_text(encoding="utf-8"))
    guards = json.loads(Path("/root/step24_dev_guards.json").read_text(encoding="utf-8"))

    gen_pairs = gen_dev["pairs"]
    reg_pairs = gen_dev["regression_pairs"]
    rare_pairs = guards["rare_word_guard"]
    spoken_pairs = guards["spoken_compound_dev"]

    univ_gen = [p for p in gen_pairs if p["slice"] != "tdk_circumflex_compound_guard"]
    guard_gen = [p for p in gen_pairs if p["slice"] == "tdk_circumflex_compound_guard"]

    all_u_words = [p["typo"] for p in univ_gen] + [r["typo"] for r in reg_pairs] + [p["typo"] for p in rare_pairs] + [p["typo"] for p in spoken_pairs]
    all_t_words = [p["typo"] for p in gen_pairs] + [r["typo"] for r in reg_pairs] + [p["typo"] for p in rare_pairs] + [p["typo"] for p in spoken_pairs]

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        u_dic, u_added = _add_ns(Path("/root/univ.dic").read_text(encoding="utf-8"), ns_set)
        t_dic, t_added = _add_ns(Path("/root/tdk.dic").read_text(encoding="utf-8"), ns_set)
        u_aff = _patch_aff(Path("/root/univ.aff").read_text(encoding="utf-8"), new_try, extra_reps)
        t_aff = _patch_aff(Path("/root/tdk.aff").read_text(encoding="utf-8"), new_try, extra_reps)
        (td_p / "u.aff").write_text(u_aff, encoding="utf-8")
        (td_p / "u.dic").write_text(u_dic, encoding="utf-8")
        (td_p / "t.aff").write_text(t_aff, encoding="utf-8")
        (td_p / "t.dic").write_text(t_dic, encoding="utf-8")

        u_sugs = _run_hunspell_sugs(str(td_p / "u"), all_u_words, workers=4)
        t_sugs = _run_hunspell_sugs(str(td_p / "t"), all_t_words, workers=4)

    # General dev: score both pure TDK and Universal (with TDK circumflex guard routed to TDK)
    tdk_gen_overall, tdk_gen_slices = _score_pairs(gen_pairs, t_sugs)
    # Universal composite (exact same routing as Step 21)
    u_composite_map = dict(u_sugs)
    for p in guard_gen:
        u_composite_map[p["typo"]] = t_sugs.get(p["typo"], [])
    univ_gen_overall, univ_gen_slices = _score_pairs(gen_pairs, u_composite_map)

    tdk_rare, _ = _score_pairs(rare_pairs, t_sugs)
    univ_rare, _ = _score_pairs(rare_pairs, u_sugs)
    tdk_spoken, tdk_spoken_slices = _score_pairs(spoken_pairs, t_sugs)
    univ_spoken, _ = _score_pairs(spoken_pairs, u_sugs)

    def check_reg(sugs_map: dict[str, list[str]]) -> tuple[int, list[dict]]:
        ok = 0
        fails = []
        for r in reg_pairs:
            sugs = sugs_map.get(r["typo"], [])
            tgt = r["target"]
            mr = r.get("max_rank", 1)
            rank = sugs.index(tgt) + 1 if tgt in sugs else 0
            if 1 <= rank <= mr:
                ok += 1
            elif len(fails) < 20:
                fails.append({"typo": r["typo"], "target": tgt, "max_rank": mr, "got": sugs[:3]})
        return ok, fails

    t_reg_ok, t_reg_fails = check_reg(t_sugs)
    u_reg_ok, u_reg_fails = check_reg(u_sugs)

    elapsed = round(time.time() - t0, 1)
    est_cost = elapsed * 4.0 * 0.0000131
    print(
        f"[{name:20s}] ns={t_added:5d}/{u_added:5d} | TDK Gen T1={tdk_gen_overall['t1']:6.2f}% T5={tdk_gen_overall['t5']:6.2f}% MRR={tdk_gen_overall['mrr']:.4f} reg={t_reg_ok}/{len(reg_pairs)} "
        f"| Univ T1={univ_gen_overall['t1']:6.2f}% | Rare={tdk_rare['t1']:5.2f}% | Sp={tdk_spoken['t1']:5.2f}% ({elapsed}s)"
    )
    return {
        "name": name,
        "requested_ns": len(ns_set),
        "added_ns_tdk": t_added,
        "added_ns_univ": u_added,
        "tdk_gen": tdk_gen_overall,
        "tdk_gen_slices": tdk_gen_slices,
        "univ_gen": univ_gen_overall,
        "univ_gen_slices": univ_gen_slices,
        "tdk_rare": tdk_rare,
        "univ_rare": univ_rare,
        "tdk_spoken": tdk_spoken,
        "tdk_spoken_slices": tdk_spoken_slices,
        "univ_spoken": univ_spoken,
        "tdk_reg_pass": t_reg_ok,
        "univ_reg_pass": u_reg_ok,
        "reg_total": len(reg_pairs),
        "tdk_reg_fails": t_reg_fails,
        "univ_reg_fails": u_reg_fails,
        "elapsed_s": elapsed,
        "est_cost_usd": round(est_cost, 4),
    }


@app.local_entrypoint()
def main() -> None:
    root = Path(__file__).resolve().parent.parent
    q = json.loads((root / "raw_data" / "step24_queue.json").read_text(encoding="utf-8"))
    cands = q["nosuggest_candidates"]

    def sel(max_ff: int, max_len: int | None, ed1_only: bool) -> list[str]:
        return sorted({
            c["lemma"]
            for c in cands
            if c["family_freq"] < max_ff
            and (max_len is None or c["len"] <= max_len)
            and (not ed1_only or c["ed1_neighbor_count"] > 0)
        })

    configs = [
        {"name": "baseline", "ns_stems": []},
        {"name": "ns_zero_ed1_len8", "ns_stems": sel(1, 8, True)},
        {"name": "ns_zero_ed1_len10", "ns_stems": sel(1, 10, True)},
        {"name": "ns_zero_all_len8", "ns_stems": sel(1, 8, False)},
        {"name": "ns_zero_all", "ns_stems": sel(1, None, False)},
        {"name": "ns_lt10_ed1_len8", "ns_stems": sel(10, 8, True)},
        {"name": "ns_lt20_ed1_len8", "ns_stems": sel(20, 8, True)},
        {"name": "ns_lt50_ed1_len8", "ns_stems": sel(50, 8, True)},
        {"name": "ns_lt20_all_len8", "ns_stems": sel(20, 8, False)},
        {"name": "try_fineweb", "ns_stems": [], "new_try": q["meta"]["fw_try"]},
        {"name": "spoken_suffix_reps", "ns_stems": [], "extra_reps": q["missing_spoken_suffix_reps"]},
    ]

    for c in configs:
        print(f"  config {c['name']:20s}: ns_stems={len(c['ns_stems']):,}")

    t0 = time.time()
    print(f"[*] Launching {len(configs)} parallel Modal CPU configs...")
    results = list(eval_config.map(configs))
    total_cost = sum(r["est_cost_usd"] for r in results)
    wall_s = round(time.time() - t0, 1)

    out = root / "raw_data" / "step24_cpu_sweep_results.json"
    out.write_text(
        json.dumps(
            {
                "meta": {
                    "configs": len(configs),
                    "wall_s": wall_s,
                    "est_cost_usd": round(total_cost, 4),
                },
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[+] Saved {out} | wall={wall_s}s | est_cost=${total_cost:.4f}")
