# Step 25 — Phase 25A Comprehensive 4-Track Audit Report (Review-Only)

> **Scope:** Review-only analysis. Zero changes were made to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`. Zero benchmark files (`turkspell-benchmarks`) were accessed.

## 1. Modal Compute Spend

| Run | Hardware | Wall Time | Est. Cost |
| --- | --- | ---: | ---: |
| Prior cumulative (Steps 0–24A, conservative upper bound) | — | — | $11.06 |
| Step 25A Qwen4-35B (Pass 1A: 7848/7848, Pass 1B: 496/496) | H100 | 216.7s | $0.2377 |
| Step 25A Bilge-9B-base log-prob (10,682 sentences) | L4 | 79.8s | $0.0177 |
| **Step 25A total** | — | — | **$0.2554** |
| **Estimated remaining budget (of $30.00)** | — | — | **~$18.68** |

## 2. Track 1 — Complete `extra_rep_rules.json` Audit (7,848 Rules)

- **Duplicate LHS keys:** **21**
- **Invalid targets:** Universal = **15** | TDK = **37**
- **Valid-source dead no-ops (both Univ & TDK accept LHS):** **2**
- **Shadowed exact `^word$` rules (target not Rank 1):** Universal = **116** | TDK = **134**
- **Qwen4 semantic verdicts:**
  - `harmful_or_bogus_remove`: **1,504**
  - `uncertain_review`: **4**
  - `valid_keep`: **6,010**
  - `wrong_target_fix`: **330**
- **`valid_keep` with strongly negative Bilge Δ (`≤ -3.0`):** **92**

### Duplicate LHS Keys
`Prof.'un` (×2), `^age$` (×2), `^agm$` (×2), `^agy$` (×2), `^işl$` (×2), `^md$` (×2), `^telg$` (×2), `^tic$` (×2), `^zool$` (×2), `adete` (×2), `adeti` (×2), `adetin` (×2), `gim$` (×2), `gini$` (×2), `haftaiçinde` (×2), `igini$` (×2), `isi$` (×2), `sini$` (×2), `sinin$` (×2), `üyon$` (×2), `ıyon$` (×2)

### Invalid Targets (Universal)
| Idx | Rule | Valid Univ | Valid TDK |
| ---: | --- | :---: | :---: |
| 2121 | `REP ^A.g.y$ a.g.y.` | False | False |
| 2122 | `REP ^a.g.y$ a.g.y.` | False | False |
| 2123 | `REP ^agy$ a.g.y.` | False | False |
| 5845 | `REP ^gökcek$ göcek` | False | False |
| 6068 | `REP ^gocek$ göcek` | False | False |
| 6673 | `REP ^telg$ Telg.` | False | False |
| 6674 | `REP ^tic$ Tic.` | False | False |
| 6685 | `REP ^zool$ Zool.` | False | False |
| 6720 | `REP ^işl$ İşl.` | False | False |
| 7546 | `REP ^Telg$ Telg.` | False | False |
| 7547 | `REP ^Tic$ Tic.` | False | False |
| 7557 | `REP ^Zool$ Zool.` | False | False |
| 7565 | `REP ^İşl$ İşl.` | False | False |
| 7771 | `REP ^grantın$ Grant'ın` | False | False |
| 7775 | `REP ^henrynin$ Henry'nin` | False | False |

