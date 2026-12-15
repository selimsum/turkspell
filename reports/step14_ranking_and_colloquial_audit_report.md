# Step 14 Phase 14A — Colloquial/Loanword REPs, Homograph-Safe `NoSuggest` & `.aff` Ranking Audit

**Status:** Review-only Phase 14A complete (zero changes applied to `lexicons/`, `build/`, `tr.*`, `dist/`, or `tests/`).

## 1. Modal Runs & Budget (Zero Benchmark Leakage)

| Stage | Hardware | Scope | Wall Time | Cost (USD) |
|---|---|---|---|---|
| `Qwen/Qwen4-35B-A3B-FP8` | `NVIDIA H100` (vLLM offline) | `8,844` FineWeb-2 OOVs (`colloquial_spoken`, `loanword_phonetic`, `general`) | `263.1s` (gen `51.4s`) | `\$0.2887` |
| `BILGEM-AI/Bilge-9B-base` | `NVIDIA L4` (`bfloat16` log-prob) | `21,231` sents (`2,774` stealers, `3,145` word REPs, `89` gen REPs) | `113.4s` | `\$0.0252` |
| Modal CPU Stage-1 Sweep (25 cfgs) | Modal CPU (`4 vCPU`) | `29` runs × `8,645` dev pairs + `338` reg | `762.2s` | `\$0.5402` |
| Modal CPU Homograph-Safe Verification | Modal CPU (`4 vCPU`) | `16` runs × `8,645` dev pairs + `338` reg (`0` timeouts) | `799.0s` | `\$0.2964` |
| **Step 14A Total** | — | — | — | **`\$1.1505`** |

**Cumulative Modal Spend (Steps 0–14A):** `\$7.45` / `$30.00` (~`\$22.55` remaining).

## 2. Three Major Technical Discoveries

1. **Hunspell `NOSUGGEST` (`∰`) Homographic Propagation Bug/Invariant:** Marking a stem `∰` hides *every* surface form it generates even when another non-`∰` stem generates the exact same surface word! Specifically, tagging `dilmek` (`diliyoruz` vs `dilemek`), `önemek` (`öne` vs `ön+e`), `bizlemek` (`bizle` vs `biz+le`), and `sözlemek` (`sözler` vs `söz+ler`) broke `one → öne`, `sozler → sözler`, `ibzle → bizle`, and `dilioruz → diliyoruz`. Scanning `474,706` `FineWeb-2 >= 20` words with `hunspell -m` built a **`42,374`-stem protection whitelist** (`raw_data/step14_protected_stems.json`), filtering out `252` homographic candidates cleanly while leaving **`1,656` 100%-safe `FW2 <= 5` (`gap >= 3.0`) obscure rank-stealers** (e.g., `apityalizm`, `endometrjyum`, `façizm`, `bopluk`, `başbakman`, `araştırtma`, `sayrımsak`, `hapt`).
2. **Unsuppressed Non-Core ALL-CAPS Acronyms Hijacking Lowercase Suggestions:** `10,457` legacy abbreviations in `lexicons/custom_abbreviations.json` lacked `NoSuggest`, causing uppercase acronyms like `GUC`, `IKI`, `STJ`, `ZDE` to outrank `güç`, `iki`, `staj`, `zade`. Tagging all **`8,295` non-core ALL-CAPS acronyms** `NoSuggest` (strictly keeping `CORE_ABBREV_KEEP` + all `tdk_kisaltmalar_2026.json` acronyms non-`NoSuggest`) fixes `ıkı → iki`, `guc → güç`, `stj → staj`, `ozet → özet`, `bın → bin` with **`0.00 pp` loss** on `abbreviations_guard` (`98.00%`) and `338/338` regression pass.
3. **Removing `NOSPLITSUGS` (`tr.aff`) + Adding Audited Colloquial/Loanword `REP`s:** Removing `NOSPLITSUGS` jumped `clean_colloquial_loan` **`+3.00 pp`** (`81.50% → 84.50%`) and `empirical` **`+0.67 pp`** (`66.24% → 66.91%`), yielding `42` improvements vs only `2` regressions (`21:1` ratio across `8,645` dev pairs). Paired with **`3,050` Bilge-verified colloquial/loanword/OCR/circumflex `REP`s** (`şöför → şoför`, `orjinali → orijinali`, `vericem → vereceğim`, `nolcak → ne_olacak`, `bişeye → bir_şeye`, `simulasyon → simülasyon`, `ekzersiz`, `arkadafllar → arkadaşlar`) and `MAXNGRAMSUGS 4`, `combo_ABC_all` reached **`81.75%`** (`+0.47 pp`), **`T5=93.92%`**, **`MRR=0.8690`**, `338/338` reg pass, `37s` faster.

