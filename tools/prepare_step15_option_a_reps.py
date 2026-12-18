"""
tools/prepare_step15_option_a_reps.py
=====================================
Step 15 Phase 15B — Step 1:
Mines zero-leakage 2-word joined-compound split REPs (`^w1w2$ w1_w2`) from
TDK/DD authority wordlists and FineWeb-2 (`vocab_ge5` + `cap_ge5`), guarded
against proper-noun collisions, 1-char diacritic-swap common words, DD valid
compounds, and non-standalone target tokens.

Saves raw_data/step15_option_a_reps.json without modifying repo files.
"""
from __future__ import annotations

import gzip
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
from build_common import find_hunspell, tr_lower


def _tr_title(s: str) -> str:
    if not s:
        return s
    c = s[0]
    u = "İ" if c == "i" else ("I" if c == "ı" else c.upper())
    return u + s[1:]


DIACRITIC_ALTS = {
    "a": ("â",),
    "â": ("a",),
    "i": ("ı", "î"),
    "ı": ("i", "î"),
    "î": ("i", "ı"),
    "o": ("ö",),
    "ö": ("o",),
    "u": ("ü", "û"),
    "ü": ("u", "û"),
    "û": ("u", "ü"),
    "c": ("ç",),
    "ç": ("c",),
    "g": ("ğ",),
    "ğ": ("g",),
    "s": ("ş",),
    "ş": ("s",),
}


def _gen_1char_diacritic_variants(word: str) -> list[str]:
    out: list[str] = []
    for idx, ch in enumerate(word):
        alts = DIACRITIC_ALTS.get(ch)
        if not alts:
            continue
        prefix, suffix = word[:idx], word[idx + 1 :]
        for alt in alts:
            out.append(f"{prefix}{alt}{suffix}")
    return out


