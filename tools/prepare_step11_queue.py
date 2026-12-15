#!/usr/bin/env python3
"""
tools/prepare_step11_queue.py
=============================
Step 11 Phase 11A:
Builds two clean, zero-leakage candidate queues from FineWeb-2 + prior Step 1/8 sweeps
and saves them to raw_data/step11_queue.json:
  - Queue A (`deep_proper_entities`, cap 12,000):
      A1: `step1_mined_entities_abbrevs.json` rejected proper entities beyond Step 4's 5,000,
          strictly filtered so NEITHER the entity NOR its lowercase form is accepted by
          post-Step-10 `dist/turkspell-universal/tr`.
      A2: `step8_qwen4_reps.json` `valid_or_entity` tokens with FineWeb-2 cap_ratio >= 0.35
          and freq >= 30, rejected in lowercase, TitleCase, and ALLCAPS.
  - Queue B (`deep_modern_lexicon`, cap 10,000):
      B1: `step8_qwen4_reps.json` `valid_or_entity` tokens with cap_ratio < 0.35, freq >= 30,
          rejected in lowercase, TitleCase, and ALLCAPS.
      B2: Unadjudicated FineWeb-2 mid-frequency lowercase tokens (freq >= 50, cap_ratio < 0.35)
          not covered by Steps 3/5/8 or Queue A, rejected in lowercase, TitleCase, and ALLCAPS.

Zero benchmark leakage: strictly excludes any benchmark or trwiki files.
"""
from __future__ import annotations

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
from build_common import find_hunspell, tr_lower, tr_title, tr_upper  # noqa: E402

DOMAIN_OR_FILE_EXT = (
    ".com", ".tr", ".net", ".org", ".io", ".gl", ".ly", ".co", ".gov", ".edu",
    ".php", ".html", ".htm", ".asp", ".aspx", ".jsp", ".xyz", ".ru", ".de",
    ".uk", ".me", ".tv", ".be", ".info", ".biz", ".pw", ".cc", ".in", ".fr",
    "www.", "pic.", "ftp.", "http", "sputnik", "/", "@",
)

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

RE_ENTITY = re.compile(r"^[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+(?:-[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+)*$")
RE_TR_LC = re.compile(r"^[a-zçğıöşüâîû]+$")