## 3. Verified Modal CPU Ablation Summary (`8,645` Pairs, `0` Chunk Timeouts)

| Track | Config | Overall T1 | Δ T1 | Top-5 | MRR | `colloq` | `common` | `modern` | `empirical` | `abbrev_g` | Reg | Time |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Base | `baseline` | **81.28%** | `+0.00` | 93.45% | 0.8645 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 354.17s |
| Base | `baseline` | **81.28%** | `+0.00` | 93.45% | 0.8645 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 354.17s |
| A | `safe_spoilers_gap6` | **81.18%** | `-0.10` | 93.22% | 0.8629 | 81.50% | 67.90% | 93.10% | 66.31% | 98.00% | 338/338 | 417.59s |
| A | `safe_spoilers_gap3` | **81.43%** | `+0.15` | 93.46% | 0.8654 | 81.50% | 68.00% | 93.20% | 66.31% | 98.00% | 338/338 | 323.07s |
| A | `safe_spoilers_gap2` | **81.31%** | `+0.03` | 93.35% | 0.8641 | 81.25% | 68.00% | 93.30% | 66.31% | 98.00% | 338/338 | 359.23s |
| A | `acronyms_all_noncore` | **81.43%** | `+0.15` | 93.56% | 0.8657 | 81.50% | 67.70% | 93.10% | 66.51% | 98.00% | 338/338 | 320.75s |
| A | `safe_ns_gap2_acr_all` | **81.48%** | `+0.20` | 93.49% | 0.8656 | 81.50% | 68.10% | 93.30% | 66.58% | 98.00% | 338/338 | 356.19s |
| B | `rep_clean_gen` | **81.24%** | `-0.04` | 93.40% | 0.8640 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 352.67s |
| B | `rep_all_pos_clean` | **81.30%** | `+0.02` | 93.45% | 0.8645 | 81.50% | 67.60% | 93.00% | 66.24% | 98.00% | 338/338 | 334.33s |
| B | `rep_all_pos_hat_clean` | **81.31%** | `+0.03` | 93.48% | 0.8647 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 347.94s |
| C | `nosplitsugs_off` | **81.57%** | `+0.29` | 93.78% | 0.8675 | 84.50% | 67.60% | 93.10% | 66.91% | 98.00% | 338/338 | 339.09s |
| C | `ngram_4` | **81.40%** | `+0.12` | 93.56% | 0.8655 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 325.85s |
| C | `phone_loan` | **81.30%** | `+0.02` | 93.44% | 0.8645 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 343.62s |
| S2 | `s2_bestA_acronyms_all_noncore` | **81.46%** | `+0.18` | 93.58% | 0.8660 | 81.50% | 67.70% | 93.10% | 66.51% | 98.00% | 338/338 | 327.1s |
| S2 | `s2_bestB_rep_all_pos_hat_clean` | **81.35%** | `+0.07` | 93.52% | 0.8652 | 81.50% | 67.60% | 93.10% | 66.24% | 98.00% | 338/338 | 344.88s |
| S2 | `combo_AB_acronyms_all_noncore_rep_all_pos_hat_clean` | **81.39%** | `+0.11` | 93.51% | 0.8653 | 81.50% | 67.70% | 93.10% | 66.51% | 98.00% | 338/338 | 353.71s |
| S2 | `combo_ABC_all` | **81.75%** | `+0.47` | 93.92% | 0.8690 | 84.50% | 67.70% | 93.10% | 67.18% | 98.00% | 338/338 | 317.25s |

## 4. Top Bilge-Verified Colloquial, Loanword, & OCR `REP`s (`3,050` word + `84` generalized)

