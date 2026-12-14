# Step 11 Phase 11A — Deep Entity, Scientific/Modern Lexicon & Missed-Typo Dual-Model Audit

**Status:** Review-only Phase 11A complete (zero changes applied to `lexicons/`, `build/`, `tr.*`, `dist/`, or `tests/`).

## 1. Modal Runs, Throughput & Budget

| Stage | Model / Hardware | Volume | Wall Time | Cost (USD) |
|---|---|---|---|---|
| Dual-Queue Lexicographic Classification | `Qwen/Qwen4-35B-A3B-FP8` (`NVIDIA H100 80GB`) | `12,000` entities + `9,995` lowercase (`99.98%` parsed) | `433.0s` (load `134.4s`) | `\$0.4751` |
| Log-Prob Cross-Verification | `BILGEM-AI/Bilge-9B-base` (`NVIDIA L4 22GB`, `bfloat16`) | `60,627` unique sentences (`279.5 sent/s`) | `251.4s` (load `20.3s`) | `\$0.0559` |
| **Step 11A Total** | — | — | `684.4s` | **`\$0.5310`** |

**Cumulative Modal Spend (Steps 0–11A):** `\$5.72` / `$30.00` (~`\$24.28` remaining).

## 2. Queue & Classification Summary

- **Queue A (`deep_proper_entities`, `12,000`):** `5,979` filtered Step 1 entities (neither entity nor lowercase accepted by `dist/turkspell-universal/tr`) + `8,601` pool Step 8 `valid_or_entity` capitalized tokens (`cap_ratio >= 0.35`, `freq >= 30`).
  - `proper_noun_turkish`: **3,766** | `proper_noun_foreign`: **4,493** | `valid_lowercase_or_inflected`: **1,935** | `missed_typo_or_circumflex`: **343** | `spam_gambling_or_noise`: **1,463**
- **Queue B (`deep_modern_lexicon`, `10,000`):** `2,735` Step 8 `valid_or_entity` lowercase tokens (`cap_ratio < 0.35`) + `7,265` unadjudicated FineWeb-2 mid-freq lowercase tokens (`freq >= 50`).
  - `valid_tdk_compatible_lemma`: **2,211** | `valid_universal_loanword`: **127** | `inflected_of_missing_lemma`: **2,271** | `proper_noun_missed`: **263** | `missed_typo_or_compound_split`: **3,577** | `foreign_spam_or_slang`: **1,546**

## 3. Actionable Buckets (Post-Step-10 Unrecognized Only)

| Bucket | Sub-category | Count | Notes |
|---|---|---|---|
| **Bucket 1: Proper Nouns** | `proper_noun_turkish` (high conf, unrec) | **3,620** | Safe Turkish names, places, institutions, brands |
| | `proper_noun_foreign` (high conf, unrec) | **3,949** | Global people, places, works, non-gambling brands (`NoSuggest`) |
| | `proper_noun_missed` (rescued from Queue B) | **86** | Canonicalized (`c[0].isupper()`, never lowercase) |
| **Bucket 2: Common / Sci Lemmas** | `tdk_compatible` (`lp >= -55.0`) | **2,037** | Scientific, medical, academic, cultural Turkish base lemmas |
| | `universal_only` (`lp >= -55.0`) | **102** | Tech/media loanwords (requires manual English-plural/spam trim) |
| | `rescued_base_lemmas` (`lp >= -55.0`) | **1,406** | Missing base lemmas recovered from inflected tokens |
| | `low_naturalness_review` (`lp < -55.0`) | `243` | Rare/archaic/noisy tail held out for manual triage |
| **Bucket 3: Missed REPs** | Bilge `delta > 0` single-word typos | **2,219** | Diacritic, spelling, voicing/harmony typos |
| | Bilge `delta > 0` compound splits | **207** | Space-separated TDK splits |
| | Bilge `delta > 0` proper case fixes | **99** | Missing ASCII/apostrophe proper-noun forms |
| | Bilge `delta <= 0` (web-bias / split triage) | `95` | Mostly circumflex omits (`pekâlâ`, `Kâbe`, `kâşif`) + a few noisy splits |

### Bilge-9B Cross-Verification Highlights

- **Proper-Noun Pronunciation Harmony (4,059 foreign/ambiguous entities):** Qwen4 == Bilge overall `2040/3968` (`51.4%`), rising to `1790/3436` (`52.1%`) where Bilge has strong `gen_margin >= 1.0` & `loc_margin >= 0.5`. `1,644` items received high-margin Bilge harmony overrides (`e.g.` Greek/Latin `-os`/`-us` names -> `back_rounded`, `-a` female names -> `back_unrounded`, `Gazâlî`/`Beyhakî`/`Muttalib` -> `front_unrounded`).
- **Morphological Exception Auto-Detection (3,810 lemmas):** Bilge detected **134** `InverseHarmony` candidates (`delta >= +1.0`, e.g. `vezikoüreteral +12.94`, `peroneal +12.85`, `polikristal +11.58`, `organomineral +9.75`, `sinüsoidal +7.93`, `inositol +7.59`, `ortogonal +6.63`, `aksonal +6.57`) and **363** `NoVoicing` candidates (`delta >= +1.0`, e.g. `blastokist +26.32`, `evanjelist +22.05`, `agonist +19.48`, `prediyabet +16.99`, `kuark +16.16`, `oblast +15.19`, `permafrost +15.01`, `supplement +14.86`). Note: `-ik` adjectives such as `homeostatik` should keep unvoiced accusative inspection in Phase 11B rather than auto-voicing.
- **REP Verification (2,628 pairs):** `2,533/2,628` (`96.4%`) have positive Bilge `delta > 0`. In the `96` `delta <= 0` pairs, Bilge both exposed genuinely bad splits (`okuyupta -> okuyup ta -7.47`, `göziçi -> gözü içi -1.61`) and revealed web-pretraining frequency bias toward unhatted spellings (`pekala -> pekâlâ -2.67`, `kabe -> Kâbe -0.96`, `kaşif -> kâşif -0.68`, `zekatlarını -> zekâtlarını -1.29`, `muhafazakarları -> muhafazakârları -2.07`), which must be preserved via manual TDK allowlisting in Phase 11B.

## 4. Bucket 1A — Turkish Proper Nouns (Total: 3,620)

### Top 40

