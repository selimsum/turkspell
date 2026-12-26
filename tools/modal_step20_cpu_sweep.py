"""
tools/modal_step20_cpu_sweep.py
===============================
Step 20 Phase 20A — Step 4:
Runs parallel Modal CPU ablation sweeps across 10,645 zero-leakage dev pairs
(10,145 Universal + 500 TDK circumflex/compound guard) + 338 regression pairs.

Tests:
  1. baseline
  2. t1a_anchored_first  (exact ^word$ REPs before general REPs)
  3. t1a_tiered_order    (^word$ -> ^prefix/suffix$ -> len>=3 -> len<=2)
  4. t1b_word_strict     (Qwen4 valid_typo_rep + Bilge delta >= 2.0 & > top1)
  5. t1b_word_med        (Qwen4 valid_typo_rep + Bilge delta >= 1.0 & > top1)
  6. t1b_gen_reps        (Qwen4 safe_general_rep + Bilge verified)
  7. t2c_apostrophe_reps (Qwen4 safe_apostrophe_rep + Bilge verified)
  8. combo_strict        (best order + word_strict + gen + apostrophe)
  9. combo_med           (best order + word_med + gen + apostrophe)

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Saves raw_data/step20_cpu_sweep_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step20_cpu_sweep.py
"""
from __future__ import annotations

import json
import re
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

app = modal.App("turkspell-step20-cpu-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/univ.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/univ.dic")
    .add_local_file("dist/turkspell-tdk/tr.aff", "/root/tdk.aff")
    .add_local_file("dist/turkspell-tdk/tr.dic", "/root/tdk.dic")
    .add_local_file("raw_data/step18_dev_suite.json", "/root/step18_dev_suite.json")
)


def _carrier(word: str) -> str:
    return f"Bu metinde {word.replace('_', ' ')} geçmektedir."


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


def _tier_key(rule: str) -> int:
    p = rule.split()
    src = p[0] if p else ""
    if src.startswith("^") and src.endswith("$"):
        return 0
    if src.startswith("^") or src.endswith("$"):
        return 1
    if len(src) >= 3:
        return 2
    return 3


def _patch_aff_rep(aff_text: str, add_reps: list[str], reorder: str | None) -> tuple[str, int]:
    existing_reps: list[str] = []
    for m in re.findall(r"^REP\s+(.+)$", aff_text, re.MULTILINE):
        rs = m.strip()
        parts = rs.split()
        if len(parts) >= 2 and not (len(parts) == 1 and parts[0].isdigit()):
            existing_reps.append(rs)

    merged: list[str] = []
    seen = set()
    for r in add_reps + existing_reps:
        r = r.strip()
        if r.startswith("REP "):
            r = r[4:].strip()
        parts = r.split()
        if len(parts) >= 2 and parts[0] != parts[1] and r not in seen:
            merged.append(r)
            seen.add(r)

    if reorder == "anchored_first":
        anchored = [r for r in merged if r.split()[0].startswith("^") and r.split()[0].endswith("$")]
        other = [r for r in merged if not (r.split()[0].startswith("^") and r.split()[0].endswith("$"))]
        merged = anchored + other
    elif reorder == "tiered":
        tiers: list[list[str]] = [[], [], [], []]
        for r in merged:
            tiers[_tier_key(r)].append(r)
        merged = tiers[0] + tiers[1] + tiers[2] + tiers[3]

    rep_block = f"REP {len(merged)}\n" + "\n".join(f"REP {r}" for r in merged) + "\n"
    cleaned = re.sub(r"^REP.*$\n?", "", aff_text, flags=re.MULTILINE)
    patched = re.sub(
        r"(MAXNGRAMSUGS \d+)\n+",
        lambda m: f"{m.group(1)}\n\n{rep_block}\n",
        cleaned,
        count=1,
    )
    return patched, len(merged)


