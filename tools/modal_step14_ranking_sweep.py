"""
tools/modal_step14_ranking_sweep.py
===================================
Step 14 Phase 14A (Review-Only):
Runs parallel Modal CPU ablation sweeps over the 8,645-pair zero-leakage
Step 14 Dev Suite (including clean_modern_ed1, clean_common_ed1,
clean_colloquial_loan, abbreviations_guard, and Step 12 dev slices) +
338 regression pairs across 3 tracks:
  - Track A: Deep NoSuggest Rank-Stealer Suppression (lowercase len 2..14,
             colliding ALLCAPS acronyms, non-core acronyms, colliding/all dotted)
  - Track B: Colloquial/Loanword/OCR/Circumflex Specific + Generalized REPs
  - Track C: .aff Suggestion Params (NOSPLITSUGS, MAXNGRAMSUGS, MAXDIFF,
             ONLYMAXDIFF, TRY, narrow PHONE phonetic additions)
Then runs Stage 2 combined Track A + Track B + Track C winners & marginal audit.

Does NOT modify any workspace dictionary, build script, or lexicon files.
Saves raw_data/step14_modal_sweep_results.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step14_ranking_sweep.py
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

app = modal.App("turkspell-step14-ranking-sweep")

sweep_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("hunspell", "libhunspell-dev")
    .add_local_file("dist/turkspell-universal/tr.aff", "/root/tr.aff")
    .add_local_file("dist/turkspell-universal/tr.dic", "/root/tr.dic")
    .add_local_file("raw_data/step14_dev_suite.json", "/root/step14_dev_suite.json")
    .add_local_file("raw_data/step14_bilge_scores.json", "/root/step14_bilge_scores.json")
    .add_local_file("raw_data/step14_spoiler_queue.json", "/root/step14_spoiler_queue.json")
    .add_local_file("raw_data/step14_protected_stems.json", "/root/step14_protected_stems.json")
)

DEHAT = str.maketrans("âîûÂÎÛ", "aiuAIU")
KEEP_FIRST_TOKENS = {"bir", "her", "hiç", "bu", "şu", "o", "ne"}
KEEP_SECOND_TOKENS = {
    "de", "da", "mi", "mı", "mu", "mü", "şey", "şeyi", "şeye", "şeyin", "şeyden",
    "oldu", "olacak", "oluyor", "olsa", "olan", "yapıyor", "yapıyorsun", "yapacağım",
    "zaman", "ki", "kadar", "gibi", "diye", "için", "ile", "göre", "anda", "andan",
}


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
    nosplitsugs = cfg.get("nosplitsugs")  # None (keep), False (remove), True (ensure)
    add_reps = cfg.get("add_reps") or []
    add_phones = cfg.get("add_phones") or []

    existing_reps_set: set[str] = set()
    i = 0
    has_onlymaxdiff = any(l.startswith("ONLYMAXDIFF") for l in lines)
    inserted_onlymaxdiff = False

    while i < len(lines):
        l = lines[i]
        if l.startswith("NOSPLITSUGS") and nosplitsugs is False:
            i += 1
            continue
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
        if l.startswith("REP ") and re.match(r"^REP\s+\d+\s*$", l):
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
        if l.startswith("PHONE ") and re.match(r"^PHONE\s+\d+\s*$", l):
            i += 1
            phone_body = []
            while i < len(lines) and lines[i].startswith("PHONE "):
                phone_body.append(lines[i])
                i += 1
            if add_phones:
                # Multi-char PHONE rules MUST precede single-char prefixes!
                multi = [p for p in add_phones if p not in phone_body]
                new_body = multi + phone_body
                out_lines.append(f"PHONE {len(new_body)}")
                out_lines.extend(new_body)
            else:
                out_lines.append(f"PHONE {len(phone_body)}")
                out_lines.extend(phone_body)
            continue
        out_lines.append(l)
        i += 1

    if onlymaxdiff is True and not inserted_onlymaxdiff and not has_onlymaxdiff:
        out_lines.insert(10, "ONLYMAXDIFF")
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


def _is_clean_split(w: str, corr: str) -> bool:
    if " " not in corr:
        return True
    toks = corr.split()
    if len(toks) != 2:
        return False
    if toks[0] in KEEP_FIRST_TOKENS or toks[1] in KEEP_SECOND_TOKENS:
        return True
    return len(w) <= 13


def _is_pure_dehat(w: str, corr: str) -> bool:
    return " " not in corr and len(w) == len(corr) and corr.translate(DEHAT) == w


def _build_rep_list(cfg: dict, bilge_data: dict) -> list[str]:
    mode = cfg.get("rep_mode")
    if not mode:
        return []
    reps: list[str] = []
    seen = set()

    # Generalized colloquial & phonetic patterns (strict hygiene: zero trailing apostrophe, no unsafe icem$/ücem$ overgen)
    if cfg.get("include_gen", True):
        for g in bilge_data["gen_rep_scores"]:
            rule = g["rule"]
            lhs, rhs = g["lhs"], g["rhs"]
            if "'" in lhs or "'" in rhs:
                continue
            if g["kind"] == "suffix" and lhs in ("icem", "ücem", "cam", "cem", "yom", "yon", "yoz"):
                continue
            if g["bilge_delta"] > 0 or (lhs.translate(DEHAT) == lhs and rhs.translate(DEHAT) == lhs):
                if rule not in seen:
                    seen.add(rule)
                    reps.append(rule)

    wr_limit = cfg.get("word_rep_limit", 5000)
    allow_hat = cfg.get("allow_hat", True)
    only_s14 = cfg.get("only_step14", False)
    min_delta = cfg.get("min_delta", 0.0)

    count = 0
    for it in bilge_data["word_rep_scores"]:
        if only_s14 and it["source"] != "step14_qwen4":
            continue
        w, corr = it["word"], it["correction"]
        if not _is_clean_split(w, corr):
            continue
        ok_delta = it["bilge_delta"] > min_delta
        ok_hat = allow_hat and _is_pure_dehat(w, corr) and it["bilge_delta"] > -7.0
        if not (ok_delta or ok_hat):
            continue
        rhs = corr.replace(" ", "_")
        rule = f"REP ^{w}$ {rhs}"
        if rule not in seen:
            seen.add(rule)
            reps.append(rule)
            count += 1
            if count >= wr_limit:
                break
    return reps


@app.function(
    image=sweep_image,
    cpu=4.0,
    memory=2048,
    timeout=1200,
)
def evaluate_step14_config(cfg: dict) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    t_start = time.time()
    work_dir = Path("/tmp/work_step14")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    aff_text = Path("/root/tr.aff").read_text(encoding="utf-8")
    dic_lines = Path("/root/tr.dic").read_text(encoding="utf-8").splitlines(keepends=True)
    dev_data = json.loads(Path("/root/step14_dev_suite.json").read_text(encoding="utf-8"))
    bilge_data = json.loads(Path("/root/step14_bilge_scores.json").read_text(encoding="utf-8"))
    spoiler_q = json.loads(Path("/root/step14_spoiler_queue.json").read_text(encoding="utf-8"))
    protected_stems = set(json.loads(Path("/root/step14_protected_stems.json").read_text(encoding="utf-8")))

    dev_pairs = dev_data["pairs"]
    reg_pairs = dev_data["regression_pairs"]

    spoiler_set: set[str] = set()
    sp_gap = cfg.get("spoiler_min_gap")
    if sp_gap is not None:
        max_pfw = cfg.get("spoiler_max_pfw", 20)
        use_prot = cfg.get("use_protected_stems", True)
        for it in bilge_data["spoiler_scores"]:
            if it["bilge_obscurity_gap"] >= sp_gap and it["rare_paradigm_fw2"] <= max_pfw:
                if use_prot and it["rare"] in protected_stems:
                    continue
                spoiler_set.add(it["rare"])
    acr_mode = cfg.get("acronym_ns_mode")
    if acr_mode in ("colliding", "all_noncore"):
        for it in spoiler_q["colliding_acronyms"]:
            spoiler_set.add(it["lemma"])
    if acr_mode == "all_noncore":
        for it in spoiler_q["noncore_acronyms"]:
            spoiler_set.add(it["lemma"])
    dot_mode = cfg.get("dotted_ns_mode")
    if dot_mode in ("colliding", "all_noncore"):
        for it in spoiler_q["colliding_dotted"]:
            spoiler_set.add(it["lemma"])
    if dot_mode == "all_noncore":
        for it in spoiler_q["noncore_dotted"]:
            spoiler_set.add(it["lemma"])

    add_reps = _build_rep_list(cfg, bilge_data)
    mutated_aff = _apply_aff_mutations(aff_text, {**cfg, "add_reps": add_reps})
    mutated_dic = _apply_dic_nosuggest(dic_lines, spoiler_set)

    (work_dir / "tr.aff").write_text(mutated_aff, encoding="utf-8")
    (work_dir / "tr.dic").write_text("".join(mutated_dic), encoding="utf-8")
    dict_prefix = str(work_dir / "tr")

    all_queries = list(dict.fromkeys([p["typo"] for p in dev_pairs] + [r["typo"] for r in reg_pairs]))
    chunks = [all_queries[i : i + 60] for i in range(0, len(all_queries), 60)]
    timed_out_chunks = 0

    def _run_chunk(chunk):
        try:
            p = subprocess.run(
                ["hunspell", "-d", dict_prefix, "-i", "UTF-8", "-a"],
                input="\n".join(chunk) + "\n",
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=True,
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
        "timed_out_chunks": timed_out_chunks,
        "sug_time_s": sug_time,
        "wall_time_s": round(time.time() - t_start, 2),
    }
    if cfg.get("return_ranks"):
        res["ranks"] = [r for _, r in per_pair_t1]
    return res


PHONE_LOAN = ["PHONE ph f", "PHONE sh s", "PHONE ch c", "PHONE w v", "PHONE qu k"]
PHONE_COLLOQ = ["PHONE cam cagim", "PHONE cem cegim", "PHONE yom yorum", "PHONE yoz yoruz", "PHONE yon yorsun"]
TRY_CONSONANT_FIX = "aeinrlıdkçşüğöıtmsyuobzgvhcpfjâîû'’AEİRLIKÇŞÜĞÖDTMSYUOBZGVHCPFJÂÎÛ"


@app.local_entrypoint()
def main():
    root = Path(__file__).resolve().parent.parent
    dev_pairs = json.loads((root / "raw_data/step14_dev_suite.json").read_text(encoding="utf-8"))["pairs"]

    configs = [
        {"name": "baseline", "track": "Base", "return_ranks": True},
        # Track A (Homographic-Protected via step14_protected_stems.json)
        {"name": "safe_spoilers_gap6", "track": "A", "spoiler_min_gap": 6.0, "use_protected_stems": True},
        {"name": "safe_spoilers_gap3", "track": "A", "spoiler_min_gap": 3.0, "use_protected_stems": True},
        {"name": "safe_spoilers_gap2", "track": "A", "spoiler_min_gap": 2.0, "use_protected_stems": True},
        {"name": "acronyms_all_noncore", "track": "A", "acronym_ns_mode": "all_noncore"},
        {"name": "safe_ns_gap2_acr_all", "track": "A", "spoiler_min_gap": 2.0, "use_protected_stems": True, "acronym_ns_mode": "all_noncore"},
        # Track B (Clean Word + Generalized REPs)
        {"name": "rep_clean_gen", "track": "B", "rep_mode": True, "word_rep_limit": 0, "include_gen": True},
        {"name": "rep_all_pos_clean", "track": "B", "rep_mode": True, "word_rep_limit": 5000, "allow_hat": False, "include_gen": True},
        {"name": "rep_all_pos_hat_clean", "track": "B", "rep_mode": True, "word_rep_limit": 5000, "allow_hat": True, "include_gen": True},
        # Track C (.aff clean winners)
        {"name": "nosplitsugs_off", "track": "C", "nosplitsugs": False},
        {"name": "ngram_4", "track": "C", "maxngramsugs": 4},
        {"name": "phone_loan", "track": "C", "add_phones": PHONE_LOAN},
    ]

    print("=" * 100)
    print(f"TURKSPELL STEP 14A: STAGE 1 MODAL CPU SWEEP ({len(configs)} configs x {len(dev_pairs):,} pairs)")
    print("=" * 100)
    t_wall = time.time()
    raw_s1 = list(evaluate_step14_config.map(configs, return_exceptions=True))
    stage1_results = [r for r in raw_s1 if isinstance(r, dict) and "overall" in r]
    for c, r in zip(configs, raw_s1):
        if not (isinstance(r, dict) and "overall" in r):
            print(f"[WARN] {c['name']} failed: {r}")

    base = next(r for r in stage1_results if r["name"] == "baseline")
    base_ranks = base.pop("ranks")

    for r in stage1_results:
        ov = r["overall"]
        sl = r["slices"]
        dt1 = ov["top1"] - base["overall"]["top1"]
        mod_d = sl["clean_modern_ed1"]["top1"] - base["slices"]["clean_modern_ed1"]["top1"]
        com_d = sl["clean_common_ed1"]["top1"] - base["slices"]["clean_common_ed1"]["top1"]
        col_d = sl["clean_colloquial_loan"]["top1"] - base["slices"]["clean_colloquial_loan"]["top1"]
        ab_d = sl["abbreviations_guard"]["top1"] - base["slices"]["abbreviations_guard"]["top1"]
        print(
            f"[{r['track']:4s}] {r['name']:22s} T1={ov['top1']:.2f}({dt1:+.2f}) T5={ov['top5']:.2f} MRR={ov['mrr']:.4f} | "
            f"mod={mod_d:+.2f} com={com_d:+.2f} col={col_d:+.2f} abg={ab_d:+.2f} | reg={r['reg_pass']}/{r['reg_total']} t={r['sug_time_s']}s"
        )

    def _guard_ok(r):
        sl = r["slices"]
        bsl = base["slices"]
        return (
            sl["circumflex_guard"]["top1"] >= bsl["circumflex_guard"]["top1"] - 0.2
            and sl["compound_guard"]["top1"] >= bsl["compound_guard"]["top1"] - 0.2
            and sl["abbreviations_guard"]["top1"] >= bsl["abbreviations_guard"]["top1"] - 0.5
            and r["reg_pass"] >= base["reg_pass"]
        )

    best_a = max([r for r in stage1_results if r["track"] == "A" and _guard_ok(r)], key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]), default=None)
    best_b = max([r for r in stage1_results if r["track"] == "B" and _guard_ok(r)], key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]), default=None)

    c_cands = [r for r in stage1_results if r["track"] == "C" and _guard_ok(r) and r["overall"]["top1"] > base["overall"]["top1"] and r["sug_time_s"] <= base["sug_time_s"] * 1.5]
    best_c_by_param = {}
    cfg_map = {c["name"]: c for c in configs}
    for rc in c_cands:
        cc = cfg_map[rc["name"]]
        pkey = next(k for k in ("nosplitsugs", "maxngramsugs", "maxdiff", "onlymaxdiff", "try", "add_phones") if k in cc)
        if pkey not in best_c_by_param or rc["overall"]["top1"] > best_c_by_param[pkey][0]["overall"]["top1"]:
            best_c_by_param[pkey] = (rc, cc)

    stage2_configs = []
    if best_a and best_a["overall"]["top1"] > base["overall"]["top1"]:
        a_src = cfg_map[best_a["name"]]
        a_kw = {k: v for k, v in a_src.items() if k not in ("name", "track")}
        stage2_configs.append({**a_kw, "name": f"s2_bestA_{best_a['name']}", "track": "S2", "return_ranks": True})
    if best_b and best_b["overall"]["top1"] > base["overall"]["top1"]:
        b_src = cfg_map[best_b["name"]]
        b_kw = {k: v for k, v in b_src.items() if k not in ("name", "track")}
        stage2_configs.append({**b_kw, "name": f"s2_bestB_{best_b['name']}", "track": "S2", "return_ranks": True})
    if best_a and best_b:
        a_src = cfg_map[best_a["name"]]
        b_src = cfg_map[best_b["name"]]
        combo_ab = {
            **{k: v for k, v in a_src.items() if k not in ("name", "track")},
            **{k: v for k, v in b_src.items() if k not in ("name", "track")},
            "name": f"combo_AB_{best_a['name']}_{best_b['name']}",
            "track": "S2",
            "return_ranks": True,
        }
        stage2_configs.append(combo_ab)
        if best_c_by_param:
            combo_abc = {**combo_ab, "name": "combo_ABC_all"}
            for _, cc in best_c_by_param.values():
                for k in ("nosplitsugs", "maxngramsugs", "maxdiff", "onlymaxdiff", "try", "add_phones"):
                    if k in cc:
                        combo_abc[k] = cc[k]
            stage2_configs.append(combo_abc)

    stage2_results = []
    marginal_diff = {"improved_count": 0, "regressed_count": 0}
    if stage2_configs:
        print(f"\n>>> Running Stage 2 ({len(stage2_configs)} combined configs)...")
        stage2_results = list(evaluate_step14_config.map(stage2_configs))
        best_s2 = max(stage2_results, key=lambda x: (x["overall"]["top1"], x["overall"]["mrr"]))
        for r in stage2_results:
            ranks = r.pop("ranks", None)
            ov = r["overall"]
            sl = r["slices"]
            dt1 = ov["top1"] - base["overall"]["top1"]
            print(
                f"  [S2] {r['name']:36s} T1={ov['top1']:.2f}({dt1:+.2f}) T5={ov['top5']:.2f} MRR={ov['mrr']:.4f} | "
                f"mod={sl['clean_modern_ed1']['top1']:.2f} com={sl['clean_common_ed1']['top1']:.2f} col={sl['clean_colloquial_loan']['top1']:.2f} reg={r['reg_pass']}/{r['reg_total']} t={r['sug_time_s']}s"
            )
            if ranks and r["name"] == best_s2["name"]:
                imp, reg = [], []
                for idx_p, (rb, rn) in enumerate(zip(base_ranks, ranks)):
                    if rb != 1 and rn == 1:
                        imp.append(dev_pairs[idx_p])
                    elif rb == 1 and rn != 1:
                        reg.append({**dev_pairs[idx_p], "base_rank": rb, "new_rank": rn})
                marginal_diff = {
                    "winner_name": r["name"],
                    "improved_count": len(imp),
                    "regressed_count": len(reg),
                    "improved_by_slice": dict(Counter(x["slice"] for x in imp)),
                    "regressed_by_slice": dict(Counter(x["slice"] for x in reg)),
                    "regressed_sample": reg[:30],
                    "improved_sample": imp[:30],
                }

    wall_s = round(time.time() - t_wall, 1)
    total_cpu_s = sum(r["wall_time_s"] for r in stage1_results + stage2_results)
    est_cost = round(total_cpu_s * 4 * (0.047 / 3600.0) + len(stage1_results + stage2_results) * 0.0005, 4)

    out_path = root / "raw_data/step14_modal_sweep_results.json"
    out_path.write_text(
        json.dumps(
            {
                "wall_time_s": wall_s,
                "total_container_s": round(total_cpu_s, 1),
                "est_cost_usd": est_cost,
                "baseline": base,
                "stage1": stage1_results,
                "stage2": stage2_results,
                "best_c_params": [rc["name"] for rc, _ in best_c_by_param.values()],
                "marginal_diff": marginal_diff,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\n[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.4f} Modal CPU)")
