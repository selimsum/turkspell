# Turkspell Step 5 Report: FineWeb-2 Lexicon Expansion, Bilge Verification & Integration

> **Status**: Phase 5A (Proposal) + Phase 5B (Curated Integration & Verification) **COMPLETE**.

## 1. Pipeline Summary
- **Queue Adjudicated (`Qwen4-35B-A3B-FP8`, H100)**: `20,000 / 20,000` (`0` retry failures)
- **Clean Missing Turkish Lemmas (`clean_lemmas`)**: **1,708** (`1,707` `tdk_compatible`, `1` `universal`-only)
- **POS Breakdown**: `Noun`: 1,247, `Adjective`: 377, `Verb`: 63, `Adverb`: 21
- **Additional Lowercased Turkish Proper Nouns (`freq >= 300`)**: **3,154**
- **Corpus Token Frequency Covered (FineWeb-2 1.12B tokens)**: **4,864,516** occurrences
- **Bilge-9B-base Attribute Corrections**: **62** | **Splittable Compounds Held for Audit**: **360**
- **Excluded During Hygiene Filtering**: `{'already_accepted_or_hat_clone': 570, 'splittable_compound_held_for_audit': 360, 'bad_or_excluded_list': 20, 'low_bilge_plausibility': 16, 'voiced_variant_of_existing_stem': 8, 'mandatory_hatted_unhatted_form': 4}`

## 2. Top 40 Missing Turkish Lemmas (Clean & Bilge-Verified)
| Lemma | POS | Corpus Freq | Attributes | TDK? | Plaus | Top Observed Forms |
|---|---|---:|---|:---:|---:|---|
| `bonus` | Noun | 720,489 | `CompoundP3sg` | yes | -6.11 | `bonus`, `bonusu`, `bonuslar` |
| `mod` | Noun | 94,883 | `CompoundP3sg` | yes | -6.38 | `modu`, `mod`, `modunda` |
| `kovid` | Noun | 29,388 | `-` | yes | -5.83 | `kovid` |
| `ultra` | Adverb | 23,725 | `-` | yes | -6.14 | `ultra` |
| `mega` | Adjective | 14,063 | `-` | yes | -6.40 | `mega` |
| `namık` | Noun | 9,379 | `Voicing` | yes | -6.26 | `namık` |
| `blog` | Noun | 9,082 | `CompoundP3sg` | yes | -6.14 | `bloglar`, `bloglarda`, `bloguma` |
| `pilates` | Noun | 8,875 | `-` | yes | -7.10 | `pilates`, `pilatesin`, `pilatesi` |
| `metabolik` | Adjective | 8,517 | `NoVoicing` | yes | -7.01 | `metabolik` |
| `vegan` | Adjective | 8,230 | `-` | yes | -6.54 | `vegan`, `veganlar` |
| `retro` | Adjective | 7,676 | `-` | yes | -6.57 | `retro`, `retrosu` |
| `zuhal` | Noun | 6,972 | `-` | yes | -6.11 | `zuhal` |
| `aloe` | Noun | 6,852 | `-` | yes | -6.69 | `aloe` |
| `ikonik` | Adjective | 6,778 | `-` | yes | -6.65 | `ikonik` |
| `botoks` | Noun | 6,745 | `-` | yes | -6.26 | `botoks`, `botoksun` |
| `parsiyel` | Adjective | 6,486 | `-` | yes | -6.47 | `parsiyel` |
| `sputnik` | Noun | 5,296 | `-` | yes | -5.79 | `sputnik` |
| `vajinismus` | Noun | 4,760 | `-` | yes | -6.31 | `vajinismus`, `vajinismusun` |
| `figen` | Adjective | 4,591 | `-` | yes | -6.57 | `figen` |
| `biyometrik` | Adjective | 4,539 | `-` | yes | -6.66 | `biyometrik` |
| `vehbi` | Adjective | 4,504 | `-` | yes | -6.39 | `vehbi` |
| `acent` | Noun | 4,475 | `NoVoicing` | yes | -6.93 | `acentaları`, `acentası`, `acentamız` |
| `epoksi` | Noun | 4,444 | `-` | yes | -5.89 | `epoksi` |
| `inflamatuar` | Adjective | 4,257 | `-` | yes | -6.89 | `inflamatuar` |
| `teala` | Noun | 4,234 | `-` | yes | -7.17 | `teala` |
| `pelvik` | Adjective | 4,187 | `Voicing` | yes | -6.89 | `pelvik` |
| `jazz` | Noun | 4,153 | `-` | yes | -6.74 | `jazz` |
| `serotonin` | Noun | 3,955 | `-` | yes | -6.49 | `serotonin`, `serotoninin` |
| `kanvas` | Noun | 3,893 | `-` | yes | -5.85 | `kanvas` |
| `amoled` | Adjective | 3,867 | `-` | yes | -6.81 | `amoled` |
| `bipolar` | Adjective | 3,769 | `-` | yes | -6.90 | `bipolar` |
| `arge` | Noun | 3,690 | `-` | yes | -5.87 | `arge` |
| `numeroloji` | Noun | 3,666 | `-` | yes | -5.50 | `numeroloji`, `numerolojisi`, `numerolojisini` |
| `anabolik` | Adjective | 3,663 | `NoVoicing` | yes | -6.07 | `anabolik` |
| `proaktif` | Adjective | 3,551 | `-` | yes | -6.78 | `proaktif` |
| `provokatif` | Adjective | 3,479 | `NoVoicing` | yes | -6.44 | `provokatif` |
| `necla` | Adverb | 3,348 | `-` | yes | -6.46 | `necla` |
| `vinil` | Noun | 3,345 | `-` | yes | -6.03 | `vinil` |
| `argan` | Noun | 3,310 | `-` | yes | -6.42 | `argan` |
| `filtrelemek` | Verb | 3,281 | `-` | yes | -6.48 | `filtreleyerek`, `filtrelemek`, `filtreleyebilir` |