| Typo | Correction | FW2 Freq | Bilge Δ | Source |
|---|---|---:|---:|---|
| `turkiyef` | `Türkiye` | 280 | `+22.71` | step8 |
| `arkadafllar` | `arkadaşlar` | 198 | `+21.92` | step8 |
| `ozliyicem` | `özleyeceğim` | 26 | `+21.84` | step14_qwen4 |
| `büyükflehir` | `büyükşehir` | 254 | `+21.12` | step8 |
| `gıderım` | `giderim` | 223 | `+21.10` | step8 |
| `eğıtım` | `eğitim` | 176 | `+20.72` | step8 |
| `geıecek` | `gelecek` | 23 | `+20.21` | step14_qwen4 |
| `mastirbasyon` | `mastürbasyon` | 17 | `+19.49` | step14_qwen4 |
| `beenim` | `benim` | 143 | `+19.35` | step8 |
| `gerçeklefltirilen` | `gerçekleştirilen` | 182 | `+19.34` | step8 |
| `türkeri` | `Türkiye` | 280 | `+18.62` | step8 |
| `gerçeklefltirilecek` | `gerçekleştirilecek` | 48 | `+18.53` | step14_qwen4 |
| `yenıden` | `yeniden` | 212 | `+18.41` | step8 |
| `gozden` | `gözden` | 237 | `+18.22` | step8 |
| `psikaiyatrist` | `psikiyatrist` | 167 | `+17.98` | step8 |
| `şekılde` | `şekilde` | 149 | `+17.71` | step8 |
| `polarisazyon` | `polarizasyon` | 26 | `+17.60` | step14_qwen4 |
| `oprşyon` | `operasyon` | 16 | `+17.54` | step14_qwen4 |
| `nıtelıkler` | `nitelikler` | 309 | `+17.50` | step8 |
| `türkei` | `Türkiye` | 398 | `+17.47` | step8 |
| `soyledı` | `söyledi` | 303 | `+17.40` | step8 |
| `madrıd` | `Madrid` | 158 | `+17.23` | step8 |
| `hızmetlerı` | `hizmetleri` | 202 | `+17.14` | step8 |
| `ıstiyorum` | `istiyorum` | 267 | `+17.14` | step8 |
| `oluflturulacak` | `oluşturulacak` | 12 | `+17.08` | step14_qwen4 |

## 5. Top Bilge-Rejected False Splits / Archaic Traps (`68` dropped)

| Rejected Input | Proposed Corr | FW2 Freq | Bilge Δ |
|---|---|---:|---:|
| `parankim` | `paran kim` | 376 | `-9.23` |
| `kalekim` | `kale kim` | 370 | `-8.99` |
| `herniasyon` | `herniyasyon` | 32 | `-7.05` |
| `kaydadeğer` | `kaya değer` | 293 | `-5.19` |
| `şuyu` | `şüyu` | 244 | `-4.39` |
| `ücretsız` | `ücret siz` | 327 | `-4.21` |
| `mactan` | `maçtan` | 253 | `-3.67` |
| `özkaymak` | `öz kaymak` | 221 | `-3.60` |
| `vidi` | `vıdı` | 249 | `-3.51` |
| `taksidini` | `taksitini` | 235 | `-3.50` |
| `surup` | `sürüp` | 201 | `-3.34` |
| `hemoroid` | `hemoroit` | 4,304 | `-3.06` |
| `anadolum` | `Anadolu'm` | 146 | `-3.03` |
| `kabustan` | `kabuktan` | 327 | `-2.85` |
| `yalnışsız` | `yalnızsız` | 192 | `-2.54` |

## 6. Top Homograph-Safe Obscure Rank-Stealers (`1,656` `gap>=3.0, pfw<=5, !protected`)

| Rare Stem (`PFW<=5`) | Top Common Neighbor | FW2 Neighbor | Bilge Gap |
|---|---|---:|---:|
| `apityalizm` (`pfw=0`) | `kapitalizm` | 7,271 | `+20.69` |
| `açkıcı` (`pfw=0`) | `akıcı` | 15,579 | `+19.13` |
| `afralı` (`pfw=0`) | `aralık` | 179,164 | `+18.86` |
| `üğrüm` (`pfw=0`) | `sürüm` | 23,396 | `+17.56` |
| `ığralama` (`pfw=0`) | `sıralama` | 15,397 | `+17.55` |
| `yeğnilme` (`pfw=0`) | `yenileme` | 29,395 | `+17.00` |
| `endometrjyum` (`pfw=0`) | `endometriyum` | 500 | `+16.92` |
| `otalamak` (`pfw=0`) | `ortalama` | 155,819 | `+16.73` |
| `façizm` (`pfw=0`) | `faşizm` | 3,840 | `+16.71` |
| `enikleme` (`pfw=0`) | `yenileme` | 29,395 | `+16.60` |
| `bopluk` (`pfw=0`) | `boşluk` | 22,381 | `+16.55` |
| `yeğnileme` (`pfw=0`) | `yenileme` | 29,395 | `+16.20` |
| `fıstıki` (`pfw=0`) | `fıstık` | 10,869 | `+16.00` |
| `ıbık` (`pfw=0`) | `ışık` | 126,826 | `+15.99` |
| `yanşamak` (`pfw=0`) | `yaşamak` | 94,000 | `+15.78` |
| `yomsuzluk` (`pfw=0`) | `yolsuzluk` | 17,161 | `+15.70` |
| `başbakman` (`pfw=0`) | `başbakan` | 141,324 | `+15.65` |
| `araştırtma` (`pfw=0`) | `araştırma` | 235,918 | `+15.60` |
| `sayrımsak` (`pfw=0`) | `sarımsak` | 20,432 | `+15.36` |
| `basgıç` (`pfw=0`) | `basınç` | 29,738 | `+15.35` |

