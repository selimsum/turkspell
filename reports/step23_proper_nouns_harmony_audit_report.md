# Step 23A — Proper-Noun Grammar, Flag-Leak & Harmony Audit (Review-Only)

> **Zero benchmark leakage.** Review-only audit over `dist/turkspell-tdk`, `dist/turkspell-universal`, `lexicons/`, `build/generate_grammar_rules.py`, and FineWeb-2 frequencies. No tracked files modified.

## Modal Compute Summary
- **Bilge-9B-base (L4 pure log-prob):** `13,244/13,244` sentences in `57.2s` (wall `80.3s`), **\$0.0178**
- **Qwen4-35B-A3B-FP8 (H100):** `1,434/1,434` items (`init_partial=0`, `retry_fail=0`), wall `174.8s`, **\$0.1918**
- **Step 23A Total:** **\$0.2096** | Cumulative Steps 0–23A: **~\$10.37 / \$30.00** (**~\$19.63** remaining)

---

## Track 1 — Deterministic Grammar & `BRAND_FLAG_MAP` Bugs
1. **`pF*` wildcard-dot harmony & hiatus bug (`build/generate_grammar_rules.py`):**
   - Affects **`14,537` TDK / `14,595` Universal** front-harmony proper nouns (allows `*Ahmet'a`, `*Ahmet'ı`, `*Ahmet'ın`, `*İzmir'a`, `*Türkiye'e`, `*Ali'i`).
   - Rules: `pFN` (6), `pFY` (2), `pFA` (2).
2. **`pB*` / `pO*` `[eıiEİ]` hiatus bug:**
   - Affects **`508` `ı/i`-final TDK proper nouns** (allows `*Ağrı'a`, `*Polatlı'a`, etc.). Sample: `Adaklı, Adaları, Adalı, Adapazarı, Adası, Ahırlı, Ajansı, Akyapı, Akyazı, Akımı, Akşamyıldızı, Alacaatlı`.
3. **`COPULAS_PROP` unconditional `'dI`/`'tI`/`'dIr`/`'tIr` voicing bug:**
   - Allows `*Ahmet'di` and `*Ali'ti` across all 4 harmony families (`pBC=16`, `pOC=16`, `pFC=16`, `pUC=16`).
4. **`BRAND_FLAG_MAP` `L1`/`L2` plain-locative leak (`tools/build.py`):**
   - Entries with `L1`/`L2`: `Apple, Google, Twitter, VMware, YouTube, iPad, iPhone` (accepts `*Googleda`, `*Appleda`, `*Twitterda`, `*YouTubeda`, `*iPhoneda`, `*iPadde`).

---

## Track 2 — Capitalized Plain-Case Heads Without Proper Apostrophe Flags (`760`)
- Verdict breakdown: `{'true_derived_no_apos': 600, 'common_noun_keep': 72, 'root_proper_needs_apos': 88}`
- **`root_proper_needs_apos` (Qwen4):** `88` (`Bilge apos_delta > 0` consensus: **`34`**, `Bilge <= 0`: `54`)