## 3. Bilge-9B-base Attribute Corrections vs Qwen4 (Top 25)
| Lemma | Fix | Bilge Δ | Qwen4 Prior |
|---|---|---:|---|
| `inguinal` | InverseHarmony (+) | `+8.99` | `[]` |
| `otozomal` | InverseHarmony (+) | `+8.71` | `[]` |
| `resveratrol` | InverseHarmony (+) | `+8.60` | `[]` |
| `proksimal` | InverseHarmony (+) | `+8.51` | `[]` |
| `olak` | InverseHarmony (+) | `+8.22` | `['Voicing']` |
| `multifokal` | InverseHarmony (+) | `+8.18` | `[]` |
| `bronşiyal` | InverseHarmony (+) | `+7.92` | `[]` |
| `atriyal` | InverseHarmony (+) | `+7.83` | `[]` |
| `kranial` | InverseHarmony (+) | `+7.83` | `[]` |
| `abdominal` | InverseHarmony (+) | `+7.69` | `[]` |
| `oksipital` | InverseHarmony (+) | `+7.65` | `[]` |
| `nazolabial` | InverseHarmony (+) | `+7.65` | `[]` |
| `panthenol` | InverseHarmony (+) | `+7.61` | `[]` |
| `admiral` | InverseHarmony (+) | `+7.44` | `[]` |
| `ürogenital` | InverseHarmony (+) | `+7.27` | `[]` |
| `apikal` | InverseHarmony (+) | `+7.22` | `[]` |
| `mikrobiyal` | InverseHarmony (+) | `+6.82` | `[]` |
| `duktal` | InverseHarmony (+) | `+6.77` | `[]` |
| `pantenol` | InverseHarmony (+) | `+6.77` | `[]` |
| `sakral` | InverseHarmony (+) | `+6.42` | `[]` |
| `diyastolik` | Voicing (+) | `+6.37` | `['NoVoicing']` |
| `stanozolol` | InverseHarmony (+) | `+6.23` | `[]` |
| `linolenik` | Voicing (+) | `+6.15` | `['NoVoicing']` |
| `epistemik` | Voicing (+) | `+6.12` | `['NoVoicing']` |
| `troll` | InverseHarmony (+) | `+6.08` | `[]` |

