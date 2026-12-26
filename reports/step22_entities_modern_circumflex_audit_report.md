# Step 22 Phase 22A — Missing Entities, Modern/Scientific Vocab & TDK 2026 Circumflex Audit

> **Status:** Review-only Phase 22A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, `tests/`, or `README.md`).
> **Strict TDK 2026 rule enforced:** `İslâm` is **rejected/mapped to `İslam`** (`{'probe': 'İslâm', 'target': 'İslam', 'freq': 25322, 'bilge_delta': 4.88, 'note': 'TDK 2026 spells İslam without circumflex'}`).

## 1. Modal Runs & Spend
| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |
|---|---|---|---:|---:|
| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `2817/2815` items (`retry_fail=0`) | `218.0s` | `\$0.2392` |
| `BILGEM-AI/Bilge-9B-base` | L4 (`bfloat16` log-prob) | `3831/3831` sents | `40.9s` | `\$0.0091` |
| **Step 22A Total** | — | — | — | **`\$0.2483`** |

**Cumulative Modal Spend (Steps 0–22A):** `\$10.16 / \$30.00` (~`\$19.84` remaining).

## 2. Summary Counts Across All 6 Tracks
- **Track 1A (`missing_proper_nouns`):** **`353`** Qwen4-verified proper nouns to add (hard-excluding `İslâm`).
- **Track 1A (`titlecase_acronym_reps`):** **`194`** safe Title-case acronym `REP`s (`Tbmm -> TBMM`, `Kpss -> KPSS`, etc.).
- **Track 1B (`missing_modern_sci_words`):** **`398`** TDK-valid additions + **`438`** Universal-only modern/scientific/medical additions.
- **Track 2A (`tdk_dual_hatted_pairs`):** `32` true homographs kept; **`31`** illicit unhatted forms flagged.
- **Track 2B (`tdk_inflected_circumflex_leaks`):** `42` valid noun-inflection homographs kept; **`44`** illicit-both + **`97`** illicit-TDK-only.
- **Track 2C (`archaic_hat_typos`):** **`18`** archaic circumflex `REP`s (incl. `İslâm -> İslam`).

### Top 25 Missing Proper Nouns (`valid_proper_add`)
`Erkan` (26,801, back_unrounded/back), `Binali` (21,850, front_unrounded/front), `Kamil` (13,313, back_unrounded/front), `Mehmed` (12,004, front_unrounded/front), `Mahmud` (8,462, back_rounded/back), `Seyyid` (7,572, front_unrounded/front), `Kağıthane` (6,444, front_rounded/front), `Fetullahçı` (6,414, back_unrounded/back), `Barack` (5,961, back_rounded/back), `Sergey` (5,257, front_unrounded/front), `Murad` (5,126, back_rounded/back), `Cevat` (5,076, front_unrounded/back), `Mevlid` (4,956, front_unrounded/front), `Rifat` (4,633, back_rounded/back), `Şehitkamil` (4,396, back_rounded/front), `Demirdöküm` (4,086, front_rounded/front), `Kahta` (3,880, back_unrounded/back), `Lumia` (3,689, front_rounded/back), `Cristiano` (3,652, back_rounded/back), `Dota` (3,606, back_rounded/back), `BioNTech` (3,481, front_rounded/front), `Zenfone` (3,373, front_unrounded/back), `Independent` (3,362, front_unrounded/back), `Aston` (3,280, back_rounded/back), `Bravofly` (3,261, back_rounded/front)