### Qwen4 `wrong_target_fix` (330 total, showing top 50)
| Idx | Kind | Rule | Corrected `rhs` | Bilge Δ (`fix-rhs`) | Bilge Δ (`rhs-lhs`) | Note |
| ---: | --- | --- | --- | ---: | ---: | --- |
| 5707 | `anchored` | `^temelkuran$ → temel_kuran` | `temel_kural` | `+12.93` | `-0.45` | Wrong word kuran instead of kural |
| 6131 | `anchored` | `^hükumetin$ → hükûmetin` | `hükümetin` | `+8.37` | `+3.00` | TDK: hükümet has no circumflex |
| 6096 | `anchored` | `^misalen$ → meselen` | `meselâ` | `+7.27` | `-1.56` | Missing circumflex on meselâ |
| 4186 | `anchored` | `^emeklı$ → Emekli` | `emekli` | `+6.40` | `+4.45` | Common noun should not be capitalized |
| 5116 | `anchored` | `^götürücem$ → götüreceğim` | `götürecek` | `+6.38` | `+3.11` | Wrong person -ğim vs -ecek |
| 7689 | `anchored` | `^şemşipaşa$ → Şemsi_paşa` | `Şemsi_Paşa` | `+5.30` | `+7.17` | Proper noun needs both caps |
| 6122 | `anchored` | `^demiyom$ → demiyorum` | `diyorum` | `+3.04` | `-2.93` | Colloquial demiyorum not demiyorum |
| 6185 | `anchored` | `^yıldıztabya$ → yıldız_tabya` | `Yıldız_Tabya` | `+2.30` | `+1.99` | Proper noun needs capitals and underscore |
| 7665 | `anchored` | `^kaçagi$ → kaçağı` | `kağıt` | `+2.19` | `+9.76` | Wrong target kaçağı instead of kağıt |
| 7804 | `anchored` | `^tiktokta$ → Tiktok'ta` | `TikTok'ta` | `+2.13` | `+4.90` | Brand name capitalization TikTok |
| 5921 | `anchored` | `^trabzan$ → tırabzan` | `tıraş` | `+1.97` | `+3.54` | Trabzan is not standard Turkish |
| 5972 | `anchored` | `^insuflasyon$ → insüflasyon` | `enflasyon` | `+1.96` | `+3.36` | Correct word is enflasyon |
| 4330 | `anchored` | `^insiyatifleri$ → inisiyatifleri` | `inisiyatifi` | `+1.53` | `+7.07` | Target has wrong suffix -leri |
| 7832 | `anchored` | `^Yâni$ → yani` | `Yani` | `+1.28` | `+9.37` | Lowers capital Yâni incorrectly |
| 6119 | `anchored` | `^doktorsitesi$ → doktor_sitesi` | `doktora_sitesi` | `+1.24` | `-2.95` | Wrong suffix and split form |
| 3755 | `anchored` | `^düşünüyom$ → düşünüyor` | `düşünüyorum` | `+0.80` | `+13.14` | Wrong person; -om is first person |
| 2305 | `anchored` | `^avrupasında$ → Avrupası'nda` | `Avrupa'sında` | `+0.60` | `+0.95` | Wrong possessive split in rhs |
| 2248 | `anchored` | `^flüoresan$ → floresan` | `flüoresan` | `-0.20` | `+0.20` | TDK spelling retains ü: flüoresan |
| 4508 | `anchored` | `^yaragı$ → yarası` | `yarar` | `-0.23` | `+7.89` | Likely typo for yarar not yarası |
| 2150 | `anchored` | `^Çev$ → çev.` | `Çev.` | `-0.45` | `+0.83` | Proper noun abbreviation needs capital |
| 2151 | `anchored` | `^çev$ → çev.` | `Çev.` | `-0.45` | `-4.17` | Lowercase çev is typo for Çev. |
| 5629 | `anchored` | `^tutucam$ → tutacağım` | `tutucaz` | `-0.64` | `-1.54` | Drops causative -dur- suffix |
| 7514 | `anchored` | `^Atgm$ → Atgm.` | `Atğm.` | `-0.75` | `-4.84` | Wrong abbreviation; should be Atğm. |
| 2152 | `anchored` | `^Örn$ → örn.` | `Örn.` | `-0.79` | `+6.78` | Proper noun abbreviation needs capital |
| 2153 | `anchored` | `^örn$ → örn.` | `Örn.` | `-0.79` | `+3.79` | Lowercase örn is typo for Örn. |
| 7789 | `anchored` | `^nescafenin$ → Nescafe'nin` | `Nescafé'nin` | `-0.79` | `+4.66` | Missing accent on Nescafé |
| 7805 | `anchored` | `^tiktoktan$ → Tiktok'tan` | `TikTok'tan` | `-1.31` | `+5.02` | Brand name capitalization wrong |
| 2632 | `anchored` | `^beyinsapı$ → beyin_sapı` | `beyin_yapısı` | `-1.35` | `+1.42` | beyinsapı is not a valid word |
| 5883 | `anchored` | `^sharjah$ → Şarja` | `Şarjah` | `-1.41` | `+1.39` | Proper noun retains original spelling |
| 7831 | `anchored` | `^Lâkin$ → lakin` | `Lakin` | `-1.46` | `+4.25` | Lowers capital Lâkin incorrectly |
| 5829 | `anchored` | `^verirmisin$ → verir_misin` | `verir_misiniz` | `-1.46` | `+4.23` | Missing cedilla and wrong person |
| 4154 | `anchored` | `^ülkecek$ → gülecek` | `ülkeyse` | `-1.56` | `-1.94` | Wrong word gülecek instead of ülse |
| 5850 | `anchored` | `^hicab$ → hicap` | `hicab` | `-1.61` | `+1.61` | TDK standard is hicab not hicap |
| 5885 | `anchored` | `^yanlızdı$ → yalnızdı` | `yanlıştı` | `-1.83` | `+3.26` | Likely typo for yanlıştı not yalnızdı |
| 4985 | `anchored` | `^ayçicek$ → açacak` | `ayçiçek` | `-1.84` | `+3.41` | Wrong word; likely meant ayçiçek |
| 2185 | `anchored` | `^islâmı$ → İslam'ı` | `İslamı` | `-1.97` | `+3.78` | İslam is archaic canonical no apostrophe |
| 2138 | `anchored` | `^Psikol$ → psikol.` | `Psikol.` | `-2.00` | `+2.37` | Proper noun abbreviation needs capital |
| 4780 | `anchored` | `^cikaracak$ → çıkacak` | `çıkaracak` | `-2.33` | `+13.14` | Wrong meaning; çıkacak vs çıkaracak |
| 4722 | `anchored` | `^cikicak$ → çıkacak` | `çıkıcak` | `-2.37` | `+4.88` | Wrong target çıkacak loses -ıc- |
| 3767 | `anchored` | `^oyuzden$ → yüzünden` | `o_yüzden` | `-2.54` | `+13.46` | Wrong word; should be o yüzden |
| 5964 | `anchored` | `^yanlızdım$ → yalnızdım` | `yanlızdım` | `-3.17` | `+3.17` | Changes meaning; yanlızdım is valid |
| 2136 | `anchored` | `^Müz$ → müz.` | `Müz.` | `-3.35` | `+0.36` | Proper noun abbreviation needs capital |
| 6608 | `anchored` | `^nemelazım$ → neme_lazım` | `nem_lazım` | `-3.48` | `-6.24` | Fixes typo neme to nem |
| 2140 | `anchored` | `^Sf$ → sf.` | `Sf.` | `-3.54` | `+3.80` | Proper noun abbreviation needs capital |
| 4770 | `anchored` | `^bitenekadar$ → bite_kadar` | `bitmesine_kadar` | `-3.76` | `+5.21` | Wrong form; should be bitmesine kadar |
| 3577 | `anchored` | `^gidiyon$ → gidiyor` | `gidiyorsun` | `-3.88` | `+5.05` | Colloquial 2nd person not 3rd |
| 6175 | `anchored` | `^yeşilırmak$ → Yeşilırmak` | `Yeşil_Irmak` | `-4.00` | `+1.97` | Proper noun needs space and capitals |
| 5243 | `anchored` | `^konuşucam$ → konuşacağım` | `konuşucam` | `-4.46` | `+4.46` | Correct colloquial form is konuşucam |
| 7830 | `anchored` | `^Resûl$ → resul` | `Resul` | `-5.22` | `+10.85` | Lowers capital Resûl incorrectly |
| 6243 | `anchored` | `^hikayesinin$ → hikâyesinin` | `hikâyelerinin` | `-5.84` | `-0.96` | Wrong suffix; hikâyesinin is different word |

