#!/usr/bin/env python3
"""Step 9 Phase 9B: Apply audited morphological fixes to lexicons/build_wordlists.json.

Changes applied (idempotent):
1. Move 10 misclassified InverseHarmony -at/-ak stems from `back_novoicing_stems`
   to `front_novoicing_stems` and remove stale `base_head_flag_overrides`:
   kıraat, şefaat, feragat, liyakat, refakat, sefahat, sarahat, itaat, kanaat, iştirak.
2. Move `kabahat` from `base_head_flag_overrides` to `front_novoicing_stems`;
   set `base_head_flag_overrides["hal"]` to pure FRONT_UNVOICED_FLAGS + "∟" (`G3` doubling).
3. Move `golf` from `back_rounded_novoicing_stems` & `base_head_flag_overrides`
   to `base_palatal_l_heads`.
4. Move `bumerang` from `front_novoicing_stems` & `base_head_flag_overrides`
   to `back_novoicing_stems`.
5. Add 16 Tier-1 audited NoVoicing stems:
   - back_novoicing_stems: birkaç, manat
   - back_rounded_novoicing_stems: turp, tarot, isot, despot, sukut
   - front_novoicing_stems: hibrit, kompozit, perlit, vesaik, şerik, evet, siret, hayalperest, müttefik

Usage:
  python tools/apply_step9_morph_fixes.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from utf8_flag_mapping import LONG_TO_UTF8, remap_flag_string

BW_PATH = ROOT_DIR / "lexicons" / "build_wordlists.json"
SUMMARY_PATH = ROOT_DIR / "raw_data" / "step9_applied_summary.json"

FRONT_UNVOICED_FLAGS = remap_flag_string(
    "A3 CI CK DE F1 I2 L2 LI LK N3 P3 P7 PF PP PU PW Q2 R2 SL SZ Y2 cl vc".replace(" ", "")
)
HAL_PURE_FRONT_FLAGS = FRONT_UNVOICED_FLAGS + LONG_TO_UTF8["G3"]  # "∟"

INV_HARM_MOVE_TO_FRONT = [
    "kıraat", "şefaat", "feragat", "liyakat", "refakat",
    "sefahat", "sarahat", "itaat", "kanaat", "iştirak",
]

ADD_BACK_NOVOICING = ["birkaç", "manat"]
ADD_BACK_ROUNDED_NOVOICING = ["turp", "tarot", "isot", "despot", "sukut"]
ADD_FRONT_NOVOICING = [
    "hibrit", "kompozit", "perlit", "vesaik", "şerik",
    "evet", "siret", "hayalperest", "müttefik",
]


def _append_unique(lst: list[str], items: list[str]) -> int:
    seen = set(lst)
    added = 0
    for w in items:
        if w not in seen:
            lst.append(w)
            seen.add(w)
            added += 1
    return added


def _remove_items(lst: list[str], to_remove: set[str]) -> tuple[list[str], int]:
    new_lst = [w for w in lst if w not in to_remove]
    return new_lst, len(lst) - len(new_lst)


def main() -> None:
    with open(BW_PATH, "r", encoding="utf-8") as f:
        bw = json.load(f)

    counts = {}

    # 1. Remove misclassified InverseHarmony & bumerang & golf from old lists / overrides
    bw["back_novoicing_stems"], counts["removed_back_nv"] = _remove_items(
        bw["back_novoicing_stems"], set(INV_HARM_MOVE_TO_FRONT)
    )
    bw["back_rounded_novoicing_stems"], counts["removed_back_rnd_nv"] = _remove_items(
        bw["back_rounded_novoicing_stems"], {"golf"}
    )
    bw["front_novoicing_stems"], counts["removed_front_nv"] = _remove_items(
        bw["front_novoicing_stems"], {"bumerang"}
    )

    overrides = bw["base_head_flag_overrides"]
    removed_ov = 0
    for w in INV_HARM_MOVE_TO_FRONT + ["kabahat", "golf", "bumerang", "total"]:
        if w in overrides:
            del overrides[w]
            removed_ov += 1
    counts["removed_overrides"] = removed_ov

    # 2. Update hal override to pure front unvoiced + doubling G3 ("∟")
    hal_changed = int(overrides.get("hal") != HAL_PURE_FRONT_FLAGS)
    overrides["hal"] = HAL_PURE_FRONT_FLAGS
    counts["hal_override_updated"] = hal_changed

    # 3. Add targets to correct lists (idempotent)
    counts["added_front_nv_invharm"] = _append_unique(bw["front_novoicing_stems"], INV_HARM_MOVE_TO_FRONT + ["kabahat"])
    counts["added_palatal_l"] = _append_unique(bw["base_palatal_l_heads"], ["golf"])
    counts["added_back_nv"] = _append_unique(bw["back_novoicing_stems"], ["bumerang"] + ADD_BACK_NOVOICING)
    counts["added_back_rnd_nv"] = _append_unique(bw["back_rounded_novoicing_stems"], ADD_BACK_ROUNDED_NOVOICING)
    counts["added_front_nv_typo"] = _append_unique(bw["front_novoicing_stems"], ADD_FRONT_NOVOICING)

    with open(BW_PATH, "w", encoding="utf-8") as f:
        json.dump(bw, f, ensure_ascii=False, indent=2)
        f.write("\n")

    summary = {
        "counts": counts,
        "list_sizes": {
            "back_novoicing_stems": len(bw["back_novoicing_stems"]),
            "back_rounded_novoicing_stems": len(bw["back_rounded_novoicing_stems"]),
            "front_novoicing_stems": len(bw["front_novoicing_stems"]),
            "base_palatal_l_heads": len(bw["base_palatal_l_heads"]),
            "base_head_flag_overrides": len(bw["base_head_flag_overrides"]),
        },
        "hal_flags": HAL_PURE_FRONT_FLAGS,
    }
    SUMMARY_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
