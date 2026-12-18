# Step 15 Phase 15A — Multi-Word `.dic` Hygiene & N-Gram Suggestion De-Pollution Report

**Status:** Review-only Phase 15A complete (`0` edits made to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/*`, or `tests/`).

---

## 1. Modal CPU Spend & Execution Summary
- **Modal Run:** `tools/modal_step15_multiword_sweep.py` (`4 vCPU`, `2 GB RAM`, `7` configs × `8,645` zero-leakage FineWeb-2 dev pairs + `338` regression pairs, chunk size `60`, `0` timeouts)
- **Step 15A Wall Time / Container Time / Cost:** `405.1s` wall (`2,293.4s` total container time) → **`\$0.1212` USD**
- **Cumulative Modal Spend (Steps 0–15A):** **`\$7.57` / `\$30.00`** (~**`\$22.43`** remaining)

---

## 2. Multi-Word Footprint & Source Audit

### 2.1 Profile Footprint Breakdown
| Profile | Total `.dic` Entries | Multi-Word Entries | % of Entries | Multi-Word Size | Total `.dic` Size | % of Bytes |
|---|---:|---:|---:|---:|---:|---:|
| `universal` | `148,423` | `23,163` | `15.6%` | `1.67 MB` | `8.71 MB` | `19.2%` |
| `tdk` | `134,949` | `20,955` | `15.5%` | `1.55 MB` | `7.82 MB` | `19.8%` |
| `dd` | `143,079` | `23,039` | `16.1%` | `1.67 MB` | `8.29 MB` | `20.1%` |

*(Note: `tr.dic` file sizes differ slightly between local LF/CRLF working tree `8.71 MB` and Linux container upload `8.57 MB`; `0` multi-word entries in `universal` currently carry `NoSuggest` (`∰`).)*

### 2.2 Source Lexicon Breakdown
- `raw_data/tdk_words.txt`: `17,113` / `81,319` (`21.0%`)
- `raw_data/dil_dernegi_words.txt`: `4,951` / `59,504` (`8.3%`)
- `lexicons/custom_names.json`: `900` / `16,484` (`5.5%`) → pruning all custom multi-word entries leaves `94.54%` single-word presence, which triggers `validate_build.py::check_presence` (`MIN_PRESENCE = 95.00%`) unless updated.
- `lexicons/custom_abbreviations.json`: `56` / `10,830` (`0.5%`) → `99.48%` single-word presence.
- `bilim_sanat_lexicon.json` (`4,955`), `modern_turkish_lexicon.json` (`824`), `zemberek_lexicon.json` (`33,749`): `0` multi-word entries.

### 2.3 Compositionality of Universal's `23,163` Multi-Word Entries
Testing all `14,166` unique whitespace-separated tokens extracted from Universal's `23,163` multi-word entries against a single-word-only `tr.dic`:
- **`19,702` (`85.1%`) Fully Compositional:** All component tokens are already valid standalone tokens in single-word `tr.dic` (e.g., `alt etmek`, `aba güreşi`, `A Haber`).
- **`3,461` (`14.9%`) Non-Compositional** (`1,894` unique rejected tokens):
  - **`1,022` Capitalized / Custom Proper Nouns & Abbreviations:** e.g., `ATATÜRK ÜNİ` (`['ATATÜRK']`), `Abu dabi` (`['dabi']`), `American Express`, `Aston Martin`, `Avrupa kayını`, foreign languages/peoples (`Altay türkçesi`, `Ahıska türkleri`).
  - **`2,439` Lowercase Turkish Idioms / Reduplications / Voiced Stems:** `1,230` unique standalone-rejected tokens, mostly softened virtual stem heads (`abidik gubidiğ`, `abuk sabukluğ`, `acı balığ`), multi-word botanical/zoological `-giller` stems (`arısıgiller`, `balığıgiller`), or bound reduplication halves (`abbas yolcu`, `abdüsselam otu`, `maganigi`, `arabi`).

### 2.4 Audit of Multi-Word `REP ... _...` Split Rules Across All 3 Profiles
Running every non-prefix and exact-anchor `REP` split rule (`_` in target) through `hunspell -a` on single-word-only `.dic` files revealed critical `REP` dependencies:
- **`universal` (`1,141` `_` REPs):** `1` non-prefix rule loses Top-1 when multi-word entries are pruned — `omuzomuza → omuz omuza` (fails because `omuza` is rejected standalone; `omuz` drops its second vowel to `omzu`).
- **`dd` (`1,285` `_` REPs):** `1` non-prefix rule loses Top-1 (`omuzomuza → omuz omuza`). Several DD reduplication/phrase REPs (`carcur`, `cırcır`, `dırdır`, `fısfıs`, `itoğluit`, `zamkıarabi`, `ömrübillah`) have a token rejected in isolation yet retained Top-1 in `dd` single-word-only testing.
- **`tdk` (`3,690` `_` REPs):** **`183` non-prefix `REP` split rules lose Top-1** when multi-word entries are pruned! Most are TDK-separated compound splits (e.g., `afrikadomuzu → afrika domuzu`, `antepfıstığı → antep fıstığı`, `antepfıstığıgiller → antep fıstığıgiller`, `arnavutbiberi → arnavut biberi`, `arıkuşugiller → arı kuşugiller`) whose component token is either capitalized in TDK/standalone (`Afrika`, `Antep`, `Arnavut`) or only exists inside a multi-word `-giller` entry (`kuşugiller`, `balığıgiller`, `çiçeğigiller`).

---

## 3. Modal CPU 7-Config Ablation Table (`8,645` Dev Pairs)

| Config | `.dic` Entries | `.dic` MB | `Δ` MB | Top-1 | `Δ` T1 | Top-5 | MRR | `circ_g` | `comp_g` | `abg` | `emp` | `col` | `asc` | `+` / `-` | `reg` | `sug_time` | Speedup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `baseline` | `148,423` | `8.57` | `+0.00` | **81.49%** | `+0.00` | **93.63%** | **0.8664** | 98.00 | 85.60 | 98.00 | 66.51 | 81.50 | 87.00 | `+0 / -0` | `338/338` | `298.1s` | `+0.0%` |
| `nosuggest_all_multi` | `148,423` | `8.62` | `+0.06` | **81.23%** | `-0.26` | 93.33% | 0.8636 | 98.00 | 85.60 | 98.00 | 65.84 | 80.50 | 86.20 | `+1 / -24` | `338/338` | `318.4s` | `-6.8%` |
| `prune_compositional_only` | `128,721` | `7.08` | `-1.49` | **81.26%** | `-0.23` | 93.41% | 0.8640 | 98.00 | 85.60 | 98.00 | 65.84 | 80.50 | 86.50 | `+1 / -21` | `338/338` | `312.2s` | `-4.7%` |
| `prune_all_multi_keep_custom` | `127,672` | `7.05` | `-1.52` | **81.30%** | `-0.19` | 93.40% | 0.8642 | 98.00 | 85.60 | 98.00 | 65.91 | 80.75 | 86.60 | `+4 / -21` | `338/338` | **`282.9s`** | **`+5.1%`** |
| `prune_all_multi` | `125,260` | `6.89` | `-1.68` | **81.12%** | `-0.37` | 93.21% | 0.8624 | 98.00 | 85.60 | 98.00 | 65.91 | 80.75 | 85.40 | `+2 / -34` | `338/338` | `329.1s` | `-10.4%` |
| `nosuggest_all_multi_ngram4` | `148,423` | `8.62` | `+0.06` | **80.88%** | `-0.61` | 92.97% | 0.8600 | 98.00 | 85.60 | 98.00 | 65.84 | 80.50 | 83.40 | `+0 / -53` | `338/338` | `398.0s` | `-33.5%` |
| `prune_all_multi_ngram4` | `125,260` | `6.89` | `-1.68` | **81.19%** | `-0.30` | 93.29% | 0.8631 | 98.00 | 85.60 | 98.00 | 65.91 | 80.75 | 85.80 | `+3 / -29` | `338/338` | `311.4s` | `-4.5%` |

- Note on `nosuggest_all_multi`: `20,925` of `23,163` multi-word entries received `∰`; the remaining `2,238` hold `NEEDAFFIX` (`X`) and were left unmarked.
- `MAXNGRAMSUGS 4` hurt both `nosuggest` (`-0.61 pp`) and `prune` (`-0.30 pp`) overall (`ascii_stripped` fell `-3.60 pp` under `nosuggest_all_multi_ngram4`).

---

## 4. Root Cause Analysis of Modal Regressions & Observed Suggestion Examples

Every single non-baseline configuration regressed slightly (`-0.19` to `-0.37 pp` without `ngram4`) due to two distinct mechanisms:

### 4.1 Deterministic Loss of `14` Un-`REP`'d Joined-Compound Splits (`empirical`: `10`, `clean_colloquial_loan`: `4`)
Because `tr.aff` sets `NOSPLITSUGS` (proven essential in Step 14 for proper nouns and `Deep Affixation`), Hunspell can only emit spaced two-word corrections at edit distance `1` (inserting `' '`) when the target phrase exists in `.dic` without `NoSuggest` — OR when backed by an explicit `REP` rule.

All 14 deterministic regressions across `nosuggest_all_multi`, `prune_compositional_only`, `prune_all_multi_keep_custom`, and `prune_all_multi` are missing-space joined forms without explicit `REP` entries:
- **`[empirical]` (`10`):**
  - `herneyse → her neyse` (new: `['rehneyse', 'herkeyse', 'herzeyse']`)
  - `herhangibir → herhangi bir` (new: `['herhangidir', 'herhangi', 'cihangirane']`)
  - `anamuhalefet → ana muhalefet` (new: `['muhalefet', 'muhabbetname', 'muhannetlik']`)
  - `birsürü → bir sürü` (new: `['bisülfürü', 'bisülfür', 'sürürü']`)
  - `enaz → en az` (new: `['enez', 'ezan', 'naz']`)
  - `kremşanti → krem şanti` (new: `['krizantemi', 'krizantem', 'klemantin']`)
  - `birtane → bir tane` (new: `['birahane', 'bitertanol', 'bitirtmene']`)
  - `dişhekimi → diş hekimi` (new: `['başhekimimi', 'başhekimi', 'hekimimi']`)
  - `sıksık → sık sık` (new: `['şıkşık', 'sıksak', 'sıksın']`)
  - `anaakım → ana akım` (new: `['anaarım', 'anakapım', 'anakartım']`)
- **`[clean_colloquial_loan]` (`4`):**
  - `allahaşkına → allah aşkına` (new: `['Allahlıkına', 'Allahsızlıkına', 'allahtanına']`)
  - `yaşgünü → yaş günü` (new: `['yarımgünü', 'işgününü', 'işgünü']`)
  - `özbakım → öz bakım` (new: `['bakımım', 'gözakım', 'bakımsız']`)
  - `busefer → bu sefer` (new: `['buseler', 'seferber', 'sefer']`)

### 4.2 Hunspell C++ `TIMELIMIT` / N-Gram Scan Sensitivity on `ascii_stripped` / `diacritic`
Under `prune_all_multi`, single-word multi-diacritic typos (`calismasi → çalışması`, `kisitlanmasi → kısıtlanması`, `kotulugunu → kötülüğünü`, `gecirdigimi → geçirdiğimi`, `değiştirpldiğini → değiştirildiğini`) shifted between `+4` wins (like `ekkür → teşekkür`, `yogunlasmasi → yoğunlaşması`, `sisirildi → şişirildi`) and `-18` losses.
- Local reproduction confirmed **Hunspell `TIMELIMIT` non-determinism** inside `ngsuggest`: querying `ogunlerinizi` alone on unmodified `dist/turkspell-universal/tr` failed (`['Oem\'lerinlerinizi', ...]`), whereas querying `calismasi\nkisitlanmasi\nogunlerinizi\n` in one `hunspell -a` process passed `ogunlerinizi → öğünlerinizi` at rank 1, and in `temp/pruned.dic` (`23,163` fewer roots to scan), all three (`calismasi`, `kisitlanmasi`, `ogunlerinizi`) succeeded even in short 6-word batches while `temp/base.dic` failed all three.

### 4.3 Concrete De-Pollution Wins
- `ekkür`: `['tezekkür', 'teşekkür', 'tefekkür']` → **`['teşekkür', 'tefekkür', 'tezekkür']`** (`prune_all_multi_keep_custom`, `prune_all_multi`)
- `ekkürler`: `['tefekkürler', 'tezekkürler', 'teşekkürler']` → **`['teşekkürler', 'tezekkürler', 'tefekkürler']`** (`prune_all_multi_keep_custom`, `prune_all_multi`)
- `yogunlasmasi`: `['yosunlanma', 'yosunlaşma', 'yoksunlaşma']` → **`['yoğunlaşması']`** (`prune_all_multi_keep_custom`)
- `sisirildi`: `['sildirildi', 'sindirildi', 'sislendirildi']` → **`['şişirildi']`** (`nosuggest_all_multi`, `prune_compositional_only`, `prune_all_multi_keep_custom`)

---

## 5. Local Temp-Dir Verification (`pytest`, Equivalence & Latency)

All checks ran cleanly on temporary copies without touching any tracked workspace files:
- **`pytest` on `prune_all_multi` / `nosuggest_all_multi`:**
  - Universal (`prune_all_multi`): **`96 passed, 368 subtests passed in 32.54s`**
  - Universal (`nosuggest_all_multi`): **`96 passed, 368 subtests passed in 37.41s`**
  - TDK (`prune_all_multi`, `test_morphology` + `test_overgeneration` + `test_golden_verbs`): **`70 passed, 5 skipped in 18.90s`**
  - DD (`prune_all_multi`, `test_morphology` + `test_overgeneration` + `test_golden_verbs`): **`75 passed in 21.07s`**
- **Single-Token Equivalence (`36,759` unique single tokens via `hunspell -l`):**
  - `diff(baseline, prune_all_multi)`: **`[]` (`0` differences)**
  - `diff(baseline, nosuggest_all_multi)`: **`[]` (`0` differences)**
- **Local Latency (`hunspell 1.7.0`, Windows):**
  - Cold-start median (10 runs of 1-word `-l`): `base = 296.9 ms`, `ns = 298.6 ms`, **`pruned = 268.2 ms (-9.7%)`**
  - 1,000-typo suggestion throughput (`-a`): `base = 23.10s (43.3 w/s)`, `ns = 21.44s (46.6 w/s)`, **`pruned = 18.89s (52.9 w/s, +22.2% throughput / 18.2% faster)`**

---

## 6. Recommendation & Phase 15B Options

Purely pruning or `NoSuggest`-ing multi-word `.dic` entries cuts `.dic` size by **`17.5%–19.6%`** (`-1.52` to `-1.68 MB`) and speeds up cold-start/suggestions (`-9.7%` cold-start, `+22.2%` local throughput), **zero** tests fail, and single-token spellchecking is `100%` unchanged—**however**, doing it blindly without compensatory split `REP`s drops `14` real joined-compound corrections (`herneyse → her neyse`, `anamuhalefet → ana muhalefet`, `busefer → bu sefer`, etc.) and breaks `183` TDK compound split `REP` targets plus `omuzomuza → omuz omuza`.

### Option A (Recommended): **Prune Non-Custom Compositional Multi-Word + Add Compensating Split `REP`s (~`\$0.25` verify first or direct Phase 15B)**
1. In `tools/build.py::build_sanitized_dic`, drop space-containing entries **except** custom entries (`custom_names.json` / `custom_abbreviations.json`, so `validate_build.py::check_presence` keeps `100%` without loosening the 95% gate) AND any phrase referenced by an active `REP ... _...` rule whose component tokens fail standalone (preserving `omuz omuza` and all `183` TDK split `REP`s!), and mark those kept multi-word entries `NoSuggest` (`∰`).
2. Add explicit `REP` split rules in `lexicons/extra_rep_rules.json` for high-frequency TDK/DD spaced compounds (`herneyse`, `herhangibir`, `anamuhalefet`, `birsürü`, `enaz`, `kremşanti`, `birtane`, `dişhekimi`, `sıksık`, `anaakım`, `allahaşkına`, `yaşgünü`, `özbakım`, `busefer`, + any similar FineWeb-2 joined compounds mined from `tdk_words.txt`/`dil_dernegi_words.txt`!).
   - Expected result: **~`-1.50 MB` `.dic` reduction (`~7.05 MB`)**, **positive** Top-1/Top-5 delta on `step14_dev_suite` (recovering all `14` misses while keeping `prune_all_multi_keep_custom`'s `+5.1%` Modal / `+22%` local speedup), and **zero** TDK `REP` or `validate_build` regressions.

### Option B: **Full `prune_all_multi` + `validate_build.py` Multi-Word Exception + Compensating `REP`s**
- Drops all `23,163` multi-word entries except those explicitly required by broken `REP` targets (or fixes `REP omuzomuza → omuz_omuza` + 183 TDK casing rules), saving the full **`1.68 MB` (`-19.3%`)** `.dic` footprint. Requires updating `validate_build.py::check_presence` to filter single-word lemmas when auditing `custom_names.json` (`900` multi-word).

### Option C: **Skip Step 15 Application & Move Directly to Step 16 (Suffix-Chain / Participle Paradigm Audit)**
- Leave multi-word entries untouched if preserving zero-`REP` edit-distance-1 matches (`herneyse`, `anamuhalefet`) outweighs `-1.5 MB` size reduction, and move directly to **Step 16** (suffix-chain & participle paradigm audit) or **Step 18** (`TRY`/`KEY` + colloquial verb contraction `REP`s).


---

## 7. Phase 15B Applied Results & Clean Verification (Option A)

### 7.1 Pre-Apply Guarded Mining & Verification (`tools/prepare_step15_option_a_reps.py`, `tools/modal_step15b_verify.py`)
- **Mined Split `REP`s (`raw_data/step15_option_a_reps.json`):** From `21,003` authority 2-word phrases crossed against FineWeb-2 (`vocab_ge5 >= 20`, `cap_ge5`), **`333`** guarded joined-compound split `REP` rules (`REP ^w1w2$ w1_w2`) passed all 4 guards (including `14/14` Step 15A regressions while filtering `akyazılı → Akyazılı`, `taki → takı`, and 23 non-standalone proper/loanword splits like `yarabbi`, `kickboks`, `redbull`).
- **Modal CPU Pre-Apply Check (`raw_data/step15b_modal_verify_results.json`, `$0.0542` USD; cumulative Modal spend `$7.62` / `$30.00`):**
  - `baseline` (`148,423` ent, `8.57 MB`): `T1=81.41%`, `T5=93.55%`, `MRR=0.8655`, `emp=66.51%`, `col=81.50%`, `reg=338/338`, `sug=322.2s`.
  - `option_a_no_reps` (`127,731` ent, `7.05 MB`): `T1=81.20% (-0.21)`, `emp=65.91%`, `col=80.75%`, `reg=338/338`, `sug=298.6s (+7.3%)`.
  - `option_a_with_reps` (`127,865` ent, `7.07 MB`, `+333 REPs`): **`emp=66.51%`, `col=81.50%`**, `circ/comp/abg` unchanged (`98.00 / 85.60 / 98.00`), `reg=338/338`, though Modal container `sug=386.0s` saw `25` synthetic `TIMELIMIT`-sensitive `ascii_stripped`/`q_keyboard`/`diacritic` drops (`81.12%`).
- **Dedicated-CPU `ascii_stripped` (`1,000` pairs) Confirmation:** On local dedicated CPU (`hunspell 1.7.0`), `opt_a_333` **outperformed** `baseline`: `86.50% vs. 85.90%` Top-1 (`+0.60 pp`), `91.60% vs. 91.10%` Top-5 (`+0.50 pp`), `64.10s vs. 67.70s` (`-5.3%` faster), confirming the Modal dip was container `TIMELIMIT` jitter.

### 7.2 Applied Code & Lexicon Changes
- **`tools/apply_step15.py` → `lexicons/extra_rep_rules.json`:** Idempotently added **`333`** split `REP` rules (`6,261 → 6,594` custom `REP` rules total).
- **`tools/build.py`:** Updated `build_sanitized_dic(..., aff_content=None, prune_multiword=False)` and `compile_v06(...)` so profile builds keep `custom_names`/`custom_abbreviations` multi-word entries with `NoSuggest` (`∰`), preserve multi-word `REP ... _...` backing targets whose tokens fail standalone without `∰`, and prune all other multi-word entries.
- **`tests/test_suggestions.py`:** Added `test_step15_multiword_pruning_and_joined_compound_splits` (`20` pairs covering all 14 joined splits, `omuzomuza`, `dahada`, `arkaplan`, `evsahibi`, `enaz`, and non-hijack guards `akyazılı → Akyazılı`, `taki → takı`).

### 7.3 Deterministic Build, Validation & All-Profile `pytest` Results
- **Determinism (`PYTHONHASHSEED=1` vs. `PYTHONHASHSEED=999`):** `python tools/build.py --compile-base --skip-tests` produced **100% identical SHA-256 hashes** across all 8 files (`tr.dic`, `tr.aff`, `dist/turkspell-{universal,tdk,dd}/tr.{dic,aff}`).
- **`validate_build.py --no-tests` (`0 errors, 0 warning(s)`):**

| Profile | Entries (`S14 → S15B`) | Pruned | Kept Multi (`Custom [∰]` + `REP-backing`) | `.dic` Size | `.aff` Size | Total Footprint |
|---|---|---:|---|---:|---:|---:|
| `universal` | `148,423 → 127,865` | `20,558` | `2,407` + `198` | `7.19 MB` (`-1.52`) | `1.42 MB` | **`8.61 MB` (`-1.50 MB`)** |
| `tdk` | `134,949 → 117,706` | `17,243` | `2,063` + `1,649` | `6.53 MB` (`-1.29`) | `1.50 MB` | **`8.02 MB` (`-1.29 MB`)** |
| `dd` | `143,079 → 122,701` | `20,378` | `2,403` + `258` | `6.78 MB` (`-1.51`) | `1.43 MB` | **`8.21 MB` (`-1.49 MB`)** |

- **Full `pytest` Suite:**
  - Universal (`pytest -v`): **`97 passed, 388 subtests passed in 45.84s`**
  - TDK (`test_morphology`, `test_overgeneration`, `test_golden_verbs`): **`70 passed, 5 skipped in 28.52s`**
  - DD (`test_morphology`, `test_overgeneration`, `test_golden_verbs`): **`75 passed in 29.40s`**
- **`_` `REP` Spot-Checks:** All Top-1 passed on Universal (`3/3`), DD (`2/2`), and TDK (`6/6`, including `omuzomuza → omuz omuza`, `afrikadomuzu → afrika domuzu`, `antepfıstığı → antep fıstığı`, `antepfıstığıgiller → antep fıstığıgiller`, `arnavutbiberi → arnavut biberi`, `arıkuşugiller → arı kuşugiller`).

### 7.4 Clean Benchmarks (`Step 14 → Step 15B`, `raw_data/step15_benchmark_results.json`)

| Clean Benchmark Suite [Profile] | F1 (`S14 → S15B`) | Top-1 (`S14 → S15B`) | Top-5 (`S14 → S15B`) | MRR (`S14 → S15B`) | `t_suggestion` (`S14 → S15B`) |
|---|---:|---:|---:|---:|---:|
| **Abbreviations & Boundaries (Combined)** [`univ`] | `90.23% → 90.23%` | **`66.10% → 66.53%` (`+0.42`)** | **`69.07% → 69.49%` (`+0.42`)** | `0.675 → 0.680` | `3.15s → 3.42s` |
| **↳ Acronym Punctuation (`TBMM` vs `T.B.M.M.`)** [`univ`] | `97.52% → 97.52%` | **`80.65% → 82.26%` (`+1.61`)** | **`80.65% → 82.26%` (`+1.61`)** | `0.806 → 0.823` | `1.10s → 1.34s` |
| **Proper Nouns (Combined)** [`univ`] | `85.21% → 85.21%` | `71.80% → 71.80%` | `73.60% → 73.50%` | `0.726 → 0.726` | `15.32s → 16.27s` |
| **Mukayese V1 (Clean)** [`univ`] | `99.77% → 99.78%` | `74.10% → 74.10%` | `97.60% → 97.60%` | `0.840 → 0.840` | **`48.17s → 37.41s` (`-22.3%`)** |
| **Mukayese V2 (Clean)** [`univ`] | `99.77% → 99.77%` | `65.80% → 65.60%` | **`77.80% → 78.20%` (`+0.40`)** | `0.706 → 0.707` | **`49.46s → 32.77s` (`-33.7%`)** |
| **Deep Affixation** [`univ`] | `100.00% → 100.00%` | `85.60% → 85.50%` | `93.10% → 93.10%` | `0.890 → 0.889` | **`41.56s → 37.88s` (`-8.9%`)** |
| **Benchmark v3 (Flagship TDK)** [`univ`] | `99.22% → 99.22%` | `80.30% → 80.30%` | `93.40% → 93.40%` | `0.860 → 0.860` | **`42.39s → 32.79s` (`-22.6%`)** |
| **Benchmark v3 (Flagship TDK)** [`tdk`] | `99.86% → 99.86%` | **`81.80% → 81.90%` (`+0.10`)** | **`95.00% → 95.20%` (`+0.20`)** | **`0.875 → 0.877`** | **`39.88s → 29.34s` (`-26.4%`)** |
| **Benchmark v3 (Flagship TDK)** [`dd`] | `99.12% → 99.12%` | **`80.20% → 80.30%` (`+0.10`)** | **`93.30% → 93.40%` (`+0.10`)** | `0.860 → 0.860` | **`37.84s → 28.50s` (`-24.7%`)** |
| **Benchmark v3 (Dual-Standard / DD)** [`univ`] | `99.22% → 99.22%` | `80.30% → 80.30%` | `93.40% → 93.40%` | `0.860 → 0.860` | `32.93s → 29.15s` |
| **Benchmark v3 (Dual-Standard / DD)** [`tdk`] | `99.15% → 99.15%` | `82.00% → 81.90%` | `95.30% → 95.20%` | `0.878 → 0.877` | `33.46s → 29.28s` |
| **Benchmark v3 (Dual-Standard / DD)** [`dd`] | `99.12% → 99.12%` | `80.30% → 80.30%` | `93.30% → 93.40%` | `0.860 → 0.860` | **`39.77s → 28.12s` (`-29.3%`)** |
| **Benchmark v3 (Overgen Traps)** [`univ/tdk/dd`] | `100.00% → 100.00%` | — | — | — | — |
| **Corpus Coverage (`trwiki`)** [`univ`] | `83.26% → 83.26%` | — | — | — | — |