def hunspell_accepted(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not words:
        return set()
    accepted: set[str] = set()
    for i in range(0, len(words), 50000):
        chunk = words[i : i + 50000]
        res = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-i", "UTF-8", "-G"],
            input="\n".join(chunk) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        accepted.update(line for line in res.stdout.splitlines() if line)
    return accepted


def main() -> None:
    hunspell_bin = find_hunspell()
    assert hunspell_bin, "hunspell binary not found"
    dict_path = ROOT_DIR / "dist" / "turkspell-universal" / "tr"

    print("[*] Loading existing lexicons and prior sweep artifacts...")
    custom_names = json.loads((ROOT_DIR / "lexicons/custom_names.json").read_text(encoding="utf-8"))
    existing_names_lc = {tr_lower(x["lemma"]) for x in custom_names if x.get("lemma")}

    build_wordlists = json.loads((ROOT_DIR / "lexicons/build_wordlists.json").read_text(encoding="utf-8"))
    existing_compound_lc = {tr_lower(w) for w in build_wordlists.get("compound_proper_terms", [])}

    s4 = json.loads((ROOT_DIR / "raw_data/step4_entities_queue.json").read_text(encoding="utf-8"))
    s4_ents_lc = {tr_lower(x["entity"]) for x in s4.get("proper_entities", []) if x.get("entity")}

    s3 = json.loads((ROOT_DIR / "raw_data/step3_qwen4_adjudicated.json").read_text(encoding="utf-8"))
    s3_all_words = {tr_lower(x["word"]) for x in s3.get("results", []) if x.get("word")}

    s5 = json.loads((ROOT_DIR / "raw_data/step5_vocab_queue.json").read_text(encoding="utf-8"))
    s5_all_words = {tr_lower(x["word"]) for x in s5.get("items", []) if x.get("word")}

    s8 = json.loads((ROOT_DIR / "raw_data/step8_qwen4_reps.json").read_text(encoding="utf-8"))
    s8_results = s8.get("results", [])
    s8_all_words = {tr_lower(x["word"]) for x in s8_results if x.get("word")}
    s8_voe = {
        x["word"]: x
        for x in s8_results
        if isinstance(x, dict) and x.get("category") == "valid_or_entity" and x.get("word")
    }

    with gzip.open(ROOT_DIR / "raw_data/fineweb2_full_vocab_freq.json.gz", "rt", encoding="utf-8") as f:
        fw = json.load(f)
    vocab_ge5: dict[str, int] = fw["vocab_ge5"]
    cap_ge5: dict[str, int] = fw["cap_ge5"]

    mined = json.loads((ROOT_DIR / "raw_data/step1_mined_entities_abbrevs.json").read_text(encoding="utf-8"))

    # =========================================================================
    # Queue A: deep_proper_entities (cap: 12,000)
    # =========================================================================
    raw_a1 = []
    for item in mined.get("rejected_proper_entities", []):
        ent = item.get("entity", "")
        if not ent or len(ent) < 3 or len(ent) > 30:
            continue
        if not ent[0].isupper() or (ent.isupper() and len(ent) >= 2):
            continue
        if not RE_ENTITY.fullmatch(ent):
            continue
        ent_lc = tr_lower(ent)
        if any(u in ent_lc for u in DOMAIN_OR_FILE_EXT):
            continue
        if ent_lc in s4_ents_lc or ent_lc in existing_names_lc or ent_lc in existing_compound_lc:
            continue
        raw_a1.append(item)

    a1_forms = set()
    for item in raw_a1:
        a1_forms.add(item["entity"])
        a1_forms.add(tr_lower(item["entity"]))
    a1_acc = hunspell_accepted(sorted(a1_forms), hunspell_bin, dict_path)

    queue_a_by_lc: dict[str, dict] = {}
    for item in raw_a1:
        ent = item["entity"]
        ent_lc = tr_lower(ent)
        if ent in a1_acc or ent_lc in a1_acc:
            continue
        if ent_lc in queue_a_by_lc:
            continue
        fw_f = vocab_ge5.get(ent_lc, 0)
        cr = round(cap_ge5.get(ent_lc, 0) / fw_f, 3) if fw_f > 0 else 1.0
        sufs = dict(sorted((item.get("suffixes") or {}).items(), key=lambda kv: -kv[1])[:5])
        exs = [ex["form"] for ex in (item.get("rejected_examples") or [])[:3] if isinstance(ex, dict) and ex.get("form")]
        queue_a_by_lc[ent_lc] = {
            "entity": ent,
            "freq": int(item.get("rejected_freq", 0)),
            "cap_ratio": cr,
            "top_suffixes": sufs,
            "examples": exs,
            "source": "step1_mined",
        }
    pool_a1_count = len(queue_a_by_lc)

    # Pool A2: step8_voe with cap_ratio >= 0.35
    a2_words = []
    for w in s8_voe:
        if not (3 <= len(w) <= 28) or not RE_TR_LC.fullmatch(w):
            continue
        if w in existing_names_lc or w in queue_a_by_lc:
            continue
        freq = int(vocab_ge5.get(w, 0))
        if freq < 30:
            continue
        cr = cap_ge5.get(w, 0) / freq
        if cr >= 0.35:
            a2_words.append((w, freq, cr))

    a2_forms = set()
    for w, _, _ in a2_words:
        a2_forms.add(w)
        a2_forms.add(tr_title(w))
        a2_forms.add(tr_upper(w))
    a2_acc = hunspell_accepted(sorted(a2_forms), hunspell_bin, dict_path)

    pool_a2_count = 0
    for w, freq, cr in a2_words:
        wt = tr_title(w)
        wu = tr_upper(w)
        if w in a2_acc or wt in a2_acc or wu in a2_acc:
            continue
        queue_a_by_lc[w] = {
            "entity": wt,
            "raw_word": w,
            "freq": freq,
            "cap_ratio": round(cr, 3),
            "top_suffixes": {},
            "examples": [],
            "source": "step8_voe_cap",
        }
        pool_a2_count += 1

    queue_a = sorted(queue_a_by_lc.values(), key=lambda x: (-x["freq"], x["entity"]))[:12000]
    qa_lc_set = {tr_lower(x["entity"]) for x in queue_a}

    # =========================================================================
    # Queue B: deep_modern_lexicon (cap: 10,000)
    # =========================================================================
    # Pool B1: step8_voe with cap_ratio < 0.35
    b1_raw = []
    for w in s8_voe:
        if not (3 <= len(w) <= 28) or not RE_TR_LC.fullmatch(w):
            continue
        if w in PURE_EN_OR_BOILERPLATE or w in qa_lc_set:
            continue
        freq = int(vocab_ge5.get(w, 0))
        if freq < 30:
            continue
        cr = cap_ge5.get(w, 0) / freq
        if cr < 0.35:
            b1_raw.append((w, freq, cr))

    b1_forms = set()
    for w, _, _ in b1_raw:
        b1_forms.add(w)
        b1_forms.add(tr_title(w))
        b1_forms.add(tr_upper(w))
    b1_acc = hunspell_accepted(sorted(b1_forms), hunspell_bin, dict_path)

    pool_b1 = []
    b1_words_set = set()
    for w, freq, cr in b1_raw:
        if w in b1_acc or tr_title(w) in b1_acc or tr_upper(w) in b1_acc:
            continue
        b1_words_set.add(w)
        pool_b1.append({
            "word": w,
            "freq": freq,
            "cap_ratio": round(cr, 3),
            "source": "step8_voe_lc",
        })
    pool_b1.sort(key=lambda x: (-x["freq"], x["word"]))

    # Pool B2: unadjudicated FineWeb-2 lowercase-dominant tokens (freq >= 50)
    b2_raw = []
    for w, freq in vocab_ge5.items():
        if freq < 50 or not (4 <= len(w) <= 26) or not RE_TR_LC.fullmatch(w):
            continue
        if (
            w in PURE_EN_OR_BOILERPLATE
            or w in s3_all_words
            or w in s5_all_words
            or w in s8_all_words
            or w in qa_lc_set
            or w in b1_words_set
        ):
            continue
        cr = cap_ge5.get(w, 0) / freq
        if cr < 0.35:
            b2_raw.append((w, int(freq), cr))

    b2_raw.sort(key=lambda x: (-x[1], x[0]))
    # Batch check hunspell acceptance in chunks to fill up to 10,000 total
    needed_b2 = max(0, 10000 - len(pool_b1))
    pool_b2 = []
    chunk_size = 15000
    for start in range(0, len(b2_raw), chunk_size):
        if len(pool_b2) >= needed_b2:
            break
        slice_items = b2_raw[start : start + chunk_size]
        forms = set()
        for w, _, _ in slice_items:
            forms.add(w)
            forms.add(tr_title(w))
            forms.add(tr_upper(w))
        acc = hunspell_accepted(sorted(forms), hunspell_bin, dict_path)
        for w, freq, cr in slice_items:
            if w in acc or tr_title(w) in acc or tr_upper(w) in acc:
                continue
            pool_b2.append({
                "word": w,
                "freq": freq,
                "cap_ratio": round(cr, 3),
                "source": "fw2_midfreq_lc",
            })
            if len(pool_b2) >= needed_b2:
                break

    queue_b = pool_b1 + pool_b2
    payload = {
        "stats": {
            "queue_a_total": len(queue_a),
            "queue_a_pool_a1_step1_mined_filtered": pool_a1_count,
            "queue_a_pool_a2_step8_voe_cap": pool_a2_count,
            "queue_b_total": len(queue_b),
            "queue_b_pool_b1_step8_voe_lc": len(pool_b1),
            "queue_b_pool_b2_fw2_midfreq_lc": len(pool_b2),
        },
        "deep_proper_entities": queue_a,
        "deep_modern_lexicon": queue_b,
    }
    out_path = ROOT_DIR / "raw_data/step11_queue.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[OK] Saved {out_path}")
    print("Stats:", json.dumps(payload["stats"], ensure_ascii=False, indent=2))
    print("Queue A top 20:", [(x["entity"], x["freq"], x["cap_ratio"], x["source"]) for x in queue_a[:20]])
    print("Queue A tail 10:", [(x["entity"], x["freq"], x["cap_ratio"], x["source"]) for x in queue_a[-10:]])
    print("Queue B top 20:", [(x["word"], x["freq"], x["cap_ratio"], x["source"]) for x in queue_b[:20]])
    print("Queue B B2 top 20:", [(x["word"], x["freq"], x["cap_ratio"]) for x in pool_b2[:20]])


if __name__ == "__main__":
    main()