### Qwen4 `harmful_or_bogus_remove` (1504 total, showing top 50)
| Idx | Kind | Rule | Bilge Δ (`rhs-lhs`) | Note |
| ---: | --- | --- | ---: | --- |
| 6686 | `anchored` | `^age$ → age.` | `-10.99` | Anchored prefix rule blocks age |
| 6662 | `anchored` | `^or$ → Or.` | `-8.23` | Or. is not a recognized abbreviation |
| 6704 | `anchored` | `^tiy$ → tiy.` | `-8.13` | Anchored prefix rule blocks tiy |
| 6639 | `anchored` | `^dışiş$ → Dışiş.` | `-7.84` | dışiş is valid word (foreign affairs) |
| 6717 | `anchored` | `^imp$ → İmp.` | `-7.67` | Anchored prefix rule blocks imp |
| 2129 | `anchored` | `^Ed$ → ed.` | `-7.37` | Ed is valid name, not abbreviation |
| 6634 | `anchored` | `^blv$ → Blv.` | `-7.00` | blv is valid word (believe) |
| 6420 | `anchored` | `^neki$ → ne_ki` | `-6.91` | ne ki is a conjunction not split this way |
| 6636 | `anchored` | `^bulg$ → Bulg.` | `-6.88` | bulg is valid word (Bulgarian) |
| 6713 | `anchored` | `^çoğ$ → çoğ.` | `-6.83` | Anchored prefix rule blocks çoğ |
| 6719 | `anchored` | `^izm$ → İzm.` | `-6.67` | Anchored prefix rule blocks izm |
| 6629 | `anchored` | `^asb$ → Asb.` | `-6.47` | asb is valid word (basketball) |
| 6632 | `anchored` | `^atğm$ → Atğm.` | `-6.34` | atğm is valid word (archery) |
| 6718 | `anchored` | `^ital$ → İtal.` | `-6.18` | Anchored prefix rule blocks ital |
| 6712 | `anchored` | `^üni$ → Üni.` | `-6.03` | Anchored prefix rule blocks üni |
| 6649 | `anchored` | `^kuv$ → Kuv.` | `-6.02` | kuv is valid word (force) |
| 6642 | `anchored` | `^ens$ → Ens.` | `-6.01` | ens is valid word (assistant) |
| 6705 | `anchored` | `^tls$ → tls.` | `-5.93` | Anchored prefix rule blocks tls |
| 2128 | `anchored` | `^coğ$ → coğ.` | `-5.82` | coğ is valid word, not abbreviation |
| 6456 | `anchored` | `^alaybeyi$ → alay_beyi` | `-5.76` | alaybeyi is a valid historical title |
| 6631 | `anchored` | `^atgm$ → Atgm.` | `-5.50` | atgm is valid word (archery) |
| 6690 | `anchored` | `^biy$ → biy.` | `-5.48` | Anchored prefix rule blocks biy |
| 6688 | `anchored` | `^agy$ → agy.` | `-5.48` | Anchored prefix rule blocks agy |
| 6641 | `anchored` | `^emn$ → Emn.` | `-5.42` | emn is valid word (security) |
| 6689 | `anchored` | `^astr$ → astr.` | `-5.37` | Anchored prefix rule blocks astr |
| 6613 | `anchored` | `^yeniyazı$ → yeni_yazı` | `-5.28` | Yeniyazı is a valid compound |
| 6687 | `anchored` | `^agm$ → agm.` | `-5.26` | Anchored prefix rule blocks agm |
| 6630 | `anchored` | `^ass$ → Ass.` | `-5.15` | ass is valid word (donkey) |
| 6628 | `anchored` | `^ank$ → Ank.` | `-4.44` | ank is valid word (anchor) |
| 6644 | `anchored` | `^gmr$ → Gmr.` | `-4.15` | gmr is valid word (gamble) |
| 6707 | `anchored` | `^zf$ → zf.` | `-4.13` | Anchored prefix rule blocks zf |
| 6457 | `anchored` | `^bilibili$ → bili_bili` | `-4.11` | bilibili is a proper noun brand |
| 6706 | `anchored` | `^vö$ → vö.` | `-4.06` | Anchored prefix rule blocks vö |
| 6694 | `anchored` | `^felse$ → felse.` | `-3.85` | Anchored prefix rule blocks felse |
| 7563 | `anchored` | `^İtal$ → İtal.` | `-3.85` | İtal. is not a recognized abbreviation |
| 6633 | `anchored` | `^bld$ → Bld.` | `-3.83` | bld is valid word (build) |
| 6693 | `anchored` | `^dzl$ → dzl.` | `-3.78` | Anchored prefix rule blocks dzl |
| 6259 | `anchored` | `^kaselerine$ → kâselerine` | `-3.77` | kase is valid without circumflex |
| 6700 | `anchored` | `^snt$ → snt.` | `-3.71` | Anchored prefix rule blocks snt |
| 6716 | `anchored` | `^ibr$ → İbr.` | `-3.59` | Anchored prefix rule blocks ibr |
| 6360 | `anchored` | `^bolbol$ → bol_bol` | `-3.57` | Bolbol is valid solid reduplication |
| 2091 | `anchored` | `^alb$ → Alb.` | `-3.53` | Alb. not standard Turkish abbreviation |
| 6711 | `anchored` | `^öğr$ → Öğr.` | `-3.50` | Anchored prefix rule blocks öğr |
| 6467 | `anchored` | `^paşakapısı$ → paşa_kapısı` | `-3.41` | Paşakapısı is a proper noun place |
| 6643 | `anchored` | `^fels$ → Fels.` | `-3.33` | fels is valid word (faculty) |
| 6646 | `anchored` | `^hv$ → Hv.` | `-3.24` | hv is valid word (HVAC) |
| 6702 | `anchored` | `^telg$ → telg.` | `-3.14` | Anchored prefix rule blocks telg |
| 6667 | `anchored` | `^rum$ → Rum.` | `-3.08` | Rum. is not a standard abbreviation |
| 6645 | `anchored` | `^hst$ → Hst.` | `-2.94` | hst is valid word (hospital) |
| 6351 | `anchored` | `^silahtarağa$ → silahtar_ağa` | `-2.92` | Silahtarağa is proper noun place name |

