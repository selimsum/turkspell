# Turkspell Step 1 Audit: Full FineWeb-2 + Bilge-9B-base

## 1. Corpus Sweep Summary
- **Shards Scanned**: 30 / 30 (`HuggingFaceFW/fineweb-2`, `tur_Latn/train`, `language_score >= 0.99`)
- **Documents Kept / Scanned**: 3,000,000 / 3,056,333
- **Total Tokens**: 1,122,732,988
- **Unique Lowercase Tokens (freq >= 5)**: 783,731
- **Bilge-9B-base L4 Scoring**: 29,944 sentences in 107.4s (load 114.8s)

## 2. Active `tr.dic` Lowercase Stem Frequency Buckets (for Step 2 `NOSUGGEST`)
- **Total Active Lowercase Stems**: 103,804
- **0 occurrences**: 29,086
- **1–2 occurrences**: 10,110
- **3–9 occurrences**: 10,182
- **10+ occurrences**: 54,426

## 3. Phonological & Morphotactic Audit Summary
| Category | Scored | Tier 1 (Corpus + Bilge Agree vs Hunspell) | Tier 2 (Low-Freq Bilge \|Δ\|>=4 vs Hunspell) |
|---|---:|---:|---:|
| `voicing` | 4,972 | 357 | 602 |
| `inverse_harmony` | 2,500 | 1,096 | 175 |
| `compound_p3sg` | 2,500 | 1,515 | 33 |
| `abbreviations` | 2,500 | 232 (best rejected) | 968 (total review) |

### Voicing / NoVoicing — Top Tier 1 Findings (showing up to 25 of 357)
| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |
|---|---|---:|---:|:---:|:---:|
| `büt` | `büdü` / `bütü` | 140 / 616,793 | -4.99 | `neither` | **`B`** |
| `çok` | `çoğu` / `çoku` | 233,897 / 82 | +6.25 | `both` | **`A`** |
| `sırat` | `sıradı` / `sıratı` | 168,682 / 295 | +4.51 | `B` | **`A`** |
| `kart` | `kardı` / `kartı` | 3,986 / 156,779 | -7.35 | `both` | **`B`** |
| `güç` | `gücü` / `güçü` | 146,563 / 477 | +7.22 | `both` | **`A`** |
| `bat` | `badı` / `batı` | 327 / 121,972 | -3.34 | `both` | **`B`** |
| `kot` | `kodu` / `kotu` | 91,718 / 9,288 | +10.80 | `both` | **`A`** |
| `mot` | `modu` / `motu` | 98,820 / 181 | +11.49 | `neither` | **`A`** |
| `millet` | `milledi` / `milleti` | 1 / 95,544 | -16.48 | `both` | **`B`** |
| `kayp` | `kaybı` / `kaypı` | 81,600 / 13 | +12.68 | `both` | **`A`** |
| `seç` | `seci` / `seçi` | 280 / 80,653 | -2.04 | `both` | **`B`** |
| `kayt` | `kaydı` / `kaytı` | 72,781 / 8 | +13.18 | `both` | **`A`** |
| `sık` | `sığı` / `sıkı` | 493 / 68,330 | -7.94 | `both` | **`B`** |
| `istek` | `isteği` / `isteki` | 66,983 / 47 | +7.46 | `both` | **`A`** |
| `ket` | `kedi` / `keti` | 55,534 / 672 | +5.35 | `both` | **`A`** |
| `bilet` | `biledi` / `bileti` | 44 / 55,150 | -13.79 | `both` | **`B`** |
| `suç` | `sucu` / `suçu` | 1,230 / 50,864 | -3.01 | `both` | **`B`** |
| `sevdik` | `sevdiği` / `sevdiki` | 43,075 / 8 | +5.43 | `both` | **`A`** |
| `vak` | `vağı` / `vakı` | 2 / 40,874 | -4.63 | `neither` | **`B`** |
| `süt` | `südü` / `sütü` | 44 / 39,358 | -12.68 | `both` | **`B`** |
| `list` | `lisdi` / `listi` | 2 / 37,543 | -10.38 | `neither` | **`B`** |
| `çak` | `çağı` / `çakı` | 31,639 / 3,079 | +3.06 | `both` | **`A`** |
| `dak` | `dağı` / `dakı` | 34,160 / 449 | +13.99 | `both` | **`A`** |
| `kut` | `kudu` / `kutu` | 141 / 33,603 | -4.55 | `both` | **`B`** |
| `teşkilat` | `teşkiladı` / `teşkilatı` | 0 / 31,423 | -15.08 | `both` | **`B`** |