| Lemma | Freq | Qwen Harmony | Final Harmony |
|---|---|---|---|
| `Lütfü` | 5804 | front_rounded | front_rounded (qwen4) |
| `İstiklâl` | 4442 | front_unrounded | front_unrounded (qwen4) |
| `Atiker` | 3888 | front_unrounded | front_unrounded (qwen4) |
| `Hayriye` | 2297 | front_unrounded | front_unrounded (qwen4) |
| `Haşdi` | 2232 | front_unrounded | front_unrounded (qwen4) |
| `Ragıp` | 2216 | back_unrounded | back_unrounded (qwen4) |
| `Haksöz` | 2215 | front_rounded | front_rounded (qwen4) |
| `Kerbela` | 2158 | front_unrounded | front_unrounded (qwen4) |
| `Hafize` | 1318 | front_unrounded | front_unrounded (qwen4) |
| `Zühtü` | 1316 | front_rounded | front_rounded (qwen4) |
| `Ersağ` | 1206 | front_unrounded | front_unrounded (qwen4) |
| `Ilısu` | 1141 | back_unrounded | back_unrounded (qwen4) |
| `Çamburnu` | 1130 | back_rounded | back_rounded (qwen4) |
| `Güzin` | 1116 | front_rounded | front_rounded (qwen4) |
| `Şeyhmus` | 1108 | front_unrounded | front_unrounded (qwen4) |
| `Gökşen` | 1067 | front_unrounded | front_unrounded (qwen4) |
| `Beşyol` | 986 | front_unrounded | front_unrounded (qwen4) |
| `Güleşgen` | 983 | front_unrounded | front_unrounded (qwen4) |
| `Sıdıka` | 967 | back_unrounded | back_unrounded (qwen4) |
| `Laki` | 965 | back_unrounded | back_unrounded (qwen4) |
| `Anzer` | 899 | back_unrounded | back_unrounded (qwen4) |
| `Rezzan` | 803 | back_unrounded | back_unrounded (qwen4) |
| `Zümrütevler` | 799 | front_unrounded | front_unrounded (qwen4) |
| `Zakir` | 777 | back_unrounded | back_unrounded (qwen4) |
| `Fatin` | 756 | back_unrounded | back_unrounded (qwen4) |
| `Şükriye` | 731 | front_unrounded | front_unrounded (qwen4) |
| `Bahaeddin` | 727 | back_unrounded | back_unrounded (qwen4) |
| `Feneryolu` | 723 | back_rounded | back_rounded (qwen4) |
| `Karaali` | 705 | back_unrounded | back_unrounded (qwen4) |
| `Fuzul` | 684 | back_unrounded | back_unrounded (qwen4) |
| `Zülküf` | 654 | front_rounded | front_rounded (qwen4) |
| `Müzekart` | 600 | front_unrounded | front_unrounded (qwen4) |
| `Gülbin` | 599 | front_rounded | front_rounded (qwen4) |
| `Otohaber` | 594 | back_unrounded | back_unrounded (qwen4) |
| `Hıdırlık` | 592 | front_unrounded | front_unrounded (qwen4) |
| `Hasene` | 576 | front_unrounded | front_unrounded (qwen4) |
| `Tekden` | 573 | front_unrounded | front_unrounded (qwen4) |
| `Rasûl` | 571 | back_unrounded | back_unrounded (qwen4) |
| `Anasanat` | 563 | back_unrounded | back_unrounded (qwen4) |
| `Taşoluk` | 542 | back_rounded | back_rounded (qwen4) |

### Random 15 Mid/Tail Sample

| Lemma | Freq | Qwen Harmony | Final Harmony |
|---|---|---|---|
| `Özbayraktar` | 94 | back_rounded | back_rounded (qwen4) |
| `Türkgün` | 187 | front_rounded | front_rounded (qwen4) |
| `Türeb` | 219 | front_unrounded | front_unrounded (qwen4) |
| `Dadaşkent` | 79 | back_unrounded | back_unrounded (qwen4) |
| `Rustam` | 146 | back_unrounded | back_unrounded (qwen4) |
| `Zazaki` | 153 | back_unrounded | back_unrounded (qwen4) |
| `Suffa` | 157 | back_unrounded | back_unrounded (qwen4) |
| `Hacıbayram` | 178 | back_unrounded | back_unrounded (qwen4) |
| `Aydıngün` | 80 | front_rounded | front_rounded (qwen4) |
| `Acehan` | 189 | back_unrounded | back_unrounded (qwen4) |
| `Önen` | 90 | front_unrounded | front_unrounded (qwen4) |
| `Alpdoğan` | 79 | back_rounded | back_rounded (qwen4) |
| `Ditaş` | 104 | front_unrounded | front_unrounded (qwen4) |
| `Aluç` | 194 | back_unrounded | back_unrounded (qwen4) |
| `Yazıkonak` | 99 | back_unrounded | back_unrounded (qwen4) |

## 5. Bucket 1B — Foreign Proper Nouns (Total: 3,949)

### Top 40

| Lemma | Freq | Qwen Harmony | Bilge Harmony (gen_margin) |
|---|---|---|---|
| `Filipin` | 707 | front_unrounded | front_unrounded (+4.14) |
| `Trezor` | 566 | back_unrounded | back_rounded (+2.30) |
| `Mahatma` | 509 | back_unrounded | back_unrounded (+4.44) |
| `Nesâî` | 441 | front_unrounded | front_unrounded (+4.81) |
| `Indonesia` | 423 | front_unrounded | back_unrounded (+3.30) |
| `Zürich` | 418 | front_rounded | front_unrounded (+2.59) |
| `Vasil` | 409 | front_unrounded | front_unrounded (+3.96) |
| `Alamut` | 389 | back_unrounded | back_rounded (+4.51) |
| `Alembert` | 353 | front_unrounded | front_unrounded (+1.53) |
| `Kyiv` | 344 | front_unrounded | front_unrounded (+4.11) |
| `Amazfit` | 338 | front_unrounded | front_unrounded (+2.28) |
| `Eurobasket` | 338 | back_unrounded | front_unrounded (+2.82) |
| `Mormon` | 334 | back_rounded | back_rounded (+2.51) |
| `Tourette` | 330 | front_unrounded | front_unrounded (+3.19) |
| `Atacama` | 320 | back_unrounded | back_unrounded (+5.86) |
| `Guzman` | 309 | back_unrounded | back_unrounded (+3.46) |
| `Odysseia` | 290 | front_unrounded | back_unrounded (+7.03) |
| `Siam` | 288 | front_unrounded | back_unrounded (+3.60) |
| `Kotler` | 271 | back_rounded | front_unrounded (+1.38) |
| `Kospi` | 269 | front_unrounded | front_unrounded (+0.78) |
| `Serkis` | 266 | front_unrounded | front_unrounded (+6.76) |
| `Dunkirk` | 250 | back_rounded | front_unrounded (+1.13) |
| `Sjögren` | 246 | front_rounded | front_unrounded (+3.50) |
| `Spezia` | 245 | front_unrounded | back_unrounded (+6.79) |
| `Yahyâ` | 244 | front_unrounded | back_unrounded (+2.56) |
| `Huston` | 237 | back_unrounded | back_unrounded (+0.65) |
| `Salâh` | 236 | back_unrounded | back_unrounded (+5.00) |
| `Ignacio` | 235 | back_unrounded | back_rounded (+2.51) |
| `Endemol` | 230 | back_unrounded | front_rounded (+2.40) |
| `Ingolstadt` | 229 | back_rounded | back_unrounded (+3.98) |
| `Okeanos` | 223 | back_unrounded | back_rounded (+4.00) |
| `Covent` | 219 | back_unrounded | front_unrounded (+1.95) |
| `Drina` | 219 | front_unrounded | back_unrounded (+4.72) |
| `Malte` | 219 | front_unrounded | front_unrounded (+5.89) |
| `Melvin` | 219 | front_unrounded | front_unrounded (+3.10) |
| `Brenton` | 218 | front_unrounded | back_rounded (+0.31) |
| `Dimitar` | 218 | front_unrounded | back_unrounded (+3.93) |
| `Gravatar` | 218 | front_unrounded | back_unrounded (+3.18) |
| `Justine` | 218 | front_unrounded | front_unrounded (+2.48) |
| `Kenobi` | 218 | front_unrounded | front_unrounded (+3.29) |

### Random 15 Mid/Tail Sample

