"""
tools/prepare_step3_queue.py
============================
Phase 3A of Turkspell Step 3:
Builds a deduplicated, high-priority 10,000-word adjudication queue
(raw_data/step3_qwen4_queue.json) from:
  1. raw_data/unapproved_all_findings.json (de_da, mi_mu, compounds, typos)
  2. raw_data/step1_unrecognized_with_context.json (1.12B-token FineWeb-2 rejects)

Filters out words already accepted by tr or already solved at Top-1 by Hunspell,
and attaches exact FineWeb-2 frequencies, sentence snippets, and Hunspell Top-3.

Usage:
  python tools/prepare_step3_queue.py
"""

import gzip
import json
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
sys.path.insert(0, str(ROOT_DIR / "tools"))

from build_common import find_hunspell
from corpus_rule_miner import FOREIGN_AND_WEB_STOPWORDS

VALID_TR_LOWER_RE = re.compile(r"^[abcçdefgğhıijklmnoöprsştuüvyzâîû]+$")
EXTRA_SPAM_STOPWORDS = {
    "bonus", "bonusu", "bonuslar", "bonusları", "slot", "slotlar", "casino", "casinolar",
    "escort", "escortlar", "bahis", "betting", "poker", "rulet", "jackpot",
    "whatsapp", "telegram", "tiktok", "spotify", "netflix", "linkedin", "discord",
    "android", "iphone", "ipad", "macbook", "samsung", "huawei", "xiaomi",
}
STOPWORDS = FOREIGN_AND_WEB_STOPWORDS | EXTRA_SPAM_STOPWORDS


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


def hunspell_top3(words: list[str], hunspell_bin: str, dict_path: Path) -> dict[str, list[str]]:
    res = {w: [] for w in words}
    qset = set(words)
    for i in range(0, len(words), 2500):
        batch = words[i : i + 2500]
        proc = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-a"],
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
                    res[hdr[1]] = [s.strip() for s in parts[1].split(",") if s.strip()][:3]
    return res