### Top 25 Title-Case Acronym `REP`s (`safe_acronym_rep`)
`Pkk → PKK` (70,525, Δ=+5.53), `Fetö → FETÖ` (69,006, Δ=+1.15), `Hdp → HDP` (52,833, Δ=+5.89), `Sms → SMS` (34,683, Δ=+5.63), `Işid → IŞİD` (27,873, Δ=+4.37), `İha → İHA` (26,850, Δ=+1.22), `Apk → APK` (25,063, Δ=+4.92), `Btc → BTC` (23,629, Δ=+5.21), `İbb → İBB` (19,645, Δ=+3.65), `Bıst → BIST` (17,736, Δ=+4.13), `Imdb → IMDb` (17,088, Δ=+5.03), `Ssl → SSL` (16,563, Δ=+7.43), `Eur → EUR` (16,212, Δ=-0.10), `Pyd → PYD` (15,605, Δ=+7.39), `Ypg → YPG` (13,584, Δ=+3.89), `Pvc → PVC` (13,410, Δ=+4.63), `Ohal → OHAL` (12,454, Δ=+1.16), `Bdp → BDP` (12,252, Δ=+2.71), `Nft → NFT` (11,214, Δ=+4.77), `Dns → DNS` (10,999, Δ=+4.10), `Yks → YKS` (10,608, Δ=+6.22), `Deaş → DEAŞ` (10,565, Δ=+3.30), `Pubg → PUBG` (10,444, Δ=+4.10), `Cnn → CNN` (10,168, Δ=+8.05), `Ygs → YGS` (9,917, Δ=+3.92)

### Top 25 TDK-Valid Missing Words (`valid_tdk_add`)
`imkanı` (137,808), `adeta` (96,312), `şikayet` (78,484, NoVoicing), `kağıt` (59,576, Voicing), `zeka` (52,857), `mekan` (50,630), `hikaye` (46,327), `imkan` (46,221), `hikayesi` (42,080), `rüzgar` (39,589), `imkanları` (28,122), `imkansız` (26,797), `mahkum` (24,402), `burda` (17,602), `hikayeler` (15,356), `mekanda` (14,855), `inkar` (14,481), `mekanı` (14,440), `imkanına` (12,833), `mekanlar` (12,362), `dükkan` (12,285), `mynet` (12,204, NoVoicing), `mekanları` (11,949), `muhafazakar` (11,587), `nerde` (11,489)

### Top 25 Universal-Only Modern/Scientific Words (`valid_universal_modern_add`)
`http` (109,230, NoVoicing), `https` (94,660), `HTML` (26,493), `blockchain` (20,784), `slotlar` (14,477), `metaverse` (6,501), `aktive` (6,217), `blogger` (4,930), `holdem` (4,637), `pulmoner` (4,065), `molotof` (3,365), `ebook` (3,330, NoVoicing), `apps` (3,171), `casino` (3,166), `fintech` (3,139), `servikal` (3,083), `enflamatuar` (2,951), `pimaş` (2,915), `keylogger` (2,880), `serebral` (2,811, InverseHarmony), `glisemik` (2,728, Voicing), `permalink` (2,682, NoVoicing), `dropshipping` (2,655), `slot` (2,633, NoVoicing), `bebekoloji` (876)

### Track 2A Illicit Dual-Hatted Pairs
`adem → âdem` (illicit_unhatted_tdk_only, Δ=-2.87), `ademiyet → âdemiyet` (illicit_unhatted_both, Δ=-0.15), `alemci → âlemci` (illicit_unhatted_tdk_only, Δ=-7.42), `alemcilik → âlemcilik` (illicit_unhatted_both, Δ=-2.31), `alim → âlim` (illicit_unhatted_both, Δ=-1.69), `araz → âraz` (illicit_unhatted_tdk_only, Δ=-7.09), `batın → bâtın` (illicit_unhatted_tdk_only, Δ=-4.98), `dahil → dâhil` (illicit_unhatted_tdk_only, Δ=-0.15), `emir → emîr` (illicit_unhatted_tdk_only, Δ=-6.23), `fani → fâni` (illicit_unhatted_tdk_only, Δ=-5.65), `hal → hâl` (illicit_unhatted_tdk_only, Δ=0.36), `harbi → harbî` (illicit_unhatted_tdk_only, Δ=-9.2), `ilahi → ilahî` (illicit_unhatted_tdk_only, Δ=-4.56), `kabil → kabîl` (illicit_unhatted_tdk_only, Δ=-2.71), `karlıca → kârlıca` (illicit_unhatted_both, Δ=-1.64), `karlılık → kârlılık` (illicit_unhatted_both, Δ=-2.34), `karsız → kârsız` (illicit_unhatted_both, Δ=-3.13), `karsızlık → kârsızlık` (illicit_unhatted_both, Δ=-2.29), `lam → lâm` (illicit_unhatted_tdk_only, Δ=-3.6), `manici → mânici` (illicit_unhatted_both, Δ=-4.42), `metin → metîn` (illicit_unhatted_tdk_only, Δ=-11.05), `milli → millî` (illicit_unhatted_tdk_only, Δ=-3.56), `rahim → rahîm` (illicit_unhatted_tdk_only, Δ=-4.84), `sadır → sâdır` (illicit_unhatted_tdk_only, Δ=-4.41), `tabii → tâbii` (illicit_unhatted_tdk_only, Δ=-13.13), `vakıa → vâkıâ` (illicit_unhatted_tdk_only, Δ=-11.83), `vale → vâle` (illicit_unhatted_tdk_only, Δ=-6.0), `varisli → vârisli` (illicit_unhatted_tdk_only, Δ=-1.41), `varissiz → vârissiz` (illicit_unhatted_both, Δ=-3.67), `zahir → zahîr` (illicit_unhatted_tdk_only, Δ=-1.2), `zati → zatî` (illicit_unhatted_tdk_only, Δ=-3.99)