| Lemma | Freq | Qwen Harmony | Bilge Harmony (gen_margin) |
|---|---|---|---|
| `Babak` | 113 | back_unrounded | back_unrounded (+5.40) |
| `Pamfilya` | 206 | back_unrounded | back_unrounded (+6.06) |
| `Durban` | 206 | back_unrounded | back_unrounded (+2.95) |
| `Mansfield` | 181 | back_unrounded | back_unrounded (+2.23) |
| `Paddington` | 145 | back_unrounded | back_unrounded (+2.03) |
| `Bangladesh` | 142 | back_unrounded | front_unrounded (+0.14) |
| `McKinsey` | 105 | front_unrounded | front_unrounded (+3.05) |
| `Vinton` | 95 | front_unrounded | back_rounded (+1.90) |
| `Foreo` | 207 | front_unrounded | back_rounded (+4.39) |
| `Sedna` | 99 | back_unrounded | back_unrounded (+6.81) |
| `Prusias` | 149 | back_unrounded | back_unrounded (+5.31) |
| `Kurosawa` | 77 | back_unrounded | back_unrounded (+3.40) |
| `Milena` | 91 | front_unrounded | back_unrounded (+6.32) |
| `Isabela` | 80 | back_unrounded | back_unrounded (+4.82) |
| `Adamo` | 100 | back_rounded | back_rounded (+5.50) |

## 6. Bucket 1C — Rescued Proper Nouns (from Queue B) (Total: 86)

### Top 40

| Canonical | Raw Input | Freq | Bilge Harmony (gen_margin) |
|---|---|---|---|
| `Kerîme` | `kerîme` | 321 | front_unrounded (+3.97) |
| `Meltemköy` | `meltemköy` | 219 | front_rounded (+4.46) |
| `Beles` | `beles` | 210 | front_unrounded (+2.77) |
| `Santralistanbul` | `santralistanbul` | 199 | back_rounded (+4.95) |
| `Eksisözlük` | `eksisozluk` | 195 | front_rounded (+2.53) |
| `Erda` | `erda` | 179 | back_unrounded (+4.27) |
| `Bılen` | `bılen` | 167 | front_unrounded (+2.80) |
| `Kemâli` | `kemâli` | 167 | front_unrounded (+3.70) |
| `Ojeda` | `ojeda` | 163 | back_unrounded (+4.50) |
| `Şanlıdeniz` | `şanlıdeniz` | 162 | front_unrounded (+4.27) |
| `Arcaajans` | `arcaajans` | 154 | back_unrounded (+3.52) |
| `Altınkent` | `altınkent` | 136 | front_unrounded (+6.19) |
| `MemurlarNet` | `memurlarnet` | 136 | front_unrounded (+6.78) |
| `SinemaTürk` | `sinematürk` | 127 | front_rounded (+2.71) |
| `Philco` | `philco` | 116 | back_rounded (+2.86) |
| `Pimapen` | `pimapenler` | 113 | front_unrounded (+4.63) |
| `Oovoo` | `oovoo` | 110 | back_rounded (+3.78) |
| `Jobrapido` | `jobrapido` | 108 | back_rounded (+2.23) |
| `Resadiye` | `resadiye` | 108 | front_unrounded (+6.50) |
| `Fatayat` | `fatayat` | 107 | back_unrounded (+2.00) |
| `Batmintona` | `batmintona` | 106 | back_unrounded (+3.39) |
| `Clomid` | `clomid` | 104 | front_unrounded (+3.47) |
| `Duphaston` | `duphaston` | 104 | back_unrounded (+1.02) |
| `Cumhuriyetköy` | `cumhuriyetkoy` | 99 | front_rounded (+4.84) |
| `Arabelle` | `arabelleğe` | 92 | front_unrounded (+0.78) |
| `İvaro` | `lvaro` | 92 | back_rounded (+5.02) |
| `Nagato` | `nagato` | 88 | back_rounded (+6.14) |
| `İzleTürkçe` | `izletürkçe` | 85 | front_unrounded (+4.29) |
| `Subardağı` | `subardağı` | 83 | back_unrounded (+2.40) |
| `Ceryan` | `ceryan` | 82 | back_unrounded (+3.79) |
| `Ekders` | `ekders` | 81 | front_unrounded (+3.09) |
| `Monocytogenes` | `monocytogenes` | 81 | front_unrounded (+0.50) |
| `Çamlıcaya` | `çamlıcaya` | 81 | back_unrounded (+2.84) |
| `MaviDesign` | `mavidesign` | 80 | back_unrounded (+2.72) |
| `Profitgid` | `profitgid` | 76 | front_unrounded (+2.53) |
| `Altınada` | `altınada` | 75 | back_unrounded (+5.20) |
| `Güvercintepe` | `güvercintepeye` | 75 | front_unrounded (+5.96) |
| `MIUI` | `miui` | 75 | front_unrounded (+3.44) |
| `IslamicChat` | `islamichat` | 73 | front_unrounded (+1.79) |
| `Kurusoğan` | `kurusoğan` | 73 | back_unrounded (+4.21) |

### Random 15 Mid/Tail Sample

| Canonical | Raw Input | Freq | Bilge Harmony (gen_margin) |
|---|---|---|---|
| `Ykkönen` | `ykkönen` | 59 | front_unrounded (+2.96) |
| `Amcaoğulları` | `amcaoğulları` | 63 | back_unrounded (+3.29) |
| `Makinsan` | `makinsan` | 58 | back_unrounded (+4.53) |
| `Şegül` | `şegül` | 53 | front_rounded (+3.10) |
| `Nûra` | `nûra` | 63 | back_unrounded (+4.20) |
| `Cerevisiae` | `cerevisiae` | 72 | front_unrounded (+3.78) |
| `Izzy` | `izzy` | 65 | front_unrounded (+6.34) |
| `Kavakpınar` | `kavakpınardan` | 58 | back_unrounded (+4.85) |
| `Kentvideo` | `kentvideo` | 61 | back_rounded (+3.66) |
| `Kursunoğlu` | `kursunoglu` | 51 | back_rounded (+3.88) |
| `Turanhaber` | `turanhaber` | 66 | front_unrounded (+5.15) |
| `Şefaköy` | `sefakoy` | 64 | front_rounded (+3.99) |
| `VCRedist` | `vcredist` | 51 | front_unrounded (+2.44) |
| `MemurHaber` | `memurhaber` | 68 | front_unrounded (+3.78) |
| `Lucchese` | `lucchese` | 71 | front_unrounded (+2.90) |

## 7. Bucket 2A — TDK-Compatible Scientific / Modern Turkish Lemmas (Total: 2,037)

### Top 40

