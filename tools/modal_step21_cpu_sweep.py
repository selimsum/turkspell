"""
tools/modal_step21_cpu_sweep.py
===============================
Step 21 Phase 21A — Step 3:
Runs 9 parallel Modal CPU Pareto ablation configs across BOTH:
  - raw_data/step18_dev_suite.json (10,645 general Turkish dev + 338 regression)
  - raw_data/step21_proper_dev.json (zero-leakage proper-noun dev suite)

Strictly restricted to Qwen4 `unlock_safe_proper` stems.
Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Saves raw_data/step21_cpu_sweep_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step21_cpu_sweep.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step21-cpu-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/univ.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/univ.dic")
    .add_local_file("dist/turkspell-tdk/tr.aff", "/root/tdk.aff")
    .add_local_file("dist/turkspell-tdk/tr.dic", "/root/tdk.dic")
    .add_local_file("raw_data/step18_dev_suite.json", "/root/step18_dev_suite.json")
    .add_local_file("raw_data/step21_proper_dev.json", "/root/step21_proper_dev.json")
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


def _run_hunspell_sugs(dict_prefix: str, words: list[str], chunk_size: int = 500) -> dict[str, list[str]]:
    uniq = list(dict.fromkeys(words))
    out: dict[str, list[str]] = {}
    for i in range(0, len(uniq), chunk_size):
        batch = uniq[i : i + chunk_size]
        proc = subprocess.run(
            ["hunspell", "-d", dict_prefix, "-a"],
            input="\n".join(batch) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        out.update(_parse_hunspell_a(proc.stdout, batch))
    return out


def _strip_ns(dic_text: str, unlock_set: set[str]) -> tuple[str, int]:
    if not unlock_set:
        return dic_text, 0
    lines = dic_text.splitlines()
    out = [lines[0]]
    unlocked = 0
    for l in lines[1:]:
        if "/" in l:
            h, fl = l.split("/", 1)
            if h in unlock_set and NS_CHAR in fl:
                fl2 = fl.replace(NS_CHAR, "")
                out.append(f"{h}/{fl2}" if fl2 else h)
                unlocked += 1
                continue
        out.append(l)
    return "\n".join(out) + "\n", unlocked


def _score_pairs(pairs: list[dict], sugs_map: dict[str, list[str]], tdk_sugs_map: dict[str, list[str]] | None = None) -> tuple[dict, dict]:
    sl_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "t1": 0, "t3": 0, "t5": 0, "rr": 0.0})
    tn = tt1 = tt3 = tt5 = 0
    trr = 0.0
    for p in pairs:
        sl = p["slice"]
        tgt = p["target"]
        src_map = tdk_sugs_map if (tdk_sugs_map is not None and sl == "tdk_circumflex_compound_guard") else sugs_map
        sugs = src_map.get(p["typo"], [])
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


@app.function(image=sweep_image, cpu=2.0, memory=4096, timeout=900)
def eval_config(cfg: dict) -> dict:
    t0 = time.time()
    name = cfg["name"]
    unlock_set = set(cfg["unlock_stems"])

    gen_dev = json.loads(Path("/root/step18_dev_suite.json").read_text(encoding="utf-8"))
    prop_dev = json.loads(Path("/root/step21_proper_dev.json").read_text(encoding="utf-8"))

    gen_pairs = gen_dev["pairs"]
    reg_pairs = gen_dev["regression_pairs"]
    univ_gen = [p for p in gen_pairs if p["slice"] != "tdk_circumflex_compound_guard"]
    guard_gen = [p for p in gen_pairs if p["slice"] == "tdk_circumflex_compound_guard"]
    prop_pairs = prop_dev["pairs"]

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        u_dic, u_unlocked = _strip_ns(Path("/root/univ.dic").read_text(encoding="utf-8"), unlock_set)
        t_dic, t_unlocked = _strip_ns(Path("/root/tdk.dic").read_text(encoding="utf-8"), unlock_set)
        (td_p / "u.aff").write_bytes(Path("/root/univ.aff").read_bytes())
        (td_p / "u.dic").write_text(u_dic, encoding="utf-8")
        (td_p / "t.aff").write_bytes(Path("/root/tdk.aff").read_bytes())
        (td_p / "t.dic").write_text(t_dic, encoding="utf-8")

        u_words = [p["typo"] for p in univ_gen] + [r["typo"] for r in reg_pairs] + [p["typo"] for p in prop_pairs]
        u_sugs = _run_hunspell_sugs(str(td_p / "u"), u_words, chunk_size=500)
        t_sugs = _run_hunspell_sugs(str(td_p / "t"), [p["typo"] for p in guard_gen], chunk_size=500)

    gen_overall, gen_slices = _score_pairs(gen_pairs, u_sugs, t_sugs)
    prop_overall, prop_slices = _score_pairs(prop_pairs, u_sugs)

    reg_pass = 0
    reg_fails = []
    for r in reg_pairs:
        sugs = u_sugs.get(r["typo"], [])
        tgt = r["target"]
        mr = r.get("max_rank", 1)
        rank = sugs.index(tgt) + 1 if tgt in sugs else 0
        if 1 <= rank <= mr:
            reg_pass += 1
        elif len(reg_fails) < 15:
            reg_fails.append({"typo": r["typo"], "target": tgt, "max_rank": mr, "got": sugs[:3]})

    elapsed = round(time.time() - t0, 1)
    est_cost = elapsed * 2.0 * 0.0000131
    print(
        f"[{name:22s}] unlk={u_unlocked:4d} | Gen T1={gen_overall['t1']:6.2f}% MRR={gen_overall['mrr']:.4f} reg={reg_pass}/{len(reg_pairs)} "
        f"| Prop T1={prop_overall['t1']:6.2f}% T5={prop_overall['t5']:6.2f}% MRR={prop_overall['mrr']:.4f} ({elapsed}s)"
    )
    return {
        "name": name,
        "requested_unlock": len(unlock_set),
        "unlocked_univ": u_unlocked,
        "unlocked_tdk": t_unlocked,
        "general": gen_overall,
        "general_slices": gen_slices,
        "proper": prop_overall,
        "proper_slices": prop_slices,
        "reg_pass": reg_pass,
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails,
        "elapsed_s": elapsed,
        "est_cost_usd": round(est_cost, 4),
    }


@app.local_entrypoint()
def main() -> None:
    root = Path(__file__).resolve().parent.parent
    q = json.loads((root / "raw_data" / "step21_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((root / "raw_data" / "step21_qwen4_audit.json").read_text(encoding="utf-8"))

    safe_items = []
    for rec in qwen["results"]:
        if rec.get("verdict") != "unlock_safe_proper":
            continue
        it = qmap.get(rec.get("id", ""))
        if it:
            safe_items.append(it)
    print(f"[*] Qwen4 unlock_safe_proper stems: {len(safe_items):,} / {len(q['qwen_items']):,}")

    def sel(min_cap: int, min_len: int, no_ed1: bool) -> list[str]:
        return sorted({
            it["token"]
            for it in safe_items
            if it["context"]["cap_freq"] >= min_cap
            and it["context"]["len"] >= min_len
            and (not no_ed1 or it["context"]["max_ed1_common_freq"] == 0)
        })

    configs = [
        {"name": "baseline", "unlock_stems": []},
        {"name": "cap5000_len5_no_ed1", "unlock_stems": sel(5000, 5, True)},
        {"name": "cap2000_len5_no_ed1", "unlock_stems": sel(2000, 5, True)},
        {"name": "cap1000_len5_no_ed1", "unlock_stems": sel(1000, 5, True)},
        {"name": "cap500_len5_no_ed1", "unlock_stems": sel(500, 5, True)},
        {"name": "cap2000_len5_all", "unlock_stems": sel(2000, 5, False)},
        {"name": "cap1000_len5_all", "unlock_stems": sel(1000, 5, False)},
        {"name": "cap500_len5_all", "unlock_stems": sel(500, 5, False)},
        {"name": "cap500_len4_all", "unlock_stems": sel(500, 4, False)},
    ]

    t0 = time.time()
    print(f"[*] Launching {len(configs)} parallel Modal CPU Pareto configs...")
    results = list(eval_config.map(configs))
    total_cost = sum(r["est_cost_usd"] for r in results)
    wall_s = round(time.time() - t0, 1)

    out = root / "raw_data" / "step21_cpu_sweep_results.json"
    out.write_text(
        json.dumps(
            {
                "meta": {
                    "configs": len(configs),
                    "safe_items_total": len(safe_items),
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
    for r in results:
        print(
            f"  {r['name']:22s} unlk={r['unlocked_univ']:4d} | Gen={r['general']['t1']:6.2f}% reg={r['reg_pass']}/{r['reg_total']} "
            f"| Prop={r['proper']['t1']:6.2f}% T5={r['proper']['t5']:6.2f}% MRR={r['proper']['mrr']:.4f}"
        )