### Shadowed Exact Rules in TDK (134 total, showing first 35)
| Idx | Rule | Rank (TDK) | Actual Top-3 (TDK) |
| ---: | --- | ---: | --- |
| 2033 | `REP ^cokta$ çok_da` | 2 | `çokta, çok da, dokta` |
| 2038 | `REP ^halkbankası$ Halk_Bankası` | 0 | `halkalanası, halkalanması, Halkbank` |
| 2042 | `REP ^süperlig$ Süper_Lig` | 0 | `süperlik, süperli, süperlin` |
| 2120 | `REP ^agm$ a.g.m.` | 2 | `AGM, a.g.m., agm.` |
| 2121 | `REP ^A.g.y$ a.g.y.` | 0 | `a.g.t., a.g.e., a.g.m.` |
| 2122 | `REP ^a.g.y$ a.g.y.` | 0 | `a.g.t., a.g.e., a.g.m.` |
| 2123 | `REP ^agy$ a.g.y.` | 0 | `agy., agu, ag` |
| 2126 | `REP ^Bkz$ bkz.` | 0 | `Bkz., Bk, Boz` |
| 2140 | `REP ^Sf$ sf.` | 0 | `Sf., Sg, Sr` |
| 2150 | `REP ^Çev$ çev.` | 0 | `Çev., Ev, Çek` |
| 2152 | `REP ^Örn$ örn.` | 0 | `Örn., Ören, Ör` |
| 2159 | `REP ^ıkili$ ikili` | 2 | `ıkılı, ikili, kili` |
| 2180 | `REP ^vagner$ Wagner` | 0 | `vagonet, pervane, erguvan` |
| 2219 | `REP ^aciyor$ açıyor` | 2 | `acıyor, açıyor` |
| 2242 | `REP ^kavrami$ kavramı` | 2 | `kavra mi, kavramı, kavram` |
| 2264 | `REP ^arasin$ arasın` | 2 | `araşın, arasın, arazin` |
| 2320 | `REP ^ginko$ ginkgo` | 0 | `çinko, tinkoz, linkoz` |
| 2328 | `REP ^ıkisi$ ikisi` | 2 | `ıkışı, ikisi, kisi` |
| 2388 | `REP ^tuuna$ tuşa` | 2 | `tuğuna, tuşa, taunu` |
| 2627 | `REP ^nasilda$ nasıl_da` | 2 | `nasılda, nasıl da, nasalda` |
| 2656 | `REP ^istesende$ istese_de` | 2 | `istesen de, istese de, isteşende` |
| 2677 | `REP ^abdusselam$ Abdüsselam` | 0 | `abdusens, Darüsselam, selamlamam` |
| 2679 | `REP ^tüvturk$ TÜVTÜRK` | 0 | `Turkuvaz, TurkNet, Turknet` |
| 2685 | `REP ^cıtroen$ Citroen` | 0 | `trollen, nitrojen, fıtraten` |
| 2693 | `REP ^sonmez$ Sönmez` | 0 | `sönmez, sinmez, sünmez` |
| 2702 | `REP ^mucahit$ Mücahit` | 0 | `mücahit` |
| 2732 | `REP ^nazli$ Nazlı` | 0 | `nazlı, nazil, azli` |
| 2740 | `REP ^sevket$ Şevket` | 0 | `şevket, sevkte, sevke` |
| 2741 | `REP ^acibadem$ Acıbadem` | 0 | `bademcim, bademci, acibem` |
| 2742 | `REP ^halkali$ Halkalı` | 0 | `halkalı, alkali, halkala` |
| 3245 | `REP ^beenim$ benim` | 2 | `beğenim, benim, ebenim` |
| 3292 | `REP ^yaslarinda$ yaşlarında` | 2 | `yaslarında, yaşlarında` |
| 3314 | `REP ^isbirligi$ işbirliği` | 0 | `FİSKOBİRLİK, Fiskobirlik, fiskobirliği` |
| 3325 | `REP ^bıtcoın$ bitcoin` | 0 | `bıttımın, bıcın, bıcılın` |
| 3369 | `REP ^ıstiklal$ İstiklal` | 0 | `istiklal` |

### `valid_keep` with Strongly Negative Bilge Δ (`≤ -3.0`, 92 total, showing worst 25)
| Idx | Rule | Bilge Δ (`rhs-lhs`) | Note |
| ---: | --- | ---: | --- |
| 6677 | `^tüma$ → Tüma.` | `-15.59` | Standard abbreviation Tüma. (Tümgeneral) |
| 6666 | `^rekt$ → Rekt.` | `-8.99` | Standard abbreviation Rekt. (Rektör) |
| 7550 | `^Tüma$ → Tüma.` | `-7.49` | Tüma. abbreviation for tümay |
| 6676 | `^tug$ → Tug.` | `-7.40` | Standard abbreviation Tug. (Tuğgeneral) |
| 6678 | `^tümh$ → Tümh.` | `-7.31` | Standard abbreviation Tümh. (Tümgeneral) |
| 6672 | `^tbp$ → Tbp.` | `-7.17` | Standard abbreviation Tbp. (Tabip) |
| 6653 | `^müd$ → Müd.` | `-7.14` | Standard abbreviation Müd. (Müdür) |
| 6683 | `^yd$ → Yd.` | `-6.99` | Standard abbreviation Yd. (Yüzbaşı) |
| 2664 | `^yararmı$ → yarar_mı` | `-6.66` | Correctly separates question particle mı |
| 6221 | `^hakimliğinin$ → hâkimliğinin` | `-6.20` | hâkim requires circumflex per TDK |
| 6675 | `^tlf$ → Tlf.` | `-6.11` | Standard abbreviation Tlf. (Telefon) |
| 2137 | `^müz$ → müz.` | `-6.01` | Abbreviation müz. needs period |
| 5456 | `^napsın$ → ne_yapsın` | `-5.93` | Colloquial contraction to standard form |
| 6250 | `^imkanların$ → imkânların` | `-5.93` | imkân circumflex correction |
| 112 | `^Korg$ → Korg.` | `-5.85` | Korg abbreviation gets required period |
| 6655 | `^mür$ → Mür.` | `-5.68` | Standard abbreviation Mür. (Mühürdar) |
| 2740 | `^sevket$ → Şevket` | `-5.66` | Proper noun missing Turkish diacritics |
| 7526 | `^Fels$ → Fels.` | `-5.49` | Fels. abbreviation for felsefe |
| 6370 | `^olaki$ → ola_ki` | `-5.47` | TDK: ola ki ayrı yazılır |
| 6226 | `^hakimlik$ → hâkimlik` | `-5.43` | hâkimlik requires circumflex per TDK |
| 7545 | `^Tbp$ → Tbp.` | `-5.35` | Tbp. abbreviation for tıp |
| 2123 | `^agy$ → a.g.y.` | `-5.30` | Expanded form to a.g.y. |
| 6721 | `^şb$ → Şb.` | `-5.26` | Abbreviation expansion Şb. (Şube) |
| 2709 | `^bektas$ → Bektaş` | `-5.18` | Proper noun capitalization fix |
| 6558 | `^akkese$ → ak_kese` | `-5.11` | Valid compound split for ak kese |

## 3. Track 2 — Proper Nouns, Missing Apostrophes & TDK Parity