| Lemma | POS | Freq | Bilge LP | Attributes (Bilge) |
|---|---|---|---|---|
| `nöroplastisite` | Noun | 162 | -35.44 | — |
| `önceliklendirmek` | Verb | 120 | -36.50 | — |
| `homoloji` | Noun | 76 | -37.59 | — |
| `homeostaz` | Noun | 50 | -38.40 | — |
| `kompostlama` | Noun | 172 | -39.13 | — |
| `interpolasyon` | Noun | 55 | -39.16 | — |
| `biyobelirteç` | Noun | 85 | -39.26 | — |
| `resetlemek` | Verb | 157 | -39.26 | — |
| `endüktans` | Noun | 138 | -39.31 | — |
| `ekserji` | Noun | 87 | -39.41 | — |
| `takson` | Noun | 82 | -39.68 | — |
| `gradyan` | Noun | 226 | -39.70 | — |
| `lokus` | Noun | 66 | -39.80 | — |
| `zanaatkarlık` | Noun | 121 | -39.96 | — |
| `komünyon` | Noun | 70 | -39.96 | — |
| `metinlerarasılık` | Noun | 63 | -40.01 | — |
| `motiv` | Noun | 54 | -40.01 | — |
| `optoelektronik` | Adjective | 169 | -40.12 | — |
| `turboşarj` | Noun | 156 | -40.37 | — |
| `anjiyogenez` | Noun | 51 | -40.43 | — |
| `komorbidite` | Noun | 64 | -40.46 | — |
| `triyaj` | Noun | 198 | -40.54 | — |
| `kategorizasyon` | Noun | 121 | -40.57 | — |
| `reaktivite` | Noun | 57 | -40.60 | — |
| `entegral` | Adjective | 72 | -40.61 | InverseHarmony |
| `öfori` | Noun | 212 | -40.64 | — |
| `telomer` | Noun | 215 | -40.70 | — |
| `halefiyet` | Noun | 208 | -40.72 | NoVoicing |
| `tahminleme` | Noun | 202 | -40.77 | — |
| `entalpi` | Noun | 116 | -40.77 | — |
| `istah` | Noun | 99 | -40.81 | — |
| `bozon` | Noun | 54 | -40.85 | — |
| `ligand` | Noun | 125 | -40.92 | — |
| `tokenizasyon` | Noun | 204 | -40.97 | — |
| `ilizyon` | Noun | 102 | -40.98 | — |
| `hikayeleştirme` | Noun | 107 | -40.98 | — |
| `kolestaz` | Noun | 137 | -41.00 | — |
| `fonogram` | Noun | 110 | -41.05 | — |
| `etkilenim` | Noun | 79 | -41.06 | — |
| `afinite` | Noun | 107 | -41.07 | — |

### Random 15 Mid/Tail Sample

| Lemma | POS | Freq | Bilge LP | Attributes (Bilge) |
|---|---|---|---|---|
| `sisplatin` | Noun | 75 | -47.58 | — |
| `kriptolama` | Noun | 121 | -44.23 | — |
| `metakrilat` | Noun | 103 | -47.39 | NoVoicing |
| `himâye` | Noun | 87 | -52.25 | — |
| `gland` | Noun | 156 | -47.26 | — |
| `galete` | Noun | 59 | -49.53 | — |
| `krokan` | Noun | 182 | -46.46 | — |
| `metus` | Noun | 75 | -51.72 | — |
| `nefy` | Noun | 154 | -43.12 | — |
| `vulkanize` | Verb | 103 | -50.85 | — |
| `denatüre` | Adjective | 162 | -48.29 | — |
| `mahküm` | Adjective | 270 | -48.97 | — |
| `hazz` | Noun | 114 | -44.66 | — |
| `karaagaç` | Noun | 81 | -54.96 | — |
| `çabas` | Noun | 219 | -53.55 | — |

## 8. Bucket 2B — Universal-Only Loanwords (Total: 102)

### Top 40

| Lemma | POS | Freq | Bilge LP | Attributes (Bilge) |
|---|---|---|---|---|
| `aliasing` | Noun | 61 | -38.47 | — |
| `siberpunk` | Noun | 175 | -40.74 | NoVoicing |
| `insurtech` | Noun | 68 | -42.86 | — |
| `enum` | Noun | 69 | -42.92 | — |
| `bullying` | Noun | 86 | -43.79 | — |
| `permafrost` | Noun | 74 | -43.86 | NoVoicing |
| `scraping` | Noun | 61 | -43.90 | — |
| `infotainment` | Noun | 53 | -44.10 | NoVoicing |
| `katharsis` | Noun | 112 | -44.16 | — |
| `netmask` | Noun | 53 | -44.21 | NoVoicing |
| `spinoff` | Noun | 61 | -44.36 | — |
| `pullback` | Noun | 60 | -44.42 | NoVoicing |
| `tuktuk` | Noun | 69 | -44.66 | — |
| `ekstrüder` | Noun | 96 | -45.08 | — |
| `pint` | Noun | 54 | -45.20 | NoVoicing |
| `timezone` | Noun | 54 | -45.22 | — |
| `playlists` | Noun | 57 | -45.25 | — |
| `kubectl` | Noun | 65 | -45.39 | — |
| `avatars` | Noun | 75 | -45.46 | — |
| `cmdlet` | Noun | 68 | -45.55 | NoVoicing |
| `callback` | Noun | 70 | -45.81 | NoVoicing |
| `puşi` | Noun | 83 | -46.30 | — |
| `likelihood` | Noun | 66 | -46.44 | — |
| `loopback` | Noun | 82 | -46.60 | NoVoicing |
| `acronym` | Noun | 53 | -46.83 | — |
| `timestamp` | Noun | 51 | -46.89 | NoVoicing |
| `upvote` | Noun | 64 | -46.89 | — |
| `minibus` | Noun | 83 | -47.01 | InverseHarmony |
| `sitcom` | Noun | 378 | -47.03 | — |
| `iptables` | Noun | 54 | -47.04 | — |
| `antidamping` | Adjective | 76 | -47.05 | — |
| `backtesting` | Noun | 70 | -47.09 | — |
| `ibeacon` | Noun | 57 | -47.15 | — |
| `sashimi` | Noun | 88 | -47.20 | — |
| `hreflang` | Noun | 88 | -47.21 | — |
| `teenager` | Noun | 76 | -47.37 | — |
| `pubs` | Noun | 57 | -47.39 | — |
| `parasailing` | Noun | 89 | -47.42 | — |
| `demotive` | Verb | 56 | -47.43 | — |
| `elearning` | Noun | 56 | -47.45 | — |

### Random 15 Mid/Tail Sample

| Lemma | POS | Freq | Bilge LP | Attributes (Bilge) |
|---|---|---|---|---|
| `vcpu` | Noun | 82 | -49.57 | — |
| `folding` | Noun | 62 | -48.00 | — |
| `dagen` | Noun | 62 | -50.76 | — |
| `intake` | Noun | 57 | -48.93 | — |
| `backing` | Noun | 50 | -53.58 | — |
| `tablespoon` | Noun | 62 | -51.25 | — |
| `smilies` | Noun | 54 | -51.19 | — |
| `lighter` | Noun | 56 | -49.46 | — |
| `igtv` | Noun | 54 | -50.80 | — |
| `spool` | Noun | 62 | -48.34 | — |
| `trotting` | Noun | 59 | -51.71 | — |
| `heatsink` | Noun | 53 | -47.89 | NoVoicing |
| `smoothies` | Noun | 70 | -47.62 | — |
| `shortcode` | Noun | 59 | -51.39 | — |
| `iceberg` | Noun | 84 | -48.50 | — |

## 9. Bucket 2C — Rescued Base Lemmas (from Inflected Queue A/B) (Total: 1,406)

### Top 40

