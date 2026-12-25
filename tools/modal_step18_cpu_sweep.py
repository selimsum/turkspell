"""
tools/modal_step18_cpu_sweep.py
===============================
Step 18 Phase 18A — Step 4:
Runs parallel Modal CPU ablation sweeps across 10,645 zero-leakage dev pairs
(10,145 Universal + 500 TDK circumflex/compound guard) + 338 regression pairs.

Review-only: does NOT modify lexicons/, build/, tools/build.py, tr.*, dist/, or tests/.
Saves raw_data/step18_cpu_sweep_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step18_cpu_sweep.py
"""
from __future__ import annotations

import json
import re
import shutil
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

app = modal.App("turkspell-step18-cpu-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/univ.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/univ.dic")
    .add_local_file("dist/turkspell-tdk/tr.aff", "/root/tdk.aff")
    .add_local_file("dist/turkspell-tdk/tr.dic", "/root/tdk.dic")
    .add_local_file("raw_data/step18_dev_suite.json", "/root/step18_dev_suite.json")
    .add_local_file("raw_data/step18_queue.json", "/root/step18_queue.json")
    .add_local_file("raw_data/step18_qwen4_nosuggest.json", "/root/step18_qwen4_nosuggest.json")
    .add_local_file("raw_data/step18_bilge_nosuggest.json", "/root/step18_bilge_nosuggest.json")
    .add_local_file("raw_data/step14_protected_stems.json", "/root/step14_protected_stems.json")
)

NS_CHAR = "∰"
HATS = set("âîûÂÎÛ")
TRY_FW2 = "aeinrlıkdtmsyuobüzşgvhcçğpöfjâîû'’AEİNRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ"
KEY_TRQ_ROWS = "qwertyuıopğü|asdfghjklşi|zxcvbnmöç|QWERTYUIOPĞÜ|ASDFGHJKLŞİ|ZXCVBNMÖÇ"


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


def _patch_aff(aff_text: str, aff_cfg: dict) -> str:
    if not aff_cfg:
        return aff_text
    lines = aff_text.splitlines()
    out: list[str] = []
    has_onlymaxdiff = any(l.startswith("ONLYMAXDIFF") for l in lines)
    inserted_omd = False
    for l in lines:
        if aff_cfg.get("try") and l.startswith("TRY "):
            out.append(f"TRY {aff_cfg['try']}")
            continue
        if aff_cfg.get("key") and l.startswith("KEY "):
            out.append(f"KEY {aff_cfg['key']}")
            continue
        if aff_cfg.get("maxdiff") is not None and l.startswith("MAXDIFF "):
            out.append(f"MAXDIFF {aff_cfg['maxdiff']}")
            if aff_cfg.get("onlymaxdiff") and not has_onlymaxdiff and not inserted_omd:
                out.append("ONLYMAXDIFF")
                inserted_omd = True
            continue
        out.append(l)
    return "\n".join(out) + "\n"


def _patch_dic(dic_text: str, purge_set: set[str], ns_add_set: set[str], prot_set: set[str]) -> str:
    lines = dic_text.splitlines()
    body = lines[1:]
    out: list[str] = []
    purged = 0
    ns_added = 0
    for l in body:
        if not l.strip():
            continue
        if "/" in l:
            h, fl = l.split("/", 1)
        else:
            h, fl = l, ""
        if h in purge_set and h not in prot_set and not any(c in HATS for c in h):
            purged += 1
            continue
        if h in ns_add_set and h not in prot_set and "X" not in fl and NS_CHAR not in fl and not any(c in HATS for c in h):
            fl = fl + NS_CHAR
            ns_added += 1
        out.append(f"{h}/{fl}" if fl else h)
    return f"{len(out)}\n" + "\n".join(out) + "\n", purged, ns_added


