# Turkspell Step 3 Report: Qwen4 Typo Adjudication & Compact `REP` Synthesis

## 1. Qwen4-35B-A3B-FP8 Adjudication Summary
- **Queue Adjudicated**: 10,000 / 10,000
- **Verified High-Confidence Corrections**: 4,598
- **Category Breakdown**: `typo`: 2,517, `ascii_diacritic`: 2,463, `foreign_or_noise`: 2,059, `valid_missing_turkish`: 1,002, `merged_compound`: 756, `merged_clitic`: 525, `circumflex`: 447, `proper_or_brand`: 116, `colloquial`: 115

## 2. Synthesized `REP` Rules
- **Generalizable Suffix `REP`s**: 116 (false-apostrophe, ASCII-folded suffixes, colloquial)
- **High-Frequency Word `REP`s (Top-1 misses, freq >= 20)**: 400 (`395` TDK-safe)

## 3. Dev Typo Suite (4,000 Pairs)
- **Baseline (post-Step 2)**: Top-1 `69.97%` | Top-5 `83.97%` | MRR `0.7608` | Reg `338/338` | Time `62.27s`
- **Step 3 Candidate**: Top-1 **`75.25%`** | Top-5 **`87.75%`** | MRR **`0.8071`** | Reg `338/338` | Time `61.91s`

## 4. Out-of-Sample Clean Benchmarks (Current Step2 `tr` → Step3 Candidate)
| Benchmark | Metric | Current (`tr`) | Step3 Candidate | Delta |
|---|---|---:|---:|---:|
| **Mukayese V1 (Clean)** | Top-1 / Top-5 / MRR | `74.00%` / `97.40%` / `0.838` | **`74.10%` / `97.50%` / `0.839`** | `+0.10` / `+0.10 pp` / `+0.001` |
| **Mukayese V2 (Clean)** | Top-1 / Top-5 / MRR | `64.10%` / `76.20%` / `0.691` | **`65.00%` / `77.10%` / `0.700`** | `+0.90` / `+0.90 pp` / `+0.009` |
| **Deep Affixation** | Top-1 / Top-5 / MRR | `76.10%` / `82.90%` / `0.791` | **`77.90%` / `84.80%` / `0.810`** | `+1.80` / `+1.90 pp` / `+0.018` |
| **Proper Nouns (Combined)** | Top-1 / Top-5 / MRR | `70.20%` / `73.70%` / `0.718` | **`71.90%` / `73.70%` / `0.727`** | `+1.70` / `+0.00 pp` / `+0.009` |
| **Turkspell Benchmark v3 (Flagship TDK)** | Top-1 / Top-5 / MRR | `80.30%` / `93.60%` / `0.861` | **`80.40%` / `93.60%` / `0.862`** | `+0.10` / `+0.00 pp` / `+0.001` |
| **Turkspell Benchmark v3 (Dual-Standard / DD)** | Top-1 / Top-5 / MRR | `80.20%` / `93.50%` / `0.860` | **`80.30%` / `93.50%` / `0.861`** | `+0.10` / `+0.00 pp` / `+0.001` |

## 5. Applied Subset & Verification (`lexicons/extra_rep_rules.json`)
- **Rules Applied**: **418** new deduplicated rules appended to `lexicons/extra_rep_rules.json` (`1,312` -> `1,730` rules; summary in `raw_data/step3_applied_reps_summary.json`):
  - **Suffix `REP`s**: **115** applied (`113` kept from `116` proposed — dropped `dum$ rdum`, `cak$ acak`, `icem$ eyeceğim`; `3` duplicates skipped — + **5** surgical colloquial `-yo-` suffix rules: `yodum$ yordum`, `yodun$ yordun`, `yodu$ yordu`, `yoduk$ yorduk`, `yolar$ yorlar`).
  - **Word `REP`s (TDK-safe)**: **303** applied (`395` TDK-safe considered, `5` non-TDK `hükumet*`/`hasbihal` excluded, `89` filtered out, `3` duplicates skipped; `5` short sources with `len <= 3` anchored as `^src$`; `0` rejected by profile checks across `universal`, `tdk`, and `dd`).
  - **Filtered-out word `REP` categories (`89` total)**: `43` PDF ligature / OCR / chopped-character fragments, `23` wrong inflections / TDK-contested compounds or circumflex variants, `13` vulgar / English / brand / valid terms, `8` concatenated spam site names, `2` extreme 3-letter SMS shorthand (`slm`, `msj`).
- **Build & Test Verification**:
  - `python tools/build.py --compile-base`: **PASSED** (`0` errors, `0` warnings across `universal`, `tdk`, `dd`; compiled `REP` counts: `3,517` universal, `6,088` TDK, `3,670` DD).
  - `pytest`: **85 passed in 47.31s** (`0` failures).
  - Spot-check: `korkuyodum` ranks `korkuyordum` #1 in `tr`.
- **Final Out-of-Sample Clean Benchmarks (Post-Build Rebuilt `tr`)**:
  | Benchmark | Metric | Step 2 Baseline | Raw Step 3 Scratch (516) | Cleaned Applied Step 3 (418) | Delta vs Step 2 |
  |---|---|---:|---:|---:|---:|
  | **Mukayese V1 (Clean)** | Top-1 / Top-5 / MRR | `74.00%` / `97.40%` / `0.838` | `74.10%` / `97.50%` / `0.839` | **`74.10%` / `97.50%` / `0.839`** | `+0.10` / `+0.10 pp` / `+0.001` |
  | **Mukayese V2 (Clean)** | Top-1 / Top-5 / MRR | `64.10%` / `76.20%` / `0.691` | `65.00%` / `77.10%` / `0.700` | **`65.00%` / `77.10%` / `0.700`** | `+0.90` / `+0.90 pp` / `+0.009` |
  | **Deep Affixation** | Top-1 / Top-5 / MRR | `76.10%` / `82.90%` / `0.791` | `77.90%` / `84.80%` / `0.810` | **`77.70%` / `84.70%` / `0.808`** | `+1.60` / `+1.80 pp` / `+0.017` |
  | **Proper Nouns (Combined)** | Top-1 / Top-5 / MRR | `70.20%` / `73.70%` / `0.718` | `71.90%` / `73.70%` / `0.727` | **`71.80%` / `73.70%` / `0.727`** | `+1.60` / `+0.00 pp` / `+0.009` |
  | **Turkspell Benchmark v3 (Flagship TDK)** | Top-1 / Top-5 / MRR | `80.30%` / `93.60%` / `0.861` | `80.40%` / `93.60%` / `0.862` | **`80.50%` / `93.70%` / `0.863`** | `+0.20` / `+0.10 pp` / `+0.002` |
  | **Turkspell Benchmark v3 (Dual-Standard / DD)** | Top-1 / Top-5 / MRR | `80.20%` / `93.50%` / `0.860` | `80.30%` / `93.50%` / `0.861` | **`80.50%` / `93.70%` / `0.863`** | `+0.30` / `+0.20 pp` / `+0.003` |

*(Note: Hunspell's per-word `TIMELIMIT` causes ~`±0.10–0.20 pp` variance on two 19-char synthetic tokens in Benchmark v3 depending on worker contention.)*

