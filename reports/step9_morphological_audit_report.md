# Turkspell Step 9 Report: Core Morphological Attribute Audit (`BILGEM-AI/Bilge-9B-base`)

> **Status**: **Phase 9B Applied & Verified** (`python tools/build.py --compile-base`: `Validation passed (0 warning(s))`, `pytest`: `90 passed, 332 subtests passed`, awaiting commit confirmation).

## 0. Phase 9B Systemic Fixes Applied & Verified
1. **3-char `X` voiced stems restored ([tools/build.py](file:///c:/gemini/turkspell/tools/build.py)):** Excluded `"X"` virtual stems from the short `len(head) <= 3` flag purge, restoring `güc/X`, `tac/X`, `and/X` (`güce`/`gücü`/`gücümüz`, `tacı`/`taca`/`tacımız`, `andı`/`andımız`).
2. **`-ng` non-voicing guard ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py)):** Guarded consonant+`g` (`-ng`) stems in `get_voiced_stem` and `get_poss3sg_stems` against voicing to `ğ`, eliminating `*mitinği`, `*holdinği`, `*pudinği`, `*reytinği`, `*şezlonğu`, `*bumeranğı`.
3. **ProperNoun non-voicing & dual common/proper safety ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py)):**
   - Guarded `_proper_only_lc` non-derived proper nouns from voicing (`*servedi`, `*saadedi`, `*diyanedi`, `*dürüsdü`, `*beradı`, `*hayradı`, `*ismedi`, `*ahmedi`, `*mehmedi`, `*burağı`, `*zonguldağı`, `*sinobu`, `*karabüğü`) while preserving derived `-lık/-lük` proper nouns (`Türklüğü`, `Müslümanlığı`, `Hristiyanlığı`) and capitalized Zemberek lowercase common words (`paralimpiğe`, `paralimpiğimiz`).
   - Added `_common_nominal_lc` duplicate suppression so `ProperNoun` twins of common nouns (`Umut`/`umut`, `Kanat`/`kanat`) never leak unvoiced flags onto common nouns (`*umutu`, `*umuta`, `*kanatı` rejected; `umudu`, `kanadı`, `Umut'u`, `Kanat'ı` accepted).