def main():
    hun = find_hunspell() or "hunspell"
    fw2_path = ROOT / "raw_data/fineweb2_full_vocab_freq.json.gz"
    raw_fw2 = json.loads(gzip.open(fw2_path, "rt", encoding="utf-8").read())
    vocab_ge5: dict[str, int] = raw_fw2["vocab_ge5"]
    cap_ge5: dict[str, int] = raw_fw2["cap_ge5"]

    uni_dir = ROOT / "dist/turkspell-universal"
    aff_text = (uni_dir / "tr.aff").read_text(encoding="utf-8")
    dic_lines = (uni_dir / "tr.dic").read_text(encoding="utf-8").splitlines()[1:]
    single_dic = [l for l in dic_lines if " " not in l.split("\t", 1)[0].split("/", 1)[0]]
    single_heads_lower = {tr_lower(l.split("/", 1)[0]) for l in single_dic}

    # Gather DD words (raw_data/dil_dernegi_words.txt) to never split valid DD joined compounds
    dd_words_lower: set[str] = set()
    for line in (ROOT / "raw_data/dil_dernegi_words.txt").read_text(encoding="utf-8").splitlines():
        w = line.strip()
        if not w or "/" in w:
            if "/" in w:
                head, _, _ = w.partition("/")
                dd_words_lower.add(tr_lower(head))
            continue
        dd_words_lower.add(tr_lower(w))

    # Existing REP LHS in Universal tr.aff
    existing_rep_lhs: set[str] = set()
    for line in aff_text.splitlines():
        if line.startswith("REP "):
            parts = line.split()
            if len(parts) == 3:
                existing_rep_lhs.add(parts[1].lstrip("^").rstrip("$"))

    # Collect 2-word authority phrases cleanly (prefer exact lowercase entries from universal tr.dic first)
    two_word: dict[str, str] = {}
    for l in dic_lines:
        h = l.split("\t", 1)[0].split("/", 1)[0]
        parts = h.split()
        if len(parts) == 2 and all(p.isalpha() and p.islower() for p in parts):
            two_word.setdefault(parts[0] + parts[1], f"{parts[0]} {parts[1]}")

    for fname in ("raw_data/tdk_words.txt", "raw_data/dil_dernegi_words.txt"):
        for line in (ROOT / fname).read_text(encoding="utf-8").splitlines():
            w = line.strip()
            if not w or "/" in w or "(" in w:
                continue
            parts = w.split()
            if len(parts) == 2 and all(p.isalpha() for p in parts):
                if parts[0].islower() and parts[1].islower():
                    two_word.setdefault(parts[0] + parts[1], f"{parts[0]} {parts[1]}")
                elif parts[0][0].isupper() and parts[1].islower():
                    two_word.setdefault(tr_lower(parts[0]) + parts[1], f"{parts[0]} {parts[1]}")

    dropped_counts: Counter[str] = Counter()
    dropped_examples: dict[str, list[dict]] = {}

    def _drop(reason: str, j: str, tgt: str, fw2: int, extra: str = ""):
        dropped_counts[reason] += 1
        lst = dropped_examples.setdefault(reason, [])
        if len(lst) < 25:
            lst.append({"joined": j, "target": tgt, "fw2": fw2, "detail": extra})

    pre_cands: list[tuple[str, str, int]] = []
    for j, tgt in two_word.items():
        fw2 = int(vocab_ge5.get(j, 0))
        if fw2 < 20:
            continue
        if j in single_heads_lower:
            dropped_counts["in_single_heads_lower"] += 1
            continue
        if j in dd_words_lower:
            dropped_counts["in_dd_words_lower"] += 1
            continue
        if j in existing_rep_lhs:
            dropped_counts["in_existing_rep_lhs"] += 1
            continue
        pre_cands.append((j, tgt, fw2))

    pre_cands.sort(key=lambda x: (-x[2], x[0]))

    # Batch query universal tr.dic for j, _tr_title(j), and 1-char diacritic variants
    diac_map = {j: _gen_1char_diacritic_variants(j) for j, _, _ in pre_cands}
    to_check_uni = sorted(
        {j for j, _, _ in pre_cands}
        | {_tr_title(j) for j, _, _ in pre_cands}
        | {v for vs in diac_map.values() for v in vs}
    )
    proc_uni = subprocess.run(
        [hun, "-d", str(uni_dir / "tr"), "-i", "UTF-8", "-l"],
        input="\n".join(to_check_uni) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    rej_uni = {w.strip() for w in proc_uni.stdout.splitlines() if w.strip()}

    # Batch query temporary single-word-only tr.dic for target tokens (Guard 4)
    all_tgt_toks = sorted({tok for _, tgt, _ in pre_cands for tok in tgt.split()})
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        (td_p / "single.aff").write_text(aff_text, encoding="utf-8")
        (td_p / "single.dic").write_text(
            "\n".join([str(len(single_dic))] + single_dic) + "\n",
            encoding="utf-8",
        )
        proc_tok = subprocess.run(
            [hun, "-d", str(td_p / "single"), "-i", "UTF-8", "-l"],
            input="\n".join(all_tgt_toks) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        bad_single_toks = {w.strip() for w in proc_tok.stdout.splitlines() if w.strip()}

    rules: list[dict] = []
    for j, tgt, fw2 in pre_cands:
        if j not in rej_uni:
            _drop("accepted_standalone", j, tgt, fw2)
            continue
        title_j = _tr_title(j)
        if title_j not in rej_uni:
            _drop("guard1_title_accepted", j, tgt, fw2, f"title={title_j}")
            continue
        cap_f = int(cap_ge5.get(title_j, 0))
        if cap_f >= 50 and cap_f >= fw2 * 0.5:
            _drop("guard2_fw2_cap_proper", j, tgt, fw2, f"cap_ge5({title_j})={cap_f}")
            continue
        diac_hits = [
            (v, int(vocab_ge5.get(v, 0)))
            for v in diac_map[j]
            if v not in rej_uni and int(vocab_ge5.get(v, 0)) >= 50
        ]
        if diac_hits:
            diac_hits.sort(key=lambda x: -x[1])
            _drop("guard3_diacritic_common", j, tgt, fw2, f"{diac_hits[0][0]} (fw2={diac_hits[0][1]})")
            continue
        bad_t = [t for t in tgt.split() if t in bad_single_toks]
        if bad_t:
            _drop("guard4_target_token_invalid", j, tgt, fw2, f"bad={bad_t}")
            continue
        rhs = tgt.replace(" ", "_")
        lhs = f"^{j}$"
        rules.append({
            "lhs": lhs,
            "rhs": rhs,
            "rule": f"REP {lhs} {rhs}",
            "joined": j,
            "target": tgt,
            "fw2": fw2,
        })

    out_path = ROOT / "raw_data/step15_option_a_reps.json"
    out_obj = {
        "total_authority_two_word": len(two_word),
        "pre_candidates_fw2_ge20": len(pre_cands),
        "kept_count": len(rules),
        "dropped_counts": dict(dropped_counts),
        "dropped_examples": dropped_examples,
        "rules": rules,
    }
    out_path.write_text(json.dumps(out_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Authority 2-word phrases: {len(two_word):,}")
    print(f"Pre-candidates (FW2>=20, not single/dd/existing_rep): {len(pre_cands):,}")
    print(f"Kept guarded split REPs: {len(rules):,}")
    print("Dropped counts:", dict(dropped_counts))
    for reason, exs in dropped_examples.items():
        print(f"  {reason}: {[(e['joined'], e['target'], e['fw2'], e['detail']) for e in exs[:8]]}")
    print("\nTop 30 kept rules:")
    for r in rules[:30]:
        print(f"  {r['rule']:42s} (fw2={r['fw2']:,})")

    step15_14 = [
        "herneyse", "herhangibir", "anamuhalefet", "birsürü", "enaz",
        "kremşanti", "birtane", "dişhekimi", "sıksık", "anaakım",
        "allahaşkına", "yaşgünü", "özbakım", "busefer",
    ]
    kept_map = {r["joined"]: r for r in rules}
    print("\nCoverage of the 14 Step 15A regressions:")
    for w in step15_14:
        print(f"  {w:16s}: {kept_map[w]['rule'] if w in kept_map else 'MISSING'}")


if __name__ == "__main__":
    main()