- **Univ-only capitalized entries:** **137**
- **Shared capitalized entries with flag diffs (Univ vs TDK):** **693**
  - Univ-only flags: `{'LI': 675, 'SZ': 675, 'LK': 673, 'KC': 8, 'pOA': 7, 'pOC': 7, 'pOI': 7, 'pOL': 7, 'pON': 7, 'pOP': 7, 'pOR': 7, 'pOY': 7, 'LCI': 5, 'LF': 5, 'LFK': 5, 'LSZ': 5, 'PB': 3, 'PF': 3, 'pFA': 2, 'pFC': 2, 'pFI': 2, 'pFL': 2, 'pFN': 2, 'pFP': 2, 'pFR': 2, 'pFY': 2, 'CI': 1, 'CK': 1, 'DE': 1, 'DL': 1, 'DT': 1, 'F3': 1, 'L2': 1, 'P3': 1, 'P7': 1, 'PP': 1, 'PU': 1, 'PW': 1, 'Q2': 1, 'R2': 1, 'SL': 1, 'a3': 1, 'cl': 1, 'i2': 1, 'n3': 1, 'y2': 1, 'pBA': 1, 'pBC': 1, 'pBI': 1, 'pBL': 1, 'pBN': 1, 'pBP': 1, 'pBR': 1, 'pBY': 1}`
  - TDK-only flags: `{'LK': 8, 'DE': 5, 'CK': 3, 'LI': 3, 'SZ': 3, 'KC': 1, 'PB': 1, 'pBA': 1, 'pBC': 1, 'pBI': 1, 'pBL': 1, 'pBN': 1, 'pBP': 1, 'pBR': 1, 'pBY': 1, 'DL': 1, 'DT': 1}`
- **`p/ç/t/k` proper-noun voicing divergences (Univ vs TDK):** **0**
- **`custom_names` with plain `COMMON_CASE_CHARS`:** derived=697, non-derived/suspicious=14
  - Qwen4 verdicts on suspicious: `{'homograph_common_keep': 14}`
- **Missing-apostrophe forms accepted in TDK (top 2,000 names × 8 suffixes):** **1848**

### Top Missing-Apostrophe Leaks Accepted in TDK (by lowercase freq)
| Name | Form | Lower Freq | Has Common Case | Lower in TDK |
| --- | --- | ---: | :---: | :---: |
| `Ne` | `Neda` | 2,063,209 | False | True |
| `Zaman` | `Zamanda` | 1,620,174 | False | True |
| `Alan` | `Alanda` | 910,683 | False | True |
| `Güzel` | `Güzelde` | 849,806 | False | True |
| `Uygun` | `Uygunda` | 830,118 | False | True |
| `Uzun` | `Uzunda` | 759,373 | False | True |
| `Olur` | `Olurda` | 645,730 | False | True |
| `İstanbul` | `İstanbulin` | 633,756 | False | False |
| `Az` | `Azda` | 629,595 | False | True |
| `Dünya` | `Dünyada` | 600,623 | False | True |
| `Küçük` | `Küçükte` | 525,897 | False | True |
| `Ay` | `Ayda` | 448,950 | False | True |
| `Yeniden` | `Yenidende` | 435,649 | False | True |
| `El` | `Elde` | 404,565 | False | True |
| `Temel` | `Temelde` | 390,981 | False | True |
| `Genç` | `Gençte` | 358,991 | False | True |
| `Müşteri` | `Müşteride` | 336,966 | False | True |
| `Verdi` | `Verdide` | 324,518 | False | True |
| `İn` | `İnde` | 324,046 | False | True |
| `Araç` | `Araçta` | 292,443 | False | True |
| `Dolar` | `Dolarda` | 273,335 | False | True |
| `Orta` | `Ortada` | 254,715 | False | True |
| `Altın` | `Altında` | 254,513 | False | True |
| `Kalan` | `Kalanda` | 253,493 | False | True |
| `Deniz` | `Denizde` | 237,927 | True | True |
| `Allah` | `Allahta` | 224,017 | False | True |
| `Hak` | `Hakta` | 217,904 | False | True |
| `Te` | `Teda` | 208,971 | False | True |
| `Can` | `Canda` | 189,744 | False | True |
| `Posta` | `Postada` | 180,975 | False | True |
| `Sabah` | `Sabahta` | 180,472 | False | True |
| `Cumhuriyet` | `Cumhuriyette` | 180,213 | True | True |
| `Akşam` | `Akşamda` | 177,087 | False | True |
| `Güneş` | `Güneşte` | 176,702 | False | True |
| `Pazar` | `Pazarda` | 175,704 | False | True |

## 4. Track 3 — Dotted Abbreviations (TDK 2026 + `custom_abbreviations.json`)

- **Missing TDK 2026 single-dotted:** `['Bl.']`
- **Missing `custom_abbreviations.json` dotted (in TDK):** `[]` (total=0)
- **Zero-affix dotted entries in TDK:** `['No.lu', 'No.suz', 'bak.', 'haz.', 'krş.']`
- **Dotted + apostrophe (`'leri`/`'da`/`'a`/...) leaks in TDK:** **0** -> `[]`
- **Bare undotted forms accepted in TDK:** **96** | Qwen4: `{'forbidden_undotted_abbrev': 58, 'keep_real_word_or_unit': 38}`
- **Rejected bare undotted forms NOT suggesting dotted at Rank 1:** **35**