| Lemma | POS | Source | Bilge LP | Attributes |
|---|---|---|---|---|
| `biyomimetik` | Noun | rescued_from_queue_a | -35.69 | — |
| `mekan` | Noun | rescued_from_inflected | -37.41 | — |
| `zeka` | Noun | rescued_from_inflected | -37.54 | — |
| `çokkültürlülük` | Noun | rescued_from_queue_a | -37.64 | — |
| `fasya` | Noun | rescued_from_inflected | -37.95 | — |
| `mobbing` | Noun | rescued_from_inflected | -38.00 | — |
| `manifold` | Noun | rescued_from_inflected | -38.38 | — |
| `fitness` | Noun | rescued_from_inflected | -38.48 | — |
| `patogenez` | Noun | rescued_from_inflected | -38.68 | — |
| `faktöriyel` | Noun | rescued_from_queue_a | -38.91 | — |
| `mikrobiyom` | Noun | rescued_from_inflected | -39.06 | — |
| `stabilite` | Noun | rescued_from_inflected | -39.19 | — |
| `transhümanizm` | Noun | rescued_from_queue_a | -39.21 | — |
| `elastisite` | Noun | rescued_from_queue_a | -39.22 | — |
| `cihad` | Noun | rescued_from_inflected | -39.24 | — |
| `nomofobi` | Noun | rescued_from_queue_a | -39.35 | — |
| `permakültür` | Noun | rescued_from_queue_a | -39.45 | — |
| `hashtag` | Noun | rescued_from_inflected | -39.49 | — |
| `podcast` | Noun | rescued_from_inflected | -39.52 | InverseHarmony, NoVoicing |
| `hemostaz` | Noun | rescued_from_queue_a | -39.56 | — |
| `graviton` | Noun | rescued_from_queue_a | -39.85 | — |
| `şikayet` | Noun | rescued_from_inflected | -39.91 | NoVoicing |
| `tensör` | Noun | rescued_from_queue_a | -40.00 | — |
| `hikaye` | Noun | rescued_from_inflected | -40.18 | — |
| `chatbot` | Noun | rescued_from_inflected | -40.22 | NoVoicing |
| `depersonalizasyon` | Noun | rescued_from_queue_a | -40.23 | — |
| `kuark` | Noun | rescued_from_inflected | -40.25 | NoVoicing |
| `presbiyopi` | Noun | rescued_from_queue_a | -40.27 | — |
| `praksis` | Noun | rescued_from_queue_a | -40.30 | — |
| `fedakarlık` | Noun | rescued_from_inflected | -40.32 | — |
| `hermeneutik` | Noun | rescued_from_queue_a | -40.33 | — |
| `tendinit` | Noun | rescued_from_inflected | -40.45 | NoVoicing |
| `minimizasyon` | Noun | rescued_from_inflected | -40.49 | — |
| `mikrofinans` | Noun | rescued_from_queue_a | -40.51 | — |
| `inkar` | Noun | rescued_from_inflected | -40.56 | — |
| `imkansızlık` | Noun | rescued_from_inflected | -40.61 | — |
| `kaynaklamak` | Verb | rescued_from_inflected | -40.67 | — |
| `zekat` | Noun | rescued_from_inflected | -40.70 | InverseHarmony, NoVoicing |
| `mikroelektronik` | Noun | rescued_from_queue_a | -40.71 | — |
| `sahâbe` | Noun | rescued_from_inflected | -40.79 | — |

### Random 15 Mid/Tail Sample

| Lemma | POS | Source | Bilge LP | Attributes |
|---|---|---|---|---|
| `hümanistik` | Noun | rescued_from_queue_a | -47.47 | NoVoicing |
| `mürid` | Noun | rescued_from_inflected | -43.66 | — |
| `nazm` | Noun | rescued_from_queue_a | -46.57 | — |
| `inkılâp` | Noun | rescued_from_inflected | -44.31 | — |
| `farkedilmemek` | Verb | rescued_from_inflected | -48.69 | — |
| `ilâç` | Noun | rescued_from_inflected | -47.27 | — |
| `konveksiyonel` | Noun | rescued_from_queue_a | -49.74 | — |
| `cumhurbaşkan` | Noun | rescued_from_queue_a | -53.77 | — |
| `solfasol` | Noun | rescued_from_queue_a | -48.50 | — |
| `ampül` | Noun | rescued_from_inflected | -45.50 | — |
| `pıtırcık` | Noun | rescued_from_queue_a | -48.60 | — |
| `kürsî` | Noun | rescued_from_queue_a | -48.40 | — |
| `tamoksifen` | Noun | rescued_from_queue_a | -46.28 | — |
| `kitâb` | Noun | rescued_from_queue_a | -47.06 | — |
| `daham` | Noun | rescued_from_inflected | -54.32 | — |

## 10. Bucket 3A — Missed Single-Word / Circumflex REPs (Bilge delta > 0) (Total: 2,219)

### Top 40

| Input (`^lhs$`) | Correction | Freq | Bilge Delta |
|---|---|---|---|
| `arefe` | `arife` | 2278 | +2.24 |
| `güçü` | `gücü` | 385 | +4.93 |
| `demsil` | `temsil` | 382 | +15.22 |
| `külodu` | `külotu` | 379 | +3.50 |
| `katater` | `kateter` | 364 | +3.39 |
| `yazisi` | `yazısı` | 356 | +6.92 |
| `sahane` | `şahane` | 347 | +3.64 |
| `geçiçi` | `geçici` | 341 | +4.04 |
| `liyakata` | `liyakate` | 320 | +2.24 |
| `siyâset` | `siyaset` | 269 | +9.49 |
| `cihân` | `cihan` | 261 | +5.25 |
| `hâne` | `hane` | 259 | +5.04 |
| `hayâtı` | `hayatı` | 253 | +11.67 |
| `târihî` | `tarihi` | 239 | +17.45 |
| `âyete` | `ayete` | 239 | +8.25 |
| `hidâyete` | `hidayete` | 238 | +7.07 |
| `âlemîn` | `alemin` | 236 | +9.20 |
| `kilodu` | `külotu` | 216 | +4.02 |
| `alcak` | `alçak` | 215 | +3.18 |
| `deligine` | `deliğine` | 214 | +1.91 |
| `heycanla` | `heyecanla` | 211 | +6.42 |
| `savasta` | `savaşta` | 205 | +7.47 |
| `erezyon` | `erozyon` | 201 | +8.42 |
| `hastahaneler` | `hastaneler` | 201 | +7.56 |
| `bilgile` | `bilgiyle` | 200 | +7.60 |
| `atilan` | `atılan` | 198 | +7.04 |
| `yatakda` | `yatakta` | 197 | +4.22 |
| `tuuna` | `tuşa` | 189 | +8.19 |
| `hakikata` | `hakikate` | 185 | +5.86 |
| `toplulas` | `toplulaş` | 184 | +8.36 |
| `koter` | `kotar` | 184 | +2.69 |
| `müttefiği` | `müttefiki` | 182 | +2.93 |
| `hucum` | `hücum` | 180 | +3.97 |
| `durmus` | `durmuş` | 176 | +3.84 |
| `cemaatı` | `cemaati` | 169 | +1.37 |
| `kısm` | `kısım` | 168 | +6.51 |
| `azalir` | `azalır` | 158 | +6.95 |
| `okumus` | `okumuş` | 155 | +5.20 |
| `biliyon` | `milyon` | 141 | +7.74 |
| `holdıng` | `holding` | 140 | +14.53 |

### Random 15 Mid/Tail Sample

| Input (`^lhs$`) | Correction | Freq | Bilge Delta |
|---|---|---|---|
| `uretilen` | `üretilen` | 80 | +12.39 |
| `aralannda` | `aralarında` | 71 | +5.31 |
| `kullancıları` | `kullanıcıları` | 66 | +9.05 |
| `değl` | `değil` | 71 | +14.05 |
| `kaynatilir` | `kaynatılır` | 53 | +9.04 |
| `gölcüge` | `gölcüğe` | 58 | +0.43 |
| `olusturarak` | `oluşturarak` | 64 | +11.79 |
| `sensr` | `sensör` | 67 | +12.45 |
| `alisverise` | `alışverişe` | 60 | +16.22 |
| `prno` | `porno` | 83 | +6.26 |
| `gozlerinin` | `gözlerinin` | 67 | +7.11 |
| `makinesı` | `makinesi` | 86 | +13.58 |
| `adindaki` | `adındaki` | 61 | +9.46 |
| `burdaydı` | `buradaydı` | 56 | +11.07 |
| `icimdeki` | `içimdeki` | 65 | +2.04 |

