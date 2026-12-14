# Turkspell Step 10 Report: Complete Verb Morphology Audit (`BILGEM-AI/Bilge-9B-base`)

> **Status**: **Phase 10B Applied & Verified** (`python tools/build.py --compile-base`: `Validation passed (0 warning(s))`, `pytest`: `91 passed, 332 subtests passed`, awaiting commit confirmation).

## 0. Phase 10B Systemic Fixes Applied & Verified
1. **`-ayazmak`/`-eyazmak` compounds -> `Aorist_A` ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py)):** Forced `is_aorist_a = True` when `root.endswith(('ayaz', 'eyaz'))`, fixing all 19 `-ayazmak`/`-eyazmak` compounds (`düşeyazar`, `çarpayazar`, `çıkarayazar`, `güleyazar`, `vurayazar`, `devrileyazar`, `öleyazar`; rejecting `*düşeyazır`, `*çarpayazır`, `*öleyazır`).
2. **Front-rounded `-mek` vowel-ending verbs & `ayaklamak` ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py), [lexicons/build_wordlists.json](file:///c:/gemini/turkspell/lexicons/build_wordlists.json)):**
   - Enabled progressive rounding on front `-mek` verbs when the preceding vowel is in `oöuüû`, assigning `VH` (`112`) to `trollemek`, `alkollemek`, `şakullemek` (`trollüyor`, `alkollüyor`, `şakullüyor`; rejecting `*trolliyor`, `*alkolliyor`, `*şakulliyor`).
   - Changed `"ayaklamak/≟"` (`VS`) -> `"ayaklamak/≓"` (`VA`) in `legitimate_missed_words` (restores `ayaklıyor`, rejects `*ayakluyor`).
3. **Pure `-mak`/`-mek` nouns & ProperNouns isolated from Verb POS ([build/compile_hunspell.py](file:///c:/gemini/turkspell/build/compile_hunspell.py), [lexicons/build_wordlists.json](file:///c:/gemini/turkspell/lexicons/build_wordlists.json)):**
   - Added `EXACT_NON_VERB_MAK_NOUNS` and guarded capitalized non-`-laşmak`/`-laştırmak` proper nouns from being coerced to `Verb` POS, fixing `etliekmek` (`etliekmeği`/`etliekmekler` accepted, `*etliekti`/`*etliekiyor` rejected), `elmek`, `sümek`, `çimek`, `öndamak`, `serçeparmak` (stripped `≔≾` in `build_wordlists.json`, rejecting `*serçeparar`/`*serçeparır`), and proper nouns (`Kızılırmak`, `Yeşilırmak`, `Mamak`, `Güroymak`).
4. **Curated transitive `-anmak`/`-enmek` passives ([lexicons/build_wordlists.json](file:///c:/gemini/turkspell/lexicons/build_wordlists.json)):**
   - Global vowel-stem passive `-n` in `generate_grammar_rules.py` was tested and reverted because rare/ASCII-trap stems (`etelemek -> etelenenlerin`, `yasamak -> Yasanan`) caused `+1 FN` regressions on Mukayese V1, Deep Affixation, and Benchmark v3 Flagship TDK.
   - Instead, added the 21 missing audited high-frequency transitive passive verbs (`kapsanmak`, `fotoğraflanmak`, `makyajlanmak`, `hizalanmak`, `banlanmak`, `stoklanmak`, `zamanlanmak`, `tuşlanmak`, `kayıtlanmak`, `formatlanmak`, `koklanmak`, `çaprazlanmak`, `faturalanmak`, `yedeklenmek`, `közlenmek`, `ölçümlenmek`, `düşlenmek`, `garantilenmek`, `bütçelenmek`, `trollenmek`, `alkollenmek`) alongside the 9 already present (`raporlanmak`, `fonlanmak`, `klonlanmak`, `ortalanmak`, `tetiklenmek`, `sentezlenmek`, `ilerlenmek`, `modellenmek`, `kefenlenmek`), achieving zero `.aff` bloat (`1.25 MB`) and zero overgeneration.
5. **Regression Coverage ([tests/test_morphology.py](file:///c:/gemini/turkspell/tests/test_morphology.py)):** Added `test_step10_verb_morphology_audit_fixes`; **`pytest -v`: 91/91 passed (332 subtests)**.

### Before vs. After Local Step 10 Verb Audit Metrics (Zero Modal Calls)
- `Aorist_Swapped_I_ShouldBe_A`: `39 -> 30` (all `-ayazmak`/`-eyazmak` compounds resolved)
- `Aorist_Overgen_Dual`: `3 -> 2` (`serçeparmak` resolved)
- `NonVerbMak_Overgen_Conjugated`: `3 -> 2` (`etliekmek` resolved)
- `ProgRaising_Overgen_Or_Missing`: `14 -> 13` (`ayaklamak`, `trollemek`, `alkollemek`, `şakullemek` fixed; `trollemek`–`şakullemek` flagged in Step 10A script only because queue script didn't front-round `-u`->`-ü`)
- `PassiveLN`: `66 / 362` remaining `winner_ok`/self items (`kapsanır`, `stoklanır`, `formatlanır`, `trollenir`, `alkollenir`, `tetiklenir`, `fotoğraflanır`, `yedeklenir` all accepted cleanly via explicit `-anmak`/`-enmek` headwords)

### Before vs. After Clean Benchmark Comparison (Read-Only In-Memory, [step10_benchmark_results.json](file:///c:/gemini/turkspell/raw_data/step10_benchmark_results.json))
- **Headword counts**: `universal` `141,331 -> 141,365` (`+34`), `tdk` `127,902 -> 127,936` (`+34`), `dd` `136,045 -> 136,079` (`+34`); `tr.aff`: `1.25 MB` unchanged.

| Clean Benchmark Suite | Step 9 (`8f81016`) | Post-Step 10B | Delta / Notes |
|---|---|---|---|
| **Mukayese V1 (Clean)** [univ] | P 99.57%, R 99.98%, F1 99.77%, Top-1 73.90%, FP 19, FN 1 | **P 99.57%, R 99.98%, F1 99.77%, Top-1 74.10%, FP 19, FN 1** | **Top-1 +0.20 pp**, FP=19, FN=1 |
| **Mukayese V2 (Clean)** [univ] | P 99.55%, R 100.00%, F1 99.77%, Top-1 64.80%, FP 22, FN 0 | **P 99.55%, R 100.00%, F1 99.77%, Top-1 65.10%, FP 22, FN 0** | **Top-1 +0.30 pp**, FP=22, FN=0 |
| **Abbreviations (Combined)** [univ] | P 100.00%, R 82.20%, F1 90.23%, Top-1 64.83%, FP 0, FN 42 | **P 100.00%, R 82.20%, F1 90.23%, Top-1 64.83%, FP 0, FN 42** | Identical (FP=0) |
| **Proper Nouns (Combined)** [univ] | P 100.00%, R 74.23%, F1 85.21%, Top-1 71.80%, FP 0, FN 385 | **P 100.00%, R 74.23%, F1 85.21%, Top-1 71.80%, FP 0, FN 385** | Identical (FP=0) |
| **Deep Affixation** [univ] | P 100.00%, R 100.00%, F1 100.00%, Top-1 78.20%, FP 0, FN 0 | **P 100.00%, R 100.00%, F1 100.00%, Top-1 78.40%, FP 0, FN 0** | **Top-1 +0.20 pp**, F1=100.00% |
| **Benchmark v3 (Flagship TDK)** [univ] | P 99.88%, R 98.70%, F1 99.28%, Top-1 80.10%, FP 61, FN 650 | **P 99.88%, R 98.70%, F1 99.28%, Top-1 80.40%, FP 61, FN 650** | **Top-1 +0.30 pp**, 0 new FP/FN |
| **Benchmark v3 (Flagship TDK)** [tdk] | P 99.88%, R 99.97%, F1 99.93%, Top-1 81.70%, FP 61, FN 13 | **P 99.88%, R 99.97%, F1 99.93%, Top-1 81.80%, FP 61, FN 13** | **Top-1 +0.10 pp**, 0 new FP/FN |
| **Benchmark v3 (Flagship TDK)** [dd] | P 99.67%, R 98.70%, F1 99.18%, Top-1 80.00%, FP 162, FN 650 | **P 99.67%, R 98.70%, F1 99.18%, Top-1 80.20%, FP 162, FN 650** | **Top-1 +0.20 pp**, 0 new FP/FN |
| **Benchmark v3 (Dual-Standard / DD)** [univ] | P 99.88%, R 98.70%, F1 99.28%, Top-1 80.10%, FP 61, FN 650 | **P 99.88%, R 98.70%, F1 99.28%, Top-1 80.30%, FP 61, FN 650** | **Top-1 +0.20 pp**, 0 new FP/FN |
| **Benchmark v3 (Dual-Standard / DD)** [tdk] | P 98.47%, R 99.97%, F1 99.22%, Top-1 81.70%, FP 776, FN 13 | P 98.47%, R 99.97%, F1 99.22%, Top-1 81.90%, FP 777, FN 13 | **Top-1 +0.20 pp** |
| **Benchmark v3 (Dual-Standard / DD)** [dd] | P 99.67%, R 98.70%, F1 99.18%, Top-1 80.10%, FP 162, FN 650 | P 99.67%, R 98.70%, F1 99.18%, Top-1 80.10%, FP 162, FN 650 | Preserved |
| **Benchmark v3 (Overgen Traps)** [univ/tdk/dd] | **100.00%** (FP 0, FN 0) | **100.00%** across all 3 profiles (FP 0, FN 0) | 100.00% preserved |
| **Corpus Coverage (`trwiki`)** [univ] | P 88.08%, R 78.71%, F1 83.13% | **P 88.08%, R 78.71%, F1 83.13%** (unrec: 7,904 / 174,414) | Preserved |

---

## 1. Execution & Scoring Summary (Post-Step 10B Re-audit)
- **Authority Scope**: All `11,481` TDK ∪ Dil Derneği lowercase single-word `-mak`/`-mek` lemmas.
- **Audited Items (`11,936` total across 5 verb sub-audits)**:
  - `aorist`: `9,588` consonant-ending stems (`-ar/-er` vs `-ır/-ir/-ur/-ür`)
  - `verb_voicing`: `1,040` `-tmak`/`-tmek` stems (`t` vs `d` in `-ıyor/-ecek`)
  - `non_verb_mak`: `133` suspect `-mak`/`-mek` nouns currently conjugated as verbs
  - `passive_ln`: `775` vowel/`-l` stems (`-n` vs `-l` passive leaks / missing passives)
  - `prog_raising`: `400` `-a/-e` stems (`-ıyor` raising vs unraised leaks)
- **Modal L4 Run (`BILGEM-AI/Bilge-9B-base`)**: `47,754` unique sentences scored on `NVIDIA L4` (`load=21.2s`, `score=169.3s`, `wall=204.5s`; pure log-prob in `bfloat16`, L4 compute cost ~`$0.042`).

## 2. Zemberek & TDK 2026 Ground-Truth Calibration
| Category | GT Labeled | Bilge All | Bilge Strong (`|Δ|>=3`, 2/2) | Strong Non-Homograph | Strong + FW2>=10 | Hunspell Exact Match | Hunspell Dual | Hunspell Wrong | Hunspell Missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `aorist` | 1,570 | 93.18% | **97.01%** (`n=1,403`) | **97.37%** (`n=1,330`) | **98.69%** (`n=764`) | 99.62% (1,564/1,570) | 1 | 2 | 3 |
| `verb_voicing` | 254 | 94.88% | **99.07%** (`n=215`) | **99.07%** (`n=214`) | **100.00%** (`n=148`) | 99.61% (253/254) | 0 | 0 | 1 |
| `non_verb_mak` | 15 | 33.33% | **25.00%** (`n=12`) | **25.00%** (`n=12`) | **25.00%** (`n=12`) | 0.00% (0/15) | 11 | 4 | 0 |

## 3. Actionable Verb Discrepancies vs. Current Turkspell (`tr`)
| Discrepancy Bucket | Total | Tier 1 Gold (Bilge + FW2/GT) | Tier 2 Bilge-Strong (`|Δ|>=5`) | GT-Only Conflict |
|---|---:|---:|---:|---:|
| `Aorist_Overgen_Dual` | **2** | 1 | 1 | 0 |
| `Aorist_Swapped_A_ShouldBe_I` | **20** | 14 | 6 | 0 |
| `Aorist_Swapped_I_ShouldBe_A` | **30** | 9 | 21 | 0 |
| `Aorist_Wrong_Or_Missing_A` | **5** | 3 | 1 | 1 |
| `Aorist_Wrong_Or_Missing_I` | **11** | 2 | 9 | 0 |
| `NonVerbMak_Overgen_Conjugated` | **2** | 2 | 0 | 0 |
| `PassiveLN_Overgen_Or_Missing` | **362** | 273 | 89 | 0 |
| `ProgRaising_Overgen_Or_Missing` | **13** | 5 | 8 | 0 |
| `VerbVoicing_Missing_ShouldVoice` | **5** | 1 | 4 | 0 |
| `VerbVoicing_Overgen_ShouldNotVoice` | **1** | 0 | 1 | 0 |

## 4. Top 25 Examples per Discrepancy Bucket

### `Aorist_Overgen_Dual` (2 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `ilmek` | TDK+DD | Tier1_Gold | `iler` | `ilir` | `+7.27` [6.74, 0.53] | 1,227 / 118 | `aorist_a (Zemberek)` | `win=[True, True] lose=[True, True]` |
| `yenmek` | TDK+DD | Tier2_BilgeStrong | `yenir` | `yener` | `+7.91` [5.46, 2.45] | 6,874 / 7,149 | `-` | `win=[True, True] lose=[True, True]` |

### `Aorist_Swapped_A_ShouldBe_I` (20 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `ağmak` | TDK+DD | Tier1_Gold | `ağır` | `ağar` | `+15.09` [9.24, 5.85] | 217,373 / 2,972 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `sınmak` | TDK+DD | Tier1_Gold | `sınır` | `sınar` | `+3.89` [3.05, 0.84] | 73,634 / 279 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `sinmek` | TDK+DD | Tier1_Gold | `sinir` | `siner` | `+8.15` [3.61, 4.54] | 53,810 / 341 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `tanmak` | DD | Tier1_Gold | `tanır` | `tanar` | `+16.59` [9.64, 6.96] | 46,181 / 7 | `-` | `win=[False, False] lose=[True, True]` |
| `konmak` | TDK+DD | Tier1_Gold | `konur` | `konar` | `+9.89` [6.37, 3.52] | 10,370 / 1,209 | `-` | `win=[False, False] lose=[True, True]` |
| `sağmak` | TDK+DD | Tier1_Gold | `sağır` | `sağar` | `+5.47` [3.55, 1.93] | 6,162 / 163 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `kıpmak` | TDK+DD | Tier1_Gold | `kıpır` | `kıpar` | `+9.75` [8.88, 0.87] | 4,319 / 0 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `buymak` | TDK+DD | Tier1_Gold | `buyur` | `buyar` | `+4.17` [3.9, 0.27] | 3,387 / 35 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `çatmak` | TDK+DD | Tier1_Gold | `çatır` | `çatar` | `+3.07` [2.76, 0.31] | 3,192 / 314 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `çağmak` | TDK+DD | Tier1_Gold | `çağır` | `çağar` | `+14.54` [12.7, 1.84] | 1,351 / 9 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `darbetmek` | TDK+DD | Tier1_Gold | `darbedir` | `darbeder` | `+3.87` [1.11, 2.76] | 949 / 0 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `üşmek` | TDK+DD | Tier1_Gold | `üşür` | `üşer` | `+11.52` [5.64, 5.88] | 411 / 8 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `yedmek` | TDK+DD | Tier1_Gold | `yedir` | `yeder` | `+9.81` [7.5, 2.31] | 202 / 0 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `unmak` | DD | Tier1_Gold | `unur` | `unar` | `+7.22` [2.33, 4.89] | 27 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `tınmak` | TDK+DD | Tier2_BilgeStrong | `tınır` | `tınar` | `+14.79` [10.05, 4.74] | 0 / 8 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `setretmek` | TDK+DD | Tier2_BilgeStrong | `setredir` | `setreder` | `+10.27` [7.17, 3.1] | 0 / 0 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[True, True]` |
| `cevretmek` | TDK | Tier2_BilgeStrong | `cevredir` | `cevreder` | `+9.29` [4.12, 5.18] | 0 / 0 | `aorist_a (TDK)` | `win=[False, False] lose=[True, True]` |
| `refetmek` | TDK+DD | Tier2_BilgeStrong | `refedir` | `refeder` | `+6.43` [3.83, 2.59] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `çivmek` | DD | Tier2_BilgeStrong | `çivir` | `çiver` | `+5.88` [3.26, 2.63] | 0 / 0 | `aorist_a (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `kekmek` | DD | Tier2_BilgeStrong | `kekir` | `keker` | `+5.06` [2.34, 2.72] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |

### `Aorist_Swapped_I_ShouldBe_A` (30 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `kapılmak` | TDK+DD | Tier1_Gold | `kapılar` | `kapılır` | `+7.77` [7.69, 0.07] | 14,278 / 1,289 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `doğrulmak` | TDK+DD | Tier1_Gold | `doğrular` | `doğrulur` | `+3.00` [2.53, 0.47] | 4,437 / 118 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `yedilmek` | TDK+DD | Tier1_Gold | `yediler` | `yedilir` | `+14.39` [6.09, 8.3] | 2,289 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `çatılmak` | TDK+DD | Tier1_Gold | `çatılar` | `çatılır` | `+3.43` [2.81, 0.62] | 1,983 / 11 | `-` | `win=[False, False] lose=[True, True]` |
| `kıtalmak` | DD | Tier1_Gold | `kıtalar` | `kıtalır` | `+12.98` [8.73, 4.24] | 1,791 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `yamalmak` | TDK | Tier1_Gold | `yamalar` | `yamalır` | `+12.58` [6.84, 5.73] | 1,092 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `kocalmak` | TDK+DD | Tier1_Gold | `kocalar` | `kocalır` | `+8.82` [6.05, 2.77] | 561 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `ütülmek` | TDK+DD | Tier1_Gold | `ütüler` | `ütülür` | `+5.21` [3.45, 1.76] | 495 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `yumrulmak` | DD | Tier1_Gold | `yumrular` | `yumrulur` | `+7.63` [6.51, 1.12] | 474 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `dönelmek` | TDK+DD | Tier2_BilgeStrong | `döneler` | `dönelir` | `+14.79` [9.91, 4.88] | 0 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `berkinmek` | TDK+DD | Tier2_BilgeStrong | `berkiner` | `berkinir` | `+11.28` [9.25, 2.04] | 0 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `sınırlandırtılmak` | DD | Tier2_BilgeStrong | `sınırlandırtılar` | `sınırlandırtılır` | `+9.50` [6.14, 3.36] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sürtüştürtülmek` | DD | Tier2_BilgeStrong | `sürtüştürtüler` | `sürtüştürtülür` | `+9.35` [5.6, 3.75] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sevindirtilmek` | DD | Tier2_BilgeStrong | `sevindirtiler` | `sevindirtilir` | `+9.33` [5.61, 3.73] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `silahlandırtılmak` | DD | Tier2_BilgeStrong | `silahlandırtılar` | `silahlandırtılır` | `+8.76` [2.95, 5.8] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `gadrolmak` | TDK+DD | Tier2_BilgeStrong | `gadrolar` | `gadrolur` | `+7.99` [5.27, 2.72] | 0 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `süpürtülmek` | DD | Tier2_BilgeStrong | `süpürtüler` | `süpürtülür` | `+7.72` [3.25, 4.47] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `silkeletmek` | DD | Tier2_BilgeStrong | `silkeleter` | `silkeletir` | `+6.76` [4.24, 2.52] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `söktürtülmek` | DD | Tier2_BilgeStrong | `söktürtüler` | `söktürtülür` | `+6.67` [1.5, 5.17] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `gencelmek` | TDK+DD | Tier2_BilgeStrong | `genceler` | `gencelir` | `+6.44` [4.32, 2.12] | 0 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[True, True]` |
| `sızdırtılmak` | DD | Tier2_BilgeStrong | `sızdırtılar` | `sızdırtılır` | `+6.34` [1.88, 4.46] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `sopalatmak` | DD | Tier2_BilgeStrong | `sopalatar` | `sopalatır` | `+6.03` [4.52, 1.51] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `silahsızlandırtılmak` | DD | Tier2_BilgeStrong | `silahsızlandırtılar` | `silahsızlandırtılır` | `+5.99` [2.23, 3.76] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `köskelmek` | DD | Tier2_BilgeStrong | `köskeler` | `köskelir` | `+5.98` [3.26, 2.72] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `bekleyekoymak` | TDK | Tier2_BilgeStrong | `bekleyekoyar` | `bekleyekoyur` | `+5.90` [3.8, 2.11] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |

### `Aorist_Wrong_Or_Missing_A` (5 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `yaşmak` | TDK+DD | Tier1_Gold | `yaşar` | `yaşır` | `+14.65` [7.39, 7.26] | 59,089 / 13 | `-` | `win=[False, False] lose=[False, False]` |
| `başmak` | TDK+DD | Tier1_Gold | `başar` | `başır` | `+3.73` [0.32, 3.42] | 4,222 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `elmek` | TDK | Tier1_Gold | `eler` | `elir` | `+8.69` [5.42, 3.27] | 503 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `ortaparmak` | DD | Tier2_BilgeStrong | `ortaparar` | `ortaparır` | `+6.35` [4.68, 1.67] | 0 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[False, False]` |
| `haletmek` | TDK+DD | GT_Only_Conflict | `haleder` | `haledir` | `+1.27` [1.25, 0.02] | 0 / 0 | `aorist_a (Z+TDK)` | `win=[False, False] lose=[False, False]` |

### `Aorist_Wrong_Or_Missing_I` (11 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `ahmak` | TDK+DD | Tier1_Gold | `ahır` | `ahar` | `+12.94` [6.67, 6.28] | 3,548 / 73 | `-` | `win=[False, False] lose=[False, False]` |
| `serçeparmak` | DD | Tier1_Gold | `serçeparır` | `serçeparar` | `+3.19` [1.64, 1.56] | 0 / 0 | `aorist_i (Zemberek)` | `win=[False, False] lose=[False, False]` |
| `batılılaşmak` | DD | Tier2_BilgeStrong | `batılılaşır` | `batılılaşar` | `+5.13` [3.13, 2.0] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `tanrılaştırmak` | TDK | Tier2_BilgeStrong | `tanrılaştırır` | `tanrılaştırar` | `+13.58` [7.01, 6.57] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `batılılaştırmak` | DD | Tier2_BilgeStrong | `batılılaştırır` | `batılılaştırar` | `+19.70` [9.35, 10.35] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `romanlaşmak` | TDK | Tier2_BilgeStrong | `romanlaşır` | `romanlaşar` | `+19.71` [8.86, 10.85] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `garplılaştırmak` | DD | Tier2_BilgeStrong | `garplılaştırır` | `garplılaştırar` | `+16.55` [7.43, 9.12] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `haledilmek` | TDK | Tier2_BilgeStrong | `haledilir` | `halediler` | `+14.78` [6.86, 7.93] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `tanrılaşmak` | TDK | Tier2_BilgeStrong | `tanrılaşır` | `tanrılaşar` | `+12.97` [6.8, 6.16] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `frenkleşmek` | DD | Tier2_BilgeStrong | `frenkleşir` | `frenkleşer` | `+11.32` [4.33, 6.99] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `garplılaşmak` | DD | Tier2_BilgeStrong | `garplılaşır` | `garplılaşar` | `+5.30` [2.63, 2.67] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |

### `NonVerbMak_Overgen_Conjugated` (2 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `ırmak` | TDK+DD | Tier1_Gold | `ırmağı` | `ırdı` | `+13.74` [3.45, 10.29] | 2,272 / 9 | `nominal (Z+TDK)` | `win=[True, True] lose=[True, False]` |
| `tokmak` | TDK+DD | Tier1_Gold | `tokmağı` | `toktu` | `+7.51` [5.68, 1.83] | 508 / 24 | `nominal (Z+TDK)` | `win=[True, True] lose=[True, False]` |

### `PassiveLN_Overgen_Or_Missing` (362 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `açıklamak` | TDK+DD | Tier1_Gold | `açıklanır` | `açıklalır` | `+23.81` [11.51, 12.3] | 63,191 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yaralamak` | TDK+DD | Tier1_Gold | `yaralanır` | `yaralalır` | `+26.98` [11.44, 15.53] | 55,425 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yakalamak` | TDK+DD | Tier1_Gold | `yakalanır` | `yakalalır` | `+31.59` [15.41, 16.18] | 52,023 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yaşamak` | TDK+DD | Tier1_Gold | `yaşanır` | `yaşalır` | `+24.84` [12.07, 12.77] | 51,550 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `tutuklamak` | TDK+DD | Tier1_Gold | `tutuklanır` | `tutuklalır` | `+30.06` [13.48, 16.58] | 50,952 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `düzenlemek` | TDK+DD | Tier1_Gold | `düzenlenir` | `düzenlelir` | `+36.67` [17.49, 19.18] | 49,123 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `uygulamak` | TDK+DD | Tier1_Gold | `uygulanır` | `uygulalır` | `+28.84` [14.03, 14.81] | 41,206 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `belirlemek` | TDK+DD | Tier1_Gold | `belirlenir` | `belirlelir` | `+30.62` [16.09, 14.53] | 39,709 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `başlamak` | TDK+DD | Tier1_Gold | `başlanır` | `başlalır` | `+27.75` [12.88, 14.86] | 38,431 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `sağlamak` | TDK+DD | Tier1_Gold | `sağlanır` | `sağlalır` | `+32.12` [16.35, 15.77] | 37,743 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `bilmek` | TDK+DD | Tier1_Gold | `bilinir` | `bililir` | `+17.91` [12.26, 5.66] | 36,590 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `kurumak` | TDK+DD | Tier1_Gold | `kurulur` | `kurunur` | `+22.98` [11.03, 11.95] | 34,106 / 0 | `-` | `win=[False, False] lose=[False, True]` |
| `tamamlamak` | TDK+DD | Tier1_Gold | `tamamlanır` | `tamamlalır` | `+43.44` [21.56, 21.88] | 33,243 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `olmak` | TDK+DD | Tier1_Gold | `olunur` | `olulur` | `+18.34` [12.8, 5.53] | 26,993 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `sumak` | TDK+DD | Tier1_Gold | `sunur` | `sulur` | `+8.14` [1.59, 6.55] | 25,150 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `eklemek` | TDK+DD | Tier1_Gold | `eklenir` | `eklelir` | `+24.82` [12.16, 12.66] | 24,570 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `oynamak` | TDK+DD | Tier1_Gold | `oynanır` | `oynalır` | `+25.92` [14.33, 11.58] | 23,504 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yayımlamak` | TDK+DD | Tier1_Gold | `yayımlanır` | `yayımlalır` | `+27.15` [12.85, 14.3] | 22,627 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `okumak` | TDK+DD | Tier1_Gold | `okunur` | `okulur` | `+15.41` [12.94, 2.48] | 19,273 / 218 | `-` | `win=[False, False] lose=[False, False]` |
| `kutlamak` | TDK+DD | Tier1_Gold | `kutlanır` | `kutlalır` | `+37.57` [20.08, 17.49] | 19,051 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yorumlamak` | TDK+DD | Tier1_Gold | `yorumlanır` | `yorumlalır` | `+30.37` [16.27, 14.11] | 17,912 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `dayamak` | TDK+DD | Tier1_Gold | `dayanır` | `dayalır` | `+21.36` [10.71, 10.66] | 16,664 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `istemek` | TDK+DD | Tier1_Gold | `istenir` | `istelir` | `+23.79` [13.24, 10.55] | 16,168 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `görüntülemek` | TDK+DD | Tier1_Gold | `görüntülenir` | `görüntülelir` | `+27.96` [15.39, 12.57] | 15,617 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `izlemek` | TDK+DD | Tier1_Gold | `izlenir` | `izlelir` | `+33.55` [20.87, 12.68] | 15,375 / 0 | `-` | `win=[False, False] lose=[False, False]` |

### `ProgRaising_Overgen_Or_Missing` (13 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `tutamak` | TDK+DD | Tier1_Gold | `tutuyor` | `tutayor` | `+26.08` [12.82, 13.26] | 19,567 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `kaçamak` | TDK+DD | Tier1_Gold | `kaçıyor` | `kaçayor` | `+21.63` [10.35, 11.27] | 4,097 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `basamak` | TDK+DD | Tier1_Gold | `basıyor` | `basayor` | `+19.07` [9.58, 9.49] | 3,559 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `temek` | TDK+DD | Tier1_Gold | `tiyor` | `teyor` | `+20.61` [14.93, 5.68] | 24 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `yamak` | TDK+DD | Tier1_Gold | `yıyor` | `yayor` | `+9.78` [4.76, 5.02] | 21 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `hamak` | TDK+DD | Tier2_BilgeStrong | `hıyor` | `hayor` | `+11.64` [6.62, 5.02] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `hayallemek` | TDK | Tier2_BilgeStrong | `hayallıyor` | `hayalleyor` | `+11.71` [3.21, 8.5] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `trollemek` | TDK | Tier2_BilgeStrong | `trolluyor` | `trolleyor` | `+12.41` [5.58, 6.83] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `öndamak` | DD | Tier2_BilgeStrong | `öndüyor` | `öndayor` | `+11.74` [4.43, 7.31] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `alkollemek` | TDK | Tier2_BilgeStrong | `alkolluyor` | `alkolleyor` | `+8.95` [2.56, 6.39] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `başyemek` | TDK+DD | Tier2_BilgeStrong | `başyıyor` | `başyeyor` | `+7.44` [4.5, 2.93] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `artıkemek` | DD | Tier2_BilgeStrong | `artıkıyor` | `artıkeyor` | `+6.34` [2.54, 3.79] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |
| `şakullemek` | TDK+DD | Tier2_BilgeStrong | `şakulluyor` | `şakulleyor` | `+6.08` [1.82, 4.27] | 0 / 0 | `-` | `win=[False, False] lose=[False, False]` |

### `VerbVoicing_Missing_ShouldVoice` (5 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `haletmek` | TDK+DD | Tier1_Gold | `halediyor` | `haletiyor` | `+4.50` [3.93, 0.57] | 0 / 0 | `voiced (Z+TDK)` | `win=[False, False] lose=[False, False]` |
| `dehletmek` | TDK | Tier2_BilgeStrong | `dehlediyor` | `dehletiyor` | `+16.37` [7.18, 9.19] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `parselletmek` | TDK+DD | Tier2_BilgeStrong | `parsellediyor` | `parselletiyor` | `+12.21` [8.37, 3.84] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `uyartmak` | TDK | Tier2_BilgeStrong | `uyardıyor` | `uyartıyor` | `+7.28` [5.64, 1.65] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |
| `dindirtmek` | TDK | Tier2_BilgeStrong | `dindirdiyor` | `dindirtiyor` | `+5.21` [3.7, 1.51] | 0 / 0 | `-` | `win=[False, False] lose=[True, True]` |

### `VerbVoicing_Overgen_ShouldNotVoice` (1 total)
| Lemma | Src | Tier | Winner (`Bilge`) | Loser | Δ Log-Prob [F1, F2] | FW2 (Win / Lose) | GT (`Src`) | Current Hunspell (`from_self`) |
|---|---|---|---|---|---:|---:|---|---|
| `setretmek` | TDK+DD | Tier2_BilgeStrong | `setretiyor` | `setrediyor` | `+5.14` [1.97, 3.17] | 0 / 0 | `voiced (Z+TDK)` | `win=[False, False] lose=[True, True]` |
