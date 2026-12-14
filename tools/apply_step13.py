"""
tools/apply_step13.py
=====================
Step 13 Phase 13B:
Applies verified CompoundP3sg (-sI possessive compound) audit decisions from
raw_data/step13_findings.json across Turkspell source lexicons:
  1. lexicons/authority_pos_completed.json (+verified missing CompoundP3sg, -verified false CompoundP3sg)
  2. lexicons/zemberek_lexicon.json (+verified missing CompoundP3sg, -verified false & non-vowel bugs)
  3. lexicons/modern_turkish_lexicon.json (-istihbari false CompoundP3sg)
  4. lexicons/build_wordlists.json (fix kübit -> F1, nötrino -> B4, ortaparmak -> non_verb_mak_nouns)

Saves audit summary to raw_data/step13_apply_summary.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
from build_common import noun_chain, tr_lower
from utf8_flag_mapping import LONG_TO_UTF8, remap_flag_string

# Spot-checked exclusions from Phase 13A:
# - Non-compounds / inflected / agentive forms caught during short-tail audit
EXCLUDE_ADDS = {
    "adesi", "dağlağı", "dikeği", "dişeği", "dumağı", "düzeği",
    "gözdikeği", "gözebi", "gözleği", "günısı", "iteği", "sagucu",
    "stadı", "tumağı", "cıdağı", "sarıağı",
}
# - Real CompoundP3sg stems preserved against conservative removal
EXCLUDE_REMOVES = {"tanyeli", "çingülü", "kalburüstü"}


def main():
    findings = json.loads((ROOT / "raw_data" / "step13_findings.json").read_text(encoding="utf-8"))

    add_set = {x["word"] for x in findings["add_verified"] if x["word"] not in EXCLUDE_ADDS}
    rem_set = {x["word"] for x in findings["remove_verified"] if x["word"] not in EXCLUDE_REMOVES}
    non_vowel_bugs = {"büyükşehir", "ortaparmak", "şöylemesine"}
    rem_all = rem_set | non_vowel_bugs

    stats = {
        "auth_added": 0,
        "auth_removed": 0,
        "zem_added": 0,
        "zem_removed": 0,
        "mod_removed": 0,
        "bwl_fixed": [],
    }

    # 1. Update lexicons/authority_pos_completed.json
    auth_path = ROOT / "lexicons" / "authority_pos_completed.json"
    auth_data = json.loads(auth_path.read_text(encoding="utf-8"))
    for item in auth_data:
        lem = tr_lower(item.get("lemma", ""))
        attrs = list(item.get("attributes", []))
        if lem in add_set and "CompoundP3sg" not in attrs:
            attrs.append("CompoundP3sg")
            item["attributes"] = attrs
            stats["auth_added"] += 1
        elif lem in rem_all and "CompoundP3sg" in attrs:
            item["attributes"] = [a for a in attrs if a != "CompoundP3sg"]
            stats["auth_removed"] += 1
    auth_path.write_text(json.dumps(auth_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. Update lexicons/zemberek_lexicon.json
    zem_path = ROOT / "lexicons" / "zemberek_lexicon.json"
    zem_data = json.loads(zem_path.read_text(encoding="utf-8"))
    for item in zem_data:
        lem = tr_lower(item.get("lemma", ""))
        attrs = list(item.get("attributes", []))
        if lem == "ortaparmak":
            item["pos"] = "Noun"
            item["attributes"] = ["Voicing"]
            stats["zem_removed"] += 1
            continue
        if lem in add_set and item.get("pos") in ("Noun", "Adjective") and "CompoundP3sg" not in attrs:
            attrs.append("CompoundP3sg")
            item["attributes"] = attrs
            stats["zem_added"] += 1
        elif lem in rem_all and "CompoundP3sg" in attrs:
            item["attributes"] = [a for a in attrs if a != "CompoundP3sg"]
            stats["zem_removed"] += 1
    zem_path.write_text(json.dumps(zem_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. Update lexicons/modern_turkish_lexicon.json
    mod_path = ROOT / "lexicons" / "modern_turkish_lexicon.json"
    mod_data = json.loads(mod_path.read_text(encoding="utf-8"))
    for item in mod_data:
        lem = tr_lower(item.get("lemma", ""))
        attrs = list(item.get("attributes", []))
        if lem in rem_all and "CompoundP3sg" in attrs:
            item["attributes"] = [a for a in attrs if a != "CompoundP3sg"]
            stats["mod_removed"] += 1
    mod_path.write_text(json.dumps(mod_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4. Update lexicons/build_wordlists.json (kübit, nötrino, ortaparmak)
    bwl_path = ROOT / "lexicons" / "build_wordlists.json"
    bwl = json.loads(bwl_path.read_text(encoding="utf-8"))

    kubit_flags = remap_flag_string("A3 CI CK DE F1 I2 L2 LI LK N3 P3 P7 PF PP PU PW Q2 R2 SL SZ Y2 cl".replace(" ", ""))
    notrino_flags = remap_flag_string("B4 a2 y1 L1 R1 n2 i1 Q1 PB PT P2 P6 PO PR CL LI LK SZ CI CK SL DL DT DE".replace(" ", ""))
    new_lmw = []
    for entry in bwl.get("legitimate_missed_words", []):
        head = entry.split("/")[0]
        if head == "kübit":
            new_lmw.append(f"kübit/{kubit_flags}")
            stats["bwl_fixed"].append("kübit -> F1 (front unrounded unvoiced consonant noun)")
        elif head == "nötrino":
            new_lmw.append(f"nötrino/{notrino_flags}")
            stats["bwl_fixed"].append("nötrino -> B4 (back rounded vowel noun)")
        else:
            new_lmw.append(entry)
    bwl["legitimate_missed_words"] = new_lmw

    nvm = bwl.get("non_verb_mak_nouns", [])
    if "ortaparmak" not in nvm:
        nvm.append("ortaparmak")
        bwl["non_verb_mak_nouns"] = sorted(set(nvm))
        stats["bwl_fixed"].append("ortaparmak -> added to non_verb_mak_nouns")

    c1_clean = remap_flag_string(noun_chain("C1"))
    c3_clean = remap_flag_string(noun_chain("C3"))
    new_eah = []
    for entry in bwl.get("extra_authority_headwords", []):
        head = entry.split("/")[0]
        if head == "buzdağı":
            new_eah.append(f"buzdağı/{c1_clean}")
            stats["bwl_fixed"].append("buzdağı -> hardened C1 flags")
        elif head == "gökcismi":
            new_eah.append(f"gökcismi/{c3_clean}")
            stats["bwl_fixed"].append("gökcismi -> hardened C3 flags")
        else:
            new_eah.append(entry)
    bwl["extra_authority_headwords"] = new_eah

    bwl_path.write_text(json.dumps(bwl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "final_add_count": len(add_set),
        "final_remove_count": len(rem_set),
        "non_vowel_bugs_fixed": sorted(non_vowel_bugs | {"kübit", "nötrino"}),
        "stats": stats,
    }
    sum_path = ROOT / "raw_data" / "step13_apply_summary.json"
    sum_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[OK] Step 13 lexicons updated:", json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