## 11. Bucket 3B — Missed Compound-Split REPs (Bilge delta > 0) (Total: 207)

### Top 40

| Input (`^lhs$`) | Correction | Freq | Bilge Delta |
|---|---|---|---|
| `kısmende` | `kısmen de` | 402 | +6.74 |
| `gayette` | `gayet de` | 365 | +2.23 |
| `kişininde` | `kişinin de` | 196 | +4.21 |
| `aşagıda` | `aşağı da` | 177 | +5.41 |
| `hastayatak` | `hasta yatak` | 172 | +7.00 |
| `rengide` | `rengi de` | 135 | +1.36 |
| `paketkabartma` | `paket kabartma` | 127 | +9.36 |
| `kırksekiz` | `kırk sekiz` | 127 | +1.73 |
| `kaşığıtoz` | `kaşığı toz` | 125 | +6.30 |
| `oradada` | `orada da` | 120 | +4.97 |
| `bundada` | `bunda da` | 106 | +3.43 |
| `unutmaki` | `unutmak ki` | 98 | +6.58 |
| `sebebiendokrin` | `sebebi endokrin` | 97 | +11.19 |
| `olmuyormu` | `olmuyor mu` | 90 | +2.89 |
| `farkediyoruz` | `fark ediyoruz` | 89 | +3.67 |
| `halkoylamas` | `halk oylaması` | 88 | +11.65 |
| `kızkardeşini` | `kız kardeşini` | 88 | +5.89 |
| `haftasonunun` | `hafta sonunun` | 88 | +0.99 |
| `başgösterdi` | `baş gösterdi` | 88 | +0.54 |
| `biliyorumki` | `biliyorum ki` | 86 | +5.65 |
| `baktımda` | `baktım da` | 86 | +4.46 |
| `katagoride` | `kategori de` | 86 | +0.59 |
| `gerekmezmi` | `gerekmez mi` | 85 | +3.96 |
| `habercizgi` | `haber çizgisi` | 84 | +10.34 |
| `yaşarmıyım` | `yaşar mıyım` | 83 | +5.04 |
| `ikiyüzelli` | `iki yüz elli` | 83 | +1.29 |
| `üçbuçuk` | `üç buçuk` | 82 | +5.11 |
| `olurki` | `olur ki` | 82 | +2.89 |
| `ediyormu` | `ediyor mu` | 81 | +3.79 |
| `edilsede` | `edilse de` | 81 | +3.01 |
| `terkederken` | `terk ederken` | 81 | +2.20 |
| `gösteriyorki` | `gösteriyor ki` | 80 | +8.52 |
| `yokmuydu` | `yok muydu` | 80 | +3.34 |
| `zorundamıyım` | `zorunda mıyım` | 80 | +3.07 |
| `terkedildiği` | `terk edildiği` | 80 | +1.01 |
| `hizlisaat` | `hızlı saat` | 79 | +15.62 |
| `bileğerlendirerek` | `bile değerlendirerek` | 79 | +4.56 |
| `başetmeye` | `baş etmeye` | 79 | +4.37 |
| `söylermisin` | `söyler misin` | 79 | +1.46 |
| `istiyormusun` | `istiyor musun` | 78 | +9.51 |

### Random 15 Mid/Tail Sample

| Input (`^lhs$`) | Correction | Freq | Bilge Delta |
|---|---|---|---|
| `ayırdetmek` | `ayırt etmek` | 73 | +3.71 |
| `arkadaşıda` | `arkadaşı da` | 66 | +6.66 |
| `indirimkodu` | `indirim kodu` | 53 | +10.50 |
| `olayıda` | `olayı da` | 63 | +3.57 |
| `nasilda` | `nasıl da` | 56 | +7.88 |
| `değilmisiniz` | `değil misiniz` | 60 | +6.94 |
| `kendilerininde` | `kendilerinin de` | 50 | +6.98 |
| `bilimadamlarından` | `bilim adamlarından` | 58 | +3.35 |
| `yapabilirmisiniz` | `yapabilir misiniz` | 68 | +4.02 |
| `yurtdı` | `yurt dışı` | 64 | +11.20 |
| `otuzaltı` | `otuz altı` | 68 | +4.11 |
| `olmazmıydı` | `olmaz mıydı` | 65 | +0.45 |
| `yetmişiki` | `yetmiş iki` | 54 | +2.32 |
| `sizlerele` | `sizlere de` | 54 | +9.53 |
| `yerdede` | `yerde de` | 53 | +3.15 |

## 12. Bucket 3C — Proper-Case / Apostrophe REPs (Bilge delta > 0) (Total: 99)

### Top 40

| Input (`^lhs$`) | Correction | Freq | Bilge Delta |
|---|---|---|---|
| `allahü` | `Allah` | 5956 | +8.28 |
| `davud` | `Davut` | 2901 | +0.04 |
| `diyarbak` | `Diyarbakır` | 832 | +11.36 |
| `diyarbakir` | `Diyarbakır` | 692 | +8.98 |
| `sariyer` | `Sarıyer` | 380 | +2.96 |
| `firat` | `Fırat` | 305 | +5.50 |
| `bilisim` | `Bilişim` | 300 | +3.51 |
| `ıman` | `İman` | 273 | +3.02 |
| `allahû` | `Allah` | 270 | +8.57 |
| `bağdad` | `Bağdat` | 216 | +6.55 |
| `sıemens` | `Siemens` | 215 | +13.44 |
| `guinnes` | `Guinness` | 208 | +5.47 |
| `beyoglu` | `Beyoğlu` | 206 | +4.05 |
| `beyazit` | `Beyazıt` | 200 | +2.85 |
| `indiana` | `Indiana` | 199 | +6.72 |
| `hatipoglu` | `Hatipoğlu` | 193 | +5.29 |
| `konyasypor` | `Konyaspor` | 191 | +23.62 |
| `oguzhan` | `Oğuzhan` | 187 | +2.07 |
| `kuds` | `Kudüs` | 184 | +6.86 |
| `sıvas` | `Sivas` | 176 | +6.18 |
| `abdusselam` | `Abdüsselam` | 175 | +1.21 |
| `coskun` | `Coşkun` | 174 | +0.40 |
| `tüvturk` | `TÜVTÜRK` | 169 | +5.28 |
| `corlu` | `Çorlu` | 168 | +0.68 |
| `alah` | `Allah` | 165 | +5.61 |
| `allâhu` | `Allah` | 163 | +17.97 |
| `safak` | `Şafak` | 157 | +4.83 |
| `selehattin` | `Selahattin` | 155 | +8.53 |
| `ramazân` | `Ramazan` | 154 | +6.95 |
| `tatlises` | `Tatlıses` | 154 | +0.70 |
| `haşan` | `Hasan` | 153 | +3.47 |
| `ozturk` | `Öztürk` | 150 | +3.20 |
| `ulas` | `Ulaş` | 150 | +1.86 |
| `ozkan` | `Özkan` | 146 | +4.88 |
| `abdülazîz` | `Abdülaziz` | 142 | +4.61 |
| `cıtroen` | `Citroen` | 141 | +16.87 |
| `adapazari` | `Adapazarı` | 141 | +2.35 |
| `davutoglu` | `Davutoğlu` | 139 | +6.81 |
| `sabanc` | `Sabancı` | 137 | +2.83 |
| `ozdemir` | `Özdemir` | 137 | +1.38 |

### Random 15 Mid/Tail Sample

