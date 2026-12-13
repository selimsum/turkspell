"""
tools/modal_step2_aff_sweep.py
==============================
Step 2 of Turkspell Modal Campaign:
Parallel Modal CPU optimization of tr.aff suggestion parameters and tr.dic
NOSUGGEST (∰) thresholds on the independent 4,000-pair FineWeb-2 Dev Typo Suite.

Stage 1: Single-factor ablation across TRY, KEY, MAP, MAXDIFF, MAXNGRAMSUGS,
         ONLYMAXDIFF, NOSPLITSUGS, and NOSUGGEST (bare & paradigm-aware).
Stage 2: Combinatorial grid of Stage 1 winners + speed/accuracy Pareto configs.

Usage:
  modal run tools/modal_step2_aff_sweep.py
  python tools/modal_step2_aff_sweep.py --materialize-only   # materialize best from saved JSON
"""

import argparse
import gzip
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step2-aff-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("tr.aff", "/root/tr.aff")
    .add_local_file("tr.dic", "/root/tr.dic")
    .add_local_file("raw_data/fineweb2_full_vocab_freq.json.gz", "/root/fineweb2_full_vocab_freq.json.gz")
    .add_local_file("raw_data/step2_dev_typos.json", "/root/step2_dev_typos.json")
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

KEY_BASE_Q_ROWS = "qwertyuıopğü|asdfghjklşi|zxcvbnmöç|QWERTYUIOPĞÜ|ASDFGHJKLŞİ|ZXCVBNMÖÇ"
KEY_BASE_Q_COLS = "qaz|wsx|edc|rfv|tgb|yhn|ujm|ıkö|olç|pş|ği|QAZ|WSX|EDC|RFV|TGB|YHN|UJM|IKÖ|OLÇ|PŞ|Ğİ"
KEY_BASE_Q_DIAGS = (
    "wa|esz|rdx|tfc|ygv|uhb|ıjn|okm|plö|ğşç|üi|WA|ESZ|RDX|TFC|YGV|UHB|IJN|OKM|PLÖ|ĞŞÇ|Üİ|"
    "qs|wd|ef|rg|th|yj|uı|ık|ol|pş|ğü|sx|dc|fv|gb|hn|jm|kö|lç"
)
KEY_BASE_F_ROWS = "fgğıodrnhpqw|uieaütkmlyşx|jövcçzsb|FGĞIODRNHPQW|UİEAÜTKMLYŞX|JÖVCÇZSB"

KEY_MODES = {
    "baseline": None,
    "q_rows_only": KEY_BASE_Q_ROWS,
    "q_rows_cols": f"{KEY_BASE_Q_ROWS}|{KEY_BASE_Q_COLS}",
    "q_full": f"{KEY_BASE_Q_ROWS}|{KEY_BASE_Q_COLS}|{KEY_BASE_Q_DIAGS}",
    "q_plus_f_rows": f"{KEY_BASE_Q_ROWS}|{KEY_BASE_F_ROWS}",
}

TRY_MODES = {
    "baseline": None,
    "fix_y_only": "aeinrlıdk'mutsboüşzcgçhpvğfjâîûyAEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛY’",
    "fw2_exact": "aeinrlıkdtmsyuobüzşgvhcçğpöfjâîû'’AEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ",
    "fw2_apos_early": "aeinrlık'dtmsyuobüzşgvhcçğpöfjâîû’AEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ",
}

MAP_MODES = {
    "baseline": None,
    "no_consonant_pairs": [
        "aâAÂ", "uûUÛ", "uüUÜ", "iîİÎ", "ıiIİ", "oöOÖ", "eêEÊ",
        "cçCÇ", "gğGĞ", "sşSŞ", "'’‘",
    ],
    "diacritics_only": [
        "aâAÂ", "uûUÛ", "uüUÜ", "iîİÎ", "ıiIİ", "oöOÖ",
        "cçCÇ", "gğGĞ", "sşSŞ", "'’‘",
    ],
    "plus_kğ": [
        "aâAÂ", "uûUÛ", "uüUÜ", "iîİÎ", "ıiIİ", "oöOÖ", "eêEÊ",
        "cçCÇ", "gğGĞ", "sşSŞ", "dtDT", "bpBP", "vwyVWY", "kğKĞ", "'’‘",
    ],
}


