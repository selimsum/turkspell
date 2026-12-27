"""
tools/apply_step24.py
=====================
Step 24 — Phase 24B (Revised: TRY + Track 2 REPs, no bulk real-TDK NoSuggest):
Idempotently updates:
  1. lexicons/build_wordlists.json -> ensures "step24_nosuggest_stems" is removed
     (Phase 24B benchmark verification proved bulk family_freq==0 real-TDK NoSuggest
     accounted for 41/41 v3 Flagship TDK regressions and 2/2 circumflex DD drops).
  2. lexicons/extra_rep_rules.json:
     - A. Fixes 6 pre-existing legacy REP bugs in-place.
     - B. Promotes 3 shadowed exact REPs (^bıcak$, ^denicem$, ^aksıyon$) above
          'REP ıcak$ acak'.
     - C. Inserts 25 spoken suffix REPs (21 missing + 4 -yo$) immediately after
          'REP müyom$ müyorum' (before 'REP ıyon$ iyon').
     - D. Appends 13 vetted spoken & fused open-compound REPs (incl. lowercase
          ^birgün$ bir_gün).

Usage:
  python tools/apply_step24.py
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
BUILD_WORDLISTS_PATH = ROOT / "lexicons" / "build_wordlists.json"
EXTRA_REP_PATH = ROOT / "lexicons" / "extra_rep_rules.json"
QUEUE_PATH = ROOT / "raw_data" / "step24_queue.json"

LEGACY_FIXES: dict[str, str] = {
    "REP ^oyüzden$ yüzden": "REP ^oyüzden$ o_yüzden",
    "REP ^nolurr$ ne_oldu": "REP ^nolurr$ ne_olur",
    "REP ^almıcam$ alacağım": "REP ^almıcam$ almayacağım",
    "REP ^ariyom$ alıyorum": "REP ^ariyom$ arıyorum",
    "REP ^görüyon$ görüyor": "REP ^görüyon$ görüyorsun",
    "REP ^bakıyon$ bakıyor": "REP ^bakıyon$ bakıyorsun",
}

PROMOTE_BEFORE_ICAK = [
    "REP ^bıcak$ bıçak",
    "REP ^denicem$ deneyeceğim",
    "REP ^aksıyon$ aksiyon",
]

YO_SUFFIX_REPS = [
    "REP ıyo$ ıyor",
    "REP iyo$ iyor",
    "REP uyo$ uyor",
    "REP üyo$ üyor",
]

VETTED_WORD_REPS = [
    "REP ^nolur$ ne_olur",
    "REP ^napıyon$ ne_yapıyorsun",
    "REP ^napiyon$ ne_yapıyorsun",
    "REP ^napcam$ ne_yapacağım",
    "REP ^napcaz$ ne_yapacağız",
    "REP ^nehaber$ ne_haber",
    "REP ^yapiyo$ yapıyor",
    "REP ^anlatcam$ anlatacağım",
    "REP ^birgün$ bir_gün",
    "REP ^birtek$ bir_tek",
    "REP ^pekgüzel$ pek_güzel",
    "REP ^ikibin$ iki_bin",
    "REP ^biryer$ bir_yer",
]


def main() -> None:
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    bwl = json.loads(BUILD_WORDLISTS_PATH.read_text(encoding="utf-8"))
    reps: list[str] = json.loads(EXTRA_REP_PATH.read_text(encoding="utf-8"))

    # ── 1. Ensure bulk step24_nosuggest_stems is removed cleanly ────────────
    if "step24_nosuggest_stems" in bwl:
        removed_cnt = len(bwl.pop("step24_nosuggest_stems"))
        BUILD_WORDLISTS_PATH.write_text(
            json.dumps(bwl, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"[build_wordlists.json] Removed step24_nosuggest_stems ({removed_cnt:,} entries)")
    else:
        print("[build_wordlists.json] step24_nosuggest_stems already absent")

    # ── 2. Update lexicons/extra_rep_rules.json ─────────────────────────────
    orig_rep_count = len(reps)
    fixed_counts: dict[str, int] = {}
    new_reps: list[str] = []
    for r in reps:
        if r in LEGACY_FIXES:
            repl = LEGACY_FIXES[r]
            fixed_counts[r] = fixed_counts.get(r, 0) + 1
            new_reps.append(repl)
        else:
            new_reps.append(r)

    # B. Promote shadowed exact REPs immediately before 'REP ıcak$ acak'
    promote_set = set(PROMOTE_BEFORE_ICAK)
    new_reps = [r for r in new_reps if r not in promote_set]
    try:
        icak_idx = new_reps.index("REP ıcak$ acak")
    except ValueError as exc:
        raise RuntimeError("Could not locate anchor 'REP ıcak$ acak' in extra_rep_rules.json") from exc
    new_reps[icak_idx:icak_idx] = PROMOTE_BEFORE_ICAK

    # C. Insert 25 spoken suffix REPs immediately after 'REP müyom$ müyorum'
    missing_21 = [f"REP {p} {r}" for p, r in queue["missing_spoken_suffix_reps"]]
    if len(missing_21) != 21:
        raise RuntimeError(f"Expected 21 missing spoken suffix REPs, got {len(missing_21)}")
    suffix_25 = missing_21 + YO_SUFFIX_REPS
    existing_set = set(new_reps)
    to_insert_suffix = [r for r in suffix_25 if r not in existing_set]
    if to_insert_suffix:
        try:
            muyom_idx = new_reps.index("REP müyom$ müyorum")
        except ValueError as exc:
            raise RuntimeError("Could not locate anchor 'REP müyom$ müyorum' in extra_rep_rules.json") from exc
        new_reps[muyom_idx + 1 : muyom_idx + 1] = to_insert_suffix
        existing_set.update(to_insert_suffix)

    # D. Append vetted word-level spoken & fused open-compound REPs
    appended_word: list[str] = []
    for r in VETTED_WORD_REPS:
        if r not in existing_set:
            new_reps.append(r)
            existing_set.add(r)
            appended_word.append(r)

    EXTRA_REP_PATH.write_text(
        json.dumps(new_reps, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"[extra_rep_rules.json] {orig_rep_count} -> {len(new_reps)} rules")
    print(f"  Legacy fixes applied: {len(fixed_counts)}/6 -> {fixed_counts}")
    print(f"  Promoted before 'REP ıcak$ acak': {len(PROMOTE_BEFORE_ICAK)} ({PROMOTE_BEFORE_ICAK})")
    print(f"  Spoken suffix REPs inserted after 'REP müyom$ müyorum': {len(to_insert_suffix)} (target=25)")
    print(f"  Vetted word REPs appended: {len(appended_word)} ({appended_word})")


if __name__ == "__main__":
    main()
