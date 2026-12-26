# Step 20 Phase 20A — `REP` Shadowing, Next-Tier FineWeb-2 `REP`s & Proper-Noun/Apostrophe Audit

> **Status:** Review-only Phase 20A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, `tests/`, or `README.md`).
> **Zero benchmark leakage:** Built exclusively from `fineweb2_full_vocab_freq.json.gz`, `step18_dev_suite.json`, `tdk_words.txt`, `dil_dernegi_words.txt`, `lexicons/`, and `dist/turkspell-*/tr.{aff,dic}`.

## 1. Modal Runs & Spend
| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |
|---|---|---|---:|---:|
| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `4421/4415` items (`retry_fail=0`) | `231.3s` | `\$0.2538` |
| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `4587/4587` sents | `34.7s` | `\$0.0077` |
| Modal CPU Ablation Sweep | 2 vCPU × `9` cfgs | `10,645` dev + `338` reg | `757.2s` | `\$0.1629` |
| **Step 20A Total** | — | — | — | **`\$0.4244`** |

**Cumulative Modal Spend (Steps 0–20A):** `\$9.49 / \$30.00` (~`\$20.51` remaining).

## 2. Track 1A — `REP` Ordering / Shadowing Audit
- **Universal `tr.aff`:** `9,337` total `REP`s; `5,075` anchored `^word$` rules sit after the first general rule; **`3,095`** potentially shadowed.
- **TDK `tr.aff`:** `11,915` total `REP`s; **`3,096`** potentially shadowed.

## 3. Modal CPU Ablation Sweep (10,645 Zero-Leakage Dev Pairs + 338 Regression)
| Config | Top-1 (%) | Δ T1 | Top-3 (%) | Top-5 (%) | MRR | Reg Pass | +REPs |
|---|---:|---:|---:|---:|---:|---:|---:|
| `combo_med_anchored` | **78.90%** | `+0.09` | 89.28% | 92.09% | 0.8447 | 338/338 | 1074 |
| `combo_strict_anchored` | **78.88%** | `+0.07` | 89.26% | 92.07% | 0.8445 | 338/338 | 1006 |
| `t1b_word_med` | **78.88%** | `+0.07` | 89.26% | 92.06% | 0.8444 | 338/338 | 911 |
| `t1b_word_strict` | **78.86%** | `+0.05` | 89.24% | 92.04% | 0.8443 | 338/338 | 843 |
| `t1b_gen_reps` | **78.82%** | `+0.01` | 89.24% | 92.04% | 0.8440 | 338/338 | 75 |
| `baseline` | **78.81%** | `+0.00` | 89.23% | 92.04% | 0.8439 | 338/338 | 0 |
| `t2c_apostrophe_reps` | **78.77%** | `-0.04` | 89.19% | 92.00% | 0.8435 | 338/338 | 88 |
| `t1a_tiered_order` | **78.68%** | `-0.13` | 89.09% | 91.90% | 0.8425 | 335/338 | 0 |
| `t1a_anchored_first` | **78.65%** | `-0.16` | 89.07% | 91.87% | 0.8423 | 338/338 | 0 |

## 4. Qwen4 + Bilge Verified Finding Counts
- **Track 1B (`fw2_typos`):** `843` strict (`Bilge Δ ≥ 2.0` & beats prev Top-1), `911` medium (`Δ ≥ 1.0`), `944` valid words missing lexicon.
- **Track 1B (`gen_stem_reps`):** `75` safe generalized stem-prefix `REP`s (`avg Bilge Δ ≥ 1.5`, all examples positive).
- **Track 2A (`proper_flag_leaks`):** **`13`** proper nouns to strip plain case flags from, `47` valid dual-flagged homographs, `10` valid apostrophe-less derivatives.
- **Track 2B (`tdk_proper_precision`):** `0` TDK-valid derived/voicing additions, `15` DD-only (keep rejected in TDK).
- **Track 2C (`apostrophe_reps`):** **`88`** safe missing/false-apostrophe `REP`s (`Bilge Δ ≥ 1.0`).

### Sample Track 1B Strict Word `REP`s (Top 20 by freq)
| Probe | Target | Freq | Prev Top-1 | Bilge Δ |
|---|---|---:|---|---:|
| `saksocu` | `saksafoncu` | 1,167 | `sakocu` | +8.45 |
| `gözat` | `gözet` | 698 | `gözet` | +2.32 |
| `kunut` | `konut` | 613 | `kuntu` | +10.18 |
| `balikesir` | `Balıkesir` | 589 | `Balıkesirli` | +5.02 |
| `efkar` | `efkâr` | 572 | `efkâr` | +2.68 |
| `antalyaya` | `Antalya'ya` | 477 | `Antalyalıya` | +4.49 |
| `varantlarda` | `varyantlarda` | 402 | `varanlarda` | +6.84 |
| `habibler` | `habipler` | 399 | `habipler` | +5.69 |
| `usak` | `uşak` | 387 | `uşak` | +4.91 |
| `mühürü` | `mührü` | 381 | `mührü` | +2.58 |
| `sohbetci` | `sohbetçi` | 377 | `sohbetçi` | +2.57 |
| `terkederek` | `terk_ederek` | 370 | `terk ederek` | +3.35 |
| `cocuga` | `çocuğa` | 368 | `çocuğa` | +10.47 |
| `yüzbinler` | `yüz_binler` | 368 | `yüz binler` | +2.27 |
| `harekatçı` | `harekâtçı` | 366 | `harekâtçı` | +4.78 |
| `varolmayan` | `var_olmayan` | 366 | `var olmayan` | +3.38 |
| `cihazi` | `cihazı` | 357 | `cihazı` | +8.10 |
| `partlı` | `şartlı` | 354 | `pırtla` | +6.35 |
| `yarrağının` | `yarağının` | 354 | `yarağının` | +3.48 |
| `mânâya` | `manaya` | 353 | `manaya` | +5.66 |