### Top 25 Track 2B Illicit Inflected Circumflex Forms (Both / TDK-Only)
**Both:** `çividiler → çividîler` (0), `zihniler → zihnîler` (0), `zifirinin → zifirînin` (0), `zifiriler → zifirîler` (0), `zevalinin → zevalînin` (0), `zevaliler → zevalîler` (0), `zecrinin → zecrînin` (0), `zecriler → zecrîler` (0), `tezyininin → tezyinînin` (0), `tezyiniler → tezyinîler` (0), `terkibiler → terkibîler` (0), `tenzihinin → tenzihînin` (0), `tenzihiler → tenzihîler` (0), `tenkidiler → tenkidîler` (0), `temsililer → temsilîler` (0), `tedricinin → tedricînin` (0), `tedriciler → tedricîler` (0), `tatbikiler → tatbikîler` (0), `tasviriler → tasvirîler` (0), `irsinin → irsînin` (0)

**TDK-Only:** `tahlilinin → tahlilînin` (149), `emirlikler → emîrlikler` (124), `yaranı → yâranı` (79), `tabiinin → tâbiinin` (78), `taklidinin → taklidînin` (61), `emirlikten → emîrlikten` (48), `cehenneminin → cehennemînin` (38), `beşerinin → beşerînin` (30), `hilalinin → hilalînin` (27), `terkibinin → terkibînin` (20), `kalenderiler → kalenderîler` (18), `tatbikinin → tatbikînin` (16), `keyfiler → keyfîler` (16), `tenkidinin → tenkidînin` (10), `filizinin → filizînin` (10), `illilik → illîlik` (8), `zahiriler → zahirîler` (7), `zahirinin → zahirînin` (6), `tahininin → tahinînin` (6), `tabiine → tâbiine` (5)

### Top 20 Track 2C Archaic Non-TDK Circumflex `REP`s
`İslâm → İslam` (25,322, Δ=4.88), `Yâ → Ya` (2,779, Δ=2.21), `Lâkin → Lakin` (2,184, Δ=2.97), `alâ → ala` (1,783, Δ=4.83), `Resûl → Resul` (1,679, Δ=5.34), `İlâhî → İlahi` (1,577, Δ=0.24), `halâ → hala` (1,166, Δ=6.41), `İmrân → İmran` (907, Δ=-1.2), `dînî → dini` (877, Δ=11.24), `hakîm → hakim` (817, Δ=6.61), `Kurdî → Kurdi` (776, Δ=2.74), `Medenî → Medeni` (764, Δ=7.54), `aynî → ayni` (760, Δ=7.36), `Yâni → Yani` (757, Δ=2.78), `Buharî → Buhari` (742, Δ=7.73), `hâşâ → haşa` (689, Δ=-1.71), `hanîfe → hanife` (679, Δ=4.3), `Şâfiî → Şafii` (611, Δ=1.11)