Top 35 `root_proper_needs_apos` (Bilge `apos_delta > 0` consensus):
| Lemma | `cap_freq` | `lower_freq` | `in_tdk_words` | `Bilge Δ` | Note |
| :--- | ---: | ---: | :---: | ---: | :--- |
| `Turgutlu` | 5,534 | 98 | True | +1.89 | District name in İzmir province |
| `Kumluca` | 3,495 | 137 | True | +1.96 | Antalya district name, not common noun |
| `Reyhanlı` | 3,369 | 43 | True | +1.37 | Hatay district name ending in -lı |
| `Sungurlu` | 2,747 | 47 | True | +1.95 | District name ending in -lu |
| `Armutlu` | 1,738 | 118 | True | +4.38 | District name in Bursa province |
| `Çubuklu` | 1,664 | 721 | True | +0.84 | District name in Ankara, needs apostrophe |
| `Muratlı` | 1,655 | 12 | True | +1.26 | District name in Osmaniye province |
| `Saruhanlı` | 1,648 | 13 | True | +0.01 | Saruhanlı is a Turkish district name |
| `Maraşlı` | 1,543 | 83 | True | +2.48 | Maraşlı is a district/place name |
| `Kirazlı` | 1,483 | 174 | False | +3.47 | Kirazlı is a district/place name |
| `Güllüce` | 1,361 | 2 | False | +3.98 | Güllüce is a village/place name |
| `Şirince` | 1,309 | 63 | False | +5.63 | Şirince is a village/place name |
| `Söğütlü` | 1,284 | 46 | True | +1.87 | Söğütlü is a district/place name |
| `Kaleli` | 1,245 | 70 | False | +0.04 | District/place name ending in -li |
| `Kaşgarlı` | 925 | 7 | False | +0.80 | Kaşgarlı Mahmut; surname +li |
| `Karakoyunlu` | 917 | 8 | True | +0.70 | Historical Turkic dynasty name |
| `Karahanlı` | 805 | 11 | True | +0.87 | Historical dynasty name +li |
| `Bahçekapılı` | 803 | 1 | False | +0.57 | District name in İstanbul |
| `Tuncelili` | 719 | 7 | True | +0.83 | Place name Tunceli + -li suffix |
| `Gülerce` | 683 | 5 | False | +5.18 | Derived from proper name Güler |
| `Halepçe` | 679 | 8 | False | +1.64 | Place name Halepçe, not TDK word |
| `İmranlı` | 485 | 23 | True | +3.35 | Sivas district name ending in -lı |
| `Burdurlu` | 354 | 73 | True | +1.26 | İl district name ending in -lu |
| `İsabeyli` | 267 | 1 | False | +1.35 | İsabeyli district name, needs apostrophe |
| `Bilecikli` | 205 | 8 | True | +5.64 | District name; needs apostrophe |
| `Kırcali` | 187 | 1 | False | +6.17 | Place name; needs apostrophe |
| `Karabüklü` | 176 | 46 | True | +2.98 | Village/place name; needs apostrophe |
| `Erkanlı` | 173 | 9 | False | +1.96 | Surname/place name; needs apostrophe |
| `Özdemirci` | 128 | 1 | False | +2.31 | Turkish surname; needs apostrophe |
| `Özekinci` | 78 | 0 | False | +0.07 | Proper surname; needs apostrophe |
| `Mülkiyeli` | 66 | 23 | True | +3.38 | District name in Antalya; needs apostrophe |
| `Bursalılık` | 0 | 0 | True | +0.19 | From proper noun Bursa (city) |
| `Eskimoca` | 0 | 0 | True | +5.21 | Village/town name in Istanbul Sarıyer |
| `Şimalli` | 0 | 0 | True | +2.00 | Place name ending in -li |

Top 15 `root_proper_needs_apos` where Bilge `<= 0` (needs manual check):
| Lemma | `cap_freq` | `in_tdk_words` | `Bilge Δ` | Note |
| :--- | ---: | :---: | ---: | :--- |
| `Aydınlı` | 11,163 | True | -3.88 | District name ending in -lı |
| `Ilıcalı` | 8,228 | False | -4.52 | District name in Muğla province |
| `Salihli` | 5,147 | True | -4.72 | District name in Manisa province |
| `Palace` | 5,008 | False | -8.73 | Brand/place name, not TDK common noun |
| `Alice` | 4,285 | False | -2.00 | Foreign name/place, not a Turkish demonym |
| `Yahyalı` | 3,359 | True | -0.44 | Kayseri district name ending in -lı |
| `Canikli` | 3,218 | False | -5.05 | Aydın district name, not common noun |
| `Çukurca` | 2,981 | True | -4.23 | District name; çukurca is adjective |
| `Vinci` | 2,652 | False | -8.14 | Italian proper name; needs apostrophe |
| `Ortaca` | 2,642 | True | -1.72 | District name; ortaca is adverb |
| `Tunca` | 2,464 | False | -4.04 | River/place name; not a common noun |
| `Alaca` | 2,391 | True | -4.35 | District name; alaca is adjective |
| `İpekçi` | 2,350 | True | -3.90 | Surname; ipekçi is common noun |
| `Cumali` | 2,321 | False | -1.35 | Personal name; needs apostrophe |
| `Kadirli` | 2,279 | True | -6.38 | District name ending in -li |

---

## Track 3 — Dual-Case Proper-Noun Leaks (`481`: `48` direct dual-flag + `433` proper-dominant lowercase twins)
- Breakdown: `{'direct_dual_flag_cap|genuine_common_noun_keep_lower': 47, 'direct_dual_flag_cap|proper_only_purge_lower': 1, 'proper_dominant_lower_twin|archaic_or_rare_common_nosuggest': 12, 'proper_dominant_lower_twin|genuine_common_noun_keep_lower': 94, 'proper_dominant_lower_twin|proper_only_purge_lower': 327}`
- Direct dual-flag `proper_only_purge_lower`: **`1`**
- Lowercase twin `proper_only_purge_lower`: **`327`** (`in_tdk_words=False`: `148`, `in_tdk_words=True`: `179`)
- Lowercase twin `archaic_or_rare_common_nosuggest`: `12`