@app.function(image=sweep_image, cpu=2.0, memory=4096, timeout=900)
def eval_config(cfg: dict) -> dict:
    t0 = time.time()
    name = cfg["name"]
    purge_set = set(cfg.get("purge_stems", []))
    ns_add_set = set(cfg.get("ns_add_stems", []))
    aff_cfg = cfg.get("aff_cfg", {})

    dev = json.loads(Path("/root/step18_dev_suite.json").read_text(encoding="utf-8"))
    prot_set = set(json.loads(Path("/root/step14_protected_stems.json").read_text(encoding="utf-8")))

    all_pairs = dev["pairs"]
    reg_pairs = dev["regression_pairs"]
    univ_pairs = [p for p in all_pairs if p["slice"] != "tdk_circumflex_compound_guard"]
    guard_pairs = [p for p in all_pairs if p["slice"] == "tdk_circumflex_compound_guard"]

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        # Patch universal
        u_aff = _patch_aff(Path("/root/univ.aff").read_text(encoding="utf-8"), aff_cfg)
        u_dic, u_purged, u_ns = _patch_dic(Path("/root/univ.dic").read_text(encoding="utf-8"), purge_set, ns_add_set, prot_set)
        (td_p / "u.aff").write_text(u_aff, encoding="utf-8")
        (td_p / "u.dic").write_text(u_dic, encoding="utf-8")

        # Patch TDK for tdk_circumflex_compound_guard
        t_aff = _patch_aff(Path("/root/tdk.aff").read_text(encoding="utf-8"), aff_cfg)
        t_dic, _, _ = _patch_dic(Path("/root/tdk.dic").read_text(encoding="utf-8"), purge_set, ns_add_set, prot_set)
        (td_p / "t.aff").write_text(t_aff, encoding="utf-8")
        (td_p / "t.dic").write_text(t_dic, encoding="utf-8")

        u_words = [p["typo"] for p in univ_pairs] + [r["typo"] for r in reg_pairs]
        u_sugs = _run_hunspell_sugs(str(td_p / "u"), u_words, chunk_size=500)
        t_sugs = _run_hunspell_sugs(str(td_p / "t"), [p["typo"] for p in guard_pairs], chunk_size=500)

    # Score all pairs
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

    # Score regression pairs
    reg_pass = 0
    reg_fails = []
    for r in reg_pairs:
        sugs = u_sugs.get(r["typo"], [])
        tgt = r["target"]
        mr = r.get("max_rank", 1)
        rank = sugs.index(tgt) + 1 if tgt in sugs else 0
        if 1 <= rank <= mr:
            reg_pass += 1
        elif len(reg_fails) < 10:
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
    est_cost = elapsed * 2.0 * (0.0000131)  # Modal CPU ~ $0.0000131/core-sec
    print(f"[{name}] T1={100*tot_t1/tot_n:.2f}% T5={100*tot_t5/tot_n:.2f}% MRR={tot_rr/tot_n:.4f} reg={reg_pass}/{len(reg_pairs)} purge={u_purged} ns+={u_ns} ({elapsed}s)")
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
        "purged_univ": u_purged,
        "ns_added_univ": u_ns,
        "slices": slices_out,
        "elapsed_s": elapsed,
        "est_cost_usd": round(est_cost, 4),
    }


