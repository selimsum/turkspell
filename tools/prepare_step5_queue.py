"""
tools/prepare_step5_queue.py
============================
Step 5 Phase 5A:
Builds a ~20,000-word queue (raw_data/step5_vocab_queue.json) of truly unrecognized
lowercase Turkish vocabulary candidates from:
  1. FineWeb-2 3M-doc full vocab (raw_data/fineweb2_full_vocab_freq.json.gz, freq >= 200)
  2. Step 3 `valid_missing_turkish` words (raw_data/step3_qwen4_adjudicated.json)

Excludes words accepted by post-Step-4 `tr` in lowercase, TitleCase, or ALLCAPS,
words already adjudicated in Step 3 as non-`valid_missing_turkish`, and a small
pure-English function/HTML boilerplate stoplist.
"""

import gzip
import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell, tr_title

PURE_EN_OR_BOILERPLATE = {
    "the", "and", "for", "you", "that", "this", "with", "from", "your", "have",
    "are", "was", "were", "been", "will", "would", "could", "should", "about",
    "which", "their", "there", "where", "when", "what", "who", "how", "why",
    "all", "any", "some", "more", "most", "other", "into", "over", "after",
    "before", "under", "between", "through", "during", "without", "again",
    "further", "then", "once", "here", "both", "each", "few", "many", "such",
    "only", "own", "same", "than", "too", "very", "just", "also", "now", "out",
    "off", "down", "back", "not", "but", "can", "did", "does", "has", "had",
    "may", "might", "must", "shall", "our", "his", "her", "its", "they", "them",
    "she", "him", "one", "two", "three", "because", "while", "since", "until",
    "though", "although", "whether", "however", "therefore", "please", "thank",
    "thanks", "lastname", "firstname", "copyright", "reserved", "unsubscribe",
    "javascript", "localhost", "wordpress", "woocommerce", "https", "http",
    "html", "tbody", "thead", "xmlns", "charset", "viewport", "noreferrer",
    "noopener", "nofollow", "blockquote", "stylesheet", "favicon", "breadcrumb",
    "pagination", "checkbox", "dropdown", "tooltip", "sidebar", "navbar",
    "footer", "header",
}


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def hunspell_accepted(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not words:
        return set()
    acc = set()
    for i in range(0, len(words), 50000):
        chunk = words[i : i + 50000]
        res = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-G"],
            input="\n".join(chunk) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        acc.update(res.stdout.splitlines())
    return acc


def main() -> None:
    hunspell_bin = find_hunspell()
    assert hunspell_bin, "hunspell binary not found"
    dict_path = ROOT_DIR / "tr"

    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        v_ge5 = json.load(f)["vocab_ge5"]

    s3 = json.loads((ROOT_DIR / "raw_data/step3_qwen4_adjudicated.json").read_text(encoding="utf-8"))["results"]
    s3_vmt = {r["word"] for r in s3 if r.get("category") == "valid_missing_turkish"}
    s3_non_vmt = {r["word"] for r in s3 if r.get("category") != "valid_missing_turkish"}

    # Base pool: freq >= 200 lowercase alpha len>=3 + Step 3 valid_missing_turkish (alpha len>=3)
    pool_words = {
        w for w, c in v_ge5.items()
        if c >= 200 and w.islower() and w.isalpha() and len(w) >= 3
        and w not in s3_non_vmt and w not in PURE_EN_OR_BOILERPLATE
    }
    for w in s3_vmt:
        if w.islower() and w.isalpha() and len(w) >= 3 and w not in PURE_EN_OR_BOILERPLATE:
            pool_words.add(w)

    pool_list = sorted(pool_words)
    print(f"[*] Initial candidate pool: {len(pool_list):,} (incl. {len(s3_vmt):,} Step 3 VMT)")

    acc_low = hunspell_accepted(pool_list, hunspell_bin, dict_path)
    rej_low = [w for w in pool_list if w not in acc_low]

    title_map = {w: tr_title(w) for w in rej_low}
    upper_map = {w: tr_upper(w) for w in rej_low}
    acc_title = hunspell_accepted(sorted(set(title_map.values())), hunspell_bin, dict_path)
    acc_upper = hunspell_accepted(sorted(set(upper_map.values())), hunspell_bin, dict_path)

    truly_unknown = [
        {
            "word": w,
            "freq": int(v_ge5.get(w, 0)),
            "from_step3_vmt": w in s3_vmt,
        }
        for w in rej_low
        if title_map[w] not in acc_title and upper_map[w] not in acc_upper
    ]

    # Always keep all Step 3 VMT items + highest-frequency items up to 20,000 total
    vmt_items = sorted([x for x in truly_unknown if x["from_step3_vmt"]], key=lambda x: -x["freq"])
    other_items = sorted([x for x in truly_unknown if not x["from_step3_vmt"]], key=lambda x: -x["freq"])
    cap = 20000
    queue = vmt_items + other_items[: max(0, cap - len(vmt_items))]
    queue.sort(key=lambda x: -x["freq"])

    freq_floor = min((x["freq"] for x in other_items[: max(0, cap - len(vmt_items))]), default=0)

    out_path = ROOT_DIR / "raw_data/step5_vocab_queue.json"
    out_path.write_text(
        json.dumps(
            {
                "total_count": len(queue),
                "step3_vmt_count": len(vmt_items),
                "non_vmt_count": len(queue) - len(vmt_items),
                "freq_floor_non_vmt": freq_floor,
                "items": queue,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    print(f"[DONE] Saved {out_path}")
    print(f"  Total queue size   : {len(queue):,} (Step3 VMT={len(vmt_items):,}, non-VMT={len(queue)-len(vmt_items):,})")
    print(f"  Freq floor (non-VMT): {freq_floor:,}")
    print(f"  Sample top 30      : {[x['word'] for x in queue[:30]]}")
    print(f"  Sample Step3 VMT   : {[x['word'] for x in vmt_items[:20]]}")


if __name__ == "__main__":
    main()