### Voicing / NoVoicing — Top Tier 2 Findings (Low Corpus, Bilge |Δ|>=4, up to 15 of 602)
| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |
|---|---|---:|---:|:---:|:---:|
| `odontoblast` | `odontoblasdı` / `odontoblastı` | 0 / 0 | -22.58 | `A` | **`B`** |
| `içticaret` | `içticaredi` / `içticareti` | 0 / 0 | -21.96 | `A` | **`B`** |
| `kromoplast` | `kromoplasdı` / `kromoplastı` | 0 / 2 | -20.85 | `A` | **`B`** |
| `şûrayıdevlet` | `şûrayıdevledi` / `şûrayıdevleti` | 0 / 0 | -20.09 | `A` | **`B`** |
| `şekilperest` | `şekilperesdi` / `şekilperesti` | 0 / 0 | -19.70 | `A` | **`B`** |
| `ebmt` | `ebmdi` / `ebmti` | 0 / 0 | +19.53 | `neither` | **`A`** |
| `öntest` | `öntesdi` / `öntesti` | 0 / 3 | -18.11 | `A` | **`B`** |
| `makyavelist` | `makyavelisdi` / `makyavelisti` | 0 / 1 | -17.98 | `A` | **`B`** |
| `lumberjack` | `lumberjacğı` / `lumberjackı` | 0 / 0 | -17.69 | `neither` | **`B`** |
| `romanist` | `romanisdi` / `romanisti` | 0 / 0 | -17.22 | `A` | **`B`** |
| `şamanist` | `şamanisdi` / `şamanisti` | 0 / 2 | -17.08 | `A` | **`B`** |
| `panislavist` | `panislavisdi` / `panislavisti` | 0 / 0 | -16.81 | `A` | **`B`** |
| `hafifsıklet` | `hafifsıkledi` / `hafifsıkleti` | 0 / 0 | -16.65 | `A` | **`B`** |
| `reeksport` | `reekspordu` / `reeksportu` | 0 / 0 | -16.30 | `A` | **`B`** |
| `folklorist` | `folklorisdi` / `folkloristi` | 0 / 1 | -16.05 | `A` | **`B`** |

