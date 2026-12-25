# Step 18 Phase 18A — FineWeb-2 Frequency-Backed `NoSuggest`, Typo-Stem Purge & Ranking Sweep

> **Status:** Review-only Phase 18A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`).
> **Zero benchmark leakage:** Dev suite (`10,645` pairs + `338` regression pairs) built exclusively from `raw_data/step14_dev_suite.json`, `raw_data/fineweb2_full_vocab_freq.json.gz`, and `raw_data/tdk_words.txt`.

## 1. Modal Runs & Spend
| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |
|---|---|---|---:|---:|
| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `1392/1392` items (`init_partial=75`, `retry_fail=0`) | `174.8s` | `\$0.1918` |
| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `2042/2042` sentences | `36.0s` | `\$0.0080` |
| Modal CPU Ablation Sweep | 2 vCPU × `19` cfgs | `10,645` dev + `338` reg per cfg | `1420.4s` | `\$0.3222` |
| **Step 18A Total** | — | — | — | **`\$0.5220`** |

**Cumulative Modal Spend (Steps 0–18A):** `\$8.64 / $30.00` (~`\$21.36` remaining).

## 2. Ablation Sweep Results (Ranked by Overall Top-1)
| Config | Overall T1 | Δ T1 | T5 | MRR | `fw2_nat` | `common` | `modern` | `tdk_guard` | `abbrev_g` | Reg | Purge | +`∰` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| `combo_balanced` | **78.86%** | `+0.13` | 92.06% | 0.8444 | 72.53% | 67.80% | 93.60% | 51.00% | 97.60% | 338/338 | 141 | 4737 |
| `t2b_names_fw20` | **78.79%** | `+0.06` | 92.13% | 0.8444 | 72.07% | 67.70% | 93.00% | 51.00% | 97.60% | 338/338 | 0 | 637 |
| `t2a_bs_fw10` | **78.78%** | `+0.05` | 92.05% | 0.8440 | 72.13% | 67.70% | 93.60% | 51.00% | 98.00% | 338/338 | 0 | 3581 |
| `combo_conservative` | **78.78%** | `+0.05` | 91.98% | 0.8435 | 72.53% | 67.80% | 93.60% | 51.00% | 97.60% | 338/338 | 141 | 4721 |
| `t2b_names_fw50` | **78.76%** | `+0.03` | 92.11% | 0.8441 | 72.07% | 67.70% | 93.00% | 51.00% | 97.60% | 338/338 | 0 | 798 |
| `t1_purge_typos` | **78.74%** | `+0.01` | 92.03% | 0.8436 | 72.47% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 141 | 409 |
| `baseline` | **78.73%** | `+0.00` | 92.07% | 0.8438 | 72.07% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 0 |
| `t2a_bs_fw50` | **78.72%** | `-0.01` | 91.99% | 0.8434 | 72.13% | 67.70% | 93.70% | 51.00% | 98.00% | 338/338 | 0 | 4078 |
| `t2c_spoilers_med` | **78.69%** | `-0.04` | 92.00% | 0.8432 | 72.27% | 67.80% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 203 |
| `t2c_spoilers_strict` | **78.68%** | `-0.05` | 91.99% | 0.8430 | 72.20% | 67.80% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 183 |
| `t2a_bs_all` | **78.66%** | `-0.07` | 91.91% | 0.8427 | 72.13% | 67.70% | 93.70% | 51.00% | 98.00% | 338/338 | 0 | 4078 |
| `t2a_bs_fw0` | **78.64%** | `-0.09` | 91.95% | 0.8427 | 72.07% | 67.70% | 93.20% | 51.00% | 98.00% | 338/338 | 0 | 2222 |
| `t3_onlymaxdiff` | **78.63%** | `-0.10` | 91.96% | 0.8427 | 72.07% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 0 |
| `t3_maxdiff_5` | **78.62%** | `-0.11` | 91.96% | 0.8426 | 72.07% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 0 |
| `t3_try_fw2` | **78.60%** | `-0.13` | 91.94% | 0.8425 | 72.07% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 0 |
| `t3_maxdiff_3` | **78.57%** | `-0.16` | 91.88% | 0.8420 | 72.07% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 0 |
| `t2b_names_fw0` | **78.50%** | `-0.23` | 91.83% | 0.8414 | 72.07% | 67.70% | 93.00% | 51.00% | 97.60% | 338/338 | 0 | 255 |
| `t2c_spoilers_short2_4` | **78.46%** | `-0.27` | 91.79% | 0.8410 | 72.13% | 67.70% | 93.00% | 51.00% | 98.00% | 338/338 | 0 | 42 |
| `t3_key_trq` | **77.28%** | `-1.45` | 91.79% | 0.8334 | 68.20% | 66.40% | 93.10% | 51.00% | 98.00% | 338/338 | 0 | 0 |

Stage 1 auto-selections: `bs=t2a_bs_fw10`, `names=t2b_names_fw20`, `aff=none`.

## 3. Verdict Distributions (Qwen4-35B)
- **Track 1 (`typo_stem_collision`, n=700):** `{'archaic_rare_nosuggest_safe': 10, 'stray_foreign_or_acronym': 13, 'valid_everyday_keep': 227, 'ocr_typo_or_corrupt': 450}`
- **Track 2 (`stray_non_authority_lower`, n=198):** `{'valid_everyday_keep': 88, 'stray_foreign_or_acronym': 87, 'uncertain': 4, 'ocr_typo_or_corrupt': 14, 'archaic_rare_nosuggest_safe': 5}`
- **Track 3 (`empirical_short_spoilers`, n=494):** `{'archaic_rare_nosuggest_safe': 217, 'ocr_typo_or_corrupt': 69, 'valid_everyday_keep': 185, 'stray_foreign_or_acronym': 14, 'uncertain': 9}`

## 4. Top Confirmed Dictionary OCR Typos & Stray Collisions (Track 1, n=463)
| Stem | Verdict | Canonical | FW2 | Neighbor (FW2) | Bilge Δ | TDK/DD/BS | Note |
|---|---|---|---:|---|---:|---|---|
| `sünücü` | `ocr_typo_or_corrupt` | `sürücü` | 1 | `sürücü` (56,601) | +22.10 | DD | OCR corruption of sürücü |
| `apityalizm` | `ocr_typo_or_corrupt` | `kapitalizm` | 0 | `kapitalizm` (7,271) | +21.97 | BS | OCR kapi→api typo for kapitalizm |
| `yületme` | `ocr_typo_or_corrupt` | `yükleme` | 0 | `yükleme` (41,501) | +20.49 | DD | OCR k/ü typo for yükleme |
| `kilumetre` | `ocr_typo_or_corrupt` | `kilometre` | 0 | `kilometre` (59,021) | +19.37 | BS | OCR corruption of kilometre |
| `fırsant` | `ocr_typo_or_corrupt` | `fırsat` | 0 | `fırsat` (90,952) | +19.29 | BS | OCR extra 'n' in fırsat |
| `asarsör` | `ocr_typo_or_corrupt` | `asansör` | 0 | `asansör` (19,176) | +18.70 | BS | OCR n→r typo for asansör |
| `dincelme` | `ocr_typo_or_corrupt` | `dinlenme` | 0 | `inceleme` (95,336) | +18.62 | TDK/DD | OCR c→n confusion for dinlenme |
| `lüpten` | `ocr_typo_or_corrupt` | `lütfen` | 0 | `lütfen` (167,789) | +18.44 | TDK/DD | OCR t/p typo for lütfen |
| `ığralama` | `ocr_typo_or_corrupt` | `sıralama` | 0 | `sıralama` (15,397) | +18.43 | DD | OCR typo for sıralama |
| `devlit` | `ocr_typo_or_corrupt` | `devlet` | 1 | `devlet` (472,924) | +17.44 | DD | OCR v→i typo for devlet |
| `potrel` | `ocr_typo_or_corrupt` | `portre` | 0 | `portre` (5,156) | +17.28 | DD | OCR typo for portre (portrait) |
| `yerinel` | `ocr_typo_or_corrupt` | `yerine` | 4 | `yerine` (571,745) | +17.22 | TDK | OCR typo for yerine |
| `qradar` | `stray_foreign_or_acronym` | `QRadar` | 0 | `radar` (7,943) | +17.04 | CA | IBM security product brand name |
| `kırcıma` | `ocr_typo_or_corrupt` | `kırılma` | 0 | `kırılma` (11,971) | +16.76 | DD | OCR typo for kırılma |
| `yületmek` | `ocr_typo_or_corrupt` | `yüklemek` | 0 | `yüklemek` (14,512) | +16.28 | DD | OCR typo for yüklemek |
| `zorgulu` | `ocr_typo_or_corrupt` | `zorunlu` | 0 | `zorunlu` (95,000) | +16.13 | DD | OCR n/g confusion for zorunlu |
| `yatırış` | `ocr_typo_or_corrupt` | `yatırım` | 0 | `yatırım` (439,333) | +15.83 | TDK | Corrupt fragment of yatırım |
| `öçlü` | `ocr_typo_or_corrupt` | `öçlü` | 5 | `ölüm` (101,350) | +15.83 | TDK | Not a valid Turkish word form |
| `aşnılama` | `ocr_typo_or_corrupt` | `aşılama` | 0 | `aşılama` (11,450) | +15.68 | DD | OCR typo for aşılama |
| `başbakman` | `ocr_typo_or_corrupt` | `başbakan` | 0 | `başbakan` (141,324) | +15.67 | DD | OCR typo for başbakan |
| `kulometre` | `ocr_typo_or_corrupt` | `kilometre` | 0 | `kilometre` (59,021) | +15.62 | BS | OCR corruption of kilometre |
| `kbapt` | `ocr_typo_or_corrupt` | `kebap` | 0 | `kebap` (7,598) | +15.61 | CA | OCR e→a typo for kebap |
| `elikanlı` | `ocr_typo_or_corrupt` | `delikanlı` | 5 | `delikanlı` (7,291) | +15.58 | DD | OCR d→e typo for delikanlı |
| `çelmik` | `ocr_typo_or_corrupt` | `çelik` | 1 | `çelik` (129,338) | +15.38 | TDK/DD | OCR k→m typo for çelik |
| `dercep` | `ocr_typo_or_corrupt` | `derece` | 0 | `derece` (284,823) | +15.32 | TDK | OCR corruption of derece |
| `göğenci` | `ocr_typo_or_corrupt` | `öğrenci` | 0 | `öğrenci` (183,083) | +15.12 | DD | OCR corruption of öğrenci |
| `yerkatı` | `ocr_typo_or_corrupt` | `yeraltı` | 5 | `yeraltı` (15,976) | +15.05 | DD | OCR typo for yeraltı |
| `basgıç` | `ocr_typo_or_corrupt` | `basınç` | 0 | `basınç` (29,738) | +14.96 | DD | OCR typo for basınç |
| `otalamak` | `ocr_typo_or_corrupt` | `ortalama` | 1 | `ortalama` (155,819) | +14.90 | TDK/DD | OCR dropped r from ortalama |
| `otomofil` | `ocr_typo_or_corrupt` | `otomobil` | 1 | `otomobil` (98,641) | +14.81 | BS | OCR b/f confusion for otomobil |
| `gürellik` | `ocr_typo_or_corrupt` | `güzellik` | 0 | `güzellik` (52,196) | +14.78 | DD | OCR corruption of güzellik |
| `taraktör` | `ocr_typo_or_corrupt` | `traktör` | 2 | `traktör` (10,160) | +14.71 | BS | OCR typo for traktör (tractor) |
| `ığralamak` | `ocr_typo_or_corrupt` | `sıralamak` | 0 | `sıralamak` (3,536) | +14.70 | DD | OCR typo for sıralamak |
| `pekinlik` | `ocr_typo_or_corrupt` | `etkinlik` | 5 | `etkinlik` (88,219) | +14.56 | DD | OCR e/p confusion for etkinlik |
| `fribort` | `ocr_typo_or_corrupt` | `feribot` | 0 | `feribot` (7,371) | +14.37 | DD | OCR e→i typo for feribot |

## 5. Top Confirmed Non-Authority Stray Lowercase Entries (Track 2, n=101)
| Stem | Verdict | Canonical | FW2 | Note |
|---|---|---|---:|---|
| `aptx` | `stray_foreign_or_acronym` | `aptX` | 0 | Foreign Bluetooth codec brand name |
| `besys` | `stray_foreign_or_acronym` | `BeSys` | 0 | Foreign software/system acronym |
| `comex` | `stray_foreign_or_acronym` | `COMEX` | 0 | Foreign exchange market acronym |
| `cordiax` | `stray_foreign_or_acronym` | `Cordiax` | 0 | Foreign brand/proper name |
| `diseqc` | `stray_foreign_or_acronym` | `DiSEqC` | 0 | Foreign satellite technology acronym |
| `divx` | `stray_foreign_or_acronym` | `DivX` | 0 | Foreign video codec brand name |
| `dpühaber` | `stray_foreign_or_acronym` | `DPÜ Haber` | 0 | News agency acronym, not a word |
| `ectd` | `stray_foreign_or_acronym` | `eCTD` | 0 | Foreign regulatory document acronym |
| `flax` | `stray_foreign_or_acronym` | `flax` | 0 | Foreign word/brand, not Turkish |
| `fmax` | `stray_foreign_or_acronym` | `FMAX` | 0 | Foreign tech acronym, not Turkish |
| `fow` | `stray_foreign_or_acronym` | `FOW` | 0 | Foreign acronym, not Turkish word |
| `g` | `stray_foreign_or_acronym` | `g` | 0 | Single letter, not a dictionary word |
| `kbapt` | `stray_foreign_or_acronym` | `kbapt` | 0 | Foreign tech acronym, not Turkish |
| `kw` | `stray_foreign_or_acronym` | `kW` | 0 | Foreign unit symbol kilowatt |
| `l` | `stray_foreign_or_acronym` | `L` | 0 | Single letter; not a word |
| `lonworks` | `stray_foreign_or_acronym` | `LonWorks` | 0 | Foreign protocol/brand name |
| `lx` | `stray_foreign_or_acronym` | `lx` | 0 | Foreign unit symbol lux |
| `m` | `stray_foreign_or_acronym` | `m` | 0 | Single letter; not a word |
| `mvmk` | `stray_foreign_or_acronym` | `MVMK` | 0 | Turkish org acronym; not lowercase word |
| `n` | `stray_foreign_or_acronym` | `n` | 0 | Single letter; not a word |
| `pgware` | `stray_foreign_or_acronym` | `pgWare` | 0 | Foreign software product name |
| `planlanılmak` | `ocr_typo_or_corrupt` | `planlanmak` | 0 | Doubled n/l artifact; typo |
| `psexec` | `stray_foreign_or_acronym` | `psexec` | 0 | Foreign software tool name |
| `qradar` | `stray_foreign_or_acronym` | `QRadar` | 0 | Foreign software product name |
| `quizcv` | `stray_foreign_or_acronym` | `QuizCV` | 0 | Foreign software/platform name |
| `stoxx` | `stray_foreign_or_acronym` | `Stoxx` | 0 | Foreign financial index brand name |
| `t` | `stray_foreign_or_acronym` | `t` | 0 | Single letter, not a Turkish word |
| `taşırılmak` | `ocr_typo_or_corrupt` | `taşınmak` | 0 | Malformed passive; likely taşınmak |
| `v` | `stray_foreign_or_acronym` | `v` | 0 | Single letter, not a Turkish word |
| `vmax` | `stray_foreign_or_acronym` | `Vmax` | 0 | Software/tech brand name |
| `w` | `stray_foreign_or_acronym` | `w` | 0 | Single letter, not a Turkish word |
| `wpforms` | `stray_foreign_or_acronym` | `WPForms` | 0 | WordPress plugin brand name |
| `xbee` | `stray_foreign_or_acronym` | `XBee` | 0 | Wireless module brand name |
| `xfce` | `stray_foreign_or_acronym` | `Xfce` | 0 | Linux desktop environment name |
| `xmind` | `stray_foreign_or_acronym` | `XMind` | 0 | Mind-mapping software brand name |

## 6. Top Confirmed Archaic/Rare Rank-#1 Spoilers (Track 3, `Bilge Δ >= 2.5`, n=203)
| Stem | Wins | FW2 | Neighbor | Bilge Δ | Example (`typo → spoiler → gold`) | Note |
|---|---:|---:|---|---:|---|---|
| `ıbık` | 1 | 1 | `ışık` | +10.35 | `ıpık → ıbık → ışık` | Dialectal word, in DD only |
| `kerde` | 1 | 19 | `kardeş` | +9.63 | `karde → kerde → kardeş` | Dialectal/rare; TDK-listed but low frequency |
| `yave` | 1 | 13 | `yavaş` | +9.06 | `yava → yave → yavaş` | Dialectal 'gel'; TDK-listed but rare |
| `kaksa` | 1 | 2 | `kapsam` | +8.70 | `kağsam → kaksam → kapsam` | Dialectal word, in DD only |
| `müdara` | 1 | 17 | `müdafaa` | +6.48 | `müdafa → müdara → müdafaa` | Ottoman legal term; rare in modern use |
| `elmen` | 1 | 17 | `eleman` | +5.59 | `elemn → elmen → eleman` | Dialectal word, in DD only |
| `çemiç` | 1 | 2 | `cemil` | +5.55 | `cemiç → çemiç → cemil` | Rare dialectal word, in TDK only |
| `ayıpsınmak` | 1 | 0 | `yapısına` | +4.30 | `yaıpsına → ayıpsına → yapısına` | Rare dialectal verb in DD only |
| `mürt` | 1 | 6 | `müşteri` | +3.70 | `müşte → mürte → müşteri` | Rare/dialectal; TDK-listed but uncommon |
| `kuçmak` | 1 | 2 | `çıkmak` | +2.54 | `çukmak → kuçmak → çıkmak` | Rare dialectal verb, in TDK only |
| `ağman` | 0 | 0 | `zaman` | +16.06 | *(short 50x-ratio)* | Rare dialectal word, in DD only |
| `öçlü` | 0 | 5 | `ölüm` | +15.83 | *(short 50x-ratio)* | Rare word; close to öcü/ölüm |
| `bütey` | 0 | 4 | `bütçe` | +14.35 | *(short 50x-ratio)* | Rare/archaic; hijacks bütçe suggestions |
| `arkıt` | 0 | 6 | `şarkı` | +14.32 | *(short 50x-ratio)* | Rare technical term; low frequency |
| `mutçu` | 0 | 3 | `mutlu` | +14.06 | *(short 50x-ratio)* | Rare TDK word; hijacks 'mutlu' |
| `çatra` | 0 | 4 | `çanta` | +13.87 | *(short 50x-ratio)* | Rare dialectal; hijacks çanta |
| `polim` | 0 | 7 | `polis` | +13.70 | *(short 50x-ratio)* | Rare; hijacks polis suggestions |
| `tasdi` | 0 | 5 | `taksi` | +13.33 | *(short 50x-ratio)* | Rare dialectal word; hijacks taksi |
| `çasat` | 0 | 0 | `hasat` | +13.17 | *(short 50x-ratio)* | Rare dialectal word; hijacks hasat |
| `söbek` | 0 | 0 | `göbek` | +13.16 | *(short 50x-ratio)* | Rare dialectal; hijacks göbek |
| `alaim` | 0 | 7 | `anlam` | +12.83 | *(short 50x-ratio)* | Rare/interjection; hijacks anlam |
| `kımık` | 0 | 1 | `kırık` | +12.76 | *(short 50x-ratio)* | Rare dialectal; hijacks kırık suggestions |
| `yalpı` | 0 | 9 | `yapı` | +12.66 | *(short 50x-ratio)* | Rare word; close to yapı |
| `sabuh` | 0 | 5 | `sabah` | +12.28 | *(short 50x-ratio)* | Archaic Arabic loan; hijacks sabah |
| `ateh` | 0 | 7 | `ateş` | +12.01 | *(short 50x-ratio)* | Rare archaic word; hijacks ateş |
| `dılak` | 0 | 0 | `ıslak` | +11.62 | *(short 50x-ratio)* | Rare dialectal; hijacks ıslak suggestions |
| `girim` | 0 | 44 | `giriş` | +11.52 | *(short 50x-ratio)* | Rare dialectal; hijacks giriş |
| `hapır` | 0 | 29 | `hazır` | +11.45 | *(short 50x-ratio)* | Rare dialectal; hijacks hazır |
| `zarta` | 0 | 9 | `zarar` | +11.42 | *(short 50x-ratio)* | Rare dialectal; hijacks zarar suggestions |
| `coşuş` | 0 | 0 | `coşku` | +11.36 | *(short 50x-ratio)* | Rare word; low frequency |
| `değeç` | 0 | 0 | `değer` | +11.27 | *(short 50x-ratio)* | Rare plant name in TDK |
| `zağcı` | 0 | 1 | `sağcı` | +11.26 | *(short 50x-ratio)* | Rare occupational word; low frequency |
| `çamat` | 0 | 1 | `damat` | +11.25 | *(short 50x-ratio)* | Rare dialectal; hijacks damat |
| `kenme` | 0 | 0 | `kesme` | +11.10 | *(short 50x-ratio)* | Rare noun; hijacks kesme suggestions |
| `sangı` | 0 | 5 | `saygı` | +11.07 | *(short 50x-ratio)* | Rare dialectal; hijacks saygı |

## 7. Candidate Phase 18B Options (Zero-Regression on `tdk_guard` & `338/338` Reg Gate)
- **Option 1 (`t1_purge_typos` only — surgical hygiene):** Purge **`141`** non-TDK/non-DD OCR typos & stray lowercase junk (`bad_stems.json` / `bilim_sanat_lexicon.json`) and tag **`409`** TDK-attested OCR typos with `NoSuggest`.
- **Option 2 (`combo_conservative`):** Option 1 + `t2a_bs_fw10` + `t2b_names_fw20` + `t2c_spoilers_strict` (`183` Bilge Δ ≥ 4.0 archaic spoilers).
- **Option 3 (`combo_balanced`):** Option 1 + `t2a_bs_fw10` + `t2b_names_fw20` + `t2c_spoilers_med` (`203` Bilge Δ ≥ 2.5 archaic spoilers).

*(All options keep 100% of `â`/`î`/`û` stems, `NEEDAFFIX` `X` stems, and `step14_protected_stems.json` homographs untouched.)*