## 4. Splittable Compounds Held Out (Preventing Compound-Segmentation Leaks, Top 25)
| Token | Split | Corpus Freq | Observed Forms |
|---|---|---:|---|
| `formula` | `form + ula` | 11,335 | formula |
| `çerkes` | `çer + kes` | 8,380 | çerkes, çerkesler, çerkeslerin |
| `mental` | `men + tal` | 5,790 | mental |
| `burger` | `bur + ger` | 5,387 | burger |
| `avatar` | `ava + tar` | 4,782 | avatar, avatarı, avatarlar |
| `demirdöküm` | `demir + döküm` | 4,427 | demirdöküm |
| `minibar` | `mini + bar` | 4,080 | minibar |
| `sondakika` | `son + dakika` | 3,761 | sondakika |
| `duşakabin` | `duşa + kabin` | 3,400 | duşakabin, duşakabinler |
| `mobilite` | `mobil + ite` | 3,291 | mobilite, mobilitenin |
| `yüzyüze` | `yüz + yüze` | 3,068 | yüzyüze |
| `dental` | `den + tal` | 3,048 | dental |
| `açıkhava` | `açık + hava` | 2,651 | açıkhava |
| `stokastik` | `stok + astik` | 2,553 | stokastik |
| `kadriye` | `kadr + iye` | 2,427 | kadriye |
| `gülhane` | `gül + hane` | 2,379 | gülhane |
| `paraben` | `para + ben` | 2,316 | paraben |
| `haksöz` | `hak + söz` | 2,215 | haksöz |
| `mentorluk` | `men + torluk` | 2,171 | mentorluk |
| `herpes` | `her + pes` | 2,101 | herpes |
| `dedeman` | `dede + man` | 2,022 | dedeman |
| `ruhsar` | `ruh + sar` | 1,894 | ruhsar |
| `kırdar` | `kır + dar` | 1,890 | kırdar |
| `konjenital` | `kon + jenital` | 1,817 | konjenital |
| `kamupersoneli` | `kamu + personeli` | 1,791 | kamupersoneli |

## 5. Top 25 Proper Nouns Mined from Lowercased Web Tokens (`freq >= 300`)
| Proper Noun | Corpus Freq | Observed Tokens |
|---|---:|---|
| `Suudi` | 48,444 | suudi, suudiler, suudilerin |
| `Akif` | 25,119 | akif |
| `Selahattin` | 20,403 | selahattin |
| `Fahrettin` | 16,291 | fahrettin |
| `Mevlüt` | 15,716 | mevlüt |
| `İlker` | 13,984 | ilker |
| `OCA` | 13,525 | oca |
| `Vladimir` | 13,003 | vladimir |
| `Nurettin` | 12,168 | nurettin |
| `Fevzi` | 12,021 | fevzi |
| `Hilmi` | 11,299 | hilmi |
| `Cahit` | 11,092 | cahit |
| `Ebû` | 10,994 | ebû |
| `Necdet` | 10,311 | necdet |
| `Hulusi` | 10,176 | hulusi |
| `Lütfi` | 10,031 | lütfi |
| `Numan` | 9,323 | numan |
| `Muhsin` | 9,305 | muhsin |
| `HaberTürk` | 8,793 | haberturk |
| `Necmettin` | 8,694 | necmettin |
| `Medipol` | 8,487 | medipol |
| `Seyyid` | 8,006 | seyyid |
| `Abdulkadir` | 7,953 | abdulkadir |
| `İbni` | 7,281 | ibni |
| `Schengen` | 7,119 | schengen |