def _build_candidate_sets(root: Path) -> dict:
    q = json.loads((root / "raw_data" / "step18_queue.json").read_text(encoding="utf-8"))
    qw_raw = json.loads((root / "raw_data" / "step18_qwen4_nosuggest.json").read_text(encoding="utf-8"))
    bi_raw = json.loads((root / "raw_data" / "step18_bilge_nosuggest.json").read_text(encoding="utf-8"))
    prot = set(json.loads((root / "raw_data" / "step14_protected_stems.json").read_text(encoding="utf-8")))

    qw = {r["id"]: r for r in qw_raw["results"]}
    scores = bi_raw["scores"]

    def bilge_gap(stem: str, neighbor: str) -> float:
        if not neighbor:
            return 0.0
        s_st = scores.get(f"Türkçede {stem} kelimesi kullanılır.")
        s_nb = scores.get(f"Türkçede {neighbor} kelimesi kullanılır.")
        if s_st is None or s_nb is None:
            return 0.0
        return s_nb - s_st

    # Track 1 + 2: purge non-TDK OCR typos / stray foreign; NS on TDK-attested OCR typos
    purge_stems: set[str] = set()
    tdk_ocr_ns: set[str] = set()
    for r in q["track1_typo_stem_collision"]:
        st = r["stem"]
        qr = qw.get(f"typo_stem_collision:{st}", {})
        v = qr.get("verdict")
        if v in ("ocr_typo_or_corrupt", "stray_foreign_or_acronym"):
            if not r.get("in_tdk") and not r.get("in_dd"):
                purge_stems.add(st)
            elif not r.get("in_tdk"):
                # DD-only OCR typo -> NS safe without breaking DD words unexpectedly (also inspected in report)
                tdk_ocr_ns.add(st)
            else:
                tdk_ocr_ns.add(st)
    for r in q["track2_stray_non_authority_lower"]:
        st = r["stem"]
        qr = qw.get(f"stray_non_authority_lower:{st}", {})
        if qr.get("verdict") in ("ocr_typo_or_corrupt", "stray_foreign_or_acronym"):
            purge_stems.add(st)

    # Track 3: archaic_rare_nosuggest_safe spoilers filtered by Bilge log-prob gap
    sp_strict: set[str] = set()
    sp_med: set[str] = set()
    sp_short2_4: set[str] = set()
    for r in q["track3_empirical_short_spoilers"]:
        st = r["stem"]
        qr = qw.get(f"empirical_short_spoilers:{st}", {})
        if qr.get("verdict") != "archaic_rare_nosuggest_safe":
            continue
        gap = bilge_gap(st, r.get("neighbor", ""))
        if gap >= 4.0:
            sp_strict.add(st)
        if gap >= 2.5:
            sp_med.add(st)
            if len(st) <= 4:
                sp_short2_4.add(st)

    bs_non_tdk = q["track4_non_tdk_buckets"]["bilim_sanat_non_tdk"]
    names_non_ns = q["track4_non_tdk_buckets"]["custom_names_non_ns"]

    return {
        "purge_stems": sorted(purge_stems - prot),
        "tdk_ocr_ns": sorted(tdk_ocr_ns - prot),
        "bs_fw0": sorted({x["stem"] for x in bs_non_tdk if x["fw2"] == 0} - prot),
        "bs_fw10": sorted({x["stem"] for x in bs_non_tdk if x["fw2"] <= 10} - prot),
        "bs_fw50": sorted({x["stem"] for x in bs_non_tdk if x["fw2"] <= 50} - prot),
        "bs_all": sorted({x["stem"] for x in bs_non_tdk} - prot),
        "names_fw0": sorted({x["lemma"] for x in names_non_ns if x["fw2"] == 0} - prot),
        "names_fw20": sorted({x["lemma"] for x in names_non_ns if x["fw2"] <= 20} - prot),
        "names_fw50": sorted({x["lemma"] for x in names_non_ns if x["fw2"] <= 50} - prot),
        "sp_strict": sorted(sp_strict - prot),
        "sp_med": sorted(sp_med - prot),
        "sp_short2_4": sorted(sp_short2_4 - prot),
    }