@app.function(image=sweep_image, cpu=2.0, memory=4096, timeout=900)
def eval_config(cfg: dict) -> dict:
    t0 = time.time()
    name = cfg["name"]
    add_reps = cfg.get("add_reps", [])
    reorder = cfg.get("reorder")

    dev = json.loads(Path("/root/step18_dev_suite.json").read_text(encoding="utf-8"))
    all_pairs = dev["pairs"]
    reg_pairs = dev["regression_pairs"]
    univ_pairs = [p for p in all_pairs if p["slice"] != "tdk_circumflex_compound_guard"]
    guard_pairs = [p for p in all_pairs if p["slice"] == "tdk_circumflex_compound_guard"]

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        u_aff, u_rep_cnt = _patch_aff_rep(Path("/root/univ.aff").read_text(encoding="utf-8"), add_reps, reorder)
        (td_p / "u.aff").write_text(u_aff, encoding="utf-8")
        (td_p / "u.dic").write_bytes(Path("/root/univ.dic").read_bytes())

        t_aff, t_rep_cnt = _patch_aff_rep(Path("/root/tdk.aff").read_text(encoding="utf-8"), add_reps, reorder)
        (td_p / "t.aff").write_text(t_aff, encoding="utf-8")
        (td_p / "t.dic").write_bytes(Path("/root/tdk.dic").read_bytes())

        u_words = [p["typo"] for p in univ_pairs] + [r["typo"] for r in reg_pairs]
        u_sugs = _run_hunspell_sugs(str(td_p / "u"), u_words, chunk_size=500)
        t_sugs = _run_hunspell_sugs(str(td_p / "t"), [p["typo"] for p in guard_pairs], chunk_size=500)

    slice_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "t1": 0, "t3": 0, "t5": 0, "rr": 0.0})
    tot_n = tot_t1 = tot_t3 = tot_t5 = 0
    tot_rr = 0.0

    for p in all_pairs:
        sl = p["slice"]
        tgt = p["target"]
        sugs = (t_sugs if sl == "tdk_circumflex_compound_guard" else u_sugs).get(p["typo"], [])
        rank = sugs.index(tgt) + 1 if tgt in sugs else 0
        st = slice_stats[sl]
        st["n"] += 1
        tot_n += 1
        if rank == 1:
            st["t1"] += 1
            tot_t1 += 1
        if 1 <= rank <= 3:
            st["t3"] += 1
            tot_t3 += 1
        if 1 <= rank <= 5:
            st["t5"] += 1
            tot_t5 += 1
        if rank > 0:
            rr = 1.0 / rank
            st["rr"] += rr
            tot_rr += rr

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

    slices_out = {}
    for sl, st in sorted(slice_stats.items()):
        n = st["n"]
        slices_out[sl] = {
            "n": n,
            "t1": round(100.0 * st["t1"] / n, 2),
            "t3": round(100.0 * st["t3"] / n, 2),
            "t5": round(100.0 * st["t5"] / n, 2),
            "mrr": round(st["rr"] / n, 4),
        }

    elapsed = round(time.time() - t0, 1)
    est_cost = elapsed * 2.0 * 0.0000131
    print(f"[{name}] T1={100*tot_t1/tot_n:.2f}% T5={100*tot_t5/tot_n:.2f}% MRR={tot_rr/tot_n:.4f} reg={reg_pass}/{len(reg_pairs)} reps={u_rep_cnt} ({elapsed}s)")
    return {
        "name": name,
        "overall": {
            "n": tot_n,
            "t1": round(100.0 * tot_t1 / tot_n, 2),
            "t3": round(100.0 * tot_t3 / tot_n, 2),
            "t5": round(100.0 * tot_t5 / tot_n, 2),
            "mrr": round(tot_rr / tot_n, 4),
        },
        "reg_pass": reg_pass,
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails,
        "rep_count_univ": u_rep_cnt,
        "rep_count_tdk": t_rep_cnt,
        "added_reps": len(add_reps),
        "slices": slices_out,
        "elapsed_s": elapsed,
        "est_cost_usd": round(est_cost, 4),
    }


