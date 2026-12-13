"""
tools/prepare_step4_queue.py
============================
Builds two clean classification queues from Step 1's 3M-doc FineWeb-2 sweep
(raw_data/step1_mined_entities_abbrevs.json) and saves them to
raw_data/step4_entities_queue.json:
  1. proper_entities (top 5,000 rejected capitalized entities)
  2. abbreviations (up to 1,000 aggregated rejected acronyms & dotted abbrevs)
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import tr_lower

DOMAIN_OR_FILE_EXT = (
    ".com", ".tr", ".net", ".org", ".io", ".gl", ".ly", ".co", ".gov", ".edu",
    ".php", ".html", ".htm", ".asp", ".aspx", ".jsp", ".xyz", ".ru", ".de",
    ".uk", ".me", ".tv", ".be", ".info", ".biz", ".pw", ".cc", ".in", ".fr",
    "www.", "pic.", "ftp.", "http", "sputnik", "/", "@",
)


def is_clean_proper_entity(ent: str) -> bool:
    if not ent or len(ent) < 2 or len(ent) > 40:
        return False
    if not ent[0].isupper():
        return False
    low = tr_lower(ent)
    if any(u in low for u in DOMAIN_OR_FILE_EXT):
        return False
    # Allow Turkish/Latin letters plus internal hyphen
    if not re.fullmatch(r"[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+(?:-[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+)*", ent):
        return False
    # Exclude ALL-CAPS acronyms from proper_entities queue (handled in abbrev queue)
    if ent.isupper() and len(ent) >= 2:
        return False
    return True


def is_clean_dotted_abbrev(stem: str) -> bool:
    low = tr_lower(stem)
    if any(u in low for u in DOMAIN_OR_FILE_EXT):
        return False
    if stem.startswith(".") or stem.endswith("..") or ".." in stem:
        return False
    parts = stem.rstrip(".").split(".")
    if len(parts) < 2 or len(stem) > 10:
        return False
    return all(1 <= len(p) <= 4 and p.isalpha() for p in parts)


def main() -> None:
    mined = json.loads((ROOT_DIR / "raw_data/step1_mined_entities_abbrevs.json").read_text(encoding="utf-8"))
    custom_names = json.loads((ROOT_DIR / "lexicons/custom_names.json").read_text(encoding="utf-8"))
    custom_abbrevs = json.loads((ROOT_DIR / "lexicons/custom_abbreviations.json").read_text(encoding="utf-8"))
    build_wordlists = json.loads((ROOT_DIR / "lexicons/build_wordlists.json").read_text(encoding="utf-8"))

    existing_names = {x["lemma"] for x in custom_names}
    existing_abbrevs = {x["lemma"] for x in custom_abbrevs}
    existing_compound_proper = {tr_lower(w) for w in build_wordlists.get("compound_proper_terms", [])}

    dic_heads = set()
    dic_lower = set()
    with open(ROOT_DIR / "tr.dic", encoding="utf-8") as f:
        next(f, None)
        for line in f:
            h = line.rstrip("\n").split("/", 1)[0]
            if h:
                dic_heads.add(h)
                if h.islower():
                    dic_lower.add(h)

    # 1. Build proper_entities queue (top 5,000)
    proper_queue = []
    seen_ent = set()
    for item in mined["rejected_proper_entities"]:
        ent = item["entity"]
        if ent in seen_ent or not is_clean_proper_entity(ent):
            continue
        if ent in existing_names:
            continue
        ent_low = tr_lower(ent)
        if ent_low in existing_compound_proper:
            continue
        seen_ent.add(ent)
        sufs = dict(sorted(item["suffixes"].items(), key=lambda kv: -kv[1])[:6])
        exs = [ex["form"] for ex in item.get("rejected_examples", [])[:3]]
        proper_queue.append({
            "entity": ent,
            "rejected_freq": item["rejected_freq"],
            "has_lower_in_dic": ent_low in dic_lower,
            "top_suffixes": sufs,
            "examples": exs,
        })
        if len(proper_queue) >= 5000:
            break

    # 2. Build abbreviations queue (up to 1,000)
    agg = defaultdict(lambda: {"freq": 0, "in_abbrev": False, "suffixes": {}, "examples": []})
    for item in mined["rejected_abbrev_inflections"]:
        form = item["form"]
        freq = item["freq"]
        low = tr_lower(form)
        if any(u in low for u in DOMAIN_OR_FILE_EXT):
            continue
        if "'" in form or "’" in form:
            stem, suf = re.split(r"['’]", form, maxsplit=1)
        else:
            stem, suf = form, ""
        if len(stem) <= 1 or any(ch.isdigit() for ch in stem):
            continue
        # Must be either mostly uppercase/alpha acronym OR clean dotted abbrev
        is_dotted = "." in stem
        if is_dotted:
            if not is_clean_dotted_abbrev(stem):
                continue
        else:
            # Skip non-acronyms or multi-punctuation tokens
            if not stem.isalpha() or not any(c.isupper() for c in stem):
                continue
        rec = agg[stem]
        rec["freq"] += freq
        rec["in_abbrev"] = rec["in_abbrev"] or bool(item.get("in_abbrev_set")) or (stem in existing_abbrevs)
        if suf:
            rec["suffixes"][suf] = rec["suffixes"].get(suf, 0) + freq
        if len(rec["examples"]) < 4:
            rec["examples"].append(form)

    abbr_candidates = []
    for stem, rec in sorted(agg.items(), key=lambda kv: -kv[1]["freq"]):
        is_dotted = "." in stem
        # Require higher frequency for non-all-caps (to filter titlecase person names like Kur from Kur'anı)
        if is_dotted:
            if rec["freq"] < 80:
                continue
        elif stem.isupper():
            if rec["freq"] < 30:
                continue
        else:
            # Mixed case (e.g., BOTAŞ already isupper; e.g., RoHS, DeFi, eDevlet)
            if rec["freq"] < 150:
                continue
        sufs = dict(sorted(rec["suffixes"].items(), key=lambda kv: -kv[1])[:6])
        abbr_candidates.append({
            "abbrev": stem,
            "total_freq": rec["freq"],
            "is_dotted": is_dotted,
            "in_abbrev_set": rec["in_abbrev"],
            "in_tr_dic": stem in dic_heads,
            "top_suffixes": sufs,
            "examples": rec["examples"],
        })
        if len(abbr_candidates) >= 1000:
            break

    out_path = ROOT_DIR / "raw_data/step4_entities_queue.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "proper_count": len(proper_queue),
                "abbrev_count": len(abbr_candidates),
                "proper_entities": proper_queue,
                "abbreviations": abbr_candidates,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    print(f"[DONE] Saved {out_path}")
    print(f"  proper_entities: {len(proper_queue):,}")
    print(f"    sample top 10: {[x['entity'] for x in proper_queue[:10]]}")
    print(f"  abbreviations  : {len(abbr_candidates):,}")
    print(f"    sample top 15: {[(x['abbrev'], x['total_freq']) for x in abbr_candidates[:15]]}")


if __name__ == "__main__":
    main()