### Qwen4 `forbidden_undotted_abbrev` (58 total)
| Bare | Dotted | TDK Meaning | Freq | Lower in TDK | Note |
| --- | --- | --- | ---: | :---: | --- |
| `No` | `No.` | Numara | 125,816 | False | Numara abbreviation requires period |
| `Hz` | `Hz.` | Hazret, Hazreti; Hizmet, hizmette | 120,625 | True | Hazret abbreviation requires period per TDK |
| `Kur` | `Kur.` | Kurmay | 67,310 | True | Kurmay abbreviation requires period |
| `Org` | `Org.` | Orgeneral | 51,364 | True | Orgeneral abbreviation requires period |
| `dk` | `dk.` | Dakika | 45,283 | True | TDK requires period for dakika abbreviation |
| `gr` | `gr.` | Gramer | 42,899 | True | TDK abbreviation for gramer needs period |
| `Rum` | `Rum.` | Rumca | 38,043 | False | Rumca abbreviation requires period |
| `Mah` | `Mah.` | Mahalle, mahallesi; Mahkeme, mahkemesi | 36,504 | True | Mahalle/Mahkeme abbreviation requires period |
| `İt` | `İt.` | İtalyanca | 34,286 | True | TDK language abbreviation requires period |
| `Or` | `Or.` | Ordu | 32,944 | False | Ordu abbreviation requires period |
| `haz` | `haz.` | Hazırlayan | 32,156 | True | TDK abbreviation for hazırlayan needs period |
| `Ltd` | `Ltd.` | Limitet | 30,179 | False | Limitet abbreviation requires period |
| `Mac` | `Mac.` | Macarca | 27,779 | False | Macarca abbreviation requires period |
| `Sn` | `Sn.` | Sayın | 24,739 | True | TDK abbreviation Sayın requires period |
| `sn` | `sn.` | Saniye | 24,739 | True | TDK requires period for saniye abbreviation |
| `foto` | `foto.` |  | 21,719 | True | Abbreviation for fotoğraf requires period |
| `man` | `man.` | Mantık | 20,521 | True | Abbreviation for mantık requires period |
| `sat` | `sat.` |  | 19,179 | True | Abbreviation requires period per TDK rules |
| `Şti` | `Şti.` |  | 17,611 | False | Şirket abbreviation requires period per TDK |
| `Gen` | `Gen.` | General | 17,326 | True | Military rank abbreviation requires period |
| `Md` | `Md.` | Müdür, müdürlük, müdürlüğü | 15,249 | True | Müdür abbreviation requires period |
| `min` | `min.` | Mineraloji | 15,168 | True | Abbreviation for mineraloji requires period |
| `mat` | `mat.` | Matematik | 14,069 | True | Abbreviation for matematik requires period |
| `Far` | `Far.` | Farsça | 10,558 | True | Abbreviation for Farsça requires period |
| `Sok` | `Sok.` | Sokak | 9,943 | False | Abbreviation Sokak requires period |
| `Port` | `Port.` | Portekizce | 9,841 | False | Portekizce abbreviation requires period |
| `ark` | `ark.` | Arkeoloji | 7,755 | True | Abbreviation Arkeoloji requires period |
| `Tb` | `Tb.` | Tabur | 6,571 | True | Military abbreviation Tabur requires period |
| `dak` | `dak.` |  | 6,102 | True | Abbreviation for dakika requires period |
| `Fr` | `Fr.` | Fransızca | 5,170 | False | Abbreviation for Fransızca requires period |
| `ant` | `ant.` | Antropoloji | 4,905 | True | Abbreviation Antropoloji requires period |
| `Kom` | `Kom.` |  | 4,301 | True | Abbreviation requires period per TDK |
| `Kor` | `Kor.` | Kolordu | 3,355 | True | Military rank abbreviation requires period |
| `Yun` | `Yun.` | Yunanca | 3,288 | False | Abbreviation Yunanca requires period |
| `Sr` | `Sr.` |  | 3,132 | False | Abbreviation requires period per TDK |
| `ped` | `ped.` | Pedagoji | 2,841 | True | Abbreviation for pedagoji requires period |
| `Por` | `Por.` |  | 2,412 | True | Portekizce abbreviation requires period |
| `Sb` | `Sb.` | Subay | 2,360 | False | Military abbreviation Subay requires period |
| `kr` | `kr.` | Kuruş | 2,107 | True | TDK requires period for kuruş abbreviation |
| `Mim` | `Mim.` |  | 2,075 | True | Mimar abbreviation requires period |
| `mim` | `mim.` | Mimarlık | 2,075 | True | Abbreviation for mimarlık requires period |
| `Fak` | `Fak.` | Fakülte | 1,823 | True | Fakülte abbreviation requires period per TDK |
| `Ora` | `Ora.` | Oramiral | 1,528 | True | Oramiral abbreviation requires period |
| `mey` | `mey.` |  | 1,379 | True | Abbreviation requires period per TDK rules |
| `doğ` | `doğ.` | Doğum tarihi | 1,044 | True | Abbreviation for doğum tarihi needs period |
| `krş` | `krş.` | Karşılaştırınız | 816 | True | TDK requires period for karşılaştırınız |
| `Zir` | `Zir.` |  | 741 | True | Abbreviation requires period per TDK |
| `Yb` | `Yb.` | Yarbay | 593 | False | Military abbreviation Yarbay requires period |
| `Gön` | `Gön.` | Gönderen | 494 | True | Abbreviation for Gönderen requires period |
| `gön` | `gön.` |  | 494 | True | Abbreviation requires period per TDK rules |
| `Korg` | `Korg.` | Korgeneral | 416 | False | Korgeneral abbreviation requires period |
| `Kora` | `Kora.` | Koramiral | 388 | False | Koramiral abbreviation requires period |
| `ekon` | `ekon.` | Ekonomi | 162 | True | Abbreviation for ekonomi requires period |
| `Tuğa` | `Tuğa.` | Tuğamiral | 23 | False | Military rank abbreviation requires period |
| `H` | `H.` |  | 0 | False | Single-letter abbreviation requires period |
| `J` | `J.` |  | 0 | False | Single-letter abbreviation requires period |
| `K` | `K.` |  | 0 | False | Single-letter abbreviation requires period |
| `T` | `T.` | Türkçe | 0 | True | Single-letter abbreviation requires period |