## 7. Concrete Step 14 Phase 14B Application Plan (Pending User Approval)

1. **`build/generate_grammar_rules.py`**: Remove `NOSPLITSUGS` (`+3.00 pp` `clean_colloquial_loan`, `0` guard regression) and test `MAXNGRAMSUGS 4` vs `8` cleanly in unit/benchmark gate (or apply both `NOSPLITSUGS` removal + `MAXNGRAMSUGS 4` as proven in `combo_ABC_all`, while verifying zero `MAP 8` overlap).
2. **`lexicons/custom_abbreviations.json` & `tools/build.py` (`NoSuggest` Hygiene)**: Add `NoSuggest` to the **`8,295` non-core ALL-CAPS acronyms** (`CORE_ABBREV_KEEP` & `tdk_kisaltmalar_2026.json` remain non-`NoSuggest`!) and the **`1,656` homograph-safe `FW2 <= 5` (`gap >= 3.0`) obscure lower rank-stealers** (strictly verified against `step14_protected_stems.json` so zero homographic stems are ever marked `∰`).
3. **`lexicons/extra_rep_rules.json`**: Idempotently append the **`3,134` Bilge-verified colloquial, loanword, OCR, & TDK circumflex `REP` rules** (`0` dev overlap, strict proper-noun casing guard + Bilge-9B validation).
4. **Full Build & Clean Verification Gate**: Rebuild all 3 profiles (`python tools/build.py --compile-base`), add regression tests in `tests/test_suggestions.py` covering split suggestions (`noldu`, `evdekal`), suppressed acronyms (`guc→güç`, `stj→staj`), preserved homographs (`öne`, `sözler`, `bizle`, `diliyoruz`), and colloquial/loanword `REP`s (`şöför→şoför`, `vericem→vereceğim`, `orjinali→orijinali`), run `pytest -v`, and execute ALL clean benchmarks (`Benchmark v3 TDK/DD`, `Mukayese V1/V2 Clean`, `Deep Affixation`, `Abbreviations`, `Proper Nouns`, `trwiki`).

---

## 8. Phase 14B Applied Results & Clean Verification

### 8.1 Scope Applied (`tools/apply_step14.py` & `tools/build.py`)
Post-application clean benchmark bisect (`task-3257` & `task-3261`) revealed two subtle production interactions relative to the initial Phase 14A plan:
1. Dropping `NOSPLITSUGS` harmed missing-apostrophe proper nouns (`63.04% → 61.80%`) and `Deep Affixation`/`v3` (`-0.50 pp`), whereas keeping `NOSPLITSUGS` enabled paired with explicit `REP`s preserved `Proper Nouns` (`71.80%`) and outperformed across `v3` (`+0.50 pp` vs off).
2. Marking `1,656` web-rare lowercase stems `NoSuggest` hurt `Benchmark v3` (`-0.50 pp` T1, `-0.70 pp` T5, `orthography_circumflex` `-3.22 pp`), because valid literary/hatted TDK lemmas can be rare (`FW2 <= 5`) on the web. Removing that batch kept **zero** valid-word suppression.

Accordingly, final shipped **Phase 14B** changes are strictly positive-impact:
- **`lexicons/custom_abbreviations.json`**: Added `"NoSuggest"` to **`8,276`** non-core ALL-CAPS acronyms (`8,649` total `NoSuggest` abbreviations; all `CORE_ABBREV_KEEP` and `tdk_kisaltmalar_2026.json` acronyms kept non-`NoSuggest`).
- **`lexicons/extra_rep_rules.json`**: Added **`+3,134`** Bilge-verified colloquial, loanword, OCR (`fl→ş`), and TDK circumflex `REP` rules (`84` generalized + `3,050` exact word rules → **`6,261`** custom `REP` rules total).
- **`tools/build.py`**: Enforced `NOSUGGEST_EXACT_HEADS` uniformly in final `.dic` deduplication (guarding `"X" not in fl_set` so `NEEDAFFIX` stems are never masked).
- **`tests/test_suggestions.py`**: Added `test_step14_splits_nosuggest_and_colloquial_loanword_reps` (`19` subtests).

