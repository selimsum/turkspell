# Step 13 (Phase 13A) Audit Report: `CompoundP3sg` (`-(s)I` Possessive Compound) & Affix Hardening

## 1. Modal Run Summary (Zero Benchmark Leakage)
- **Bilge-9B-base (`BILGEM-AI/Bilge-9B-base`, Modal L4, pure `bfloat16` log-prob scoring):** `36,104` sentences across `5,832` stems in `181.8s` (~`\$0.0375`)
- **Qwen4-35B (`Qwen/Qwen4-35B-A3B-FP8`, Modal H100, vLLM offline batch):** `5,831/5,832` stems adjudicated in `257.2s` (gen `48.3s`, ~`\$0.2521`)
- **Combined Phase 13A GPU Cost:** **~`\$0.2896`**
- **Zero-leakage input sources:** Exclusively `tr.dic`, `lexicons/*.json`, and `raw_data/fineweb2_full_vocab_freq.json.gz` (never `turkspell-benchmarks` or `trwiki`).

## 2. Key Linguistic & Structural Findings

1. **Missing `CompoundP3sg` Stems Discovered:** **`609`** verified Turkish `-(s)I` possessive compounds currently mis-tagged as plain vowel stems (`B3/B4/F3/F4`) — `153` in TDK profile + `456` DD/Universal-only (e.g., `adaçayı`, `adasoğanı`, `adatavşanı`, `ağustosböceği`, `akdenizkansızlığı`, `anadili`, `başsağlığı`, `belsoğukluğu`, `baldırkemiği`, `kedinanesi`, `milletvekilliği`, `yılankemiği`). Currently Hunspell rejects `adaçayları` and accepts bogus `*adaçayılar`, `*adaçayıda`, `*adaçayısı`.
2. **False `CompoundP3sg` Stems in Existing `C1..C4` (`1,370` audited):** **`52`** non-compound/simulative/nisba/regular entries wrongly carry `C1..C4` (e.g., `tamsayı`, `ataerki`, `eylemsi`, `heykelsi`, `demirsi`, `ayrıksı`, `buğdaysı`, `kamışsı`, `horozsu`, `istihbari`, `hesabi`, `kitabi`, `mıknatısi`, `demirhindi`, `parazitemi`, `malakâri`, `amiralbattı`, `üstderi`, `oymabaskı`, `özdeşbaskı`), plus **`5` corrupted non-vowel-ending stems** (`büyükşehir`, `ortaparmak`, `kübit` [`A4/C4` rejects `kübiti`!], `nötrino` [`A2/C2` rejects `nötrinoyu`!], `şöylemesine`).
3. **`COMPOUND_P3SG_FLAGS` Overgeneration on Strict `CompoundP3sg` Stems:** In `tools/build.py`, `COMPOUND_P3SG_FLAGS` & `noun_chain('C1..C4')` attach `L1/L2` (`-da/-de`), `R1/R2` (`-dan/-den`), `PB/PF` (`-lar/-ler`), `PS/PT/PU/PV` (`-sı/-si/-su/-sü`), and `Q1/Q2` (`-ca/-ce`) directly onto `CompoundP3sg` stems — causing Hunspell to accept ungrammatical `*buzdolabılar`, `*buzdolabıda`, `*buzdolabısı`, `*gökcismileri`, `*gökcismide`, `*gökcismisi`, `*zeytinyağılar`, `*zeytinyağıda`, `*zeytinyağısı`! Dropping those non-compound inflection flags while keeping `C1..C4` + `P1..P8` + `PM..PZ` (valid `buzdolabım`/`soyadım`/`havalimanımız`) + `CL/cl` (`buzdolabıdır`) + derivational flags (`LI/LK/SZ/CI/CK/SL/DE/DL/DT`) eliminates millions of overgenerated forms cleanly (`elebaşı`, `yeraltı`, `yılbaşı`, `denizaltı`, `işbaşı`, `ustabaşı`, `çeribaşı` preserved as `dual`).
4. **Intrinsic `d/ğ` Preservation vs Devoicing (`C1`) Leaks:** In `build/generate_grammar_rules.py:310–345`, `C1` had `('d', 't')` and `('ğ', 'k')` active on ALL `dı`/`ğı` stems while adding `keep` rules for `("adı", "[ybd]ağı")` on top — leaking `*soyatları`, `*zeytinyakları`, `*buzdakları`, AND wrongly matching `*kanadları` (`kuşkanadı` `d_dev=+5.82`, `kazkanadı` `d_dev=+3.56`, `kartalkanadı` `d_dev=+11.65`) and allowing `*tavşanayağları`, `*balkabağları`. Bilge-9B (`38` `keep_dg` confirmations, e.g., `soybağı` `-8.58`, `belbağı` `-6.93`, `gözdağı` `-6.64`, `buzdağı` `-13.34`, `soyadı` `-9.18`, `yeradı` `-1.07`) shows exact phonetic separation: keep `d` ONLY on `[oöeyr]adı`? (`soyadı`, `yeradı`, `göbekadı`), keep `ğ` ONLY on oil/bond/mountain (`[^ak]yağı` + `mayağı`, `[^ktm]bağı` except `danabağı`, `[^ou]dağı`), and devoice `-kanadı`, `-kâğıdı`, `-ayağı`, `-kabağı`, `-tabağı`, `-zambağı`, `-dudağı`, `-odağı`, `-budağı` exclusively without emitting the wrong twin.