### Missing Bare → Dotted Rank-1 REPs (35 total, showing top 40)
| Bare | Expected Dotted | Current Top-3 | Freq | Meaning |
| --- | --- | --- | ---: | --- |
| `no` | `no.` | `on, No, mo` | 125,816 |  |
| `hz` | `hz.` | `Hz., uz, ha` | 120,625 |  |
| `sa` | `sa.` | `se, as, da` | 30,908 | Saat |
| `St` | `St.` | `At, Sr, Sg` | 28,187 |  |
| `Tic` | `Tic.` | `tic., Ti, Tc` | 17,887 |  |
| `tic` | `tic.` | `Tic., tic., ti` | 17,887 | Ticaret |
| `lt` | `lt.` | `ot, öt, l` | 12,204 |  |
| `age` | `age.` | `a.g.e., age., ege` | 7,261 | Adı geçen eser |
| `İst` | `İst.` | `İsa, Ast, Üst` | 7,256 |  |
| `bk` | `bk.` | `Bk, bö, bak` | 6,904 | Bakınız |
| `bs` | `bs.` | `ps, ns, ba` | 2,588 | Baskı, basım |
| `Ort` | `Ort.` | `Ört, Org, Or` | 2,179 | Ortaklık, ortakları, ortaklığı |
| `Yd` | `Yd.` | `YD, Yd., Gd` | 2,095 |  |
| `İşl` | `İşl.` | `işl., İş, İl` | 1,924 |  |
| `Bl` | `Bl.` | `Bk, B, L` | 1,596 | Bölük |
| `bl` | `bl.` | `hl, bö, l` | 1,596 | Bilişim |
| `gn` | `gn.` | `g, n, gan` | 1,530 | Genel |
| `Kd` | `Kd.` | `KD, Md, Kr` | 1,383 |  |
| `agm` | `agm.` | `AGM, a.g.m., agm.` | 732 | Adı geçen makale |
| `ui` | `ui.` | `u, udi, uzi` | 376 |  |
| `mec` | `mec.` | `meç, cem, me` | 361 | Mecaz |
| `fel` | `fel.` | `fal, lef, del` | 326 | Felsefe |
| `hek` | `hek.` | `hak, keh, yek` | 299 | Hekimlik, hekim, hekimi |
| `huk` | `huk.` | `HUK, huk., huğ` | 179 | Hukuk |
| `fiz` | `fiz.` | `diz, giz, tiz` | 160 | Fizik |
| `Zool` | `Zool.` | `zool., Zoom` | 9 |  |
| `zool` | `zool.` | `Zool., zool.` | 9 | Zooloji |
| `Telg` | `Telg.` | `telg., Teli, Tel` | 0 |  |
| `astrol` | `astrol.` | `Castrol, astrol., astrolog` | 0 | Astroloji |
| `c` | `c.` | `C, v, ca` | 0 |  |
| `e` | `e.` | `E, w, en` | 0 | Edat |
| `f` | `f.` | `F, g, v` | 0 | Fiil |
| `i` | `i.` | `in, ni, il` | 0 |  |
| `s` | `s.` | `S, a, w` | 0 | Sayfa |
| `telg` | `telg.` | `Telg., telg., tel` | 0 | Telgraf |

## 5. Track 4 — FineWeb-2 Top 500 Real-World OOV Lowercase Words

- **Qwen4 verdicts:**
  - `foreign_or_slang_skip`: **70**
  - `proper_noun_needs_cap`: **268**
  - `typo_needs_rep`: **31**
  - `valid_missing_turkish_word`: **17**

### Valid Missing Turkish Words (17 total, showing top 40)
| Token | Canonical | Freq | Cur Top-3 | Bilge Δ (`tok-top1`) | Note |
| --- | --- | ---: | --- | ---: | --- |
| `kağıt` | `kağıt` | 59,576 | `kâğıt, kayıt, kaşıt` | `+3.01` | Standard Turkish word for paper |
| `zeka` | `zeka` | 52,857 | `zekâ, keza, zeki` | `+0.46` | Standard Turkish word for intelligence |
| `mekan` | `mekan` | 50,630 | `mekân, meken, megan` | `+1.20` | Valid modern Turkish word, circumflex optional |
| `hikaye` | `hikaye` | 46,327 | `hikâye, hakiye, himaye` | `+3.87` | Valid modern Turkish word, circumflex optional |
| `imkan` | `imkan` | 46,221 | `imkân, imken, mikan` | `+2.09` | Valid modern Turkish word, circumflex optional |
| `hikayesi` | `hikayesi` | 42,080 | `hikâyesi, himayesi, vikayesi` | `-0.61` | Valid inflected form of hikaye |
| `anti` | `anti` | 41,420 | `ahti, ant, ani` | `+8.87` | Absorbed prefix used in compounds |
| `rüzgar` | `rüzgar` | 39,589 | `rüzgâr` | `+4.30` | Valid modern spelling without circumflex |
| `premium` | `premium` | 25,159 | `Premiere, prezidyum, prealbumin` | `+4.64` | Established loanword in Turkish usage |
| `nolu` | `nolu` | 23,433 | `onlu, onul, Nolu` | `-2.10` | Valid suffixal form of no + -lu |
| `hint` | `hint` | 22,822 | `Hint, hin, hit` | `-7.20` | Common noun: pomegranate seed, lowercase |
| `admin` | `admin` | 20,233 | `idman, adin, amin` | `+4.13` | Widely adopted tech loanword in Turkish |
| `şikayetler` | `şikayetler` | 18,459 | `şikâyetler` | `+6.38` | Valid plural; TDK accepts both şikayet/şikayet |
| `hikayesini` | `hikayesini` | 16,652 | `hikâyesini, himayesini, vikayesini` | `+2.10` | TDK 2026 accepts without circumflex |
| `imkanlar` | `imkanlar` | 16,603 | `imkânlar, imanlar` | `+1.72` | TDK 2026 accepts without circumflex |
| `yanısıra` | `yanısıra` | 16,563 | `yanı sıra, yarısına` | `+0.54` | TDK accepts as single written word |
| `şikayetleri` | `şikayetleri` | 16,473 | `şikâyetleri` | `+1.92` | TDK 2026 accepts without circumflex |

