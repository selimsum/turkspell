# Step 19 Phase 19A — TDK Circumflex/Nispet (`â`/`î`/`û`) & Dotted/Multi-Dot Abbreviation Audit

> **Status:** Review-only Phase 19A complete (zero changes applied to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`).
> **Zero benchmark leakage:** Built exclusively from `raw_data/tdk_words.txt`, `raw_data/tdk_dizin_2026.json`, `raw_data/tdk_kisaltmalar_2026.json`, `raw_data/dil_dernegi_words.txt`, and `raw_data/fineweb2_full_vocab_freq.json.gz`.

## 1. Modal Runs & Spend
| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |
|---|---|---|---:|---:|
| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `370/370` items (`init_partial=0`, `retry_fail=0`) | `154.3s` | `\$0.1693` |
| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `701/701` sentences | `34.1s` | `\$0.0076` |
| **Step 19A Total** | — | — | — | **`\$0.1769`** |

**Cumulative Modal Spend (Steps 0–19A):** `\$9.07 / $30.00` (~`\$20.93` remaining).

## 2. Executive Summary & 338-Pair Regression Gate
- **Track 1A (`missing_hatted_tdk`):** **`0`** of `805` hatted TDK lemmas missing (all 805 accepted in lowercase or Title-case!).
- **Track 1B (`leaked_unhatted_tdk`, n=126):** `{'valid_noun_inflection_homograph': 81, 'illicit_unhatted_leak_tdk_only': 29, 'uncertain': 1, 'illicit_unhatted_leak_both': 15}`
- **Track 1C (`circumflex_rep_gaps`):** **`51`** unhatted TDK twins/inflections where hatted gold ≠ Top-1.
- **Track 2A (`missing_tdk_abbrevs`):** **`1`** of `1,043` official TDK abbreviations missing.
- **Track 2B (`dotted_rep_gaps`, n=243):** **`208`** safe `REP` rules vs. `35` unsafe/uncertain excluded (`{'safe_abbrev_rep': 208, 'unsafe_common_word_collision': 31, 'multiword_skip': 3, 'uncertain': 1}`).
- **Track 2B (`allcaps_leaks`):** **`56`** lowercase TDK dotted abbreviations accepting illegal ALL-CAPS forms (missing `FORBIDDENWORD`).
- **Track 2C (`multidot_acronym_rep_gaps`):** **`789`** deterministic `X.Y.Z. → XYZ` `REP` gaps.
- **338-pair regression check (temp dict):** Universal (T2B+T2C REPs) = **`338/338`** | TDK (T1C+T2B+T2C REPs) = **`337/338`**.

## 3. Track 1B — Illicit Unhatted Leaks in BOTH TDK & DD (`n=15`)
| Unhatted | Hatted Gold | Kind | FW2 | Bilge Δ | `hunspell -m` Cause (TDK) | Note |
|---|---|---|---:|---:|---|---|
| `fanilik` | `fânilik` | lemma_twin | 71 | -7.94 | `st:fani fl:∪` | Requires â; illicit in both TDK/DD |
| `karsızca` | `kârsızca` | lemma_twin | 0 | +2.08 | `st:karsız fl:≉; st:kar fl:≎ fl:≉` | Requires circumflex on â |
| `laciverdi` | `laciverdî` | lemma_twin | 31 | +1.75 | `st:laciverd fl:≄; st:laciverd fl:∂` | Nispet adjective requires î |
| `metinlik` | `metînlik` | lemma_twin | 2 | -5.88 | `st:metin fl:∪` | Derived from metîn, needs î |
| `millici` | `millîci` | lemma_twin | 142 | -7.10 | `st:milli fl:∌` | From milli, needs nispet î |
| `millicilik` | `millîcilik` | lemma_twin | 14 | -1.75 | `st:milli fl:∌` | From millîci, needs nispet î |
| `millilik` | `millîlik` | lemma_twin | 505 | -1.89 | `st:milli fl:∪; st:mil fl:∩` | Nispet derivative requires circumflex î |
| `manicilik` | `mânicilik` | lemma_twin | 64 | -4.62 | `st:mani fl:∌` | Nispet derivative requires circumflex î |
| `vakıflık` | `vâkıflık` | lemma_twin | 0 | -2.41 | `st:vakıf fl:∪` | Vâkıf requires circumflex, derivative too |
| `varislik` | `vârislik` | lemma_twin | 0 | -3.15 | `st:varis fl:∪` | Vâris requires circumflex, derivative too |
| `alimce` | `âlimce` | lemma_twin | 0 | -7.65 | `st:alim fl:≊` | Âlim requires circumflex, derivative too |
| `aşıklı` | `âşıklı` | lemma_twin | 166 | -1.08 | `st:aşık fl:∩` | Âşık requires circumflex, derivative too |
| `aşıklık` | `âşıklık` | lemma_twin | 310 | -3.39 | `st:aşık fl:∪` | Âşık requires circumflex, derivative too |
| `halende` | `hâlende` | fw2_inflection | 297 | -5.09 | `st:hale fl:∸` | Hâl requires circumflex, inflection too |
| `tabiinden` | `tâbiinden` | fw2_inflection | 73 | -4.77 | `st:tabii fl:∸` | Requires circumflex on â |

## 4. Track 1B — Illicit Unhatted Leaks in TDK Only (`n=29`)
| Unhatted | Hatted Gold | Kind | in_DD | FW2 | Bilge Δ | `hunspell -m` Cause | Note |
|---|---|---|---|---:|---:|---|---|
| `ameli` | `amelî` | lemma_twin | True | 1668 | -2.70 | `st:amel fl:≄; st:amel fl:∂` | Nispet adjective requires circumflex in TDK |
| `beşeri` | `beşerî` | lemma_twin | True | 6964 | -1.83 | `st:beşer fl:≄; st:beşer fl:∂` | Nispet adjective requires circumflex in TDK |
| `cebri` | `cebrî` | lemma_twin | True | 1134 | +0.23 | `st:cebr fl:≄; st:cebr fl:∂` | Nispet adjective requires circumflex in TDK |
| `cezri` | `cezrî` | lemma_twin | True | 44 | -1.18 | `st:cezr fl:≄; st:cezr fl:∂` | Nispet adjective requires circumflex in TDK |
| `cinsi` | `cinsî` | lemma_twin | True | 15574 | -6.37 | `st:cins fl:≄; st:cins fl:∂` | Nispet adjective requires circumflex in TDK |
| `daimi` | `daimî` | lemma_twin | True | 16632 | -0.21 | `st:daim fl:≄; st:daim fl:∂` | Nispet adjective requires circumflex in TDK |
| `ebedi` | `ebedî` | lemma_twin | True | 8710 | -5.70 | `st:ebed fl:≄; st:ebed fl:∂` | Nispet adjective requires circumflex in TDK |
| `edebi` | `edebî` | lemma_twin | True | 11920 | -3.44 | `st:edeb fl:≄; st:edeb fl:∂` | Nispet adjective requires circumflex in TDK |
| `ezeli` | `ezelî` | lemma_twin | True | 4997 | +0.06 | `st:ezel fl:≄; st:ezel fl:∂` | Nispet adjective requires circumflex in TDK |
| `fenni` | `fennî` | lemma_twin | True | 1585 | -3.22 | `st:fen fl:∟ fl:≄; st:fen fl:∟ fl:∂` | Nispet adjective requires circumflex in TDK |
| `hayalı` | `hayâlı` | lemma_twin | False | 46 | +0.57 | `st:haya fl:∩` | Requires â; TDK mandates circumflex |
| `halen` | `hâlen` | lemma_twin | True | 78656 | -7.07 | `st:hale fl:∸` | TDK requires â; DD accepts unhatted |
| `haliyle` | `hâliyle` | lemma_twin | True | 35766 | -5.11 | `st:hali fl:≫; st:hal fl:≄` | TDK requires â; DD accepts unhatted |
| `mahalli` | `mahallî` | lemma_twin | True | 13688 | +1.15 | `st:mahal fl:⊨; st:mahal fl:∟ fl:≄` | TDK requires nispet circumflex î |
| `mahallileşmek` | `mahallîleşmek` | lemma_twin | True | 1 | -1.62 | `st:mahal fl:⊨ fl:∗` | Derived from mahallî, needs î |
| `mahallilik` | `mahallîlik` | lemma_twin | False | 6 | -1.38 | `st:mahal fl:⊨` | Derived from mahallî, needs î |
| `millileşme` | `millîleşme` | lemma_twin | True | 152 | +1.09 | `st:milli fl:∗ fl:≗` | Derived from millî, needs î |
| `millileşmek` | `millîleşmek` | lemma_twin | True | 10 | +1.57 | `st:milli fl:∗; st:mil fl:∩ fl:∗` | Derived from millî, needs î |
| `millileştirilme` | `millîleştirilme` | lemma_twin | False | 6 | -0.17 | `st:milli fl:∘ fl:≗` | Derived from millî, needs î |
| `millileştirilmek` | `millîleştirilmek` | lemma_twin | False | 1 | -1.12 | `st:milli fl:∘; st:milli fl:∘ fl:≗` | Derived from millî, needs î |
| `millileştirme` | `millîleştirme` | lemma_twin | True | 177 | -0.78 | `st:milli fl:∘ fl:≗` | Derived from millî, needs î |
| `millileştirmek` | `millîleştirmek` | lemma_twin | True | 33 | +0.79 | `st:milli fl:∘; st:mil fl:∩ fl:∘` | Derived from millî, needs î |
| `nakdi` | `nakdî` | lemma_twin | True | 7783 | -0.77 | `st:nakd fl:≄; st:nakd fl:∂` | Nispet adjective requires circumflex î |
| `nakli` | `naklî` | lemma_twin | True | 17413 | -4.49 | `st:nakl fl:≄; st:nakl fl:∂` | Nispet adjective requires circumflex î |
| `tahlili` | `tahlilî` | lemma_twin | True | 4408 | -4.06 | `st:tahlil fl:≄; st:tahlil fl:∂` | Nispet adjective requires circumflex î |
| `taklidi` | `taklidî` | lemma_twin | False | 3047 | -4.52 | `st:taklid fl:≄; st:taklid fl:∂` | Nispet adjective requires circumflex î |
| `tatbiki` | `tatbikî` | lemma_twin | True | 999 | +2.19 | `st:tatbik fl:≄; st:tatbik fl:∂` | Nispet adjective requires circumflex î |
| `tedrici` | `tedricî` | lemma_twin | True | 612 | +1.35 | `st:tedric fl:≄; st:tedric fl:∂` | Nispet adjective requires circumflex î |
| `temsili` | `temsilî` | lemma_twin | True | 7924 | -0.78 | `st:temsil fl:≄; st:temsil fl:∂` | Nispet adjective requires circumflex î |

## 5. Track 1B — Preserved Valid Noun-Inflection Homographs (`n=81`)
Sample: `adedi` (`adedî`), `ahdi` (`ahdî`), `askeri` (`askerî`), `avdeti` (`avdetî`), `bedeni` (`bedenî`), `cehennemi` (`cehennemî`), `celali` (`celâli`), `cevizi` (`cevizî`), `demiri` (`demirî`), `devri` (`devrî`), `dini` (`dinî`), `ehli` (`ehlî`), `elifi` (`elifî`), `esatiri` (`esatirî`), `ferdi` (`ferdî`), `feri` (`ferî`), `fiili` (`fiilî`), `fikri` (`fikrî`), `filizi` (`filizî`), `güvezi` (`güvezî`), `habeşi` (`habeşî`), `harici` (`haricî`), `hayali` (`hayalî`), `helali` (`helalî`), `hikemi` (`hikemî`), `hilali` (`hilalî`), `hissi` (`hissî`), `ihtimali` (`ihtimalî`), `illi` (`illî`), `ilmi` (`ilmî`)

## 6. Track 1C — Missing Circumflex `REP` Rules on TDK (`n=51`)
| Unhatted | Hatted Gold | FW2 | Current Top-1 | Gold Rank | Bilge Δ |
|---|---|---:|---|---:|---:|
| `elazığ` | `elâzığ` | 29270 | `Elâzığ` | 0 | -2.50 |
| `hakkari` | `hakkâri` | 19631 | `Hakkâri` | 0 | +0.12 |
| `milas` | `milâs` | 10153 | `misal` | 0 | -5.40 |
| `halsizlik` | `hâlsizlik` | 9017 | `halsızlık` | 2 | -4.59 |
| `kağıthane` | `kâğıthane` | 7908 | `Kâğıthane` | 0 | -4.68 |
| `şehitkamil` | `şehitkâmil` | 4690 | `Şehitkâmil` | 0 | +0.59 |
| `kabe` | `kâbe` | 4656 | `Kâbe` | 0 | +6.25 |
| `dahiliye` | `dâhiliye` | 4034 | `dâhilîye` | 2 | -1.94 |
| `ceylanpınar` | `ceylânpınar` | 3085 | `Ceylânpınar` | 0 | -1.23 |
| `zekai` | `zekâi` | 2584 | `zeki` | 0 | -9.99 |
| `mikail` | `mikâil` | 2424 | `mikalı` | 0 | -3.21 |
| `islahiye` | `islâhiye` | 1946 | `İslâhiye` | 0 | -4.05 |
| `lapseki` | `lâpseki` | 1920 | `Lâpseki` | 0 | -10.84 |
| `ladik` | `lâdik` | 1914 | `Lâdik` | 0 | -0.76 |
| `laçin` | `lâçin` | 1867 | `laçın` | 0 | -5.26 |
| `muhammedi` | `muhammedî` | 1408 | `Muhammedî` | 0 | -5.50 |
| `halet` | `hâlet` | 1303 | `hallet` | 2 | +0.36 |
| `imkani` | `imkâni` | 775 | `imkânı` | 0 | -2.17 |
| `kazımkarabekir` | `kâzımkarabekir` | 762 | `Kâzımkarabekir` | 0 | +6.70 |
| `felahiye` | `felâhiye` | 696 | `ferahiye` | 0 | -1.89 |
| `elazığlı` | `elâzığlı` | 681 | `Elâzığlılı` | 0 | -6.95 |
| `hakkarili` | `hakkârili` | 664 | `Hakkârilili` | 0 | +0.55 |
| `eflani` | `eflâni` | 626 | `Eflâni` | 0 | +0.38 |
| `kahtalı` | `kâhtalı` | 593 | `katalı` | 0 | -0.48 |
| `devrekani` | `devrekâni` | 537 | `Devrekâni` | 0 | -6.21 |
| `amelia` | `amelîa` | 483 | `ameliz` | 0 | -14.70 |
| `amelie` | `amelîe` | 371 | `ameli` | 0 | -8.57 |
| `elazığlılar` | `elâzığlılar` | 340 | `Elâzığlılar` | 0 | -5.95 |
| `elazığda` | `elâzığda` | 300 | `Elâzığlıda` | 0 | -4.27 |
| `mekani` | `mekâni` | 272 | `mekânı` | 0 | -3.92 |
| `milaslı` | `milâslı` | 248 | `melaslı` | 0 | -7.74 |
| `pişekar` | `pişekâr` | 220 | `Pişekâr` | 0 | +0.74 |
| `hakkaride` | `hakkâride` | 209 | `Hakkârilide` | 0 | -0.96 |
| `kağıthaneden` | `kâğıthaneden` | 132 | `nekahethaneden` | 0 | -4.03 |
| `kahe` | `kâhe` | 90 | `kehe` | 0 | -0.58 |

## 7. Track 2A — Missing Official TDK Abbreviations (`n=1`)
- `Bl.` (`Bölük`) — miss_univ=True, miss_tdk=True, verdict=`valid_tdk_abbrev_add`

## 8. Track 2B — Missing `FORBIDDENWORD` on ALL-CAPS Forms of Lowercase Dotted TDK Abbrevs (`n=56`)
`A.→a.`, `AGM.→agm.`, `ANT.→ant.`, `ARK.→ark.`, `ATM.→atm.`, `BAK.→bak.`, `BAS.→bas.`, `BAĞ.→bağ.`, `BK.→bk.`, `BOT.→bot.`, `BÖL.→böl.`, `C.→c.`, `CAL.→cal.`, `DAK.→dak.`, `DB.→db.`, `DK.→dk.`, `DOĞ.→doğ.`, `E.→e.`, `EKON.→ekon.`, `F.→f.`, `FİL.→fil.`, `FOLK.→folk.`, `FOTO.→foto.`, `GR.→gr.`, `GÖN.→gön.`, `HAZ.→haz.`, `HUK.→huk.`, `İ.→i.`, `İS.→is.`, `KİM.→kim.`, `KR.→kr.`, `KRŞ.→krş.`, `LT.→lt.`, `MAN.→man.`, `MAT.→mat.`, `MEY.→mey.`, `MİM.→mim.`, `MİN.→min.`, `OTO.→oto.`, `PED.→ped.`, `S.→s.`, `SAT.→sat.`, `SN.→sn.`, `SOS.→sos.`, `SP.→sp.`, `SÜT.→süt.`, `TAR.→tar.`, `TEK.→tek.`, `TEL.→tel.`, `Uİ.→ui.`, `VD.→vd.`, `ZF.→zf.`, `ZM.→zm.`, `ÖL.→öl.`, `ÖR.→ör.`, `ÖZ.→öz.`

## 9. Track 2B — Safe Dotted-Abbreviation `REP` Rules (`n=208`)
| Probe | Target | Kind | Current Top-1 | Gold Rank | Bilge Δ | Note |
|---|---|---|---|---:|---:|---|
| `Adr` | `Adr.` | missing_dot | `Ar` | 8 | +1.56 | Unambiguous missing-dot TDK abbreviation |
| `adr.` | `Adr.` | wrong_lower | `dar` | 8 | +4.65 | Wrong-case probe maps to TDK abbrev |
| `Ank` | `Ank.` | missing_dot | `Anka` | 0 | -2.17 | Unambiguous missing-dot TDK abbreviation |
| `ank.` | `Ank.` | wrong_lower | `anı` | 0 | -5.21 | Wrong-case probe maps to TDK abbrev |
| `ANK.` | `Ank.` | wrong_upper | `ANI` | 0 | -4.77 | Wrong-case probe maps to TDK abbrev |
| `Asb` | `Asb.` | missing_dot | `As` | 0 | -2.35 | Unambiguous missing-dot TDK abbreviation |
| `asb.` | `Asb.` | wrong_lower | `as` | 9 | -6.23 | Wrong-case probe maps to TDK abbrev |
| `ASB.` | `Asb.` | wrong_upper | `AS` | 9 | -7.81 | Wrong-case probe maps to TDK abbrev |
| `Ass` | `Ass.` | missing_dot | `As` | 0 | -1.79 | Unambiguous missing-dot TDK abbreviation |
| `ass.` | `Ass.` | wrong_lower | `aş` | 11 | -7.04 | Wrong-case probe maps to TDK abbrev |
| `ASS.` | `Ass.` | wrong_upper | `AŞ` | 0 | -9.31 | Wrong-case probe maps to TDK abbrev |
| `Atgm` | `Atgm.` | missing_dot | `At'm` | 8 | +0.10 | Unambiguous missing-dot TDK abbreviation |
| `atgm.` | `Atgm.` | wrong_lower | `atam` | 7 | -3.20 | Wrong-case probe maps to TDK abbrev |
| `ATGM.` | `Atgm.` | wrong_upper | `ATAM` | 8 | -10.76 | Wrong-case probe maps to TDK abbrev |
| `Atğm` | `Atğm.` | missing_dot | `At'm` | 8 | -5.63 | Unambiguous missing-dot TDK abbreviation |
| `atğm.` | `Atğm.` | wrong_lower | `atim` | 8 | -7.22 | Wrong-case probe maps to TDK abbrev |
| `ATĞM.` | `Atğm.` | wrong_upper | `ATİM` | 8 | -14.58 | Wrong-case probe maps to TDK abbrev |
| `Bl` | `Bl.` | missing_dot | `Bk` | 0 | -5.00 | Unambiguous missing-dot TDK abbreviation |
| `BL.` | `Bl.` | wrong_upper | `HL` | 0 | -5.90 | Wrong-case probe maps to TDK abbrev |
| `Bld` | `Bld.` | missing_dot | `Bad` | 3 | -3.11 | Unambiguous missing-dot TDK abbreviation |
| `bld.` | `Bld.` | wrong_lower | `bad` | 3 | -0.07 | Wrong-case probe maps to TDK abbrev |
| `BLD.` | `Bld.` | wrong_upper | `BAD` | 3 | -5.29 | Wrong-case probe maps to TDK abbrev |
| `Blv` | `Blv.` | missing_dot | `Btv` | 3 | +0.27 | Unambiguous missing-dot TDK abbreviation |
| `blv.` | `Blv.` | wrong_lower | `bav` | 2 | +1.10 | Lowercase variant of known abbreviation |
| `BLV.` | `Blv.` | wrong_upper | `BAV` | 3 | -4.25 | Uppercase variant of known abbreviation |
| `Bn` | `Bn.` | missing_dot | `Bh` | 0 | +5.15 | Unambiguous missing-dot TDK abbreviation |
| `bn.` | `Bn.` | wrong_lower | `nb` | 0 | +2.55 | Lowercase variant of known abbreviation |
| `BN.` | `Bn.` | wrong_upper | `NB` | 0 | -6.78 | Uppercase variant of known abbreviation |
| `Bulg` | `Bulg.` | missing_dot | `Bul` | 0 | -0.14 | Unambiguous missing-dot TDK abbreviation |
| `bulg.` | `Bulg.` | wrong_lower | `bul` | 5 | -2.32 | Lowercase variant of known abbreviation |
| `BULG.` | `Bulg.` | wrong_upper | `BUL` | 5 | -0.52 | Uppercase variant of known abbreviation |
| `Bşk` | `Bşk.` | missing_dot | `Bk` | 8 | -5.72 | Unambiguous missing-dot TDK abbreviation |
| `bşk.` | `Bşk.` | wrong_lower | `bak` | 7 | -0.84 | Lowercase variant of known abbreviation |
| `Dipl` | `Dipl.` | missing_dot | `Dip` | 5 | +1.85 | Unambiguous missing-dot TDK abbreviation |
| `dipl.` | `Dipl.` | wrong_lower | `dip` | 5 | -1.19 | Lowercase variant of known abbreviation |
| `DİPL.` | `Dipl.` | wrong_upper | `DİP` | 5 | -2.91 | Uppercase variant of known abbreviation |
| `Dışiş` | `Dışiş.` | missing_dot | `Deşiş` | 2 | -3.02 | Unambiguous missing-dot TDK abbreviation |
| `dışiş.` | `Dışiş.` | wrong_lower | `deşiş` | 2 | -5.91 | Lowercase variant of known abbreviation |
| `DIŞİŞ.` | `Dışiş.` | wrong_upper | `DEŞİŞ` | 2 | -3.53 | Uppercase variant of known abbreviation |
| `Ecz` | `Ecz.` | missing_dot | `Ece` | 4 | +1.45 | Unambiguous missing-dot TDK abbreviation |
| `ecz.` | `Ecz.` | wrong_lower | `ez` | 4 | -1.34 | Lowercase variant of known abbreviation |
| `ECZ.` | `Ecz.` | wrong_upper | `EZ` | 4 | -3.05 | Uppercase variant of known abbreviation |
| `Emn` | `Emn.` | missing_dot | `Mn` | 0 | -5.82 | Unambiguous missing-dot TDK abbreviation |
| `emn.` | `Emn.` | wrong_lower | `men` | 11 | -6.88 | Lowercase variant of known abbreviation |
| `EMN.` | `Emn.` | wrong_upper | `MEN` | 12 | -9.52 | Uppercase variant of known abbreviation |

## 10. Track 2B — Excluded Unsafe/Uncertain Collisions (`n=35`)
`b.→B.` (`unsafe_common_word_collision`), `Gn.Kur→Gn.Kur.` (`multiword_skip`), `gn.kur.→Gn.Kur.` (`multiword_skip`), `GN.KUR.→Gn.Kur.` (`multiword_skip`), `h.→H.` (`unsafe_common_word_collision`), `j.→J.` (`unsafe_common_word_collision`), `k.→K.` (`unsafe_common_word_collision`), `Kd→Kd.` (`unsafe_common_word_collision`), `kd.→Kd.` (`unsafe_common_word_collision`), `Ort→Ort.` (`unsafe_common_word_collision`), `sr.→Sr.` (`uncertain`), `St→St.` (`unsafe_common_word_collision`), `st.→St.` (`unsafe_common_word_collision`), `ST.→St.` (`unsafe_common_word_collision`), `tb.→Tb.` (`unsafe_common_word_collision`), `bk→bk.` (`unsafe_common_word_collision`), `bl→bl.` (`unsafe_common_word_collision`), `bs→bs.` (`unsafe_common_word_collision`), `c→c.` (`unsafe_common_word_collision`), `e→e.` (`unsafe_common_word_collision`), `f→f.` (`unsafe_common_word_collision`), `fel→fel.` (`unsafe_common_word_collision`), `fiz→fiz.` (`unsafe_common_word_collision`), `gn→gn.` (`unsafe_common_word_collision`), `hek→hek.` (`unsafe_common_word_collision`), `hz→hz.` (`unsafe_common_word_collision`), `lt→lt.` (`unsafe_common_word_collision`), `mec→mec.` (`unsafe_common_word_collision`), `no→no.` (`unsafe_common_word_collision`), `s→s.` (`unsafe_common_word_collision`), `sa→sa.` (`unsafe_common_word_collision`), `ui→ui.` (`unsafe_common_word_collision`), `İst→İst.` (`unsafe_common_word_collision`), `ist.→İst.` (`unsafe_common_word_collision`), `İST.→İst.` (`unsafe_common_word_collision`)

## 11. Track 2C — Deterministic Multi-Dot Acronym `REP` Rules (`X.Y.Z. → XYZ`, `n=789`)
| Dotted Probe | Acronym | in_TDK | FW2 | Current Top-1 | Gold Rank |
|---|---|---|---:|---|---:|
| `T.E.K.` | `TEK` | True | 869,851 | `TÜFEK` | 0 |
| `T.L.` | `TL` | True | 687,440 | `LT.` | 8 |
| `A.K.` | `AK` | True | 301,934 | `A.` | 2 |
| `Ş.E.H.İ.R.` | `ŞEHİR` | True | 233,482 | `TEŞHİRCİ` | 0 |
| `T.V.` | `TV` | True | 195,554 | `TAV` | 0 |
| `E.T.` | `ET` | True | 161,100 | `E.` | 2 |
| `T.A.Ş.` | `TAŞ` | True | 101,221 | `TEİAŞ` | 0 |
| `A.T.` | `AT` | True | 90,456 | `A.` | 2 |
| `A.A.` | `AA` | True | 69,312 | `A.` | 0 |
| `G.B.` | `GB` | True | 64,496 | `Bulg.` | 0 |
| `T.R.` | `TR` | True | 36,753 | `TAR` | 0 |
| `K.P.S.S.` | `KPSS` | True | 35,515 | `KONSOLOS` | 0 |
| `K.D.V.` | `KDV` | True | 34,578 | `v.d.` | 0 |
| `E.F.T.` | `EFT` | True | 30,006 | `EFTA` | 0 |
| `U.E.F.A.` | `UEFA` | True | 29,276 | `USTUFATO` | 0 |
| `T.I.R.` | `TIR` | True | 28,858 | `TIPIR` | 0 |
| `T.O.K.İ.` | `TOKİ` | True | 28,292 | `tek.i` | 0 |
| `P.T.T.` | `PTT` | True | 27,260 | `P.TESİ` | 0 |
| `C.D.` | `CD` | True | 25,833 | `C.` | 3 |
| `R.A.M.` | `RAM` | True | 25,801 | `EHRAM` | 0 |
| `E.B.U.` | `EBU` | True | 25,258 | `Tb.u` | 0 |
| `V.I.P.` | `VIP` | True | 22,942 | `v.d.` | 0 |
| `I.S.O.` | `ISO` | True | 22,723 | `ITSO'YA` | 0 |
| `T.F.F.` | `TFF` | True | 22,287 | `Tlf.` | 0 |
| `M.B.` | `MB` | True | 21,166 | `MİM.` | 0 |
| `K.K.T.C.` | `KKTC` | True | 21,032 | `KEPÇECİ` | 0 |
| `A.V.M.` | `AVM` | True | 20,670 | `a.g.m.` | 0 |
| `S.A.T.` | `SAT` | True | 19,179 | `SATMA` | 0 |
| `S.P.A.` | `SPA` | True | 19,056 | `sp.a` | 0 |
| `T.E.M.` | `TEM` | True | 18,509 | `TREMOLO` | 0 |
| `E.C.E.` | `ECE` | True | 18,250 | `tic.e` | 0 |
| `A.K.U.T.` | `AKUT` | True | 17,842 | `AKTİVİST` | 0 |
| `O.K.A.N.` | `OKAN` | True | 17,576 | `KIYASEN` | 0 |
| `D.N.A.` | `DNA` | True | 17,180 | `man.a` | 0 |
| `Ö.Z.Ü.` | `ÖZÜ` | True | 16,986 | `ÖZLÜK` | 0 |

## 12. Candidate Phase 19B Options
- **Option 1 (Combined Track 1 + Track 2 — Recommended):** Add `51` circumflex `REP`s (TDK-guarded or universal where non-DD), `208` safe dotted-abbrev `REP`s, `789` multi-dot acronym `REP`s, extend `FORBIDDENWORD` (`FB`) to the `56` illegal ALL-CAPS lowercase dotted forms, and purge confirmed illicit unhatted derivatives (`15` both / `29` TDK-only — **leaving all `81` valid noun-inflection homographs untouched**).
- **Option 2 (Track 2 only — Zero `.dic` risk, pure `REP` + `FORBIDDENWORD`):** Add `208` dotted-abbrev `REP`s + `789` multi-dot acronym `REP`s + `56` `FORBIDDENWORD` ALL-CAPS forms (`338/338` check: `338/338`).
- **Option 3 (Track 1 only — TDK circumflex/nispet hardening):** Purge illicit unhatted derivatives + add `51` circumflex `REP`s.