## 3. Sample Top Verified Additions (`CompoundP3sg` Missing -> Add `C1..C4`)

| Stem | TDK? | Bilge Mean Δ | Bilge Pl Δ | Bilge Loc Δ | Correct Plural | FW2 C-freq |
|---|---|---:|---:|---:|---|---:|
| `yılankemiği` | TDK | `+12.82` | `+13.19` | `+11.58` | `yılankemikleri` | `0` |
| `baldırkemiği` | DD/Univ | `+12.78` | `+14.86` | `+9.59` | `baldırkemikleri` | `0` |
| `kedinanesi` | DD/Univ | `+12.38` | `+12.29` | `+5.45` | `kedinaneleri` | `0` |
| `ışınkimyası` | DD/Univ | `+11.87` | `+11.22` | `+9.41` | `ışınkimyaları` | `0` |
| `sirkesineği` | DD/Univ | `+11.57` | `+12.79` | `+10.20` | `sirkesinekleri` | `0` |
| `dağgelinciği` | DD/Univ | `+11.43` | `+10.90` | `+9.35` | `dağgelincikleri` | `8` |
| `günçiçeği` | DD/Univ | `+11.28` | `+14.19` | `+8.08` | `günçiçekleri` | `0` |
| `tarlasincabı` | DD/Univ | `+11.20` | `+9.57` | `+11.85` | `tarlasincapları` | `0` |
| `koçyumurtası` | DD/Univ | `+11.20` | `+10.98` | `+9.03` | `koçyumurtaları` | `0` |
| `kandilçiçeği` | DD/Univ | `+11.18` | `+17.19` | `+5.96` | `kandilçiçekleri` | `0` |
| `göğüskemiği` | DD/Univ | `+11.15` | `+11.86` | `+9.08` | `göğüskemikleri` | `0` |
| `kadındüğmesi` | TDK | `+10.88` | `+12.19` | `+6.72` | `kadındüğmeleri` | `0` |
| `sığırtenyası` | DD/Univ | `+10.82` | `+9.23` | `+10.13` | `sığırtenyaları` | `0` |
| `limonçiçeği` | DD/Univ | `+10.78` | `+16.02` | `+5.89` | `limonçiçekleri` | `0` |
| `ağustosböceği` | DD/Univ | `+10.66` | `+10.14` | `+11.98` | `ağustosböcekleri` | `23` |
| `doğabilgisi` | DD/Univ | `+10.63` | `+9.46` | `+9.35` | `doğabilgileri` | `0` |
| `yerçekirdeği` | DD/Univ | `+10.60` | `+14.53` | `+6.77` | `yerçekirdekleri` | `0` |
| `sözdağarcığı` | DD/Univ | `+10.56` | `+10.39` | `+9.51` | `sözdağarcıkları` | `0` |
| `gözlükçiçeği` | DD/Univ | `+10.48` | `+14.32` | `+7.69` | `gözlükçiçekleri` | `0` |
| `kalburkemiği` | DD/Univ | `+10.47` | `+11.77` | `+6.47` | `kalburkemikleri` | `0` |
| `sakızleblebisi` | DD/Univ | `+10.45` | `+9.70` | `+7.82` | `sakızleblebileri` | `0` |
| `suböceği` | DD/Univ | `+10.42` | `+8.94` | `+12.03` | `suböcekleri` | `0` |
| `katrançamı` | DD/Univ | `+10.39` | `+20.25` | `+5.43` | `katrançamları` | `0` |
| `uçbeyliği` | DD/Univ | `+10.38` | `+9.13` | `+6.68` | `uçbeylikleri` | `0` |
| `leşkargası` | DD/Univ | `+10.32` | `+9.57` | `+10.59` | `leşkargaları` | `0` |
| `telgrafçiçeği` | DD/Univ | `+10.24` | `+12.73` | `+7.21` | `telgrafçiçekleri` | `0` |
| `mayısböceği` | DD/Univ | `+10.21` | `+11.29` | `+11.17` | `mayısböcekleri` | `0` |
| `sağlıkbilgisi` | DD/Univ | `+10.17` | `+14.03` | `+8.22` | `sağlıkbilgileri` | `0` |
| `şeytanörümceği` | DD/Univ | `+10.11` | `+13.99` | `+7.65` | `şeytanörümcekleri` | `0` |
| `balkelebeği` | DD/Univ | `+10.03` | `+13.01` | `+6.43` | `balkelebekleri` | `0` |
| `suörümceği` | DD/Univ | `+10.02` | `+12.78` | `+10.06` | `suörümcekleri` | `0` |
| `özyaşamöyküsü` | DD/Univ | `+10.01` | `+12.23` | `+6.04` | `özyaşamöyküleri` | `18` |
| `kuyrukçiçeği` | DD/Univ | `+9.96` | `+12.90` | `+8.28` | `kuyrukçiçekleri` | `0` |
| `elbilgisayarı` | DD/Univ | `+9.95` | `+12.60` | `+7.68` | `elbilgisayarları` | `0` |
| `mercimekkemiği` | DD/Univ | `+9.91` | `+11.17` | `+7.17` | `mercimekkemikleri` | `0` |