### Sample Track 1B Generalized Stem-Prefix `REP`s (Top 15)
| Prefix | Target | Examples | Avg Bilge Δ |
|---|---|---|---:|
| `^gerçekleflti` | `gerçekleşti` | gerçeklefltirilen->gerçekleştirilen, gerçeklefltirilecek->gerçekleştirilecek | +21.21 |
| `^oncelikl` | `öncelikl` | oncelikle->öncelikle, oncelikli->öncelikli | +16.80 |
| `^keşıfe` | `keşfe` | keşıfet->keşfet, keşıfed->keşfed | +14.59 |
| `^seyıre` | `seyre` | seyıret->seyret, seyıred->seyred | +14.45 |
| `^ıçeri` | `içeri` | ıçerik->içerik, ıçerir->içerir | +14.14 |
| `^ögrenciler` | `öğrenciler` | ögrencileri->öğrencileri, ögrencilere->öğrencilere | +13.71 |
| `^ögretmeni` | `öğretmeni` | ögretmenin->öğretmenin, ögretmenim->öğretmenim | +13.09 |
| `^ınsanlar` | `insanlar` | ınsanları->insanları, ınsanlara->insanlara | +12.30 |
| `^gozle` | `gözle` | gozlem->gözlem, gozler->gözler | +12.02 |
| `^arkadasları` | `arkadaşları` | arkadaslarım->arkadaşlarım, arkadasların->arkadaşların | +11.85 |
| `^yerlesi` | `yerleşi` | yerlesim->yerleşim, yerlesik->yerleşik | +11.17 |
| `^digerin` | `diğerin` | digerine->diğerine, digerini->diğerini | +10.95 |
| `^degisiklikle` | `değişiklikle` | degisiklikler->değişiklikler, degisiklikleri->değişiklikleri | +10.81 |
| `^yapabilecegi` | `yapabileceği` | yapabileceginiz->yapabileceğiniz, yapabilecegim->yapabileceğim | +10.59 |
| `^gerçeklestir` | `gerçekleştir` | gerçeklestirilen->gerçekleştirilen, gerçeklestirilecek->gerçekleştirilecek, gerçeklestirdi->gerçekleştirdi | +10.23 |

### Track 2A Proper Nouns Flagged `strip_plain_flags_proper_only`
`Kolombiya`, `Burcu`, `Misakımilli`, `Misakımillî`, `Paraguay`, `Peru`, `Uruguay`, `Venezuela`, `Şili`, `Karaçi`, `Keynesçi`, `Konfüçyüsçü`, `Urumçi`

### Track 2B `valid_tdk_derived_or_voicing_add`
_None_

### Sample Track 2C Safe Apostrophe `REP`s (Top 20 by freq)
| Probe | Target | Kind | Freq | Bilge Δ |
|---|---|---|---:|---:|
| `Ekinci'den` | `Ekinciden` | `false_apostrophe` | 5,737 | +5.33 |
| `Ekinci'nin` | `Ekincinin` | `false_apostrophe` | 5,737 | +3.38 |
| `Palace'de` | `Palacede` | `false_apostrophe` | 5,245 | +5.14 |
| `Palace'nin` | `Palacenin` | `false_apostrophe` | 5,245 | +5.11 |
| `Palace'den` | `Palaceden` | `false_apostrophe` | 5,245 | +4.26 |
| `Dağlıca'da` | `Dağlıcada` | `false_apostrophe` | 1,190 | +5.90 |
| `Ataklı'dan` | `Ataklıdan` | `false_apostrophe` | 1,020 | +1.90 |
| `Nurcu'da` | `Nurcuda` | `false_apostrophe` | 508 | +1.48 |
| `Danlı'nın` | `Danlının` | `false_apostrophe` | 391 | +3.09 |
| `Sinanın` | `Sina'nın` | `missing_apostrophe` | 247 | +1.26 |
| `Trabzonsporun` | `Trabzonspor'un` | `missing_apostrophe` | 232 | +5.32 |
| `Hocaefendinin` | `Hocaefendi'nin` | `missing_apostrophe` | 201 | +1.55 |
| `Davutoğlunun` | `Davutoğlu'nun` | `missing_apostrophe` | 161 | +2.50 |
| `Elvankentten` | `Elvankent'ten` | `missing_apostrophe` | 144 | +3.01 |
| `Muaviyenin` | `Muaviye'nin` | `missing_apostrophe` | 142 | +4.25 |
| `Dostoyevskinin` | `Dostoyevski'nin` | `missing_apostrophe` | 115 | +10.55 |
| `Ekremin` | `Ekrem'in` | `missing_apostrophe` | 112 | +1.34 |
| `Saulun` | `Saul'un` | `missing_apostrophe` | 101 | +5.78 |
| `Cyprusta` | `Cyprus'ta` | `missing_apostrophe` | 96 | +7.30 |
| `Altınokta` | `Altınok'ta` | `missing_apostrophe` | 93 | +4.17 |