### InverseHarmony (Palatal-'l' & Loanwords) — Top Tier 1 Findings (showing up to 25 of 1096)
| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |
|---|---|---:|---:|:---:|:---:|
| `hayat` | `hayati` / `hayatı` | 43,345 / 444,964 | -8.48 | `both` | **`B`** |
| `insan` | `insani` / `insanı` | 44,328 / 316,028 | -3.79 | `both` | **`B`** |
| `meydan` | `meydani` / `meydanı` | 363 / 311,298 | -5.07 | `both` | **`B`** |
| `vart` | `varti` / `vartı` | 5,111 / 232,724 | -3.06 | `A` | **`B`** |
| `grup` | `grupü` / `grupu` | 31 / 206,253 | -5.20 | `neither` | **`B`** |
| `çocuk` | `çocukü` / `çocuku` | 3 / 197,513 | -7.65 | `neither` | **`B`** |
| `mark` | `marki` / `markı` | 405 / 162,553 | -3.42 | `both` | **`B`** |
| `kitab` | `kitabi` / `kitabı` | 3,679 / 158,661 | -4.10 | `both` | **`B`** |
| `hesab` | `hesabi` / `hesabı` | 783 / 152,948 | -7.71 | `both` | **`B`** |
| `kaynak` | `kaynaki` / `kaynakı` | 39 / 128,104 | -4.59 | `neither` | **`B`** |
| `vücut` | `vücutü` / `vücutu` | 127 / 118,009 | -5.79 | `neither` | **`B`** |
| `hurt` | `hurtü` / `hurtu` | 20 / 88,926 | -3.22 | `neither` | **`B`** |
| `sokak` | `sokaki` / `sokakı` | 7 / 88,925 | -5.21 | `neither` | **`B`** |
| `olacak` | `olacaki` / `olacakı` | 17 / 87,836 | -2.56 | `neither` | **`B`** |
| `iktidar` | `iktidari` / `iktidarı` | 143 / 77,757 | -6.42 | `both` | **`B`** |
| `toprak` | `topraki` / `toprakı` | 32 / 70,984 | -2.79 | `neither` | **`B`** |
| `sahn` | `sahni` / `sahnı` | 64,429 / 48 | +4.78 | `B` | **`A`** |
| `şark` | `şarki` / `şarkı` | 361 / 64,023 | -7.59 | `both` | **`B`** |
| `cevap` | `cevapi` / `cevapı` | 1,159 / 61,023 | -3.54 | `neither` | **`B`** |
| `cevab` | `cevabi` / `cevabı` | 1,106 / 59,224 | -5.27 | `both` | **`B`** |
| `yatak` | `yataki` / `yatakı` | 12 / 53,175 | -3.50 | `neither` | **`B`** |
| `kalp` | `kalpi` / `kalpı` | 46,194 / 121 | +2.57 | `neither` | **`A`** |
| `yolculuk` | `yolculukü` / `yolculuku` | 0 / 46,276 | -2.04 | `neither` | **`B`** |
| `kanat` | `kanati` / `kanatı` | 118 / 41,521 | -4.86 | `neither` | **`B`** |
| `çoğunluk` | `çoğunlukü` / `çoğunluku` | 0 / 40,676 | -4.31 | `neither` | **`B`** |

### InverseHarmony (Palatal-'l' & Loanwords) — Top Tier 2 Findings (Low Corpus, Bilge |Δ|>=4, up to 15 of 175)
| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |
|---|---|---:|---:|:---:|:---:|
| `kızıltoprak` | `kızıltopraki` / `kızıltoprakı` | 0 / 9 | -17.09 | `neither` | **`B`** |
| `behemehal` | `behemehali` / `behemehalı` | 0 / 0 | +16.90 | `B` | **`A`** |
| `savut` | `savutü` / `savutu` | 3 / 2 | -13.36 | `neither` | **`B`** |
| `yapıncak` | `yapıncaki` / `yapıncakı` | 0 / 7 | -13.11 | `neither` | **`B`** |
| `laos` | `laosü` / `laosu` | 0 / 6 | -12.38 | `neither` | **`B`** |
| `kayapınar` | `kayapınari` / `kayapınarı` | 0 / 5 | -11.85 | `neither` | **`B`** |
| `denon` | `denonü` / `denonu` | 0 / 8 | -11.06 | `neither` | **`B`** |
| `potuk` | `potukü` / `potuku` | 0 / 9 | -10.73 | `neither` | **`B`** |
| `dutluk` | `dutlukü` / `dutluku` | 0 / 8 | -10.00 | `neither` | **`B`** |
| `rusçuk` | `rusçukü` / `rusçuku` | 0 / 5 | -9.84 | `neither` | **`B`** |
| `bisfenol` | `bisfenolü` / `bisfenolu` | 0 / 6 | +9.73 | `B` | **`A`** |
| `duluk` | `dulukü` / `duluku` | 4 / 3 | -9.49 | `neither` | **`B`** |
| `saygon` | `saygonü` / `saygonu` | 0 / 8 | -9.49 | `neither` | **`B`** |
| `ubisoft` | `ubisoftü` / `ubisoftu` | 0 / 9 | -9.45 | `neither` | **`B`** |
| `karamuk` | `karamukü` / `karamuku` | 0 / 6 | -9.33 | `neither` | **`B`** |