## 4. Sample False `CompoundP3sg` Entries to Remove

| Stem | Current | Audit Reason | Bilge Mean Δ | FW2 C vs B |
|---|---|---|---:|---|
| `tamsayı` | `C1` | `regular_non_compound` | `-6.12` | `0` vs `91` |
| `demirhindi` | `C3` | `bilge_strong_negative_false_c` | `-4.50` | `0` vs `0` |
| `özdeşbaskı` | `C1` | `bilge_strong_negative_false_c` | `-4.35` | `0` vs `0` |
| `üstderi` | `C3` | `bilge_strong_negative_false_c` | `-4.21` | `0` vs `0` |
| `parazitemi` | `C3` | `regular_non_compound` | `-3.89` | `0` vs `0` |
| `mıknatısi` | `C3` | `bilge_strong_negative_false_c` | `-3.49` | `0` vs `0` |
| `sümükdoku` | `C2` | `bilge_strong_negative_false_c` | `-2.91` | `0` vs `0` |
| `kızıltilki` | `C3` | `regular_non_compound` | `-2.89` | `0` vs `0` |
| `oymabaskı` | `C1` | `bilge_strong_negative_false_c` | `-2.79` | `0` vs `0` |
| `kıkırdakdoku` | `C2` | `bilge_strong_negative_false_c` | `-2.65` | `0` vs `0` |
| `malakâri` | `C3` | `regular_non_compound` | `-2.52` | `0` vs `0` |
| `ataerki` | `C3` | `regular_non_compound` | `-2.52` | `0` vs `11` |
| `resimyazı` | `C1` | `bilge_strong_negative_false_c` | `-2.29` | `0` vs `0` |
| `hesabi` | `C3` | `regular_non_compound` | `-2.27` | `204` vs `0` |
| `amiralbattı` | `C1` | `bilge_strong_negative_false_c` | `-2.23` | `0` vs `0` |
| `patlıcani` | `C3` | `corrupted_or_inflected_surface` | `-0.89` | `0` vs `0` |
| `demirsi` | `C3` | `regular_non_compound` | `-0.74` | `763` vs `0` |
| `kamaramsı` | `C1` | `regular_non_compound` | `-0.58` | `0` vs `0` |
| `meyvemsi` | `C3` | `regular_non_compound` | `-0.36` | `0` vs `0` |
| `direngi` | `C3` | `regular_non_compound` | `-0.34` | `0` vs `0` |
| `istihbari` | `C3` | `regular_non_compound` | `-0.31` | `0` vs `0` |
| `çingülü` | `C4` | `regular_non_compound` | `-0.13` | `0` vs `0` |
| `hikâyemsi` | `C3` | `regular_non_compound` | `-0.13` | `0` vs `0` |
| `utanılası` | `C1` | `regular_non_compound` | `-0.09` | `0` vs `0` |
| `harmandalı` | `C1` | `regular_non_compound` | `+0.37` | `0` vs `0` |
| `kalburüstü` | `C4` | `regular_non_compound` | `+0.51` | `0` vs `0` |
| `tablemsi` | `C3` | `regular_non_compound` | `+0.58` | `0` vs `0` |
| `dolabi` | `C3` | `regular_non_compound` | `+0.94` | `0` vs `0` |
| `küçültü` | `C4` | `corrupted_or_inflected_surface` | `+1.18` | `0` vs `0` |
| `anaerki` | `C3` | `regular_non_compound` | `+1.47` | `0` vs `0` |