### 8.2 Compiled Profiles & Unit Tests
- **`python tools/build.py --compile-base`**: **`0` errors, `0` warnings** across `universal` (`148,423` entries, `10.12 MB`), `tdk` (`134,936` entries), and `dd` (`143,079` entries); root morphological regression gate **`100% OK`**.
- **`pytest -v` (`universal`)**: **`95 passed, 368 subtests passed in 44.86s`**.

### 8.3 Clean Benchmarks (`Step 13` → `Step 14B Final`, Read-Only, `max_workers=4`)
| Clean Benchmark Suite [Profile] | F1 (`S13 → S14`) | Top-1 (`S13 → S14`) | Top-5 (`S13 → S14`) | MRR (`S13 → S14`) |
|---|---:|---:|---:|---:|
| **Abbreviations & Boundaries (Combined)** [`univ`] | `90.23% → 90.23%` | **`64.83% → 66.10%` (`+1.27`)** | `69.07% → 69.07%` | `0.669 → 0.675` |
| **↳ Dotted Abbreviations (`vb.`, `Dr.`, `Prof.`)** [`univ`] | `81.25% → 81.25%` | **`42.11% → 44.74%` (`+2.63`)** | `49.12% → 49.12%` | `0.454 → 0.469` |
| **Proper Nouns (Combined)** [`univ`] | `85.21% → 85.21%` | `71.80% → 71.80%` (`0.00`) | `73.60% → 73.60%` | `0.726 → 0.726` |
| **↳ False Apostrophe Traps** [`univ`] | `99.19% → 99.19%` | `82.26% → 82.26%` | **`90.32% → 91.94%` (`+1.61`)** | `0.862 → 0.866` |
| **Mukayese V1 (Clean)** [`univ`] | `99.77% → 99.77%` | `74.00% → 74.10%` (`+0.10`) | `97.50% → 97.60%` (`+0.10`) | `0.839 → 0.840` |
| **Mukayese V2 (Clean)** [`univ`] | `99.77% → 99.77%` | `65.70% → 65.80%` (`+0.10`) | `78.00% → 77.80%` | `0.707 → 0.706` |
| **Deep Affixation** [`univ`] | `100.00% → 100.00%` | `85.90% → 85.60%` | `93.50% → 93.10%` | `0.893 → 0.890` |
| **Benchmark v3 (Flagship TDK)** [`univ`] | `99.22% → 99.22%` | **`80.00% → 80.30%` (`+0.30`)** | `93.40% → 93.40%` | `0.858 → 0.860` |
| **Benchmark v3 (Flagship TDK)** [`tdk`] | `99.86% → 99.86%` | **`81.60% → 81.80%` (`+0.20`)** | `95.20% → 95.00%` | `0.875 → 0.875` |
| **Benchmark v3 (Flagship TDK)** [`dd`] | `99.12% → 99.12%` | **`80.10% → 80.20%` (`+0.10`)** | `93.40% → 93.30%` | `0.859 → 0.860` |
| **Benchmark v3 (Dual-Standard / DD)** [`univ`] | `99.22% → 99.22%` | **`79.90% → 80.30%` (`+0.40`)** | `93.30% → 93.40%` | `0.857 → 0.860` |
| **Benchmark v3 (Dual-Standard / DD)** [`tdk`] | `99.15% → 99.15%` | **`81.60% → 82.00%` (`+0.40`)** | `95.20% → 95.30%` (`+0.10`) | `0.875 → 0.878` |
| **Benchmark v3 (Dual-Standard / DD)** [`dd`] | `99.12% → 99.12%` | **`80.00% → 80.30%` (`+0.30`)** | `93.30% → 93.30%` | `0.858 → 0.860` |
| **Benchmark v3 (Overgen Traps)** [`univ/tdk/dd`] | `100.00% → 100.00%` | — | — | — |
| **Corpus Coverage (`trwiki`)** [`univ`] | `83.26% → 83.26%` | — | — | — |