Direct dual-flag `proper_only_purge_lower` (all):
| Lemma | `cap_freq` | `lower_freq` | `in_tdk_words` | Note |
| :--- | ---: | ---: | :---: | :--- |
| `Hdmi` | 101 | 238 | False | Acronym HDMI, not common noun |

Top 40 lowercase twin `proper_only_purge_lower`:
| Cap / Lower | `cap_freq` | `lower_freq` | `in_tdk_words` | `in_dd_words` | Note |
| :--- | ---: | ---: | :---: | :---: | :--- |
| `Hz` / `hz` | 118,037 | 2,588 | False | False | Abbreviation Hz (Hazretleri), needs cap |
| `Mahmut` / `mahmut` | 38,088 | 617 | False | True | Person name, never common noun |
| `Meral` / `meral` | 21,482 | 574 | False | True | Person name, not a common noun |
| `Kızılay` / `kızılay` | 21,191 | 892 | False | True | Brand/organization name (Turkish Red Crescent) |
| `Melih` / `melih` | 15,108 | 483 | False | True | Person name, not a common noun |
| `Tuna` / `tuna` | 14,829 | 487 | False | True | River name, proper noun only |
| `Kaan` / `kaan` | 13,866 | 692 | False | True | Person name, not a common noun |
| `King` / `king` | 13,198 | 2,002 | False | True | English word/brand, not Turkish common |
| `Selin` / `selin` | 9,631 | 1,643 | False | True | Person name; selin not common noun |
| `İskender` / `iskender` | 9,577 | 793 | False | True | Person name (Alexander), not common noun |
| `Gökçen` / `gökçen` | 9,333 | 521 | False | True | Person name/surname, not common noun |
| `Buda` / `buda` | 7,627 | 6,945 | False | True | Proper name (Buda peninsula/person) |
| `Medine` / `medine` | 7,181 | 255 | False | True | City name (Medina), not common noun |
| `Pekin` / `pekin` | 7,122 | 114 | False | True | City name (Beijing); adverb is separate |
| `Ferdi` / `ferdi` | 6,976 | 5,805 | False | True | Proper name only, no common noun |
| `Benz` / `benz` | 6,652 | 161 | False | False | Brand name; TDK entry is chemical |
| `Atay` / `atay` | 6,475 | 237 | False | True | Proper name only, no common noun |
| `Tarhan` / `tarhan` | 6,149 | 55 | False | True | Proper name only, no common noun |
| `Aytaç` / `aytaç` | 5,548 | 47 | False | True | Proper name only, no common noun |
| `Hazal` / `hazal` | 5,297 | 390 | False | True | Proper name only, no common noun |
| `Şahan` / `şahan` | 4,052 | 154 | False | True | Proper name only, no common noun |
| `Eray` / `eray` | 3,918 | 159 | False | True | Proper name only, no common noun |
| `TrBet` / `trbet` | 3,761 | 422 | False | False | Brand name, not a common noun |
| `Trbet` / `trbet` | 3,761 | 422 | False | False | Brand name, not a common noun |
| `Aral` / `aral` | 3,504 | 380 | False | True | Proper name (month/name), no common |
| `Gürel` / `gürel` | 3,446 | 68 | False | True | Proper name only, no common noun |
| `Safa` / `safa` | 3,446 | 836 | False | True | Proper name; Arabic loan, not common |
| `Ertem` / `ertem` | 3,439 | 52 | False | True | Proper name only, no common noun |
| `Tiflis` / `tiflis` | 3,278 | 32 | False | True | City name Tiflis, not common noun |
| `Cavcav` / `cavcav` | 2,894 | 42 | False | True | Proper name, not TDK common noun |
| `Akdemir` / `akdemir` | 2,855 | 30 | False | True | Proper name, not common noun |
| `Ataç` / `ataç` | 2,666 | 200 | False | True | Proper name, not TDK common noun |
| `Gencer` / `gencer` | 2,602 | 35 | False | True | Proper name, not common noun |
| `Sevr` / `sevr` | 2,580 | 117 | False | True | Place name (Sèvres), not common noun |
| `Hüsrev` / `hüsrev` | 2,569 | 39 | False | True | Proper name, not common noun |
| `Madonna` / `madonna` | 2,517 | 168 | False | True | Brand/person name, not common noun |
| `Evran` / `evran` | 2,440 | 51 | False | True | District name, not common noun |
| `Göcek` / `göcek` | 2,207 | 54 | False | True | Town name, not common noun |
| `Ülgen` / `ülgen` | 2,156 | 16 | False | True | Proper name, not common noun |
| `Arkın` / `arkın` | 2,048 | 405 | False | True | Proper name, not common noun |