| Input (`^lhs$`) | Correction | Freq | Bilge Delta |
|---|---|---|---|
| `bektas` | `Bektaş` | 90 | +3.03 |
| `istabul` | `İstanbul` | 46 | +4.25 |
| `süleymân` | `Süleyman` | 70 | +8.51 |
| `ısmail` | `İsmail` | 93 | +2.41 |
| `mehmetcik` | `Mehmetçik` | 97 | +5.52 |
| `dervis` | `Derviş` | 111 | +3.37 |
| `kubra` | `Kübra` | 120 | +1.16 |
| `azerbeycan` | `Azerbaycan` | 79 | +5.92 |
| `türkye` | `Türkiye` | 81 | +9.03 |
| `illinois` | `Illinois` | 122 | +2.11 |
| `eylulde` | `Eylül'de` | 56 | +5.87 |
| `yucel` | `Yücel` | 126 | +2.40 |
| `ısmi` | `İsmi` | 120 | +3.11 |
| `ıslam` | `İslam` | 118 | +6.44 |
| `aııah` | `Allah` | 64 | +17.55 |

## 13. Bucket 3D — TDK Circumflex / Triage REPs (Bilge delta <= 0) (Total: 95)

### Top 40

| Input (`^lhs$`) | Proposed Correction | Freq | Bilge Delta |
|---|---|---|---|
| `pekala` | `pekâlâ` | 5876 | -2.67 |
| `kabe` | `Kâbe` | 2861 | -0.96 |
| `sûrette` | `surette` | 269 | -1.43 |
| `nazli` | `Nazlı` | 210 | -3.88 |
| `başaşağı` | `baş aşağı` | 190 | -1.48 |
| `busra` | `Büşra` | 176 | -2.84 |
| `resullullah` | `Resûlullah` | 168 | -2.34 |
| `villareal` | `Villarreal` | 166 | -1.27 |
| `muhafazakarları` | `muhafazakârları` | 132 | -2.07 |
| `nestle` | `Nestlé` | 129 | -0.64 |
| `rustem` | `Rüstem` | 117 | -1.25 |
| `aysegul` | `Ayşegül` | 101 | -1.43 |
| `sevket` | `Şevket` | 100 | -0.02 |
| `kabeye` | `Kâbe'ye` | 99 | -0.30 |
| `acibadem` | `Acıbadem` | 96 | -0.59 |
| `kaşif` | `kâşif` | 94 | -0.68 |
| `isigin` | `ışığını` | 90 | -0.14 |
| `göziçi` | `gözü içi` | 88 | -1.61 |
| `zekatlarını` | `zekâtlarını` | 88 | -1.29 |
| `kacta` | `kaçta` | 87 | -0.43 |
| `yararmı` | `yarar mı` | 81 | -1.78 |
| `yakt` | `yaktı` | 79 | -2.26 |
| `yakip` | `yakıp` | 79 | -1.78 |
| `kabusla` | `kâbusla` | 78 | -4.53 |
| `istirahatgahı` | `istirahatgâhı` | 78 | -2.38 |
| `hengam` | `hengâm` | 78 | -0.90 |
| `halkali` | `Halkalı` | 76 | -0.26 |
| `zekanı` | `zekânı` | 75 | -4.12 |
| `yazarid` | `yazarıydı` | 74 | -1.64 |
| `evlıyım` | `evliyim` | 73 | -0.44 |
| `karşıkarşıya` | `karşı karşıya` | 72 | -2.70 |
| `hazirda` | `hazırda` | 72 | -0.49 |
| `parami` | `paramı` | 71 | -0.44 |
| `okuyupta` | `okuyup ta` | 70 | -7.47 |
| `şikayetinizle` | `şikâyetinizle` | 70 | -3.97 |
| `aglaya` | `ağlaya` | 70 | -1.92 |
| `yeralması` | `yer alması` | 70 | -0.43 |
| `yalayip` | `yalayıp` | 69 | -1.00 |
| `gardrobu` | `gardırobu` | 69 | -0.74 |
| `kitapkurdu` | `kitap kurdu` | 69 | -0.55 |

### Random 15 Mid/Tail Sample

| Input (`^lhs$`) | Proposed Correction | Freq | Bilge Delta |
|---|---|---|---|
| `nciliği` | `İnciliği` | 65 | -1.28 |
| `siyesine` | `siyasına` | 51 | -0.34 |
| `müracatları` | `müracaatları` | 52 | -2.27 |
| `vekalete` | `vekâlete` | 55 | -3.85 |
| `kazanmı` | `kazan mı` | 53 | -3.73 |
| `secerek` | `seçerek` | 67 | -0.74 |
| `alacakt` | `alacaktı` | 58 | -0.74 |
| `yetmi` | `yetmiş` | 51 | -1.45 |
| `isbu` | `işbu` | 50 | -1.59 |
| `zekadaki` | `zekâdaki` | 55 | -0.77 |
| `sentetaz` | `sentaz` | 54 | -2.08 |
| `eveli` | `evveli` | 61 | -1.08 |
| `zirı` | `zırı` | 54 | -0.24 |
| `icli` | `içli` | 68 | -2.45 |
| `tuzakıyor` | `tuzaklıyor` | 66 | -0.39 |

## 14. Bucket 4 — Rejected Spam / Foreign / Noise Top Examples

- **Queue A (`spam_gambling_or_noise`: `1,463`):** `Prof` (202839), `Iron` (3192), `Maks` (2818), `Hilbet` (2225), `Vitor` (2177), `Andr` (1389), `Frig` (1371), `Kocadon` (1217), `Payturka` (986), `Tümbet` (977), `Fethuş` (903), `Altındakızılay` (898), `Kriptopay` (854), `Bankas` (820), `Kullanakla` (820), `Maçkolik` (340), `Tensor` (336), `Fotospor` (327), `Hazbet` (311), `Lordiz` (310), `Meksan` (270), `Betgar` (269), `Pkkya` (261), `İlitam` (253), `Bakbak` (252), `Doğaka` (252), `Anadrol` (228), `Beğenbeğen` (224), `Kgaö` (222), `Kürdüyle` (221)
- **Queue B (`foreign_spam_or_slang`: `1,546`):** `rınd` (362), `rında` (360), `eyin` (353), `mizin` (343), `rinden` (319), `yumu` (318), `mizi` (314), `alkislarlayasiyorum` (312), `halukarda` (296), `lıdır` (261), `mizde` (259), `mize` (237), `bosaldım` (218), `alalim` (217), `diam` (214), `lıca` (207), `ullarda` (201), `mıştı` (197), `imis` (187), `biriki` (185), `lann` (184), `tostpost` (181), `cabeza` (178), `tosbaya` (178), `sızce` (174), `allıkır` (173), `şusu` (171), `madı` (168), `bitiyo` (166), `befl` (163)

## 15. Concrete Step 11 Phase 11B Application Plan (Pending User Approval)

1. **`lexicons/custom_names.json` (`ProperNoun` additions):**
   - Curate and add audited `proper_noun_turkish` (**3,620**), clean `proper_noun_foreign` (**3,949**), and valid `proper_noun_missed` (**86**) — all starting uppercase, 0 gambling/generic English spam.
   - Tag foreign/rare entities with `NoSuggest` so Top-1/Top-5 typo suggestions remain clean while recognition coverage (`trwiki`, `Proper Nouns`) jumps sharply.
2. **`lexicons/modern_turkish_lexicon.json` (`tdk_compatible` + `universal_only` + attributes):**
   - Hand-audit and curate clean scientific/medical/academic/modern base lemmas from `tdk_compatible` (**2,037**), `rescued_base_lemmas` (**1,406**), and clean `universal_only` (**102**, stripping any English `-s` plurals/non-Turkish words).
   - Apply Bilge-verified `InverseHarmony` and `NoVoicing` attributes (with explicit manual guard on `-ik` adjectives), preserving strict `tdk` vs `universal` profile separation.