## 6. Filtered Noise & Typo Samples (Precision Check)
- **Typo / Non-TDK / Unhatted**: `prof` (202,839), `dan` (144,366), `nın` (93,352), `doç` (64,342), `dir` (47,583), `anti` (41,420), `hoşgeldin` (33,002), `bkz` (27,491), `ınternet` (27,157), `ınternational` (18,322), `başkanvekili` (17,938), `makina` (17,892), `tic` (17,887), `cafe` (16,164), `ıstanbul` (15,292), `ıçin` (14,391), `tir` (13,929), `mescid` (13,369), `şub` (13,005), `ehl` (11,032)
- **Foreign / Spam / Slang**: `casino` (616,405), `escort` (468,191), `online` (336,804), `slot` (180,471), `mostbet` (163,424), `email` (59,095), `full` (57,477), `play` (56,054), `pro` (55,149), `hotel` (54,310), `glory` (41,220), `free` (40,116), `cepbank` (29,049), `coin` (27,773), `red` (26,147), `trade` (25,663), `club` (25,540), `premium` (25,159), `comments` (24,511), `game` (24,442)

---

## 7. Phase 5B Applied Results & Verification

### 7.1 Curated Additions Integrated
- **`lexicons/modern_turkish_lexicon.json` (`408` curated lemmas)**:
  - **Profile scoping**: `375` `tdk_compatible` lemmas (included in `universal`, `tdk`, and `dd`); `33` `universal`-only lemmas (e.g. `blog`, `bitcoin`, `ultra`, `mega`, `retro`, `kardiyo`, `tekno`, `karaoke`, `hacklemek`, `editlemek`, `minibar`, `duşakabin`, `burger`, `avatar` — included ONLY in `universal` and explicitly purged from `tdk` and `dd`).
  - **Morphological hygiene & Bilge attributes**:
    - `11` Turkish `-mak/-mek` verbs (`filtrelemek`, `fiyatlamak`, `kargolamak`, `kombinlemek`, `netlemek`, `sağlıklaştırmak`, `betonlamak`, `maliyetlemek`, `tadımlamak`, plus `universal`-only `hacklemek`, `editlemek`) compiled through `build/compile_hunspell.py` for full Turkish conjugation (`VB..`).
    - `38` Bilge-verified `InverseHarmony` stems (`-ol/-ul` palatal `-l` such as `parasetamol`, `resveratrol`, `pantenol`, `stanozolol`, `polifenol`, `retinol`, `aerosol`; `-al` front-unvoiced such as `fetal`, `abdominal`, `inguinal`, `otozomal`, `bronşiyal`, `atriyal`, `kolorektal`, `kranial`, `proksimal`, `oksipital`, etc.).
    - `22` strictly verified `NoVoicing` `[pçtk]`-final loanwords (`magnet`, `kraft`, `osteoartrit`, `defekt`, `tromboflebit`, `polikarbonat`, `peptit`, `holokost`, `kiosk`, `spondilit`, `pnömokok`, `resepsiyonist`, `stalinist`, `tonsillit`, `prekast`, `platelet`, `glutamat`, `biyoyakıt`, `laktat`, `botnet`, `antişok`, `künt`), while polysyllabic `-ik` stems (`metabolik`, `anabolik`, `empatik`, etc.) retain default Turkish `k -> ğ` voicing.
    - `352` lower-frequency entries (`freq < 2,000`, or `universal`-only `freq < 5,000`) tagged `NoSuggest` (`∰`) so Top-1 suggestions stay clean.
    - Zero TDK-forbidden joined compounds (`sondakika`, `yüzyüze`, `açıkhava`, `evsahipliği`, `sarfetmek`, `terketmek`, etc.) or English/spam noise added.