def apply_aff_dic_config(
    aff_text: str,
    dic_lines: list[str],
    cfg: dict,
    stem_freqs: dict[str, int] | None = None,
    vocab_ge5: dict[str, int] | None = None,
) -> tuple[str, list[str], int]:
    """Applies cfg overrides to tr.aff text and tr.dic lines, returning (new_aff, new_dic, nosuggest_added)."""
    lines = aff_text.splitlines()
    out_lines = []
    skip_map = False
    map_mode = cfg.get("map_mode", "baseline")
    key_mode = cfg.get("key_mode", "baseline")
    try_mode = cfg.get("try_mode", "baseline")
    maxdiff = cfg.get("maxdiff", 5)
    maxngramsugs = cfg.get("maxngramsugs", 8)
    onlymaxdiff = cfg.get("onlymaxdiff", False)
    nosplitsugs = cfg.get("nosplitsugs", True)

    for line in lines:
        if skip_map:
            if line.startswith("MAP "):
                continue
            skip_map = False

        if line == "NOSPLITSUGS":
            if nosplitsugs:
                out_lines.append(line)
            continue

        if line.startswith("KEY ") and KEY_MODES.get(key_mode):
            out_lines.append(f"KEY {KEY_MODES[key_mode]}")
            continue

        if line.startswith("TRY ") and TRY_MODES.get(try_mode):
            out_lines.append(f"TRY {TRY_MODES[try_mode]}")
            continue

        if line.startswith("MAP ") and MAP_MODES.get(map_mode) is not None:
            groups = MAP_MODES[map_mode]
            out_lines.append(f"MAP {len(groups)}")
            for g in groups:
                out_lines.append(f"MAP {g}")
            skip_map = True
            continue

        if line.startswith("MAXDIFF "):
            out_lines.append(f"MAXDIFF {maxdiff}")
            if onlymaxdiff:
                out_lines.append("ONLYMAXDIFF")
            continue

        if line == "ONLYMAXDIFF":
            continue

        if line.startswith("MAXNGRAMSUGS "):
            out_lines.append(f"MAXNGRAMSUGS {maxngramsugs}")
            continue

        out_lines.append(line)

    new_aff = "\n".join(out_lines) + "\n"

    # Apply NOSUGGEST (∰) to tr.dic if requested
    ns_mode = cfg.get("nosuggest_mode", "none")
    if ns_mode == "none" or stem_freqs is None:
        return new_aff, dic_lines, 0

    kind, thr_str = ns_mode.split("_", 1)
    threshold = int(thr_str)
    vocab_ge5 = vocab_ge5 or {}

    def _paradigm_freq(w: str) -> int:
        tot = stem_freqs.get(w, 0)
        if tot > threshold:
            return tot
        for suf in PARADIGM_NOMINAL_SUFFIXES:
            tot += vocab_ge5.get(w + suf, 0)
            if tot > threshold:
                return tot
        for suf in PARADIGM_VERBAL_SUFFIXES:
            tot += vocab_ge5.get(w + suf, 0)
            if tot > threshold:
                return tot
        if w[-1] in VOICING_MAP:
            vs = (w[:-1] + "g") if w.endswith("nk") else (w[:-1] + VOICING_MAP[w[-1]])
            for suf in ("a", "e", "ı", "i", "u", "ü", "ın", "in", "un", "ün", "ım", "im", "um", "üm"):
                tot += vocab_ge5.get(vs + suf, 0)
                if tot > threshold:
                    return tot
        return tot

    new_dic = [dic_lines[0]]
    ns_added = 0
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

        # Critical guards: NEVER tag NEEDAFFIX (X), non-lowercase, non-alpha, len < 3, or already ∰
        if (
            "∰" not in flags
            and "X" not in flags
            and len(stem) >= 3
            and VALID_TR_LOWER_RE.match(stem)
        ):
            freq = stem_freqs.get(stem, 0) if kind == "bare" else _paradigm_freq(stem)
            if freq <= threshold:
                flags = flags + "∰"
                ns_added += 1

        rebuilt = f"{stem}/{flags}" if flags else stem
        if tab_sep:
            rebuilt = f"{rebuilt}\t{morph_part}"
        new_dic.append(rebuilt + "\n")

    return new_aff, new_dic, ns_added