def main():
    hunspell_bin = find_hunspell()
    if not hunspell_bin:
        raise RuntimeError("hunspell binary not found")
    dict_path = ROOT_DIR / "tr"

    print("[*] Loading Step 1 context pool, unapproved findings, and FineWeb-2 frequencies...")
    with open(ROOT_DIR / "raw_data/step1_unrecognized_with_context.json", encoding="utf-8") as f:
        ctx_data = json.load(f)
    ctx_cands = ctx_data["candidates"]
    ctx_by_word = {c["word"]: c for c in ctx_cands}

    with open(ROOT_DIR / "raw_data/unapproved_all_findings.json", encoding="utf-8") as f:
        unapproved = json.load(f)

    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw2 = json.load(f)
    vocab_ge5 = fw2["vocab_ge5"]
    cap_ge5 = fw2.get("cap_ge5", {})

    def _valid_cand(w: str) -> bool:
        return (
            3 <= len(w) <= 28
            and bool(VALID_TR_LOWER_RE.match(w))
            and w not in STOPWORDS
        )

    # Gather unapproved items sorted by best available frequency
    bucket_limits = [
        ("de_da", 491, 1000),
        ("mi_mu", 360, 1000),
        ("compounds", 1500, 2500),
        ("typos", 3500, 7000),
    ]

    pre_unapp = []
    seen_unapp = set()
    for bname, _, scan_lim in bucket_limits:
        items = []
        for entry in unapproved.get(bname, []):
            w, corr, old_cnt = entry[0], entry[1], entry[2]
            if not _valid_cand(w) or w in seen_unapp:
                continue
            fw_cnt = vocab_ge5.get(w, 0)
            if fw_cnt > 0 and (cap_ge5.get(w, 0) / fw_cnt) >= 0.45:
                continue
            seen_unapp.add(w)
            items.append({
                "word": w,
                "source": f"unapproved_{bname}",
                "prior_correction": corr,
                "freq": max(fw_cnt, old_cnt),
                "snippets": ctx_by_word.get(w, {}).get("snippets", [])[:2],
            })
        items.sort(key=lambda x: -x["freq"])
        pre_unapp.append((bname, items[:scan_lim]))

    # Check which unapproved words are STILL rejected by tr, and drop already-Top-1-solved ones
    all_unapp_words = [it["word"] for _, lst in pre_unapp for it in lst]
    print(f"[*] Checking {len(all_unapp_words):,} unapproved candidates against current tr...")
    rej_unapp = hunspell_rejected(all_unapp_words, hunspell_bin, dict_path)
    still_rej = [w for w in all_unapp_words if w in rej_unapp]
    top3_unapp = hunspell_top3(still_rej, hunspell_bin, dict_path)

    queue = []
    queued_words = set()
    source_counts = {}
    lim_map = {b: tgt for b, tgt, _ in bucket_limits}
    skipped_already_top1 = 0

    for bname, lst in pre_unapp:
        kept = 0
        tgt = lim_map[bname]
        for it in lst:
            w = it["word"]
            if w not in rej_unapp or w in queued_words:
                continue
            t3 = top3_unapp.get(w, [])
            if t3 and it["prior_correction"] and t3[0].strip() == it["prior_correction"].strip():
                skipped_already_top1 += 1
                continue
            it["hunspell_top3"] = t3
            queue.append(it)
            queued_words.add(w)
            source_counts[it["source"]] = source_counts.get(it["source"], 0) + 1
            kept += 1
            if kept >= tgt:
                break

    print(f"    Unapproved kept: {len(queue):,} (skipped {skipped_already_top1:,} already solved at Top-1)")

    # Bucket 2: Fill up to 10,000 from step1_unrecognized_with_context (snippets first, then highest freq)
    ctx_pool = [
        c for c in ctx_cands
        if _valid_cand(c["word"]) and c["word"] not in queued_words and c.get("cap_ratio", 0) < 0.45
    ]
    ctx_with_snips = sorted([c for c in ctx_pool if c.get("snippets")], key=lambda x: -x["freq"])
    ctx_no_snips = sorted([c for c in ctx_pool if not c.get("snippets")], key=lambda x: -x["freq"])

    needed = 10000 - len(queue)
    ctx_selected = (ctx_with_snips + ctx_no_snips)[:needed]
    ctx_words = [c["word"] for c in ctx_selected]
    print(f"[*] Checking {len(ctx_words):,} Step 1 unrecognized candidates against current tr...")
    rej_ctx = hunspell_rejected(ctx_words, hunspell_bin, dict_path)
    ctx_rej_words = [w for w in ctx_words if w in rej_ctx]
    top3_ctx = hunspell_top3(ctx_rej_words, hunspell_bin, dict_path)

    for c in ctx_selected:
        w = c["word"]
        if w not in rej_ctx or w in queued_words:
            continue
        queue.append({
            "word": w,
            "source": "step1_context",
            "prior_correction": None,
            "freq": c["freq"],
            "snippets": c.get("snippets", [])[:2],
            "hunspell_top3": top3_ctx.get(w, []),
        })
        queued_words.add(w)
        source_counts["step1_context"] = source_counts.get("step1_context", 0) + 1
        if len(queue) >= 10000:
            break

    # Sort final queue by frequency descending
    queue.sort(key=lambda x: -x["freq"])
    with_snips_cnt = sum(1 for x in queue if x.get("snippets"))

    out_payload = {
        "meta": {
            "total": len(queue),
            "with_snippets": with_snips_cnt,
            "skipped_already_top1": skipped_already_top1,
            "sources": source_counts,
        },
        "items": queue,
    }
    out_path = ROOT_DIR / "raw_data/step3_qwen4_queue.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_payload, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Saved {out_path}: {out_payload['meta']}")


if __name__ == "__main__":
    main()