- **`lexicons/custom_names.json` (`+1,735` Step 5 proper nouns -> `9,959` total)**:
  - Audited Title-case personal, historical, and geographic proper nouns (`freq >= 500`, e.g., `Suudi`, `Akif`, `Selahattin`, `Fahrettin`, `Mevlüt`, `İlker`, `Vladimir`, `Namık`, `Zuhal`, etc., excluding ALL_CAPS, archaic voiced `-d/-b` variants, non-standard hatted variants, and gambling/spam tokens), all tagged `NoSuggest`.

### 7.2 Build, `pytest`, & Corpus Impact
- **`python tools/build.py --compile-base`**: Compiled `universal` (`142,291` entries), `tdk` (`128,862` entries), and `dd` (`137,004` entries) with **`0` errors, `0` warnings**.
- **`pytest`**: **`85 / 85` passed** in `39.92s`.
- **FineWeb-2 20k Unknown Queue Acceptance**: `2,309 / 20,000` unseen types covering **`3,715,328`** corpus occurrences (`1,415,612` lowercase + inflected).
- **Wikipedia (`trwiki`) Case-Preserving Coverage**: `167,535 / 174,414` tokens (**`96.06%`**), `35,481 / 40,233` unique tokens (**`88.19%`**).
- **Multi-Domain Corpus Suite (`CorpusCoverageSuite` lowercase mode, `trwiki`)**: `P (Token Cov) = 88.08%`, `R (Unique Cov) = 78.72%`, `F1 = 83.13%`.

### 7.3 Clean Out-of-Sample Benchmark Comparison (Post-Step 4 vs Post-Step 5)
| Clean Benchmark Suite | Profile | Post-Step 4 | Post-Step 5 |
|---|---|---:|---:|
| **Abbreviations & Boundaries (Combined)** | Universal | P `100.00%`, F1 `90.23%`, Top-1 `50.42%`, FP `0` | P **`100.00%`**, F1 **`90.23%`**, Top-1 **`50.42%`**, FP **`0`** |
| **Proper Nouns & Apostrophe (Combined)** | Universal | P `100.00%`, F1 `85.30%`, Top-1 `71.70%`, FP `0` | P **`100.00%`**, F1 **`85.21%`**, Top-1 **`71.70%`**, FP **`0`** |
| **Mukayese V1 (Clean)** | Universal | F1 `99.78%`, Top-1 `74.00%`, FP `19` | F1 **`99.77%`**, Top-1 **`74.00%`**, FP **`19`** |
| **Mukayese V2 (Clean)** | Universal | F1 `99.77%`, Top-1 `65.00%`, FP `22` | F1 **`99.77%`**, Top-1 **`64.70%`**, FP **`22`** |
| **Deep Affixation Stress Test** | Universal | P `100.00%`, F1 `100.00%`, Top-1 `77.70%`, FP `0` | P **`100.00%`**, F1 **`100.00%`**, Top-1 **`77.60%`**, FP **`0`** |
| **Benchmark v3 (Flagship TDK)** | Universal | P **`100.00%`**, F1 `99.35%`, Top-1 `80.20%`, FP `0` | P **`100.00%`**, F1 **`99.35%`**, Top-1 **`80.20%`**, FP **`0`** |
| **Benchmark v3 (Flagship TDK)** | TDK | — | P **`100.00%`**, F1 **`99.99%`**, Top-1 **`81.90%`**, FP **`0`** |
| **Benchmark v3 (Dual-Standard / DD)** | Universal | P **`100.00%`**, F1 `99.35%`, Top-1 `80.20%`, FP `0` | P **`100.00%`**, F1 **`99.35%`**, Top-1 **`80.20%`**, FP **`0`** |
| **Benchmark v3 (Affix Overgeneration Traps)** | Universal / TDK / DD | P `100.00%`, F1 `100.00%`, FP `0` | P **`100.00%`**, F1 **`100.00%`**, FP **`0`** |