---

## Track 4 — Proper-Noun Harmony & Silent-`e` Audit (`2,500` Bilge-scored → Qwen4 cross-check)
- Qwen4 evaluated: `193` | Verdicts: `{'confirm_harmony': 175, 'uncertain': 17, 'dual_harmony_ok': 1}`
- **New Bilge+Qwen4 consensus overrides:** **`72`**
- **Existing override revision candidates (Bilge+Qwen4 both disagree with existing):** **`10`**
- Silent-`e` confirmed (`silent_e=true`): `38` | Non-silent (`false` among cands): `14`

`BRAND_FLAG_MAP` entries:
| Brand | Current | Existing Override | Bilge Best (Δ) | Qwen4 Verdict / Harmony | `silent_e` | Note |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `Google` | `MULTI:B+F` | `` | `B` (2.56) | `confirm_harmony` / `B` | `True` | Pronounced gúgıl; silent-e back-unrounded |
| `Apple` | `MULTI:B+F` | `` | `B` (5.53) | `confirm_harmony` / `B` | `True` | Pronounced epıl; silent-e back-unrounded |
| `YouTube` | `MULTI:O+F` | `` | `O` (3.00) | `confirm_harmony` / `O` | `True` | Pronounced yu-túb; silent-e back-rounded |
| `Twitter` | `MULTI:B+F` | `` | `B` (3.68) | `dual_harmony_ok` / `F` | `False` | English short i; front-unrounded |
| `VMware` | `F` | `` | `F` (0.61) | `confirm_harmony` / `F` | `True` | Silent-e brand; front-unrounded harmony |