4. **`InverseHarmony` propagation & loanword reclassification ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py), [lexicons/build_wordlists.json](file:///c:/gemini/turkspell/lexicons/build_wordlists.json)):**
   - Propagated `InverseHarmony` across Zemberek sibling non-Verb/non-ProperNoun entries (`radikaller`, `globaller`, `totaller`, `orijinaller`, etc.) and removed `'total'` from the legacy English-word filter.
   - Moved 10 `-at`/`-ak` `InverseHarmony` stems (`kıraat`, `şefaat`, `feragat`, `liyakat`, `refakat`, `sefahat`, `sarahat`, `itaat`, `kanaat`, `iştirak`) + `kabahat` to `front_novoicing_stems`, moved `golf` to `base_palatal_l_heads`, moved `bumerang` to `back_novoicing_stems`, and narrowed `hal` override to pure front unvoiced + `G3` doubling (`∟`), dropping stale `base_head_flag_overrides["total"]`.
5. **Tier-1 `NoVoicing` stems & `anafikir`/`güç` ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py), [lexicons/build_wordlists.json](file:///c:/gemini/turkspell/lexicons/build_wordlists.json)):** Added 16 audited Tier-1 `NoVoicing` stems (`birkaç`, `manat`, `turp`, `tarot`, `isot`, `despot`, `sukut`, `hibrit`, `kompozit`, `perlit`, `vesaik`, `şerik`, `evet`, `siret`, `hayalperest`, `müttefik`), forced `güç` voicing, and added `anafikir` to `VOWEL_DROP_ADDITIONS`.
6. **Regression Coverage ([tests/test_morphology.py](file:///c:/gemini/turkspell/tests/test_morphology.py)):** Added `test_step9_morphological_audit_fixes`; **65/65 accepted** & **49/49 rejected** spot-check battery 100% passed; **`pytest`: 90/90 passed (332 subtests)**.

### Before vs. After TDK 2026 `'e'` Hunspell Exact Match Rates
| Category | TDK `'e'` Labeled | Before (Step 8 `c997de0`) | After (Step 9B) | Delta |
|---|---:|---:|---:|---:|
| `voicing` | 2,153 | 94.19% (2,028/2,153) | **94.75% (2,040/2,153)** | **+0.56 pp (+12)** |
| `inverse_harmony` | 5,230 | 99.14% (5,185/5,230) | **99.39% (5,198/5,230)** | **+0.25 pp (+13)** |
| `vowel_drop` | 716 | 93.85% (672/716) | **93.99% (673/716)** | **+0.14 pp (+1)** |
| `doubling` | 964 | 63.07% (608/964) | 62.66% (604/964) | -0.41 pp *(4 shifted frames)* |

### Before vs. After Clean Benchmark Comparison (Read-Only In-Memory)
- **Headword counts**: `universal` `142,291 -> 141,331` (`-960`), `tdk` `128,862 -> 127,902` (`-960`), `dd` `137,004 -> 136,045` (`-959`) after purging illegal voiced ProperNoun `X` stems.

| Clean Benchmark Suite | Step 8 (`c997de0`) | Post-Step 9B | Delta / Notes |
|---|---|---|---|
| **Mukayese V1 (Clean)** [univ] | P 99.57%, R 99.98%, F1 99.77%, Top-1 74.10%, FP 19, FN 1 | P 99.57%, R 99.98%, F1 99.77%, Top-1 73.90%, FP 19, FN 1 | FP=19, FN=1 unchanged |
| **Mukayese V2 (Clean)** [univ] | P 99.55%, R 100.00%, F1 99.77%, FP 22, FN 0 | P 99.55%, R 100.00%, F1 99.77%, Top-1 64.80%, FP 22, FN 0 | FP=22, FN=0 unchanged |
| **Abbreviations (Combined)** [univ] | P 100.00%, R 82.20%, F1 90.23%, Top-1 64.83%, FP 0, FN 42 | **P 100.00%, R 82.20%, F1 90.23%, Top-1 64.83%, FP 0, FN 42** | Identical (FP=0) |
| **Proper Nouns (Combined)** [univ] | P 100.00%, R 74.23%, F1 85.21%, Top-1 71.70%, FP 0, FN 385 | **P 100.00%, R 74.23%, F1 85.21%, Top-1 71.80%, FP 0, FN 385** | **Top-1 +0.10 pp**, FP=0 |
| **Deep Affixation** [univ] | P 100.00%, R 100.00%, F1 100.00%, FP 0, FN 0 | **P 100.00%, R 100.00%, F1 100.00%, Top-1 78.20%, FP 0, FN 0** | Perfect F1=100.00% |
| **Benchmark v3 (Flagship TDK)** [univ] | P 100.00%, R 98.70%, F1 99.35%, FP 0 | P 99.88%, R 98.70%, F1 99.28%, Top-1 80.10%, FP 61, FN 650 | See note below* |
| **Benchmark v3 (Flagship TDK)** [tdk] | P 100.00%, R 99.97%, F1 99.99%, FP 0 | P 99.88%, R 99.97%, F1 99.93%, Top-1 81.70%, FP 61, FN 13 | See note below* |
| **Benchmark v3 (Flagship TDK)** [dd] | — | P 99.67%, R 98.70%, F1 99.18%, Top-1 80.00%, FP 162, FN 650 | Dual-hatted DD baseline |
| **Benchmark v3 (Dual-Standard / DD)** [univ] | — | P 99.88%, R 98.70%, F1 99.28%, Top-1 80.10%, FP 61, FN 650 | Matches Flagship Univ |
| **Benchmark v3 (Dual-Standard / DD)** [tdk] | — | P 98.47%, R 99.97%, F1 99.22%, Top-1 81.70%, FP 776, FN 13 | TDK vs DD clean variants |
| **Benchmark v3 (Dual-Standard / DD)** [dd] | — | P 99.67%, R 98.70%, F1 99.18%, Top-1 80.10%, FP 162, FN 650 | — |
| **Benchmark v3 (Overgen Traps)** [univ/tdk/dd] | **100.00%** (FP 0, FN 0) | **100.00%** across all 3 profiles (FP 0, FN 0) | 100.00% preserved |
| **Corpus Coverage (`trwiki`)** [univ] | P 88.08%, R 78.71%, F1 83.13% | **P 88.08%, R 78.71%, F1 83.13%** (unrec: 7,903 / 37,118) | Coverage preserved |

> *\*Note on the 61 `v3_clean.csv` FPs*: Every single one of those 61 FPs is an objectively misspelled back-harmony inflection (`*golfa`, `*golflar`, `*golfumuz`, `*itaata`, `*itaatlar`, `*itaatımız`, `*kanaata`, `*kanaatlar`, `*kanaatımız`, `*antivirala`, `*antivirallar`, `*federala`, `*federallar`, `*feodala`, `*feodallar`, `*minimala`, `*minimallar`, `*ovalda`, `*ovallar`, `*piramidala`, `*piramidallar`) generated into `v3_clean.csv` from pre-Step-9 Turkspell (`golf`, `itaat`, `kanaat` are TDK front-harmony `-fü`/`-ti`/`-ti`; `antiviral`/`federal`/`feodal` are strongly front-harmony in FineWeb-2 & Bilge-9B).

---

## 1. Execution & Scoring Summary (Post-Step 9B Re-audit)
- **Authority Scope**: All `73,103` TDK ∪ Dil Derneği lowercase single-word lemmas (`61,622` non-infinitives).
- **Audited Stems (`26,034` total across 4 categories)**:
  - `voicing`: `6,202` stems (all eligible `p/ç/t/k/g` non-infinitives)
  - `inverse_harmony`: `11,660` stems (all back-vowel `-l` + high-freq/suspect non-`-l` stems)
  - `vowel_drop`: `3,591` stems (`V+C+[ıiuü]+C`, FW2 >= 5, TDK `'e'`, or Hunspell dropped accepted)
  - `doubling`: `4,581` stems (`len 2–5, V+C`, collision-free genitive/3sg-poss+dative frames)
- **Modal L4 Run (`BILGEM-AI/Bilge-9B-base`)**: Cumulative `112,241` active unique sentences scored on `NVIDIA L4` (`score_time=519.5s`, incl. `+24,127` incremental in `84.5s`; pure log-prob scoring, total cost ~`$0.14`).

## 2. Current Post-Step 9B TDK 2026 `'e'` Calibration (Allomorph-Aware)
| Category | TDK `'e'` Labeled | Bilge All | Bilge Strong (`|Δ|>=3`, 2/2) | Strong Non-Homograph | Strong + FW2>=20 | Hunspell Exact Match |
|---|---:|---:|---:|---:|---:|---:|
| `voicing` | 2,153 | 81.51% | **88.12%** (`n=1,591`) | **88.25%** (`n=1,532`) | **89.59%** (`n=1,182`) | 94.75% (2,040/2,153) |
| `inverse_harmony` | 5,230 | 98.15% | **99.09%** (`n=5,051`) | **99.09%** (`n=5,034`) | **98.58%** (`n=2,326`) | 99.39% (5,198/5,230) |
| `vowel_drop` | 716 | 83.38% | **92.08%** (`n=505`) | **93.81%** (`n=436`) | **92.94%** (`n=411`) | 93.99% (673/716) |
| `doubling` | 964 | 97.61% | **98.28%** (`n=928`) | **98.68%** (`n=906`) | **97.97%** (`n=789`) | 62.66% (604/964) |

## 3. Actionable Morphological Discrepancies vs. Current Turkspell (`tr`)
| Discrepancy Bucket | Total | Tier 1 Gold (Bilge + FW2/TDK) | Tier 2 Bilge-Strong (`|Δ|>=5`) | TDK-Only Conflict |
|---|---:|---:|---:|---:|
| `Doubling_Missing` | **4** | 1 | 2 | 1 |
| `Doubling_Overgen` | **918** | 278 | 640 | 0 |
| `InvHarmony_Missing_Palatal` | **23** | 1 | 15 | 7 |
| `InvHarmony_Overgen_WrongPalatal` | **135** | 25 | 110 | 0 |
| `Voicing_Missing_ShouldVoice` | **54** | 11 | 41 | 2 |
| `Voicing_Missing_Unvoiced` | **76** | 25 | 21 | 30 |
| `Voicing_Overgen_ShouldNotVoice` | **67** | 13 | 54 | 0 |
| `Voicing_Swapped_Needs_NoVoicing` | **327** | 30 | 297 | 0 |
| `VowelDrop_Missing` | **41** | 20 | 16 | 5 |
| `VowelDrop_Overgen` | **74** | 18 | 56 | 0 |

## 4. Top 25 Examples per Discrepancy Bucket

### `Doubling_Missing` (4 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `zıt` | TDK+DD | Tier1_Gold | `zıttın` | `zıtın` | `+7.45` [2.47, 4.98] | 23 / 0 | `ddı` | `win=[False, False] lose=[False, False]` |
| `muhip` | TDK+DD | Tier2_BilgeStrong | `muhibbin` | `muhibin` | `+5.63` [3.1, 2.53] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `gurul` | TDK | Tier2_BilgeStrong | `gurullun` | `gurulun` | `+7.66` [4.12, 3.54] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `sır` | TDK+DD | TDK_Only_Conflict | `sırrın` | `sırın` | `+2.10` [2.67, -0.57] | 2,131 / 82 | `rrı` | `win=[True, True] lose=[True, True]` |

### `Doubling_Overgen` (918 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `hal` | TDK+DD | Tier1_Gold | `halin` | `hallin` | `+19.64` [13.58, 6.07] | 266,964 / 124 | `li` | `win=[True, True] lose=[True, True]` |
| `yıl` | TDK+DD | Tier1_Gold | `yılın` | `yıllın` | `+14.59` [9.45, 5.14] | 196,020 / 64 | `-` | `win=[True, True] lose=[True, True]` |
| `araç` | TDK+DD | Tier1_Gold | `aracın` | `araççın` | `+19.60` [12.35, 7.25] | 77,877 / 0 | `cı` | `win=[True, True] lose=[True, True]` |
| `süreç` | TDK+DD | Tier1_Gold | `sürecin` | `süreççin` | `+21.75` [13.91, 7.84] | 75,152 / 0 | `ci` | `win=[True, True] lose=[True, True]` |
| `maç` | TDK+DD | Tier1_Gold | `maçın` | `maççın` | `+18.28` [10.14, 8.15] | 66,007 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `el` | TDK+DD | Tier1_Gold | `elin` | `ellin` | `+12.04` [7.39, 4.64] | 55,598 / 19 | `-` | `win=[True, True] lose=[True, True]` |
| `okul` | TDK+DD | Tier1_Gold | `okulun` | `okullun` | `+20.80` [12.35, 8.44] | 36,983 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `otel` | TDK+DD | Tier1_Gold | `otelin` | `otellin` | `+15.08` [10.86, 4.22] | 29,993 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `model` | TDK+DD | Tier1_Gold | `modelin` | `modellin` | `+20.22` [13.58, 6.64] | 27,085 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `dil` | TDK+DD | Tier1_Gold | `dilin` | `dillin` | `+15.43` [9.6, 5.83] | 24,498 / 6 | `-` | `win=[True, True] lose=[True, True]` |
| `amaç` | TDK+DD | Tier1_Gold | `amacın` | `amaççın` | `+28.70` [16.08, 12.62] | 22,209 / 0 | `cı` | `win=[True, True] lose=[True, True]` |
| `kurul` | TDK+DD | Tier1_Gold | `kurulun` | `kurullun` | `+25.36` [15.59, 9.77] | 20,465 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `il` | TDK+DD | Tier1_Gold | `ilin` | `illin` | `+15.58` [11.79, 3.79] | 17,751 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `mal` | TDK+DD | Tier1_Gold | `malın` | `mallın` | `+4.32` [2.44, 1.89] | 16,466 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `ilaç` | TDK+DD | Tier1_Gold | `ilacın` | `ilaççın` | `+19.01` [11.89, 7.12] | 16,136 / 0 | `cı` | `win=[True, True] lose=[True, True]` |
| `kanal` | TDK+DD | Tier1_Gold | `kanalın` | `kanallın` | `+5.25` [3.28, 1.97] | 15,954 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `ağaç` | TDK+DD | Tier1_Gold | `ağacın` | `ağaççın` | `+16.08` [11.11, 4.98] | 13,779 / 0 | `cı` | `win=[True, True] lose=[True, True]` |
| `ödül` | TDK+DD | Tier1_Gold | `ödülün` | `ödüllün` | `+18.17` [11.72, 6.45] | 11,375 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `saç` | TDK+DD | Tier1_Gold | `saçın` | `saççın` | `+15.71` [14.03, 1.68] | 9,199 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `hâl` | TDK | Tier1_Gold | `hâlin` | `hâllin` | `+18.56` [9.1, 9.47] | 8,443 / 0 | `li` | `win=[True, True] lose=[True, True]` |
| `tatil` | TDK+DD | Tier1_Gold | `tatilin` | `tatillin` | `+14.07` [10.91, 3.16] | 8,388 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `göl` | TDK+DD | Tier1_Gold | `gölün` | `göllün` | `+11.24` [7.17, 4.07] | 8,336 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `kural` | TDK+DD | Tier1_Gold | `kuralın` | `kurallın` | `+21.78` [13.35, 8.43] | 7,584 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `panel` | TDK+DD | Tier1_Gold | `panelin` | `panellin` | `+23.54` [11.98, 11.56] | 7,517 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `usul` | TDK+DD | Tier1_Gold | `usulün` | `usullün` | `+14.15` [7.37, 6.78] | 7,275 / 0 | `lü` | `win=[True, True] lose=[True, True]` |

### `InvHarmony_Missing_Palatal` (23 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `atv` | TDK | Tier1_Gold | `atvler` | `atvlar` | `+6.87` [3.23, 3.64] | 41 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `derhal` | DD | Tier2_BilgeStrong | `derhaller` | `derhallar` | `+5.25` [1.72, 3.53] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `hamdolsun` | TDK | Tier2_BilgeStrong | `hamdolsunler` | `hamdolsunlar` | `+12.27` [5.72, 6.55] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `anbean` | TDK+DD | Tier2_BilgeStrong | `anbeanler` | `anbeanlar` | `+9.91` [4.02, 5.89] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `upuzun` | TDK+DD | Tier2_BilgeStrong | `upuzunler` | `upuzunlar` | `+7.29` [4.29, 3.0] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `gribal` | TDK | Tier2_BilgeStrong | `griballer` | `griballar` | `+5.35` [3.84, 1.52] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `nazarıitibar` | TDK | Tier2_BilgeStrong | `nazarıitibarler` | `nazarıitibarlar` | `+9.29` [4.17, 5.12] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `takkadak` | TDK+DD | Tier2_BilgeStrong | `takkadakler` | `takkadaklar` | `+10.08` [4.89, 5.19] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sahn` | TDK | Tier2_BilgeStrong | `sahnler` | `sahnlar` | `+7.22` [2.15, 5.07] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `aleykümselam` | TDK+DD | Tier2_BilgeStrong | `aleykümselamler` | `aleykümselamlar` | `+9.98` [3.34, 6.64] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `fenomenal` | TDK | Tier2_BilgeStrong | `fenomenaller` | `fenomenallar` | `+7.08` [2.83, 4.25] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `yarıfinal` | DD | Tier2_BilgeStrong | `yarıfinaller` | `yarıfinallar` | `+8.07` [4.13, 3.94] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sentimental` | DD | Tier2_BilgeStrong | `sentimentaller` | `sentimentallar` | `+7.35` [3.69, 3.66] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `piryol` | TDK+DD | Tier2_BilgeStrong | `piryoller` | `piryollar` | `+5.17` [1.51, 3.66] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sücut` | TDK+DD | Tier2_BilgeStrong | `sücutler` | `sücutlar` | `+6.20` [2.63, 3.57] | 0 / 0 | `du` | `win=[False, False] lose=[True, True]` |
| `büyükamiral` | DD | Tier2_BilgeStrong | `büyükamiraller` | `büyükamirallar` | `+12.23` [5.81, 6.42] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `istimlak` | TDK+DD | TDK_Only_Conflict | `istimlakler` | `istimlaklar` | `+1.10` [0.06, 1.05] | 0 / 0 | `ki` | `win=[True, True] lose=[True, True]` |
| `aval` | TDK+DD | TDK_Only_Conflict | `avaller` | `avallar` | `+1.85` [-1.37, 3.22] | 0 / 0 | `li` | `win=[True, True] lose=[True, True]` |
| `turnusol` | TDK+DD | TDK_Only_Conflict | `turnusoller` | `turnusollar` | `+1.86` [-1.36, 3.22] | 0 / 0 | `lü` | `win=[True, True] lose=[True, True]` |
| `belagat` | TDK+DD | TDK_Only_Conflict | `belagatler` | `belagatlar` | `+4.13` [-0.55, 4.68] | 0 / 0 | `ti` | `win=[True, True] lose=[True, True]` |
| `napalm` | TDK+DD | TDK_Only_Conflict | `napalmler` | `napalmlar` | `+0.19` [-2.4, 2.59] | 0 / 0 | `mi` | `win=[False, False] lose=[True, True]` |
| `sekteikalp` | TDK | TDK_Only_Conflict | `sekteikalpler` | `sekteikalplar` | `+2.67` [4.03, -1.36] | 0 / 0 | `bi` | `win=[False, False] lose=[True, True]` |
| `paraçol` | TDK+DD | TDK_Only_Conflict | `paraçoller` | `paraçollar` | `+0.06` [0.4, -0.34] | 0 / 0 | `lü` | `win=[True, True] lose=[True, True]` |

### `InvHarmony_Overgen_WrongPalatal` (135 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `olamaz` | TDK+DD | Tier1_Gold | `olamazlar` | `olamazler` | `+15.23` [11.09, 4.14] | 2,921 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `karşın` | TDK+DD | Tier1_Gold | `karşınlar` | `karşınler` | `+10.99` [1.11, 9.88] | 2,445 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `aman` | TDK+DD | Tier1_Gold | `amanlar` | `amanler` | `+15.94` [4.55, 11.4] | 1,818 / 7 | `-` | `win=[False, False] lose=[False, False]` |
| `portal` | TDK+DD | Tier1_Gold | `portallar` | `portaller` | `+12.32` [7.72, 4.6] | 1,065 / 17 | `li` | `win=[True, True] lose=[True, True]` |
| `ırak` | TDK+DD | Tier1_Gold | `ıraklar` | `ırakler` | `+15.15` [8.71, 6.45] | 991 / 0 | `ğı` | `win=[False, False] lose=[False, False]` |
| `lap` | TDK+DD | Tier1_Gold | `laplar` | `lapler` | `+5.43` [1.12, 4.31] | 772 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `topar` | TDK | Tier1_Gold | `toparlar` | `toparler` | `+10.72` [7.32, 3.39] | 658 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `lan` | TDK | Tier1_Gold | `lanlar` | `lanler` | `+9.25` [4.15, 5.11] | 600 / 14 | `-` | `win=[False, False] lose=[False, False]` |
| `yaşasın` | TDK+DD | Tier1_Gold | `yaşasınlar` | `yaşasınler` | `+7.41` [2.38, 5.03] | 499 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `veyahut` | TDK+DD | Tier1_Gold | `veyahutlar` | `veyahutler` | `+8.56` [4.56, 3.99] | 299 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yahut` | TDK+DD | Tier1_Gold | `yahutlar` | `yahutler` | `+3.59` [2.36, 1.23] | 269 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `günaydın` | TDK+DD | Tier1_Gold | `günaydınlar` | `günaydınler` | `+5.85` [5.56, 0.28] | 247 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `elaman` | TDK+DD | Tier1_Gold | `elamanlar` | `elamanler` | `+8.55` [6.57, 1.98] | 143 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `hop` | TDK+DD | Tier1_Gold | `hoplar` | `hopler` | `+13.57` [6.85, 6.72] | 71 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `ığdır` | DD | Tier1_Gold | `ığdırlar` | `ığdırler` | `+7.47` [3.23, 4.24] | 38 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `sus` | DD | Tier1_Gold | `suslar` | `susler` | `+9.93` [1.49, 8.45] | 34 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `vah` | TDK+DD | Tier1_Gold | `vahlar` | `vahler` | `+4.32` [0.31, 4.02] | 34 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `gassal` | TDK+DD | Tier1_Gold | `gassallar` | `gassaller` | `+8.60` [5.97, 2.63] | 27 / 0 | `li` | `win=[False, False] lose=[True, True]` |
| `pırıl` | TDK | Tier1_Gold | `pırıllar` | `pırıller` | `+8.38` [5.62, 2.76] | 26 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `rızk` | DD | Tier1_Gold | `rızklar` | `rızkler` | `+5.34` [0.8, 4.54] | 26 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `şar` | TDK | Tier1_Gold | `şarlar` | `şarler` | `+6.80` [3.85, 2.95] | 19 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `parıl` | TDK | Tier1_Gold | `parıllar` | `parıller` | `+6.01` [4.0, 2.0] | 13 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `bakarak` | TDK | Tier1_Gold | `bakaraklar` | `bakarakler` | `+8.92` [6.15, 2.76] | 12 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `aport` | TDK+DD | Tier1_Gold | `aportlar` | `aportler` | `+11.65` [5.51, 6.14] | 12 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `mır` | TDK | Tier1_Gold | `mırlar` | `mırler` | `+8.97` [5.23, 3.75] | 10 / 0 | `-` | `win=[False, False] lose=[False, False]` |

### `Voicing_Missing_ShouldVoice` (54 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `ket` | TDK+DD | Tier1_Gold | `kedi` | `keti` | `+5.96` [5.29, 0.67] | 55,478 / 157 | `-` | `win=[False, False] lose=[True, True]` |
| `sevdik` | DD | Tier1_Gold | `sevdiği` | `sevdiki` | `+12.23` [8.04, 4.19] | 43,069 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `uçuç` | TDK | Tier1_Gold | `uçucu` | `uçuçu` | `+13.12` [10.5, 2.62] | 7,384 / 6 | `-` | `win=[False, False] lose=[False, False]` |
| `hisset` | TDK | Tier1_Gold | `hissedi` | `hisseti` | `+7.28` [3.52, 3.76] | 3,172 / 6 | `-` | `win=[False, False] lose=[False, False]` |
| `bakacak` | DD | Tier1_Gold | `bakacağı` | `bakacakı` | `+7.33` [6.43, 0.9] | 700 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `gönç` | TDK+DD | Tier1_Gold | `göncü` | `gönçü` | `+7.44` [6.14, 1.3] | 369 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `meç` | TDK+DD | Tier1_Gold | `meci` | `meçi` | `+5.21` [2.37, 2.84] | 65 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `cart` | TDK+DD | Tier1_Gold | `cardı` | `cartı` | `+3.75` [1.84, 1.92] | 38 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `gurç` | TDK | Tier1_Gold | `gurcu` | `gurçu` | `+8.87` [3.62, 5.24] | 26 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `dövecek` | DD | Tier1_Gold | `döveceği` | `döveceki` | `+15.13` [12.03, 3.1] | 21 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `mort` | DD | Tier1_Gold | `mordu` | `mortu` | `+7.19` [2.42, 4.77] | 10 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `kak` | TDK+DD | Tier2_BilgeStrong | `kağı` | `kakı` | `+8.80` [5.39, 3.4] | 20 / 19 | `-` | `win=[False, False] lose=[True, True]` |
| `didik` | TDK | Tier2_BilgeStrong | `didiği` | `didiki` | `+11.28` [3.06, 8.22] | 10 / 6 | `-` | `win=[False, False] lose=[False, False]` |
| `geçinecek` | DD | Tier2_BilgeStrong | `geçineceği` | `geçineceki` | `+11.61` [6.93, 4.68] | 6 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `toksik` | TDK+DD | Tier2_BilgeStrong | `toksiği` | `toksiki` | `+5.58` [2.56, 3.02] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `olimpik` | TDK | Tier2_BilgeStrong | `olimpiği` | `olimpiki` | `+12.63` [7.66, 4.97] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `canik` | DD | Tier2_BilgeStrong | `caniği` | `caniki` | `+8.42` [2.8, 5.63] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `göcek` | DD | Tier2_BilgeStrong | `göceği` | `göceki` | `+11.39` [7.44, 3.96] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `yamalak` | DD | Tier2_BilgeStrong | `yamalağı` | `yamalakı` | `+15.02` [8.14, 6.88] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `hart` | TDK+DD | Tier2_BilgeStrong | `hardı` | `hartı` | `+8.95` [2.55, 6.41] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sup` | TDK+DD | Tier2_BilgeStrong | `subu` | `supu` | `+8.84` [2.53, 6.31] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `brit` | TDK | Tier2_BilgeStrong | `bridi` | `briti` | `+8.45` [5.78, 2.67] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `despotik` | TDK | Tier2_BilgeStrong | `despotiği` | `despotiki` | `+6.73` [3.31, 3.42] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `hurt` | TDK | Tier2_BilgeStrong | `hurdu` | `hurtu` | `+5.65` [3.66, 1.99] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `zart` | TDK | Tier2_BilgeStrong | `zardı` | `zartı` | `+6.10` [2.38, 3.71] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |

### `Voicing_Missing_Unvoiced` (76 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `at` | TDK+DD | Tier1_Gold | `adı` | `atı` | `+4.10` [1.37, 2.73] | 336,018 / 45,694 | `-` | `win=[True, True] lose=[True, True]` |
| `kot` | TDK+DD | Tier1_Gold | `kodu` | `kotu` | `+19.13` [12.36, 6.76] | 90,190 / 4,049 | `-` | `win=[True, True] lose=[True, True]` |
| `dak` | DD | Tier1_Gold | `dağı` | `dakı` | `+28.38` [10.12, 18.26] | 27,078 / 57 | `-` | `win=[True, True] lose=[True, True]` |
| `trent` | DD | Tier1_Gold | `trendi` | `trenti` | `+24.73` [11.69, 13.04] | 17,279 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `aşık` | TDK+DD | Tier1_Gold | `aşığı` | `aşıkı` | `+4.85` [3.93, 0.92] | 3,781 / 147 | `ğı` | `win=[True, True] lose=[True, True]` |
| `hak` | TDK+DD | Tier1_Gold | `haki` | `haği` | `+14.46` [5.82, 8.64] | 2,010 / 0 | `kki` | `win=[False, False] lose=[False, False]` |
| `baç` | TDK+DD | Tier1_Gold | `bacı` | `baçı` | `+7.11` [1.57, 5.54] | 1,430 / 0 | `cı` | `win=[True, True] lose=[True, True]` |
| `vect` | TDK | Tier1_Gold | `vecdi` | `vecti` | `+20.29` [12.83, 7.46] | 1,284 / 0 | `cdi` | `win=[True, True] lose=[True, True]` |
| `lop` | TDK+DD | Tier1_Gold | `lobu` | `lopu` | `+5.34` [4.22, 1.12] | 660 / 14 | `bu` | `win=[True, True] lose=[True, True]` |
| `patik` | TDK+DD | Tier1_Gold | `patiği` | `patiki` | `+6.70` [1.4, 5.31] | 510 / 0 | `ği` | `win=[True, True] lose=[True, True]` |
| `şek` | TDK+DD | Tier1_Gold | `şeki` | `şeği` | `+3.04` [0.51, 2.53] | 248 / 0 | `kki` | `win=[False, False] lose=[False, False]` |
| `oksit` | TDK+DD | Tier1_Gold | `oksidi` | `oksiti` | `+3.94` [3.89, 0.05] | 153 / 84 | `di` | `win=[True, True] lose=[True, True]` |
| `hâk` | TDK+DD | Tier1_Gold | `hâki` | `hâği` | `+9.54` [4.79, 4.75] | 72 / 0 | `ki` | `win=[False, False] lose=[False, False]` |
| `mürtet` | TDK+DD | Tier1_Gold | `mürtedi` | `mürteti` | `+6.57` [0.04, 6.53] | 47 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `ideolog` | TDK+DD | Tier1_Gold | `ideoloğu` | `ideologu` | `+4.16` [3.16, 1.0] | 36 / 21 | `ğu` | `win=[True, True] lose=[True, True]` |
| `kardiyolog` | TDK+DD | Tier1_Gold | `kardiyoloğu` | `kardiyologu` | `+3.67` [1.44, 2.23] | 9 / 0 | `ğu` | `win=[True, True] lose=[True, True]` |
| `alp` | TDK+DD | Tier1_Gold | `alpı` | `albı` | `+8.84` [4.16, 4.68] | 6 / 0 | `pı` | `win=[False, False] lose=[False, False]` |
| `fizyolog` | TDK+DD | Tier1_Gold | `fizyoloğu` | `fizyologu` | `+4.18` [2.97, 1.2] | 0 / 0 | `ğu` | `win=[True, True] lose=[True, True]` |
| `sulp` | TDK+DD | Tier1_Gold | `sulbü` | `sulpü` | `+8.83` [2.14, 6.7] | 0 / 0 | `bü` | `win=[True, True] lose=[True, True]` |
| `zaç` | TDK+DD | Tier1_Gold | `zacı` | `zaçı` | `+9.90` [7.28, 2.62] | 0 / 0 | `cı` | `win=[True, True] lose=[True, True]` |
| `kriminolog` | TDK+DD | Tier1_Gold | `kriminoloğu` | `kriminologu` | `+4.70` [2.75, 1.95] | 0 / 0 | `ğu` | `win=[True, True] lose=[True, True]` |
| `toksikolog` | TDK+DD | Tier1_Gold | `toksikoloğu` | `toksikologu` | `+3.91` [2.88, 1.02] | 0 / 0 | `ğu` | `win=[True, True] lose=[True, True]` |
| `kâp` | TDK+DD | Tier1_Gold | `kâbı` | `kâpı` | `+12.00` [5.94, 6.06] | 0 / 0 | `bı` | `win=[True, True] lose=[True, True]` |
| `minerolog` | TDK | Tier1_Gold | `mineroloğu` | `minerologu` | `+7.11` [2.39, 4.72] | 0 / 0 | `ğu` | `win=[True, True] lose=[True, True]` |
| `leksikolog` | TDK+DD | Tier1_Gold | `leksikoloğu` | `leksikologu` | `+5.91` [0.78, 5.13] | 0 / 0 | `ğu` | `win=[True, True] lose=[True, True]` |

### `Voicing_Overgen_ShouldNotVoice` (67 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `bat` | TDK+DD | Tier1_Gold | `batı` | `badı` | `+4.93` [3.74, 1.19] | 121,374 / 23 | `-` | `win=[True, True] lose=[True, True]` |
| `lig` | TDK+DD | Tier1_Gold | `ligi` | `liği` | `+13.69` [6.3, 7.39] | 79,534 / 1,425 | `-` | `win=[True, True] lose=[True, True]` |
| `hap` | TDK+DD | Tier1_Gold | `hapı` | `habı` | `+17.58` [5.63, 11.95] | 8,333 / 6 | `-` | `win=[True, True] lose=[True, True]` |
| `yat` | TDK+DD | Tier1_Gold | `yatı` | `yadı` | `+15.19` [8.18, 7.01] | 3,554 / 6 | `-` | `win=[True, True] lose=[True, True]` |
| `sek` | TDK+DD | Tier1_Gold | `seki` | `seği` | `+9.76` [5.95, 3.81] | 3,333 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `kast` | TDK+DD | Tier1_Gold | `kastı` | `kasdı` | `+19.12` [7.07, 12.04] | 2,241 / 84 | `-` | `win=[True, True] lose=[True, True]` |
| `karbondioksit` | TDK+DD | Tier1_Gold | `karbondioksiti` | `karbondioksidi` | `+8.76` [3.3, 5.46] | 1,169 / 157 | `di` | `win=[True, True] lose=[True, True]` |
| `bergamot` | TDK+DD | Tier1_Gold | `bergamotu` | `bergamodu` | `+22.72` [10.69, 12.03] | 72 / 0 | `du` | `win=[True, True] lose=[True, True]` |
| `hidroksit` | TDK+DD | Tier1_Gold | `hidroksiti` | `hidroksidi` | `+3.14` [1.2, 1.95] | 25 / 0 | `di` | `win=[True, True] lose=[True, True]` |
| `maceraperest` | TDK+DD | Tier1_Gold | `maceraperesti` | `maceraperesdi` | `+34.89` [18.47, 16.42] | 15 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `hoyrat` | TDK+DD | Tier1_Gold | `hoyratı` | `hoyradı` | `+9.28` [6.62, 2.66] | 10 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `mülhak` | TDK+DD | Tier1_Gold | `mülhakı` | `mülhağı` | `+11.69` [7.2, 4.5] | 10 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `istimlak` | TDK+DD | Tier1_Gold | `istimlaki` | `istimlaği` | `+15.38` [5.24, 10.14] | 0 / 0 | `ki` | `win=[True, True] lose=[True, True]` |
| `bet` | TDK+DD | Tier2_BilgeStrong | `beti` | `bedi` | `+18.35` [6.82, 11.53] | 868 / 343 | `-` | `win=[True, True] lose=[True, True]` |
| `krank` | TDK+DD | Tier2_BilgeStrong | `krankı` | `krangı` | `+15.80` [8.47, 7.34] | 8 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `buklet` | TDK+DD | Tier2_BilgeStrong | `bukleti` | `bukledi` | `+23.12` [10.89, 12.24] | 5 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `zihayat` | TDK+DD | Tier2_BilgeStrong | `zihayatı` | `zihayadı` | `+7.94` [3.29, 4.64] | 5 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `kozmopolit` | TDK+DD | Tier2_BilgeStrong | `kozmopoliti` | `kozmopolidi` | `+22.06` [4.58, 17.47] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `reformist` | TDK | Tier2_BilgeStrong | `reformisti` | `reformisdi` | `+21.51` [10.96, 10.56] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `putperest` | TDK+DD | Tier2_BilgeStrong | `putperesti` | `putperesdi` | `+25.18` [12.16, 13.02] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `hoşsohbet` | TDK+DD | Tier2_BilgeStrong | `hoşsohbeti` | `hoşsohbedi` | `+30.91` [21.14, 9.77] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `mazbut` | TDK+DD | Tier2_BilgeStrong | `mazbutu` | `mazbudu` | `+12.86` [4.3, 8.56] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `müştak` | TDK+DD | Tier2_BilgeStrong | `müştakı` | `müştağı` | `+12.81` [4.48, 8.33] | 0 / 0 | `kkı` | `win=[True, True] lose=[True, True]` |
| `merkezkaç` | TDK+DD | Tier2_BilgeStrong | `merkezkaçı` | `merkezkacı` | `+28.94` [14.67, 14.26] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `sakıt` | TDK+DD | Tier2_BilgeStrong | `sakıtı` | `sakıdı` | `+8.33` [6.62, 1.71] | 0 / 0 | `-` | `win=[True, True] lose=[True, True]` |

### `Voicing_Swapped_Needs_NoVoicing` (327 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `gasp` | TDK+DD | Tier1_Gold | `gaspı` | `gasbı` | `+10.14` [5.34, 4.8] | 728 / 144 | `bı` | `win=[False, False] lose=[True, True]` |
| `makat` | TDK+DD | Tier1_Gold | `makatı` | `makadı` | `+6.98` [2.28, 4.7] | 285 / 0 | `dı` | `win=[False, False] lose=[True, True]` |
| `tülbent` | TDK+DD | Tier1_Gold | `tülbenti` | `tülbendi` | `+4.24` [1.37, 2.87] | 234 / 16 | `di` | `win=[False, False] lose=[True, True]` |
| `beyit` | TDK+DD | Tier1_Gold | `beyiti` | `beyidi` | `+9.37` [3.21, 6.16] | 217 / 0 | `yti` | `win=[False, False] lose=[True, True]` |
| `nakit` | TDK+DD | Tier1_Gold | `nakiti` | `nakidi` | `+5.79` [2.8, 2.99] | 199 / 0 | `kdi` | `win=[False, False] lose=[True, True]` |
| `lahit` | TDK+DD | Tier1_Gold | `lahiti` | `lahidi` | `+8.76` [6.13, 2.62] | 196 / 17 | `hdi` | `win=[False, False] lose=[True, True]` |
| `lacivert` | TDK+DD | Tier1_Gold | `laciverti` | `laciverdi` | `+10.33` [4.03, 6.3] | 153 / 21 | `di` | `win=[False, False] lose=[True, True]` |
| `polat` | TDK | Tier1_Gold | `polatı` | `poladı` | `+6.61` [2.26, 4.35] | 108 / 0 | `dı` | `win=[False, False] lose=[True, True]` |
| `meret` | TDK+DD | Tier1_Gold | `mereti` | `meredi` | `+13.51` [7.55, 5.95] | 95 / 0 | `di` | `win=[False, False] lose=[True, True]` |
| `pedagog` | TDK+DD | Tier1_Gold | `pedagogu` | `pedagoğu` | `+6.00` [2.58, 3.42] | 78 / 0 | `ğu` | `win=[False, False] lose=[True, True]` |
| `peritonit` | TDK+DD | Tier1_Gold | `peritoniti` | `peritonidi` | `+11.47` [7.55, 3.92] | 71 / 0 | `di` | `win=[False, False] lose=[True, True]` |
| `haşat` | TDK+DD | Tier1_Gold | `haşatı` | `haşadı` | `+3.49` [1.69, 1.8] | 46 / 0 | `dı` | `win=[False, False] lose=[True, True]` |
| `melekût` | TDK | Tier1_Gold | `melekûtu` | `melekûdu` | `+12.37` [7.0, 5.37] | 39 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `vesait` | TDK+DD | Tier1_Gold | `vesaiti` | `vesaidi` | `+8.24` [4.91, 3.32] | 32 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `horoskop` | TDK+DD | Tier1_Gold | `horoskopu` | `horoskobu` | `+9.15` [3.89, 5.27] | 32 / 0 | `bu` | `win=[False, False] lose=[True, True]` |
| `megakent` | TDK | Tier1_Gold | `megakenti` | `megakendi` | `+21.28` [5.77, 15.51] | 31 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `karbonmonoksit` | TDK+DD | Tier1_Gold | `karbonmonoksiti` | `karbonmonoksidi` | `+7.13` [2.55, 4.58] | 30 / 0 | `di` | `win=[False, False] lose=[True, True]` |
| `gambit` | DD | Tier1_Gold | `gambiti` | `gambidi` | `+10.40` [5.64, 4.76] | 27 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `talveg` | TDK+DD | Tier1_Gold | `talvegi` | `talveği` | `+8.85` [2.7, 6.15] | 27 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `rakit` | TDK+DD | Tier1_Gold | `rakiti` | `rakidi` | `+5.72` [1.73, 3.99] | 22 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `tefrik` | TDK+DD | Tier1_Gold | `tefriki` | `tefriği` | `+4.37` [1.02, 3.35] | 20 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `gamet` | TDK+DD | Tier1_Gold | `gameti` | `gamedi` | `+12.51` [3.42, 9.09] | 19 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `stereotip` | TDK | Tier1_Gold | `stereotipi` | `stereotibi` | `+36.05` [15.18, 20.87] | 19 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `karabulut` | TDK+DD | Tier1_Gold | `karabulutu` | `karabuludu` | `+11.20` [7.03, 4.16] | 18 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `otit` | DD | Tier1_Gold | `otiti` | `otidi` | `+5.16` [3.66, 1.5] | 18 / 0 | `-` | `win=[False, False] lose=[True, True]` |

### `VowelDrop_Missing` (41 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `emir` | TDK+DD | Tier1_Gold | `emri` | `emiri` | `+12.65` [10.54, 2.12] | 91,710 / 3,562 | `mri` | `win=[True, True] lose=[True, True]` |
| `kayıp` | TDK+DD | Tier1_Gold | `kaybı` | `kayıbı` | `+9.86` [8.8, 1.06] | 79,232 / 173 | `ybı` | `win=[True, True] lose=[True, True]` |
| `kayıt` | TDK+DD | Tier1_Gold | `kaydı` | `kayıtı` | `+6.57` [4.36, 2.21] | 69,502 / 293 | `ydı` | `win=[True, True] lose=[True, True]` |
| `aşık` | TDK+DD | Tier1_Gold | `aşkı` | `aşığı` | `+8.07` [6.45, 1.62] | 38,857 / 3,325 | `ğı` | `win=[True, True] lose=[True, True]` |
| `kurut` | TDK+DD | Tier1_Gold | `kurdu` | `kurudu` | `+14.34` [8.04, 6.31] | 31,415 / 1,391 | `-` | `win=[True, True] lose=[True, True]` |
| `metin` | TDK+DD | Tier1_Gold | `metni` | `metini` | `+13.23` [7.35, 5.88] | 28,904 / 944 | `tni` | `win=[True, True] lose=[True, True]` |
| `rızık` | TDK | Tier1_Gold | `rızkı` | `rızığı` | `+8.56` [6.87, 1.7] | 2,370 / 0 | `zkı` | `win=[True, True] lose=[True, True]` |
| `kasıt` | TDK+DD | Tier1_Gold | `kastı` | `kasıdı` | `+11.16` [7.8, 3.36] | 2,083 / 0 | `stı` | `win=[True, True] lose=[True, True]` |
| `vecit` | DD | Tier1_Gold | `vecdi` | `vecidi` | `+17.11` [5.82, 11.29] | 1,395 / 20 | `-` | `win=[True, True] lose=[True, True]` |
| `alil` | TDK+DD | Tier1_Gold | `alli` | `alili` | `+4.26` [3.47, 0.79] | 969 / 20 | `-` | `win=[False, False] lose=[True, True]` |
| `tariz` | TDK+DD | Tier1_Gold | `tarzi` | `tarizi` | `+3.77` [3.46, 0.31] | 886 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sehir` | DD | Tier1_Gold | `sehri` | `sehiri` | `+7.06` [4.19, 2.87] | 833 / 95 | `-` | `win=[False, False] lose=[False, False]` |
| `gasıp` | DD | Tier1_Gold | `gaspı` | `gasıbı` | `+11.74` [7.67, 4.07] | 825 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `aciz` | TDK+DD | Tier1_Gold | `aczi` | `acizi` | `+4.16` [0.61, 3.55] | 526 / 24 | `czi` | `win=[True, True] lose=[True, True]` |
| `cenik` | DD | Tier1_Gold | `cengi` | `ceniği` | `+14.16` [8.57, 5.59] | 275 / 0 | `-` | `win=[True, True] lose=[True, True]` |
| `sucul` | TDK+DD | Tier1_Gold | `suclu` | `suculu` | `+3.07` [2.83, 0.24] | 193 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `herik` | TDK | Tier1_Gold | `herki` | `heriği` | `+6.83` [1.95, 4.87] | 176 / 0 | `ği` | `win=[True, True] lose=[True, True]` |
| `kesif` | TDK+DD | Tier1_Gold | `kesfi` | `kesifi` | `+5.37` [2.16, 3.21] | 35 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `linin` | TDK+DD | Tier1_Gold | `linni` | `linini` | `+4.74` [3.54, 1.2] | 31 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `hutut` | TDK | Tier1_Gold | `huttu` | `hutudu` | `+7.08` [0.78, 6.3] | 13 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `senit` | TDK+DD | Tier2_BilgeStrong | `senti` | `senidi` | `+8.47` [4.27, 4.2] | 585 / 614 | `di` | `win=[True, True] lose=[True, True]` |
| `atmosferik` | TDK+DD | Tier2_BilgeStrong | `atmosferki` | `atmosferiki` | `+6.78` [4.11, 2.67] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `tıpış` | TDK | Tier2_BilgeStrong | `tıpşı` | `tıpışı` | `+7.87` [1.69, 6.18] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `cünüp` | TDK+DD | Tier2_BilgeStrong | `cünbü` | `cünübü` | `+5.89` [2.98, 2.9] | 0 / 0 | `bü` | `win=[False, False] lose=[True, True]` |
| `azizim` | TDK | Tier2_BilgeStrong | `azizmi` | `azizimi` | `+10.54` [7.17, 3.37] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |

### `VowelDrop_Overgen` (74 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | TDK `'e'` | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `kanıt` | TDK+DD | Tier1_Gold | `kanıtı` | `kantı` | `+11.30` [6.05, 5.26] | 12,632 / 23 | `-` | `win=[True, True] lose=[True, True]` |
| `katil` | TDK+DD | Tier1_Gold | `katili` | `katli` | `+4.24` [1.0, 3.24] | 6,972 / 1,086 | `tli` | `win=[True, True] lose=[True, True]` |
| `nohut` | TDK+DD | Tier1_Gold | `nohutu` | `nohtu` | `+18.40` [9.71, 8.69] | 404 / 0 | `du` | `win=[False, False] lose=[False, False]` |
| `politik` | TDK+DD | Tier1_Gold | `politiği` | `politği` | `+12.16` [5.88, 6.27] | 302 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `niçin` | TDK+DD | Tier1_Gold | `niçini` | `niçni` | `+5.24` [3.56, 1.68] | 119 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `minik` | TDK+DD | Tier1_Gold | `miniği` | `mingi` | `+11.08` [7.58, 3.5] | 89 / 11 | `ği` | `win=[True, True] lose=[True, True]` |
| `tarik` | TDK+DD | Tier1_Gold | `tariki` | `tarği` | `+8.53` [4.79, 3.75] | 85 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `sağkalım` | DD | Tier1_Gold | `sağkalımı` | `sağkalmı` | `+17.49` [10.95, 6.54] | 77 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `homur` | TDK | Tier1_Gold | `homuru` | `homru` | `+12.87` [10.07, 2.8] | 66 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `peritonit` | TDK+DD | Tier1_Gold | `peritoniti` | `peritonti` | `+19.57` [10.44, 9.14] | 64 / 0 | `di` | `win=[False, False] lose=[False, False]` |
| `kiremit` | TDK+DD | Tier1_Gold | `kiremiti` | `kiremti` | `+17.83` [6.94, 10.89] | 61 / 0 | `di` | `win=[False, False] lose=[False, False]` |
| `aşir` | TDK | Tier1_Gold | `aşiri` | `aşri` | `+4.99` [0.27, 4.72] | 61 / 0 | `şri` | `win=[False, False] lose=[True, True]` |
| `hukuk` | TDK+DD | Tier1_Gold | `hukuğu` | `hukku` | `+7.07` [5.02, 2.05] | 49 / 6 | `-` | `win=[False, False] lose=[False, False]` |
| `kikir` | TDK | Tier1_Gold | `kikiri` | `kikri` | `+4.35` [0.85, 3.5] | 35 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `gaşiy` | TDK+DD | Tier1_Gold | `gaşiyi` | `gaşyi` | `+5.07` [2.25, 2.82] | 32 / 0 | `şyi` | `win=[False, False] lose=[True, True]` |
| `tevafuk` | TDK+DD | Tier1_Gold | `tevafuku` | `tevafğu` | `+16.25` [7.86, 8.4] | 11 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `amit` | TDK+DD | Tier1_Gold | `amiti` | `amdi` | `+8.76` [2.31, 6.45] | 11 / 0 | `di` | `win=[False, False] lose=[False, False]` |
| `didik` | TDK | Tier1_Gold | `didiği` | `didği` | `+4.42` [2.34, 2.08] | 10 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `fuhuş` | TDK+DD | Tier2_BilgeStrong | `fuhuşu` | `fuhşu` | `+8.09` [5.13, 2.96] | 1,079 / 886 | `hşu` | `win=[False, False] lose=[True, True]` |
| `panzehir` | TDK+DD | Tier2_BilgeStrong | `panzehiri` | `panzehri` | `+7.70` [1.96, 5.74] | 546 / 125 | `hri` | `win=[False, False] lose=[True, True]` |
| `santimetreküp` | TDK | Tier2_BilgeStrong | `santimetreküpü` | `santimetrekbü` | `+24.91` [12.11, 12.79] | 6 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `ekotip` | DD | Tier2_BilgeStrong | `ekotipi` | `ekotpi` | `+22.73` [13.39, 9.34] | 6 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `veyahut` | TDK+DD | Tier2_BilgeStrong | `veyahutu` | `veyahdu` | `+8.38` [1.84, 6.54] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `müteakip` | TDK+DD | Tier2_BilgeStrong | `müteakipi` | `müteakbi` | `+15.27` [8.65, 6.63] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `sosyolojik` | TDK+DD | Tier2_BilgeStrong | `sosyolojiki` | `sosyolojği` | `+12.59` [3.85, 8.74] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