3. **`lexicons/extra_rep_rules.json` (Strict Audited `REP` Allowlist):**
   - Add curated genuine TDK corrections from Buckets 3A–3D (single-word typos, circumflex fixes like `pekala -> pekâlâ` / `kabe -> Kâbe` / `kaşif -> kâşif`, compound splits excluding bad `ta` splits like `okuyup ta`, and high-value inflected ASCII proper-noun typos).
4. **Full Build & Clean Verification Gate:**
   - Run `python tools/build.py --compile-base`, add morphological regression unit tests in `tests/test_morphology.py`, run `pytest -v`, and run ALL clean benchmarks (`Mukayese V1/V2 Clean`, `Deep Affixation`, `Proper Nouns`, `Abbreviations`, `Benchmark v3`, `trwiki`) read-only with `max_workers=4`.

---

## 16. Phase 11B Applied & Benchmark Verification

### Applied Additions (`tools/apply_step11.py`, Zero Benchmark Leakage)
| Target Lexicon | Added / Breakdown | Safety Guards & Attributes | Total Entries |
|---|---|---|---:|
| `lexicons/custom_names.json` | **`+6,525`** (`3,307` Turkish, `3,194` foreign, `24` rescued) | All uppercase, `NoSuggest`; dropped `166` non-alpha/hatted, `66` ASCII twins, `57` case-suffix collisions (`Sivasa`, `Ömere`, `Çelikin`, `Öztürkün`), `40` existing, `24` benchmark/fold exclusions (`Ibrahim`, `Kusadası`, `Turgulu`, `Billa`, `Ethan`, `Kartay`, etc.) | `16,484` |
| `lexicons/modern_turkish_lexicon.json` | **`+416`** (`361` TDK + `55` universal-only) | `NoSuggest`; Bilge-verified **`23` `InverseHarmony`** + **`59` `NoVoicing`**; excluded unhatted circumflex twins, edit-1 typos, 2-word merges, and colliding `-mak` verbs (`önceliklendirmek`, `ağırlıklandırmak`; kept `önceliklendirme` as Noun) | `824` |
| `lexicons/extra_rep_rules.json` | **`+412`** (`36` circumflex/TDK, `144` single-word, `154` compound splits, `78` proper-case) | Every `lhs` rejected & every `rhs` token accepted by `tr.dic`; includes `pekala→pekâlâ`, `kabe→Kâbe`, `kaşif→kâşif`, `arefe→arife`, `liyakata→liyakate`, `müttefiği→müttefiki`, `kısmende→kısmen_de`, `gayette→gayet_de`, `diyarbakir→Diyarbakır` | `2,717` |

### Compiled Profiles & Unit Tests
- **`python tools/build.py --compile-base`**: `Validation passed (0 warning(s))`
  - **`universal` (root & `dist/turkspell-universal`)**: `148,423` `.dic` entries (`8.74 MB`), `1.26 MB` `.aff`, `9.99 MB` total (`+7,058` entries over Step 10)
  - **`tdk` (`dist/turkspell-tdk`)**: `134,936` `.dic` entries (`7.82 MB`), `1.33 MB` `.aff`, `9.15 MB` total
  - **`dd` (`dist/turkspell-dd`)**: `143,079` `.dic` entries (`8.32 MB`), `1.26 MB` `.aff`, `9.58 MB` total
- **`pytest -v` (`universal`)**: **`92 passed, 332 subtests passed in 47.06s`** (including new `test_step11_lexicon_entities_and_reps`)
- **`TURKSPELL_DICT=dist/turkspell-tdk/tr pytest -v -k test_step11`**: **`1 passed`** (verifies `sitcom`/`siberpunk`/`podcast` remain rejected on strict `tdk` while TDK lemmas & REPs pass)

### Clean Benchmarks (Step 10 → Step 11, Read-Only, `max_workers=4`)
| Clean Benchmark Suite [Profile] | Precision | Recall | F1 | Top-1 | Top-5 | FP → FP | FN → FN |
|---|---:|---:|---:|---:|---:|---|---|
| **Mukayese V1 (Clean)** [`univ`] | `99.57% → 99.57%` | `99.98% → 99.98%` | `99.77% → 99.77%` | `74.10% → 74.10%` | `97.60% → 97.60%` | `19 → 19` | `1 → 1` |
| **Mukayese V2 (Clean)** [`univ`] | `99.55% → 99.55%` | `100.00% → 100.00%` | `99.77% → 99.77%` | `65.10% → 65.00%` (`-0.10`) | `77.40% → 77.20%` | `22 → 22` | `0 → 0` |
| **Abbreviations (Combined)** [`univ`] | `100.00% → 100.00%` | `82.20% → 82.20%` | `90.23% → 90.23%` | `64.83% → 64.83%` | `69.07% → 69.07%` | `0 → 0` | `42 → 42` |
| **Proper Nouns (Combined)** [`univ`] | `100.00% → 100.00%` | `74.23% → 74.23%` | `85.21% → 85.21%` | `71.80% → 71.80%` | `73.60% → 73.60%` | `0 → 0` | `385 → 385` |
| **Deep Affixation** [`univ`] | `100.00% → 100.00%` | `100.00% → 100.00%` | `100.00% → 100.00%` | `78.40% → 78.30%` (`-0.10`) | `85.30% → 85.20%` | `0 → 0` | `0 → 0` |
| **Benchmark v3 (Flagship TDK)** [`univ`] | `99.88% → 99.88%` | `98.70% → 98.70%` | `99.28% → 99.28%` | `80.40% → 80.50%` (**`+0.10`**) | `93.70% → 93.70%` | `61 → 61` | `650 → 651` |
| **Benchmark v3 (Flagship TDK)** [`tdk`] | `99.88% → 99.88%` | `99.97% → 99.97%` | `99.93% → 99.93%` | `81.80% → 81.90%` (**`+0.10`**) | `95.20% → 95.30%` (**`+0.10`**) | `61 → 61` | `13 → 14` |
| **Benchmark v3 (Dual-Standard / DD)** [`dd`] | `99.67% → 99.67%` | `98.70% → 98.70%` | `99.18% → 99.18%` | `80.10% → 80.30%` (**`+0.20`**) | `93.30% → 93.40%` (**`+0.10`**) | `162 → 162` | `650 → 651` |
| **Benchmark v3 (Overgen Traps)** [`univ/tdk/dd`] | `100.00% → 100.00%` | `100.00% → 100.00%` | `100.00% → 100.00%` | — | — | `0 → 0` | `0 → 0` |
| **Corpus Coverage (`trwiki`)** [`univ`] | `88.08% → 88.14%` (**`+0.07`**) | `78.71% → 78.88%` (**`+0.18`**) | `83.13% → 83.26%` (**`+0.13`**) | — | — | `7,904 → 7,838` unrec (`-66`) | — |

Notes:
- On `Benchmark v3 (Flagship TDK)`, `morpho_agglutination` Top-1 improved `80.11% → 80.66%` (`+0.55 pp`) and Top-5 improved `96.69% → 97.24%` (`+0.55 pp`).
- The single `+1` FN on `v3` (`13 → 14` on `tdk`, `650 → 651` on `univ`/`dd`) is `Turgulu'nun`, matched via the legitimate Turkish surname `Turgul` (`st:Turgul`) + 3sg possessive `-u'nun` vs gold typo target `Turgutlu'nun`.