### High-Frequency Typos Needing `REP` (31 total, showing top 35)
| Token | Canonical | Freq | Cur Top-3 | Bilge Δ (`canon-tok`) | Note |
| --- | --- | ---: | --- | ---: | --- |
| `escort` | `eskort` | 468,191 | `eskort, Scorsese, Ecosport` | `-0.75` | TDK canonical form is eskort |
| `yada` | `ya da` | 140,808 | `ya da, yâda, yata` | `+5.27` | Conjunction written as two separate words |
| `imkanı` | `imkânı` | 137,808 | `imkânı, mikanı, imlanı` | `-1.13` | Missing circumflex on â in imkânı |
| `adeta` | `âdeta` | 96,312 | `âdeta, adata, edata` | `-2.00` | Missing circumflex on â in âdeta |
| `şikayet` | `şikâyet` | 78,484 | `şikâyet` | `-2.41` | Missing circumflex on second a |
| `ınstagram` | `Instagram` | 70,645 | `Instagram` | `+10.74` | Wrong dotless ı instead of i |
| `icin` | `için` | 51,597 | `için, cini, ivin` | `+2.42` | Missing dotted c; should be için |
| `hemde` | `hem de` | 33,130 | `hem de, gemde, jemde` | `+7.99` | Conjunction hem de written separately |
| `hoşgeldin` | `hoş geldin` | 33,002 | `hoş geldin` | `+5.17` | Greeting phrase written as two words |
| `şuan` | `şu an` | 31,750 | `şu an, şuna, puan` | `+5.77` | Time expression written as two words |
| `birşey` | `bir şey` | 28,953 | `bir şey, birey` | `+7.75` | Must be written as two words |
| `imkanları` | `imkânları` | 28,122 | `imkânları, imanları` | `-2.38` | Missing circumflex on â |
| `imkansız` | `imkânsız` | 26,797 | `imkânsız, imkânsiz, imansız` | `-3.04` | Missing circumflex on â |
| `herşey` | `her şey` | 25,282 | `her şey` | `+6.59` | Open compound written separately |
| `mahkum` | `mahkûm` | 24,402 | `mahkûm, mahrum, mahdum` | `-1.24` | Missing circumflex on û per TDK |
| `covıd` | `covid` | 22,916 | `covid, Covid` | `+8.01` | Wrong dotless ı; should be cı |
| `aviator` | `aviatör` | 22,663 | `aviatör` | `+3.59` | Missing diacritic; Turkish form is aviatör |
| `kağıdı` | `kâğıdı` | 22,641 | `kâğıdı, kakıdı, kığıda` | `-2.43` | TDK requires circumflex: kâğıdı |
| `binali` | `binalı` | 21,969 | `binalı, bineli, banili` | `+0.92` | Missing dotless ı; correct form binalı |
| `ahmed` | `Ahmet` | 21,771 | `Ahmet, meddah, zahme` | `+3.28` | Turkish form is Ahmet, not Ahmed |
| `nikah` | `nikâh` | 21,431 | `nikâh, nikap` | `-2.66` | TDK requires circumflex: nikâh |
| `orjinal` | `orijinal` | 20,963 | `orijinal` | `+2.26` | Non-standard spelling; TDK canonical is orijinal |
| `hikayeleri` | `hikâyeleri` | 20,623 | `hikâyeleri, himayeleri, vikayeleri` | `-0.51` | Missing circumflex on â per TDK |
| `flash` | `flaş` | 18,897 | `flaş` | `+3.33` | TDK Turkish adaptation uses ş not sh |
| `şikayetçi` | `şikâyetçi` | 18,745 | `şikâyetçi` | `-0.58` | TDK requires circumflex on â |
| `guzel` | `güzel` | 18,677 | `güzel, gazel` | `+9.69` | Missing umlaut on ü |
| `türkiyenin` | `Türkiye'nin` | 18,156 | `Türkiyelinin, Türkiyelin, türküleyenin` | `+8.34` | Proper noun needs apostrophe before suffix |
| `makina` | `makine` | 17,892 | `makine, mikana, manika` | `+7.47` | Arabic-origin loan; TDK standard is makine |
| `nasil` | `nasıl` | 17,732 | `nasıl, nesil, nazil` | `+7.45` | Missing dot under s in nasıl |
| `degil` | `değil` | 16,395 | `değil, gedil, debil` | `+7.75` | Missing diacritic on ğ |
| `makinası` | `makinesi` | 16,307 | `makinesi, manikası, marinası` | `+1.17` | Vowel harmony error; should be makinesi |

### Proper Nouns Needing Capitalization (268 total, showing top 30)
| Token | Canonical | Freq | Cur Top-3 | Note |
| --- | --- | ---: | --- | --- |
| `türkiye` | `Türkiye` | 955,850 | `Türkiye, türküye, terkiye` | Country name must be capitalized |
| `türk` | `Türk` | 884,845 | `trük, Türk, tür` | Ethnonym must be capitalized in Turkish |
| `istanbul` | `İstanbul` | 633,756 | `İstanbul` | City name must be capitalized |
| `avrupa` | `Avrupa` | 355,432 | `Avrupa` | Continent name must be capitalized |
| `ankara` | `Ankara` | 345,130 | `Ankara, arkana, anlara` | City name must be capitalized |
| `mehmet` | `Mehmet` | 294,479 | `Mehmet, vehmet, fehmet` | Person name must be capitalized |
| `erdoğan` | `Erdoğan` | 259,990 | `Erdoğan, Orleans, endonöryum` | Person surname must be capitalized |
| `mustafa` | `Mustafa` | 255,359 | `Mustafa, mutafa, mutafsa` | Person name must be capitalized |
| `izmir` | `İzmir` | 223,090 | `İzmir, izdir, izmiş` | City name must be capitalized |
| `ahmet` | `Ahmet` | 222,474 | `Ahmet, rahmet, zahmet` | Person name must be capitalized |
| `anadolu` | `Anadolu` | 199,561 | `Anadolu, anayolu` | Geographic region name must be capitalized |
| `türkçe` | `Türkçe` | 191,408 | `trükçe, Türkçe, terkçe` | Language name must be capitalized |
| `google` | `Google` | 173,157 | `Google` | Brand name requires capitalization |
| `rusya` | `Rusya` | 149,485 | `Rusya, ruaya, Prusya` | Country name requires capitalization |
| `osmanlı` | `Osmanlı` | 145,266 | `Osmanlı, ormanlı` | Dynasty name requires capitalization |
| `android` | `Android` | 143,032 | `Android` | Brand/product name requires capitalization |
| `islam` | `İslam` | 136,201 | `İslam, aslim, ilam` | Religion name requires capitalization |
| `facebook` | `Facebook` | 134,793 | `Facebook, martolos, ezoterik` | Brand name requires capitalization |
| `atatürk` | `Atatürk` | 130,203 | `Atatürk` | Person name requires capitalization |
| `antalya` | `Antalya` | 129,406 | `Antalya` | City name requires capitalization |
| `ingilizce` | `İngilizce` | 128,187 | `İngilizce, ilginizce` | Language name requires capitalization |
| `http` | `HTTP` | 109,230 | `HTTP` | Technical acronym requires all caps |
| `suriye` | `Suriye` | 108,305 | `Suriye, sureyi, sufiye` | Country name requires capitalization |
| `tayyip` | `Tayyip` | 107,651 | `Tayyip, tayip, sanayi` | Person name requires capitalization |
| `iphone` | `iPhone` | 105,008 | `İphone, iPhone` | Brand name with specific casing |
| `ibrahim` | `İbrahim` | 103,621 | `İbrahim` | Person name requires capitalization |
| `amerika` | `Amerika` | 98,891 | `Amerika, amerikan` | Continent name requires capitalization |
| `fenerbahçe` | `Fenerbahçe` | 98,859 | `Fenerbahçe, fenercilik, pederşahi` | Sports club name requires capitalization |
| `israil` | `İsrail` | 98,809 | `İsrail` | Country name requires capitalization |
| `galatasaray` | `Galatasaray` | 97,883 | `Galatasaray` | Sports club name requires capitalization |