## 5. Non-Vowel Bug Fixes & Dual-Use Exceptions
- **Non-vowel corrupted stems (`5` common words):**
  - `büyükşehir` (currently `C3`)
  - `kübit` (currently `C4`)
  - `nötrino` (currently `C2`)
  - `ortaparmak` (currently `C1`)
  - `şöylemesine` (currently `C3`)
- **Dual-use compounds keeping both CompoundP3sg and regular noun paradigms:**
  - `elebaşı` (`existing_c`, Bilge `+1.83`, FW2 C=`546` / B=`373`)
  - `yeraltı` (`existing_c`, Bilge `+2.54`, FW2 C=`3516` / B=`0`)
  - `yılbaşı` (`existing_c`, Bilge `+2.77`, FW2 C=`10382` / B=`10`)
  - `denizaltı` (`add_candidate`, Bilge `-1.98`, FW2 C=`303` / B=`1573`)
  - `işbaşı` (`add_candidate`, Bilge `+2.94`, FW2 C=`2155` / B=`0`)
  - `ustabaşı` (`add_candidate`, Bilge `+3.15`, FW2 C=`0` / B=`0`)
  - `çeribaşı` (`add_candidate`, Bilge `+2.63`, FW2 C=`0` / B=`0`)

---

## 6. Phase 13B Implementation & Verification Results