Top 40 New Consensus Harmony Overrides (Bilge == Qwen4 != Current):
| Lemma | Current | New Harmony | `Bilge Δ` | `silent_e` | `cap_freq` | Note |
| :--- | :---: | :---: | ---: | :---: | ---: | :--- |
| `Google` | `MULTI:B+F` | **`B`** | 2.56 | `True` | 160,425 | Pronounced gúgıl; silent-e back-unrounded |
| `Apple` | `MULTI:B+F` | **`B`** | 5.53 | `True` | 80,841 | Pronounced epıl; silent-e back-unrounded |
| `YouTube` | `MULTI:O+F` | **`O`** | 3.00 | `True` | 64,236 | Pronounced yu-túb; silent-e back-rounded |
| `Vodafone` | `F` | **`O`** | 1.64 | `True` | 21,435 | Pronounced vodofón; silent-e back-rounded |
| `Manchester` | `F` | **`B`** | 3.94 | `False` | 17,320 | English æ → back-unrounded class |
| `Chrome` | `F` | **`O`** | 1.45 | `True` | 16,503 | Silent final e; krôm → back-rounded |
| `PlayStation` | `F` | **`B`** | 2.55 | `False` | 16,047 | Final 'on' back-unrounded in Turkish |
| `TikTok` | `F` | **`O`** | 3.20 | `False` | 15,863 | Final 'ok' back-rounded in Turkish |
| `Renault` | `F` | **`O`** | 5.54 | `False` | 13,694 | French final 't' silent; o → back-rounded |
| `Skype` | `F` | **`B`** | 1.53 | `True` | 8,713 | Silent final e; skayp → back-unrounded |
| `Stephen` | `F` | **`B`** | 2.27 | `False` | 7,408 | English ɛ → back-unrounded class |
| `Marvel` | `F` | **`B`** | 2.00 | `False` | 6,452 | English ɑː → back-unrounded class |
| `Geforce` | `F` | **`O`** | 2.21 | `True` | 5,603 | Pronounced cee-force; silent-e back-rounded |
| `IoT` | `MULTI:O+F` | **`O`** | 2.77 | `False` | 4,651 | Pronounced eye-oh-tee; back-rounded o |
| `Fortune` | `F` | **`O`** | 3.61 | `True` | 4,297 | Pronounced forchın; silent-e back-rounded |
| `Oracle` | `F` | **`B`** | 4.18 | `True` | 3,905 | Pronounced /ɔːrəkəl/; silent final e |
| `Roger` | `F` | **`B`** | 2.24 | `True` | 3,786 | Pronounced /rɒdʒər/; silent final e |
| `Python` | `O` | **`B`** | 2.53 | `False` | 3,737 | Pronounced /paɪθɒn/; back unrounded |
| `Acer` | `F` | **`B`** | 1.89 | `True` | 3,658 | Pronounced /eɪsər/; silent final e |
| `Mbps` | `MULTI:B+F` | **`F`** | 4.40 | `False` | 3,650 | Pronounced /mɪbps/; front unrounded |
| `Rf` | `B` | **`F`** | 1.74 | `False` | 3,430 | Pronounced /ar ef/; front unrounded |
| `Tm` | `B` | **`F`** | 1.01 | `False` | 3,263 | Pronounced /ti ɛm/; front unrounded |
| `Monster` | `F` | **`B`** | 1.29 | `False` | 2,711 | Pronounced 'monstır', back unrounded |
| `Guy` | `O` | **`B`** | 1.88 | `False` | 2,610 | Pronounced 'gay', back unrounded |
| `Claude` | `F` | **`O`** | 1.56 | `True` | 2,574 | Pronounced 'kod', silent-e back-rounded |
| `GmbH` | `MULTI:B+F` | **`F`** | 2.46 | `False` | 2,518 | German 'Ge-Em-Be', front unrounded |
| `Starbucks` | `O` | **`B`** | 4.06 | `False` | 2,513 | Pronounced 'starbaks', back unrounded |
| `Miles` | `F` | **`B`** | 1.89 | `False` | 2,452 | Pronounced 'maylz', back unrounded |
| `Avengers` | `F` | **`B`** | 4.14 | `False` | 2,292 | Pronounced 'avıncırs', back unrounded |
| `Youtuber` | `F` | **`B`** | 3.59 | `False` | 2,237 | Pronounced 'yutubır', back unrounded |
| `Razer` | `F` | **`B`** | 2.06 | `False` | 2,236 | Pronounced 'reyzır', back unrounded |
| `Jacob` | `O` | **`B`** | 2.59 | `False` | 2,085 | Pronounced 'ceykep', back unrounded |
| `CoV` | `MULTI:O+F` | **`O`** | 1.46 | `False` | 2,035 | Pronounced 'ko-vi', back-rounded |
| `McLaren` | `F` | **`B`** | 1.21 | `False` | 2,028 | Pronounced 'maklaren', back unrounded |
| `DDoS` | `MULTI:O+F` | **`O`** | 3.80 | `False` | 1,874 | Pronounced 'di-di-oes', back-rounded |
| `Seattle` | `F` | **`B`** | 5.32 | `True` | 1,841 | Silent-e; pronounced sıtl, back-unrounded |
| `Jules` | `F` | **`O`** | 1.26 | `True` | 1,764 | Silent-e; pronounced cuuls, back-rounded |
| `Florence` | `F` | **`B`** | 2.16 | `True` | 1,666 | Silent-e; pronounced florens, back-unrounded |
| `Tinder` | `F` | **`B`** | 2.37 | `False` | 1,650 | Pronounced tinder; back-unrounded e |
| `Hammer` | `F` | **`B`** | 4.34 | `False` | 1,612 | Pronounced hammer; back-unrounded e |

Existing Override Revision Candidates (all):
| Lemma | Existing | Bilge Best (Δ) | Qwen4 Harmony | `silent_e` | `cap_freq` | Note |
| :--- | :---: | :---: | :---: | :---: | ---: | :--- |
| `Simon` | `B` | `O` (0.17) | **`O`** | `False` | 5,628 | Pronounced saymon; back-rounded o |
| `Miller` | `B` | `F` (1.19) | **`F`** | `False` | 4,390 | Pronounced miller; front-unrounded e |
| `Secret` | `B` | `F` (0.56) | **`F`** | `False` | 3,984 | Pronounced /siːkrɪt/; front unrounded |
| `Johnny` | `F` | `B` (0.06) | **`B`** | `False` | 3,737 | Pronounced /dʒɒni/; back unrounded |
| `Earth` | `U` | `B` (0.34) | **`B`** | `False` | 2,890 | Pronounced /ɜːrθ/; back unrounded |
| `Rachel` | `B` | `F` (0.28) | **`F`** | `False` | 2,768 | Pronounced 'Reychıl', front unrounded |
| `Charlotte` | `O` | `B` (2.92) | **`B`** | `True` | 2,240 | Pronounced 'şarlot'/'şarlıt', back |
| `Morrison` | `B` | `O` (0.35) | **`O`** | `False` | 934 | Pronounced morison; back-rounded |
| `Ramsay` | `F` | `B` (0.00) | **`B`** | `False` | 917 | Pronounced ramsey; back-unrounded |
| `Busbud` | `B` | `O` (0.34) | **`O`** | `False` | 696 | Both syllables back-rounded u |