def _check_valid_targets(dict_path: str, targets: list[str]) -> set[str]:
    uniq = sorted({t.replace("_", " ") for t in targets if t})
    valid = set()
    for i in range(0, len(uniq), 3000):
        batch = uniq[i : i + 3000]
        # check each token of multiword targets
        words = list({tok for w in batch for tok in w.split() if tok})
        p = subprocess.run(
            ["hunspell", "-d", dict_path, "-l"],
            input="\n".join(words) + "\n",
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        rej = {line.strip() for line in p.stdout.splitlines() if line.strip()}
        for w in batch:
            if all(tok not in rej for tok in w.split()):
                valid.add(w.replace(" ", "_"))
    return valid


@app.local_entrypoint()
def main() -> None:
    root = Path(__file__).resolve().parent.parent
    q = json.loads((root / "raw_data" / "step20_queue.json").read_text(encoding="utf-8"))
    qmap = {it["id"]: it for it in q["qwen_items"]}
    qwen = json.loads((root / "raw_data" / "step20_qwen4_audit.json").read_text(encoding="utf-8"))
    bilge = json.loads((root / "raw_data" / "step20_bilge_audit.json").read_text(encoding="utf-8"))["scores"]

    def lp(w: str) -> float | None:
        return bilge.get(_carrier(w))

    # Validate Qwen4 canonical targets against Universal Hunspell locally
    all_targets = [
        (rec.get("canonical") or "").strip().replace(" ", "_")
        for rec in qwen["results"]
        if rec.get("verdict") in ("valid_typo_rep", "safe_apostrophe_rep")
    ]
    valid_targets = _check_valid_targets(str(root / "dist" / "turkspell-universal" / "tr"), all_targets)

    word_strict: list[str] = []
    word_med: list[str] = []
    gen_reps: list[str] = []
    apos_reps: list[str] = []

    for rec in qwen["results"]:
        it = qmap.get(rec.get("id", ""))
        if not it:
            continue
        verdict = rec.get("verdict", "")
        canon = (rec.get("canonical") or "").strip().replace(" ", "_")
        tok = it["token"]
        ctx = it["context"]

        if it["track"] == "fw2_typos" and verdict == "valid_typo_rep" and canon and canon != tok:
            if canon not in valid_targets:
                continue
            lp_bad, lp_good = lp(tok), lp(canon)
            top5 = ctx.get("top5", [])
            top1 = top5[0].get("s", "") if top5 else ""
            lp_top1 = lp(top1) if top1 and top1.replace(" ", "_") != canon else None
            if lp_bad is not None and lp_good is not None:
                delta = lp_good - lp_bad
                beats_top1 = (lp_top1 is None) or (lp_good > lp_top1)
                if delta >= 2.0 and beats_top1:
                    word_strict.append(f"^{tok}$ {canon}")
                if delta >= 1.0 and beats_top1:
                    word_med.append(f"^{tok}$ {canon}")
        elif it["track"] == "gen_stem_reps" and verdict == "safe_general_rep":
            gp = (ctx.get("target") or "").strip()
            if not gp:
                continue
            deltas = []
            for ex in ctx.get("examples", []):
                if "->" in ex:
                    a, b = ex.split("->", 1)
                    la, lb = lp(a.strip()), lp(b.strip())
                    if la is not None and lb is not None:
                        deltas.append(lb - la)
            if deltas and (sum(deltas) / len(deltas)) >= 1.5 and all(d > 0 for d in deltas):
                gen_reps.append(f"{tok} {gp}")
        elif it["track"] == "apostrophe_reps" and verdict == "safe_apostrophe_rep" and canon and canon != tok:
            if canon not in valid_targets:
                continue
            lp_bad, lp_good = lp(tok), lp(canon)
            if lp_bad is not None and lp_good is not None and (lp_good - lp_bad) >= 1.0:
                apos_reps.append(f"^{tok}$ {canon}")

    word_strict = sorted(set(word_strict))
    word_med = sorted(set(word_med))
    gen_reps = sorted(set(gen_reps))
    apos_reps = sorted(set(apos_reps))
    print(
        f"[*] Candidate REP counts: word_strict={len(word_strict)}, word_med={len(word_med)}, "
        f"gen_reps={len(gen_reps)}, apos_reps={len(apos_reps)}"
    )

    configs = [
        {"name": "baseline", "add_reps": [], "reorder": None},
        {"name": "t1a_anchored_first", "add_reps": [], "reorder": "anchored_first"},
        {"name": "t1a_tiered_order", "add_reps": [], "reorder": "tiered"},
        {"name": "t1b_word_strict", "add_reps": word_strict, "reorder": None},
        {"name": "t1b_word_med", "add_reps": word_med, "reorder": None},
        {"name": "t1b_gen_reps", "add_reps": gen_reps, "reorder": None},
        {"name": "t2c_apostrophe_reps", "add_reps": apos_reps, "reorder": None},
        {"name": "combo_strict_anchored", "add_reps": word_strict + gen_reps + apos_reps, "reorder": "anchored_first"},
        {"name": "combo_med_anchored", "add_reps": word_med + gen_reps + apos_reps, "reorder": "anchored_first"},
    ]

    t0 = time.time()
    print(f"[*] Launching {len(configs)} parallel Modal CPU sweep configs...")
    results = list(eval_config.map(configs))
    total_cost = sum(r["est_cost_usd"] for r in results)
    wall_s = round(time.time() - t0, 1)

    out = root / "raw_data" / "step20_cpu_sweep_results.json"
    out.write_text(
        json.dumps(
            {
                "meta": {
                    "configs": len(configs),
                    "wall_s": wall_s,
                    "est_cost_usd": round(total_cost, 4),
                    "candidate_counts": {
                        "word_strict": len(word_strict),
                        "word_med": len(word_med),
                        "gen_reps": len(gen_reps),
                        "apos_reps": len(apos_reps),
                    },
                },
                "results": sorted(results, key=lambda r: (-r["overall"]["t1"], -r["overall"]["mrr"])),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[+] Saved {out} | wall={wall_s}s | est_cost=${total_cost:.4f}")
    for r in sorted(results, key=lambda r: (-r["overall"]["t1"], -r["overall"]["mrr"])):
        print(
            f"  {r['name']:24s} T1={r['overall']['t1']:6.2f}% T5={r['overall']['t5']:6.2f}% "
            f"MRR={r['overall']['mrr']:.4f} reg={r['reg_pass']}/{r['reg_total']} +{r['added_reps']}"
        )