### CompoundP3sg (Pronominal 'n') — Top Tier 1 Findings (showing up to 25 of 1515)
| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |
|---|---|---:|---:|:---:|:---:|
| `içerisi` | `içerisinde` / `içeriside` | 645,314 / 97 | +11.36 | `both` | **`A`** |
| `kendisi` | `kendisinde` / `kendiside` | 388,581 / 793 | +4.29 | `both` | **`A`** |
| `tarihi` | `tarihinde` / `tarihide` | 372,264 / 255 | +6.80 | `both` | **`A`** |
| `birbiri` | `birbirinde` / `birbiride` | 222,479 / 64 | +4.31 | `both` | **`A`** |
| `merkezi` | `merkezinde` / `merkezide` | 166,367 / 173 | +9.54 | `both` | **`A`** |
| `gözaltı` | `gözaltında` / `gözaltıda` | 129,679 / 110 | +3.53 | `both` | **`A`** |
| `yukarı` | `yukarında` / `yukarıda` | 111 / 117,317 | -8.99 | `both` | **`B`** |
| `toplantı` | `toplantında` / `toplantıda` | 176 / 95,467 | -9.46 | `both` | **`B`** |
| `dışarı` | `dışarında` / `dışarıda` | 230 / 90,728 | -9.82 | `both` | **`B`** |
| `saldırı` | `saldırında` / `saldırıda` | 195 / 70,890 | -7.61 | `both` | **`B`** |
| `başarı` | `başarında` / `başarıda` | 333 / 54,891 | -3.51 | `both` | **`B`** |
| `kamuoyu` | `kamuoyunda` / `kamuoyuda` | 51,514 / 17 | +11.92 | `both` | **`A`** |
| `yurtdışı` | `yurtdışında` / `yurtdışıda` | 49,344 / 19 | +13.46 | `both` | **`A`** |
| `dahili` | `dahilinde` / `dahilide` | 42,307 / 3,711 | +6.57 | `both` | **`A`** |
| `ekonomi` | `ekonominde` / `ekonomide` | 90 / 43,396 | -6.68 | `both` | **`B`** |
| `teknoloji` | `teknolojinde` / `teknolojide` | 182 / 41,486 | -5.05 | `both` | **`B`** |
| `cezaevi` | `cezaevinde` / `cezaevide` | 40,308 / 11 | +16.32 | `both` | **`A`** |
| `tedavi` | `tedavinde` / `tedavide` | 140 / 38,731 | -8.09 | `both` | **`B`** |
| `harici` | `haricinde` / `haricide` | 34,146 / 1,112 | +6.09 | `both` | **`A`** |
| `başvuru` | `başvurunda` / `başvuruda` | 430 / 31,649 | -7.10 | `both` | **`B`** |
| `başkaları` | `başkalarında` / `başkalarıda` | 30,962 / 64 | +7.38 | `both` | **`A`** |
| `kullanıcı` | `kullanıcında` / `kullanıcıda` | 166 / 30,433 | -2.09 | `both` | **`B`** |
| `enerji` | `enerjinde` / `enerjide` | 616 / 29,884 | -6.94 | `both` | **`B`** |
| `kurulu` | `kurulunda` / `kuruluda` | 29,091 / 49 | +4.62 | `both` | **`A`** |
| `havalimanı` | `havalimanında` / `havalimanıda` | 29,119 / 14 | +8.34 | `both` | **`A`** |

### CompoundP3sg (Pronominal 'n') — Top Tier 2 Findings (Low Corpus, Bilge |Δ|>=4, up to 15 of 33)
| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |
|---|---|---:|---:|:---:|:---:|
| `vezirköprü` | `vezirköpründe` / `vezirköprüde` | 0 / 8 | -13.13 | `neither` | **`B`** |
| `uluborlu` | `uluborlunda` / `uluborluda` | 0 / 9 | -13.00 | `neither` | **`B`** |
| `lamborghini` | `lamborghininde` / `lamborghinide` | 0 / 5 | -11.21 | `neither` | **`B`** |
| `saruhanlı` | `saruhanlında` / `saruhanlıda` | 0 / 8 | -10.55 | `neither` | **`B`** |
| `kutupyıldızı` | `kutupyıldızında` / `kutupyıldızıda` | 6 / 0 | +8.29 | `neither` | **`A`** |
| `mardinli` | `mardinlinde` / `mardinlide` | 0 / 7 | -8.10 | `neither` | **`B`** |
| `ardahanlı` | `ardahanlında` / `ardahanlıda` | 0 / 6 | -7.94 | `neither` | **`B`** |
| `çiçeksepeti` | `çiçeksepetinde` / `çiçeksepetide` | 7 / 0 | +7.92 | `neither` | **`A`** |
| `mebdei` | `mebdeinde` / `mebdeide` | 7 / 0 | +7.26 | `neither` | **`A`** |
| `bitlisli` | `bitlislinde` / `bitlislide` | 0 / 7 | -6.86 | `neither` | **`B`** |
| `çamardı` | `çamardında` / `çamardıda` | 3 / 1 | +6.79 | `neither` | **`A`** |
| `lırası` | `lırasında` / `lırasıda` | 6 / 0 | +6.71 | `neither` | **`A`** |
| `manisalı` | `manisalında` / `manisalıda` | 0 / 8 | -6.58 | `neither` | **`B`** |
| `pazaryolu` | `pazaryolunda` / `pazaryoluda` | 3 / 0 | +6.52 | `neither` | **`A`** |
| `otlukbeli` | `otlukbelinde` / `otlukbelide` | 5 / 0 | +5.99 | `neither` | **`A`** |