def _parse_hunspell_a(stdout: str, query_words: list[str]) -> tuple[dict[str, list[str]], set[str]]:
    """Parses hunspell -a output lines into suggestions dict and accepted words set."""
    sugs = {w: [] for w in query_words}
    accepted = set()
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
    return sugs, accepted


@app.function(
    image=sweep_image,
    cpu=2.0,
    memory=2048,
    timeout=600,
)
def evaluate_config(cfg: dict) -> dict:
    """Materializes a candidate tr.aff/tr.dic in /tmp/work and benchmarks Dev Suite + regressions."""
    work_dir = Path("/tmp/work")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    aff_text = Path("/root/tr.aff").read_text(encoding="utf-8")
    dic_lines = Path("/root/tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)

    stem_freqs = None
    vocab_ge5 = None
    if cfg.get("nosuggest_mode", "none") != "none":
        with gzip.open("/root/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
            fw2 = json.load(f)
        stem_freqs = fw2["stem_freqs"]
        vocab_ge5 = fw2["vocab_ge5"]

    new_aff, new_dic, ns_added = apply_aff_dic_config(
        aff_text, dic_lines, cfg, stem_freqs=stem_freqs, vocab_ge5=vocab_ge5
    )
    (work_dir / "tr.aff").write_text(new_aff, encoding="utf-8")
    (work_dir / "tr.dic").write_text("".join(new_dic), encoding="utf-8")

    with open("/root/step2_dev_typos.json", encoding="utf-8") as f:
        dev_data = json.load(f)
    dev_pairs = dev_data["pairs"]
    reg_pairs = dev_data["regression_pairs"]

    # 1. Time hunspell -a on all 4,000 dev typos
    dev_words = [p["typo"] for p in dev_pairs]
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["hunspell", "-d", str(work_dir / "tr"), "-a"],
        input="\n".join(dev_words) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    elapsed_s = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"hunspell -a failed: {proc.stderr}")

    sugs, _ = _parse_hunspell_a(proc.stdout, dev_words)

    slice_stats = {}
    top1 = top3 = top5 = 0
    mrr_sum = 0.0
    n = len(dev_pairs)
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
            if rank <= 3:
                top3 += 1
                st["top3"] += 1
            if rank <= 5:
                top5 += 1
                st["top5"] += 1

    per_slice = {
        sl: {
            "top1": round(st["top1"] / st["n"] * 100, 2),
            "top3": round(st["top3"] / st["n"] * 100, 2),
            "top5": round(st["top5"] / st["n"] * 100, 2),
            "mrr": round(st["mrr_sum"] / st["n"], 4),
        }
        for sl, st in slice_stats.items()
    }

    # 2. Check unit-test regression pairs
    reg_words = [r["typo"] for r in reg_pairs]
    proc_reg = subprocess.run(
        ["hunspell", "-d", str(work_dir / "tr"), "-a"],
        input="\n".join(reg_words) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    reg_sugs, _ = _parse_hunspell_a(proc_reg.stdout, reg_words)
    reg_pass = 0
    reg_fails = []
    for r in reg_pairs:
        cand = reg_sugs.get(r["typo"], [])
        if r["target"] in cand[: r["max_rank"]]:
            reg_pass += 1
        else:
            reg_fails.append({"typo": r["typo"], "target": r["target"], "got": cand[:3]})

    # 3. Verify precision/recall invariance on 500 valid targets + 500 typos
    valid_check = sorted({tok for p in dev_pairs[:500] for tok in p["target"].split()})
    typo_check = [p["typo"] for p in dev_pairs[:500]]
    proc_val = subprocess.run(
        ["hunspell", "-d", str(work_dir / "tr"), "-l"],
        input="\n".join(valid_check) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    proc_typ = subprocess.run(
        ["hunspell", "-d", str(work_dir / "tr"), "-l"],
        input="\n".join(typo_check) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    val_fps = len([l for l in proc_val.stdout.splitlines() if l.strip()])
    typ_rec = len([l for l in proc_typ.stdout.splitlines() if l.strip()])

    return {
        "name": cfg["name"],
        "stage": cfg.get("stage", "stage1"),
        "cfg": cfg,
        "nosuggest_added": ns_added,
        "top1": round(top1 / n * 100, 2),
        "top3": round(top3 / n * 100, 2),
        "top5": round(top5 / n * 100, 2),
        "mrr": round(mrr_sum / n, 4),
        "elapsed_s": round(elapsed_s, 2),
        "ms_per_word": round(elapsed_s / n * 1000, 2),
        "per_slice": per_slice,
        "reg_pass": reg_pass,
        "reg_total": len(reg_pairs),
        "reg_fails": reg_fails[:10],
        "precision_fps": val_fps,
        "recall_detected": typ_rec,
    }


def _baseline_cfg() -> dict:
    return {
        "name": "baseline",
        "stage": "stage1",
        "try_mode": "baseline",
        "key_mode": "baseline",
        "map_mode": "baseline",
        "maxdiff": 5,
        "maxngramsugs": 8,
        "onlymaxdiff": False,
        "nosplitsugs": True,
        "nosuggest_mode": "none",
    }


def build_stage1_configs() -> list[dict]:
    base = _baseline_cfg()
    cfgs = [base]

    def _add(name: str, **overrides):
        c = dict(base)
        c.update(overrides)
        c["name"] = name
        c["stage"] = "stage1"
        cfgs.append(c)

    for tm in ("fix_y_only", "fw2_exact", "fw2_apos_early"):
        _add(f"try_{tm}", try_mode=tm)
    for km in ("q_rows_only", "q_rows_cols", "q_full", "q_plus_f_rows"):
        _add(f"key_{km}", key_mode=km)
    for mm in ("no_consonant_pairs", "diacritics_only", "plus_kğ"):
        _add(f"map_{mm}", map_mode=mm)
    for md in (3, 4, 6, 7, 8, 10):
        _add(f"maxdiff_{md}", maxdiff=md)
    for ng in (2, 4, 6, 10, 12):
        _add(f"ngramsugs_{ng}", maxngramsugs=ng)
    _add("onlymaxdiff_true", onlymaxdiff=True)
    _add("nosplitsugs_false", nosplitsugs=False)
    for nm in ("bare_0", "bare_2", "bare_5", "paradigm_0", "paradigm_2", "paradigm_5", "paradigm_10", "paradigm_25"):
        _add(f"nosug_{nm}", nosuggest_mode=nm)

    return cfgs


def build_stage2_configs(stage1_results: list[dict], baseline_res: dict) -> list[dict]:
    """Selects best performers along each Stage 1 axis and constructs Stage 2 combinatorial grid."""
    base_top1 = baseline_res["top1"]
    base_mrr = baseline_res["mrr"]
    base_reg = baseline_res["reg_pass"]

    def _best_for(prefix: str, field: str, default_val):
        cands = [
            r for r in stage1_results
            if r["name"].startswith(prefix) and r["reg_pass"] >= base_reg - 2
        ]
        cands.sort(key=lambda r: (r["top1"], r["mrr"], -r["elapsed_s"]), reverse=True)
        vals = [default_val]
        for r in cands[:2]:
            v = r["cfg"][field]
            if (r["top1"] >= base_top1 - 0.1 or r["mrr"] >= base_mrr) and v not in vals:
                vals.append(v)
        return vals[:2] if len(vals) > 1 else [default_val]

    try_vals = _best_for("try_", "try_mode", "baseline")
    key_vals = _best_for("key_", "key_mode", "baseline")
    map_vals = _best_for("map_", "map_mode", "baseline")
    md_vals = _best_for("maxdiff_", "maxdiff", 5)
    ng_vals = _best_for("ngramsugs_", "maxngramsugs", 8)
    ns_vals = _best_for("nosug_", "nosuggest_mode", "none")

    # Include top speed/accuracy alternatives if not already included
    only_res = next((r for r in stage1_results if r["name"] == "onlymaxdiff_true"), None)
    omd_vals = [False, True] if (only_res and only_res["top1"] >= base_top1 - 0.3) else [False]

    split_res = next((r for r in stage1_results if r["name"] == "nosplitsugs_false"), None)
    nsp_val = False if (split_res and split_res["top1"] > base_top1 and split_res["reg_pass"] >= base_reg) else True

    seen_keys = set()
    cfgs = []

    # Full cartesian over top 2 of core accuracy factors (keep ng at best + speed ng=4/6)
    for tm, km, mm, md, ng, ns, omd in itertools.product(
        try_vals, key_vals, map_vals, md_vals, ng_vals, ns_vals, omd_vals
    ):
        sig = (tm, km, mm, md, ng, omd, nsp_val, ns)
        if sig in seen_keys:
            continue
        seen_keys.add(sig)
        cfgs.append({
            "name": f"s2_t={tm}_k={km}_m={mm}_d={md}_n={ng}_o={int(omd)}_ns={ns}",
            "stage": "stage2",
            "try_mode": tm,
            "key_mode": km,
            "map_mode": mm,
            "maxdiff": md,
            "maxngramsugs": ng,
            "onlymaxdiff": omd,
            "nosplitsugs": nsp_val,
            "nosuggest_mode": ns,
        })

    # Add speed-focused Pareto configs (lower maxngramsugs=4,2 with top accuracy settings)
    best_tm = try_vals[-1] if len(try_vals) > 1 else try_vals[0]
    best_km = key_vals[-1] if len(key_vals) > 1 else key_vals[0]
    best_mm = map_vals[-1] if len(map_vals) > 1 else map_vals[0]
    best_md = md_vals[-1] if len(md_vals) > 1 else md_vals[0]
    best_ns = ns_vals[-1] if len(ns_vals) > 1 else ns_vals[0]
    for ng_fast in (2, 4, 6):
        for omd_fast in (False, True):
            sig = (best_tm, best_km, best_mm, best_md, ng_fast, omd_fast, nsp_val, best_ns)
            if sig not in seen_keys:
                seen_keys.add(sig)
                cfgs.append({
                    "name": f"s2_pareto_n={ng_fast}_o={int(omd_fast)}",
                    "stage": "stage2",
                    "try_mode": best_tm,
                    "key_mode": best_km,
                    "map_mode": best_mm,
                    "maxdiff": best_md,
                    "maxngramsugs": ng_fast,
                    "onlymaxdiff": omd_fast,
                    "nosplitsugs": nsp_val,
                    "nosuggest_mode": best_ns,
                })

    # Cap Stage 2 to at most 48 configs so total runtime stays crisp
    return cfgs[:48]


def materialize_config(cfg: dict, out_dir: Path, repo_dir: Path = Path(".")):
    """Writes modified tr.aff and tr.dic for cfg into out_dir without touching repo files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    aff_text = (repo_dir / "tr.aff").read_text(encoding="utf-8")
    dic_lines = (repo_dir / "tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)

    stem_freqs = None
    vocab_ge5 = None
    if cfg.get("nosuggest_mode", "none") != "none":
        with gzip.open(repo_dir / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
            fw2 = json.load(f)
        stem_freqs = fw2["stem_freqs"]
        vocab_ge5 = fw2["vocab_ge5"]

    new_aff, new_dic, ns_added = apply_aff_dic_config(
        aff_text, dic_lines, cfg, stem_freqs=stem_freqs, vocab_ge5=vocab_ge5
    )
    (out_dir / "tr.aff").write_text(new_aff, encoding="utf-8")
    (out_dir / "tr.dic").write_text("".join(new_dic), encoding="utf-8")
    print(f"[MATERIALIZED] {cfg['name']} -> {out_dir} (NOSUGGEST added={ns_added:,})")


def _write_report(all_results: list[dict], baseline: dict, best: dict):
    Path("reports").mkdir(parents=True, exist_ok=True)
    ranked = sorted(all_results, key=lambda r: (r["top1"], r["mrr"], -r["elapsed_s"]), reverse=True)
    stage1 = [r for r in all_results if r["stage"] == "stage1"]

    lines = [
        "# Turkspell Step 2 Report: Hunspell `.aff` & `NOSUGGEST` Optimization",
        "",
        "Evaluated on the independent **4,000-pair FineWeb-2 Dev Typo Suite** (`1,500` empirical, `1,000` Turkish-Q keyboard, `1,000` edit ops, `500` diacritic drops) plus **338 regression pairs** from `tests/test_suggestions.py`.",
        "",
        "## 1. Baseline vs. Best Candidate",
        "| Metric | Baseline | Best Candidate | Delta |",
        "|---|---:|---:|---:|",
        f"| **Config** | `{baseline['name']}` | `{best['name']}` | — |",
        f"| **Top-1 (%)** | {baseline['top1']:.2f}% | **{best['top1']:.2f}%** | {best['top1'] - baseline['top1']:+.2f} pp |",
        f"| **Top-3 (%)** | {baseline['top3']:.2f}% | **{best['top3']:.2f}%** | {best['top3'] - baseline['top3']:+.2f} pp |",
        f"| **Top-5 (%)** | {baseline['top5']:.2f}% | **{best['top5']:.2f}%** | {best['top5'] - baseline['top5']:+.2f} pp |",
        f"| **MRR** | {baseline['mrr']:.4f} | **{best['mrr']:.4f}** | {best['mrr'] - baseline['mrr']:+.4f} |",
        f"| **Dev Runtime (4k)** | {baseline['elapsed_s']:.2f}s | **{best['elapsed_s']:.2f}s** | {best['elapsed_s'] - baseline['elapsed_s']:+.2f}s |",
        f"| **Regression Tests** | {baseline['reg_pass']}/{baseline['reg_total']} | **{best['reg_pass']}/{best['reg_total']}** | {best['reg_pass'] - baseline['reg_pass']:+d} |",
        f"| **NOSUGGEST Stems (`∰`)** | 0 | {best['nosuggest_added']:,} | +{best['nosuggest_added']:,} |",
        "",
        "### Per-Slice Breakdown (Baseline → Best)",
        "| Slice | Baseline Top-1 | Best Top-1 | Delta | Baseline MRR | Best MRR |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for sl in ("empirical", "q_keyboard", "edit_ops", "diacritic"):
        b_s = baseline["per_slice"][sl]
        w_s = best["per_slice"][sl]
        lines.append(
            f"| `{sl}` | {b_s['top1']:.2f}% | **{w_s['top1']:.2f}%** | "
            f"{w_s['top1'] - b_s['top1']:+.2f} pp | {b_s['mrr']:.4f} | **{w_s['mrr']:.4f}** |"
        )
    lines.append("")

    lines.append("## 2. Stage 1 Single-Factor Ablation")
    lines.append("| Config | Top-1 (%) | Δ Top-1 | MRR | Time (s) | Reg Pass | NOSUGGEST |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for r in stage1:
        lines.append(
            f"| `{r['name']}` | {r['top1']:.2f}% | {r['top1'] - baseline['top1']:+.2f} | "
            f"{r['mrr']:.4f} | {r['elapsed_s']:.2f}s | {r['reg_pass']}/{r['reg_total']} | {r['nosuggest_added']:,} |"
        )
    lines.append("")

    lines.append("## 3. Top 12 Overall Configs (Accuracy & Speed Pareto)")
    lines.append("| Rank | Config | Top-1 (%) | Top-3 (%) | MRR | Time (s) | Reg Pass | NOSUGGEST |")
    lines.append("|---:|---|---:|---:|---:|---:|---:|---:|")
    for i, r in enumerate(ranked[:12], 1):
        lines.append(
            f"| {i} | `{r['name']}` | {r['top1']:.2f}% | {r['top3']:.2f}% | "
            f"{r['mrr']:.4f} | {r['elapsed_s']:.2f}s | {r['reg_pass']}/{r['reg_total']} | {r['nosuggest_added']:,} |"
        )
    lines.append("")

    Path("reports/step2_aff_optimization_report.md").write_text("\n".join(lines), encoding="utf-8")


@app.local_entrypoint()
def main(
    materialize_dir: str = "",
):
    t0 = time.time()
    stage1_cfgs = build_stage1_configs()
    print("=" * 92)
    print(f"TURKSPELL STEP 2 STAGE 1: FACTOR ABLATION ({len(stage1_cfgs)} Modal CPU workers)")
    print("=" * 92)

    stage1_results = list(evaluate_config.map(stage1_cfgs))
    baseline = next(r for r in stage1_results if r["name"] == "baseline")
    print(
        f"  [Baseline] Top-1={baseline['top1']:.2f}% | MRR={baseline['mrr']:.4f} | "
        f"Time={baseline['elapsed_s']:.2f}s | Reg={baseline['reg_pass']}/{baseline['reg_total']}"
    )
    for r in sorted(stage1_results, key=lambda x: (x["top1"], x["mrr"]), reverse=True)[:10]:
        print(
            f"  [Stage1] {r['name']:<26} Top-1={r['top1']:.2f}% ({r['top1']-baseline['top1']:+.2f}) | "
            f"MRR={r['mrr']:.4f} | Time={r['elapsed_s']:.2f}s | Reg={r['reg_pass']}/{r['reg_total']}"
        )

    stage2_cfgs = build_stage2_configs(stage1_results, baseline)
    print("\n" + "=" * 92)
    print(f"TURKSPELL STEP 2 STAGE 2: COMBINATORIAL GRID ({len(stage2_cfgs)} Modal CPU workers)")
    print("=" * 92)

    stage2_results = list(evaluate_config.map(stage2_cfgs)) if stage2_cfgs else []
    all_results = stage1_results + stage2_results

    # Pick winner among configs with zero regression drops vs baseline and zero precision FPs
    eligible = [
        r for r in all_results
        if r["reg_pass"] >= baseline["reg_pass"] and r["precision_fps"] <= baseline["precision_fps"]
    ]
    if not eligible:
        eligible = all_results
    eligible.sort(key=lambda r: (r["top1"], r["mrr"], -r["elapsed_s"]), reverse=True)
    best = eligible[0]

    print("\n" + "=" * 92)
    print(f"WINNER: {best['name']}")
    print(
        f"  Top-1: {baseline['top1']:.2f}% -> {best['top1']:.2f}% ({best['top1'] - baseline['top1']:+.2f} pp) | "
        f"MRR: {baseline['mrr']:.4f} -> {best['mrr']:.4f} | "
        f"Time: {baseline['elapsed_s']:.2f}s -> {best['elapsed_s']:.2f}s | "
        f"Reg: {best['reg_pass']}/{best['reg_total']}"
    )
    print("=" * 92)

    out_json = Path("raw_data/step2_aff_sweep_results.json")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(
            {
                "elapsed_total_s": round(time.time() - t0, 1),
                "baseline": baseline,
                "best": best,
                "results": all_results,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    _write_report(all_results, baseline, best)
    print(f"Saved {out_json} and reports/step2_aff_optimization_report.md")

    if materialize_dir:
        materialize_config(best["cfg"], Path(materialize_dir))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--materialize-only", action="store_true")
    parser.add_argument("--out-dir", type=str, required=True)
    args = parser.parse_args()
    if args.materialize_only:
        data = json.loads(Path("raw_data/step2_aff_sweep_results.json").read_text(encoding="utf-8"))
        materialize_config(data["best"]["cfg"], Path(args.out_dir))