### Changes Applied (`tools/apply_step13.py` & Build Pipeline)
1. **Verified `CompoundP3sg` Additions (`593` stems):** `486` updated in `lexicons/authority_pos_completed.json` + `118` in `lexicons/zemberek_lexicon.json` + `buzullararası` in `tools/build.py` (after filtering out `16` spot-checked non-compounds: `adesi`, `dağlağı`, `dikeği`, `dişeği`, `dumağı`, `düzeği`, `gözdikeği`, `gözebi`, `gözleği`, `günısı`, `iteği`, `sagucu`, `stadı`, `tumağı`, `cıdağı`, `sarıağı`).
2. **False `CompoundP3sg` Removals (`49` stems) & Non-Vowel Fixes (`5` stems):** Removed false `CompoundP3sg` from `49` simulative/nisba/non-compound stems (`39` auth, `12` zem, `1` modern `istihbari`; preserving `tanyeli`, `çingülü`, `kalburüstü`), plus fixed `büyükşehir`, `ortaparmak` (`Noun ['Voicing']` + `non_verb_mak_nouns`), `şöylemesine`, `kübit` (`F1`), and `nötrino` (`B4`). Dual-use overrides preserved in `tools/build.py` for `elebaşı`, `yılbaşı`, `denizaltı`, `ustabaşı`, `çeribaşı` (`yeraltı` kept strict `C1`).
3. **Strict `CompoundP3sg` Overgeneration Hardening:** Tightened `noun_chain("C1".."C4")` (`build/build_common.py`) and `COMPOUND_P3SG_FLAGS` (`tools/build.py`), guarded `build/compile_hunspell.py:952` (`vowel_end and lemma[-1] in 'ıiuü'`), and moved `C1..C4` vowel copulas (`buzdolabıdır`, `buzdolabıydı`) directly into `C1..C4` in `build/generate_grammar_rules.py` without `CL`/`cl` bare `-lar/-ler`, `PB/PF`, `L1/L2`, `R1/R2`, `PS/PT/PU/PV`, or `Q1/Q2`.
4. **Disjoint `C1` Plural Devoicing vs `keep_dg` Rules:** Split `C1` `d→t` / `ğ→k` vs intrinsic `keep_d` (`soyadı`, `yeradı`, `göbekadı`, `özadı`) and `keep_ğ` (`[^a]yağı`, `mayağı`, `[^ou]dağı`, `[^am]bağı`, `nabağı`, `rabağı`) into disjoint conditions in `build/generate_grammar_rules.py`, rejecting `*soyatları`, `*zeytinyakları`, `*buzdakları`, `*kuşkanadları`, `*tavşanayağları`, and `*balkabağları`.

### Build, Tests & Clean Benchmarks (`Step 12 → Step 13`)
- **Profile Build (`python tools/build.py --compile-base`):** `Validation passed (0 warning(s))` (`universal`: `148,423`, `tdk`: `134,936`, `dd`: `143,079`).
- **Tests (`pytest -v` on Universal):** **`94 passed, 349 subtests passed in 49.10s`** (including `test_step13_compound_p3sg_and_hardening`).
- **Clean Benchmarks (`raw_data/step13_benchmark_results.json`, read-only `max_workers=4`):**
  - `Proper Nouns (Combined)` [`univ`]: `P=100.00%`, `R=74.23%`, `T1=71.80%`, **`T5=73.50% → 73.60% (+0.10 pp)`**, `FP=0, FN=385`
  - `Deep Affixation` [`univ`]: `P=100.00%`, `R=100.00%`, `T1=85.90%`, `T5=93.50%`, `MRR=0.893`, `FP=0, FN=0`
  - `Mukayese V1 (Clean)` [`univ`]: `P=99.57%`, `R=99.98%`, `T1=74.00%`, `T5=97.50%`, `FP=19, FN=1`
  - `Mukayese V2 (Clean)` [`univ`]: `P=99.55%`, `R=100.00%`, `T1=65.80% → 65.70% (-0.10 pp)`, `T5=78.00%`, `FP=22, FN=0`
  - `Abbreviations (Combined)` [`univ`]: `P=100.00%`, `R=82.20%`, `T1=64.83%`, `FP=0, FN=42`
  - `Benchmark v3 (Overgen Traps)` [`univ/tdk/dd`]: **`100.00%` (`FP=0, FN=0`)**
  - `Corpus Coverage (trwiki)` [`univ`]: `P=88.14%`, `R=78.88%`, `F1=83.26%`, `unrec=7,838 → 7,839`
  - `Benchmark v3 (Flagship TDK)` [`tdk`]: `P=99.88% → 99.75% (-0.13 pp)`, `R=99.97%`, `T1=82.40% → 81.60% (-0.80 pp)`, `FP=61 → 124`, `FN=14` — **Note:** all `63` new `FP`s (`*belkemiğiler`, `*birbiriler`, `*cumhurbaşkanılar`, `*havalimanılar`, `*zeytinyağılar`, `*tereyağılar`, `*üzeriler`, etc.) and all `8` `correction_drops` (`*kadınevilerde`, `*huzurevilerden`, `*rüzgârgülüde`, `*denizanasılarda`, etc.) are ungrammatical `-lar/-da/-dan` forms synthetically generated in `v3` from Turkspell's legacy buggy `COMPOUND_P3SG_FLAGS`, now properly rejected.