### Abbreviations Locative Harmony Audit (Top 30 of 968)
| Abbrev | TDK | Corpus Inf Freq | Bilge Best (Margin) | Corpus Loc Best | Hunspell Accepted |
|---|:---:|---:|---|:---:|---|
| `TL` | ✅ | 132,402 | `'de` (+2.77) | `de` | `da, de` |
| `ABD` | ✅ | 193,952 | `'de` (+7.04) | `de` | `da, de` |
| `CHP` | — | 97,874 | `'de` (+8.59) | `de` | `de, te` |
| `AK` | ✅ | 85 | `'ta` (+2.11) | `—` | `da, de, ta, te` |
| `AKP` | — | 56,915 | `'de` (+5.72) | `de` | `da, de, ta, te` |
| `AB` | ✅ | 34,059 | `'de` (+5.22) | `de` | `da, de` |
| `Kur` | — | 87,015 | `'ta` (+0.08) | `—` | `da` |
| `MHP` | — | 38,008 | `'de` (+7.18) | `de` | `de, te` |
| `HDP` | — | 34,492 | `'de` (+7.39) | `de` | `de, te` |
| `is` | — | 18 | `'te` (+1.10) | `—` | `none` |
| `II` | — | 1,844 | `'de` (+3.06) | `de` | `da` |
| `GB` | ✅ | 5,767 | `'de` (+3.07) | `—` | `da, de, ta` |
| `FETÖ` | — | 42,414 | `'de` (+5.93) | `—` | `da, ta, te` |
| `PC` | — | 10,350 | `'de` (+4.34) | `de` | `de, te` |
| `TRT` | ✅ | 7,270 | `'de` (+6.62) | `de` | `de, te` |
| `gr` | — | 537 | `'de` (+0.30) | `—` | `da` |
| `SGK` | ✅ | 7,857 | `'da` (+3.50) | `da` | `da, de, ta, te` |
| `KPSS` | ✅ | 5,161 | `'de` (+3.83) | `de` | `de, te` |
| `KKTC` | ✅ | 15,214 | `'de` (+4.71) | `de` | `de, te` |
| `dk` | — | 855 | `'da` (+1.54) | `da` | `ta` |
| `III` | — | 983 | `'te` (+0.49) | `te` | `da` |
| `QR` | — | 10 | `'da` (+1.10) | `—` | `de` |
| `IP` | — | 1,333 | `'de` (+2.26) | `—` | `da, de, ta, te` |
| `MP` | — | 1,056 | `'de` (+3.11) | `de` | `de, te` |
| `AVM` | ✅ | 12,524 | `'de` (+4.62) | `de` | `da, de` |
| `TSK` | ✅ | 12,027 | `'da` (+1.69) | `da` | `da, de, ta, te` |
| `BTC` | — | 5,241 | `'de` (+4.97) | `de` | `de, te` |
| `Ar` | — | 303 | `'ta` (+0.47) | `—` | `da` |
| `PTT` | ✅ | 3,064 | `'de` (+4.75) | `de` | `de, te` |
| `TFF` | ✅ | 5,061 | `'de` (+4.21) | `de` | `de, te` |