@app.local_entrypoint()
def main() -> None:
    t0 = time.time()
    root = Path(__file__).resolve().parent.parent
    sets = _build_candidate_sets(root)
    print("[*] Candidate set sizes:", {k: len(v) for k, v in sets.items()})

    stage1_cfgs = [
        {"name": "baseline"},
        {"name": "t1_purge_typos", "purge_stems": sets["purge_stems"], "ns_add_stems": sets["tdk_ocr_ns"]},
        {"name": "t2a_bs_fw0", "ns_add_stems": sets["bs_fw0"]},
        {"name": "t2a_bs_fw10", "ns_add_stems": sets["bs_fw10"]},
        {"name": "t2a_bs_fw50", "ns_add_stems": sets["bs_fw50"]},
        {"name": "t2a_bs_all", "ns_add_stems": sets["bs_all"]},
        {"name": "t2b_names_fw0", "ns_add_stems": sets["names_fw0"]},
        {"name": "t2b_names_fw20", "ns_add_stems": sets["names_fw20"]},
        {"name": "t2b_names_fw50", "ns_add_stems": sets["names_fw50"]},
        {"name": "t2c_spoilers_strict", "ns_add_stems": sets["sp_strict"]},
        {"name": "t2c_spoilers_med", "ns_add_stems": sets["sp_med"]},
        {"name": "t2c_spoilers_short2_4", "ns_add_stems": sets["sp_short2_4"]},
        {"name": "t3_key_trq", "aff_cfg": {"key": KEY_TRQ_ROWS}},
        {"name": "t3_maxdiff_3", "aff_cfg": {"maxdiff": 3}},
        {"name": "t3_maxdiff_5", "aff_cfg": {"maxdiff": 5}},
        {"name": "t3_onlymaxdiff", "aff_cfg": {"onlymaxdiff": True}},
        {"name": "t3_try_fw2", "aff_cfg": {"try": TRY_FW2}},
    ]

    print(f"[*] Running Stage 1 ({len(stage1_cfgs)} configs in parallel on Modal CPU)...")
    s1_results = list(eval_config.map(stage1_cfgs))
    by_name = {r["name"]: r for r in s1_results}
    base = by_name["baseline"]
    base_t1 = base["overall"]["t1"]
    base_guard = base["slices"]["tdk_circumflex_compound_guard"]["t1"]
    base_abbr = base["slices"]["abbreviations_guard"]["t1"]

    def pick_best(names: list[str]) -> str:
        valid = [
            by_name[n] for n in names
            if by_name[n]["reg_pass"] == by_name[n]["reg_total"]
            and by_name[n]["slices"]["tdk_circumflex_compound_guard"]["t1"] >= base_guard
        ]
        if not valid:
            return names[0]
        valid.sort(key=lambda r: (r["overall"]["t1"], r["overall"]["mrr"], r["overall"]["t5"]), reverse=True)
        return valid[0]["name"]

    best_bs_name = pick_best(["t2a_bs_fw0", "t2a_bs_fw10", "t2a_bs_fw50", "t2a_bs_all"])
    best_names_name = pick_best(["t2b_names_fw0", "t2b_names_fw20", "t2b_names_fw50"])
    bs_key = best_bs_name.replace("t2a_", "")
    nm_key = best_names_name.replace("t2b_", "")

    # Pick best non-regressing t3 aff knob (must strictly beat baseline overall T1 without hurting guard/abbrev)
    aff_candidates = [
        by_name[n] for n in ("t3_key_trq", "t3_maxdiff_3", "t3_maxdiff_5", "t3_onlymaxdiff", "t3_try_fw2")
        if by_name[n]["overall"]["t1"] > base_t1
        and by_name[n]["reg_pass"] == by_name[n]["reg_total"]
        and by_name[n]["slices"]["tdk_circumflex_compound_guard"]["t1"] >= base_guard
        and by_name[n]["slices"]["abbreviations_guard"]["t1"] >= base_abbr
    ]
    aff_candidates.sort(key=lambda r: (r["overall"]["t1"], r["overall"]["mrr"]), reverse=True)
    best_aff_cfg = {}
    best_aff_name = "none"
    if aff_candidates:
        best_aff_name = aff_candidates[0]["name"]
        best_aff_cfg = next(c["aff_cfg"] for c in stage1_cfgs if c["name"] == best_aff_name)

    cons_ns = sorted(set(sets["tdk_ocr_ns"]) | set(sets[bs_key]) | set(sets[nm_key]) | set(sets["sp_strict"]))
    bal_ns = sorted(set(sets["tdk_ocr_ns"]) | set(sets[bs_key]) | set(sets[nm_key]) | set(sets["sp_med"]))

    stage2_cfgs = [
        {"name": "combo_conservative", "purge_stems": sets["purge_stems"], "ns_add_stems": cons_ns},
        {"name": "combo_balanced", "purge_stems": sets["purge_stems"], "ns_add_stems": bal_ns},
    ]
    if best_aff_cfg:
        stage2_cfgs.append({
            "name": f"combo_full_plus_{best_aff_name}",
            "purge_stems": sets["purge_stems"],
            "ns_add_stems": bal_ns,
            "aff_cfg": best_aff_cfg,
        })

    print(f"[*] Stage 1 winners: bs={best_bs_name}, names={best_names_name}, aff={best_aff_name}")
    print(f"[*] Running Stage 2 ({len(stage2_cfgs)} combo configs in parallel on Modal CPU)...")
    s2_results = list(eval_config.map(stage2_cfgs))

    all_results = s1_results + s2_results
    total_wall = round(time.time() - t0, 1)
    est_cost = round(sum(r["est_cost_usd"] for r in all_results), 4)

    out_payload = {
        "meta": {
            "configs_run": len(all_results),
            "best_bs": best_bs_name,
            "best_names": best_names_name,
            "best_aff": best_aff_name,
            "candidate_set_sizes": {k: len(v) for k, v in sets.items()},
            "wall_s": total_wall,
            "est_cost_usd": est_cost,
        },
        "candidate_sets": sets,
        "results": all_results,
    }
    out_path = root / "raw_data" / "step18_cpu_sweep_results.json"
    out_path.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {out_path} | wall={total_wall}s | est_cost=${est_cost:.4f}")
