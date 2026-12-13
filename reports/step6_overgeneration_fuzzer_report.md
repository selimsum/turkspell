# Turkspell Step 6 Report: Overgeneration Perplexity Fuzzer & Hardening (`BILGEM-AI/Bilge-9B-base`)

> **Status**: Phase 6A (Fuzzer Discovery) + Phase 6B (Hardening Fixes & Verification) **COMPLETE**.

## 1. Fuzzer & Bilge-9B-base Summary
- **Model / GPU**: `BILGEM-AI/Bilge-9B-base` on `NVIDIA L4` (`44,603` unique words scored in `156.0s`)
- **Total Fuzzer Candidates (all verified accepted by `hunspell -d tr -l`)**: **36,484**
  - Stream A (SFX/PFX & 2-hop continuation rules across `751` flag paths): **20,000** (`mean Δ NLL = -0.837`, `p90 = +5.072`)
  - Stream B (Edit-distance-1 real-typo FN traps from top 20k vocab): **15,000** (of `22,550` raw traps; `mean Δ NLL = -5.507`, `Δ >= 1.0`: `622`)
  - Stream C (Targeted linguistic stress probes): **1,484** (`mean Δ NLL = -2.008`, `Δ >= 1.0`: `351`)
- **`hunspell -d tr -m` Attribution Coverage**: `36,333 / 36,333` unique accepted forms (`100.0%`)

## 2. Worst Overgenerating `SFX` / `PFX` Flag Paths (<5% Corpus Attestation, Ranked by Bilge Δ)
| Flag Path | Corpus Attest | Mean Δ Mean NLL | Mean Δ Sum NLL | Items | Concrete Examples (`form` vs `control`) |
|---|---|---:|---:|---:|---|
| `I2->cl` | `1/70` | `+5.832` | `+21.868` | 22 | `yerleydi` (vs `yer`, `+15.67`), `yerlesin` (vs `yer`, `+15.17`) |
| `DE->wj` | `6/460` | `+4.900` | `+32.408` | 22 | `birlendirmeyiz` (vs `bir`, `+7.14`), `birlendirirsiniz` (vs `bir`, `+6.80`) |
| `PP->cl` | `0/210` | `+4.610` | `+27.086` | 22 | `birimizeydi` (vs `bir`, `+12.12`), `birimizleydi` (vs `bir`, `+12.12`) |
| `DT->wi` | `3/165` | `+4.604` | `+31.766` | 22 | `çoklaştırırsınız` (vs `çok`, `+8.94`), `çoklaştırmayız` (vs `çok`, `+8.27`) |
| `N2` | `-` | `+4.579` | `+28.345` | 39 | `çokunkilerinde` (vs `çok`, `+8.34`), `çokunkileriyle` (vs `çok`, `+8.34`) |
| `PF->CV` | `5/490` | `+4.575` | `+30.233` | 22 | `birlerinceyiz` (vs `bir`, `+9.51`), `birlerinceydi` (vs `bir`, `+8.51`) |
| `P6` | `-` | `+4.557` | `+28.178` | 136 | `çokunken` (vs `çok`, `+11.40`), `çokundum` (vs `çok`, `+10.90`) |
| `P3->cl` | `2/140` | `+4.301` | `+26.191` | 22 | `birimlesin` (vs `bir`, `+10.82`), `birimleydi` (vs `bir`, `+10.32`) |
| `P7->cl` | `6/180` | `+4.250` | `+24.842` | 22 | `birineydi` (vs `bir`, `+10.65`), `enindeydi` (vs `en`, `+9.71`) |
| `DE->VF` | `5/480` | `+4.220` | `+34.452` | 22 | `birleniyor` (vs `bir`, `+7.07`), `birlendiklerimizle` (vs `bir`, `+5.65`) |
| `DT->VB` | `2/180` | `+4.085` | `+32.084` | 22 | `çoklaştırıyor` (vs `çok`, `+7.06`), `çoklaştırmamanın` (vs `çok`, `+6.94`) |
| `SL->PB` | `0/180` | `+4.058` | `+41.805` | 22 | `çoksallıklardandık` (vs `çok`, `+9.11`), `çoksallıklarınınkilere` (vs `çok`, `+8.63`) |
| `SL->N1` | `1/180` | `+3.929` | `+35.033` | 22 | `çoksallığınkilerin` (vs `çok`, `+6.16`), `busallığınkilerin` (vs `bu`, `+5.87`) |
| `CI->P7` | `2/108` | `+3.857` | `+34.855` | 22 | `enciliğininkilerin` (vs `en`, `+10.24`), `encininkiler` (vs `en`, `+7.88`) |
| `CI->PB` | `0/180` | `+3.795` | `+39.998` | 22 | `çokçular` (vs `çok`, `+8.40`), `çokçuluklardandık` (vs `çok`, `+7.74`) |
| `P2` | `-` | `+3.790` | `+30.010` | 126 | `çokumla` (vs `çok`, `+9.07`), `bumdakilerden` (vs `bu`, `+8.10`) |
| `Y1->CL` | `3/64` | `+3.768` | `+19.235` | 22 | `çokaydı` (vs `çok`, `+11.07`), `çokasın` (vs `çok`, `+10.57`) |
| `SZ->P7` | `3/152` | `+3.718` | `+37.101` | 22 | `ensizliğince` (vs `en`, `+8.28`), `birsizliğince` (vs `bir`, `+7.30`) |
| `DL->wi` | `2/165` | `+3.672` | `+27.370` | 22 | `çoklaşır` (vs `çok`, `+8.90`), `çoklaşırsınız` (vs `çok`, `+6.97`) |
| `CI->n3` | `2/108` | `+3.649` | `+30.285` | 22 | `encinin` (vs `en`, `+8.04`), `encininkilerin` (vs `en`, `+7.99`) |
| `DL->VB` | `2/165` | `+3.575` | `+30.010` | 22 | `çoklaşıyor` (vs `çok`, `+8.90`), `çoklaşmamanın` (vs `çok`, `+6.30`) |
| `SZ->PO` | `0/24` | `+3.546` | `+34.479` | 22 | `çoksuzumuzla` (vs `çok`, `+7.05`), `çoksuzluğumuz` (vs `çok`, `+7.04`) |
| `SZ->PB` | `2/168` | `+3.503` | `+42.879` | 22 | `çoksuzlarınınkilere` (vs `çok`, `+7.34`), `çoksuzlardandık` (vs `çok`, `+7.09`) |
| `SZ->PU` | `4/152` | `+3.457` | `+45.495` | 22 | `ensizindekiyse` (vs `en`, `+6.37`), `birsizindekiyse` (vs `bir`, `+6.23`) |
| `SL->L2` | `0/120` | `+3.423` | `+35.188` | 22 | `enseldekiyken` (vs `en`, `+6.97`), `herselde` (vs `her`, `+6.91`) |
| `LI->P7` | `2/114` | `+3.374` | `+30.711` | 22 | `enliliğininkilerin` (vs `en`, `+8.94`), `birliliğininkilerin` (vs `bir`, `+7.96`) |
| `PR` | `-` | `+3.353` | `+32.712` | 148 | `çokunuzunkileri` (vs `çok`, `+9.72`), `çokunuzunkilere` (vs `çok`, `+9.38`) |
| `SL->P7` | `1/160` | `+3.291` | `+35.558` | 22 | `enselliğince` (vs `en`, `+8.60`), `birselliğince` (vs `bir`, `+7.37`) |
| `PW->cl` | `0/180` | `+3.285` | `+27.896` | 22 | `eninizleydi` (vs `en`, `+8.55`), `eninizesin` (vs `en`, `+7.55`) |
| `PT` | `-` | `+3.267` | `+30.370` | 82 | `çokusun` (vs `çok`, `+9.07`), `çokuyum` (vs `çok`, `+8.07`) |

## 3. Worst Overgenerating 1-Hop Rules (<5% Corpus Attestation, `n >= 5`)
| Flag : Rule | Corpus Attest | Mean Δ Mean NLL | Mean Δ Sum NLL | Concrete Examples |
|---|---|---:|---:|---|
| `L2:-0+dekilere` | `1/26` | `+6.965` | `+24.697` | `birdekilere` (`+12.28`), `herdekilere` (`+10.84`), `endekilere` (`+8.84`) |
| `L2:-0+dekiyken` | `0/26` | `+4.248` | `+31.129` | `endekiyken` (`+12.90`), `birdekiyken` (`+9.09`), `nedekiyken` (`+5.77`) |
| `P6:-0+undur` | `1/22` | `+4.192` | `+19.813` | `çokundur` (`+9.40`), `sonundur` (`+5.29`), `uygunundur` (`+3.69`) |
| `L2:-0+dekiymiş` | `0/26` | `+4.069` | `+30.701` | `endekiymiş` (`+12.40`), `birdekiymiş` (`+8.75`), `nedekiymiş` (`+5.43`) |
| `PF:-0+lerindekiler` | `0/35` | `+4.042` | `+24.191` | `Nelerindekiler` (`+6.94`), `nelerindekiler` (`+6.89`), `büyüklerindekiler` (`+5.62`) |
| `L2:-0+dekilerinde` | `0/26` | `+4.038` | `+30.582` | `endekilerinde` (`+11.88`), `birdekilerinde` (`+8.40`), `nedekilerinde` (`+5.44`) |
| `L2:-0+dekiyse` | `0/26` | `+4.035` | `+30.705` | `endekiyse` (`+11.90`), `birdekiyse` (`+8.75`), `nedekiyse` (`+5.10`) |
| `L2:-0+dekileriyle` | `0/26` | `+3.788` | `+29.868` | `endekileriyle` (`+11.38`), `birdekileriyle` (`+8.07`), `nedekileriyle` (`+5.10`) |
| `L2:-0+dekilerine` | `0/26` | `+3.769` | `+29.694` | `endekilerine` (`+11.90`), `birdekilerine` (`+8.07`), `nedekilerine` (`+4.77`) |
| `L2:-0+dekiydi` | `0/26` | `+3.761` | `+29.562` | `endekiydi` (`+12.90`), `birdekiydi` (`+8.75`), `nedekiydi` (`+4.77`) |
| `CK:-0+cik` | `0/28` | `+3.532` | `+16.181` | `bircik` (`+5.63`), `necik` (`+4.98`), `encik` (`+4.54`) |
| `PF:-0+lerindekiyken` | `0/35` | `+3.525` | `+35.681` | `nelerindekiyken` (`+6.66`), `Nelerindekiyken` (`+4.79`), `enlerindekiyken` (`+4.67`) |
| `L2:-0+dekilerini` | `0/26` | `+3.507` | `+28.980` | `endekilerini` (`+11.40`), `birdekilerini` (`+7.73`), `nedekilerini` (`+4.77`) |
| `PF:-0+lerimce` | `0/35` | `+3.499` | `+24.284` | `nelerimce` (`+7.98`), `Nelerimce` (`+7.17`), `enlerimce` (`+5.34`) |
| `PF:-0+lerininkileri` | `0/35` | `+3.463` | `+28.459` | `enlerininkileri` (`+6.64`), `birlerininkileri` (`+5.61`), `herlerininkileri` (`+4.23`) |
| `PF:-0+lerininkilerin` | `0/35` | `+3.407` | `+28.292` | `enlerininkilerin` (`+6.64`), `birlerininkilerin` (`+5.27`), `herlerininkilerin` (`+3.64`) |
| `L2:-0+dekilerinden` | `0/26` | `+3.390` | `+28.612` | `endekilerinden` (`+11.38`), `birdekilerinden` (`+7.73`), `nedekilerinden` (`+4.44`) |
| `PF:-0+lerinizdekiler` | `0/35` | `+3.272` | `+30.342` | `enlerinizdekiler` (`+7.35`), `birlerinizdekiler` (`+5.69`), `nelerinizdekiler` (`+4.46`) |
| `PB:-0+lardandınız` | `0/35` | `+3.252` | `+30.015` | `çoklardandınız` (`+8.43`), `olanlardandınız` (`+5.31`), `dahalardandınız` (`+5.03`) |
| `DL:-0+leşilmek` | `0/20` | `+3.225` | `+24.561` | `enleşilmek` (`+6.69`), `birleşilmek` (`+6.63`), `neleşilmek` (`+4.98`) |
| `L2:-0+dekilerce` | `0/26` | `+3.178` | `+30.543` | `birdekilerce` (`+8.89`), `endekilerce` (`+7.42`), `nedekilerce` (`+5.12`) |
| `PF:-0+lerimdeki` | `0/35` | `+3.160` | `+22.718` | `iyilerimdeki` (`+6.44`), `nelerimdeki` (`+5.98`), `Nelerimdeki` (`+5.94`) |
| `PV:-0+üyüm` | `1/25` | `+3.038` | `+18.165` | `sözüyüm` (`+6.05`), `bugünüyüm` (`+4.07`), `tümüyüm` (`+3.82`) |
| `PF:-0+lerimizinki` | `0/35` | `+3.011` | `+27.105` | `enlerimizinki` (`+6.43`), `birlerimizinki` (`+5.34`), `nelerimizinki` (`+3.54`) |
| `PF:-0+lerindekiyse` | `0/35` | `+3.001` | `+33.903` | `nelerindekiyse` (`+5.66`), `birlerindekiyse` (`+4.39`), `enlerindekiyse` (`+4.37`) |

## 4. Worst Overgenerating `tr.dic` Stems (Short / Function / Bogus / Wrong-Flag Stems)
| Stem | Len | B Traps | C Leaks | Cum B Freq | Mean Δ | `.dic` Flags (Count) | Top Leaking Examples |
|---|---:|---:|---:|---:|---:|---:|---|
| `kuş` | 3 | 69 | 0 | 3,401,441 | `-5.93` | 24 | `kuşlanılan`←`kullanılan` (`DE+VB`), `kuşlanarak`←`kullanarak` (`DE+VB`), `kuşlanıcı`←`kullanıcı` (`DE+VB`) |
| `yağmak` | 6 | 65 | 0 | 4,060,839 | `-7.11` | 2 | `yağılan`←`yapılan` (`VB`), `yağmak`←`yapmak` (``), `yağılacak`←`yapılacak` (`VB`) |
| `kıllanmak` | 9 | 61 | 0 | 3,153,852 | `-8.21` | 2 | `kıllanılan`←`kullanılan` (`VB`), `kıllanarak`←`kullanarak` (`VB`), `kıllanıcı`←`kullanıcı` (`VB`) |
| `esmek` | 5 | 51 | 0 | 3,660,574 | `-8.65` | 2 | `esilen`←`edilen` (`VF`), `eserek`←`ederek` (`VF`), `esildi`←`edildi` (`VF`) |
| `tapmak` | 6 | 42 | 0 | 1,768,845 | `-9.31` | 2 | `taptı`←`yaptı` (`VB`), `taparak`←`yaparak` (`VB`), `taparken`←`yaparken` (`wa`) |
| `od` | 2 | 39 | 0 | 7,011,496 | `-6.82` | 24 | `odluğu`←`olduğu` (`LK+PT`), `odluğunu`←`olduğunu` (`LK+PT`), `odlu`←`oldu` (`LI`) |
| `elmek` | 5 | 38 | 0 | 1,824,599 | `-8.37` | 2 | `eliyor`←`geliyor` (`VF`), `elecek`←`gelecek` (`VF`), `eldiği`←`geldiği` (`VF`) |
| `oyum` | 4 | 33 | 0 | 1,587,595 | `-8.64` | 24 | `oyumları`←`oyunları` (`PB`), `oyumcu`←`oyuncu` (`CI`), `oyumcular`←`oyuncular` (`CI+PB`) |
| `ilmek` | 5 | 32 | 4 | 961,060 | `-6.06` | 25 | `ileler`←`ile` (`VF`), `ilişi`←`ilişki` (`VF`), `ilesi`←`ailesi` (`VF`) |
| `ar` | 2 | 32 | 0 | 2,387,749 | `-4.15` | 24 | `arcından`←`ardından` (`CI+P5`), `ardır`←`vardır` (`CL`), `arlık`←`aralık` (`LK`) |
| `her` | 3 | 31 | 5 | 2,723,866 | `+2.19` | 24 | `herdekileri`←`her` (`L2`), `herdekilere`←`her` (`L2`), `herdesin`←`her` (`L2+cl`) |
| `tol` | 3 | 31 | 0 | 1,101,467 | `-4.08` | 24 | `tolum`←`toplum` (`P2`), `toluyla`←`yoluyla` (`PT`), `tolları`←`yolları` (`PB`) |
| `onu` | 3 | 30 | 0 | 2,259,677 | `-5.09` | 24 | `onusunda`←`konusunda` (`PT`), `onusu`←`konusu` (`PT`), `onucu`←`sonucu` (`CI`) |
| `aşlamak` | 7 | 30 | 0 | 1,695,578 | `-5.63` | 1 | `aşladı`←`başladı` (`VA`), `aşlayan`←`başlayan` (`VA`), `aşla`←`asla` (`VA`) |
| `gerek` | 5 | 30 | 0 | 1,158,599 | `-8.46` | 16 | `gerekçi`←`gerekli` (`CI`), `gerekleştirilen`←`gerçekleştirilen` (`DT+VF`), `gerekleşen`←`gerçekleşen` (`DL+VF`) |
| `naşlamak` | 8 | 30 | 0 | 1,532,432 | `-10.03` | 1 | `naşladı`←`başladı` (`VA`), `naşlayan`←`başlayan` (`VA`), `naşlar`←`başlar` (`VA`) |
| `ab` | 2 | 29 | 0 | 1,279,802 | `-2.51` | 24 | `abda`←`anda` (`L1`), `absın`←`basın` (`CL`), `abında`←`anında` (`PS`) |
| `ra` | 2 | 29 | 0 | 2,719,781 | `-3.99` | 24 | `rasında`←`arasında` (`PS`), `rasındaki`←`arasındaki` (`PS`), `ralık`←`aralık` (`LK`) |
| `am` | 2 | 29 | 0 | 1,353,357 | `-4.43` | 24 | `amda`←`anda` (`L1`), `amcıyla`←`amacıyla` (`CI+i1`), `amcı`←`amacı` (`CI`) |
| `akmak` | 5 | 29 | 0 | 907,180 | `-6.30` | 2 | `aktın`←`altın` (`VB`), `akanları`←`alanları` (`VB`), `akanlarda`←`alanlarda` (`VB`) |
| `geçek` | 5 | 29 | 0 | 629,647 | `-11.91` | 16 | `geçekleşti`←`gerçekleşti` (`DL+VF`), `geçekleştirildi`←`gerçekleştirildi` (`DT+VF`), `geçekleştirdi`←`gerçekleştirdi` (`DT+VF`) |
| `ballamak` | 8 | 28 | 0 | 1,401,600 | `-4.30` | 1 | `balladı`←`başladı` (`VA`), `ballayan`←`başlayan` (`VA`), `ballıyor`←`başlıyor` (`VA`) |
| `tapılmak` | 8 | 28 | 0 | 2,296,177 | `-6.16` | 2 | `tapılan`←`yapılan` (`VB`), `tapılacak`←`yapılacak` (`VB`), `tapılır`←`yapılır` (`wi`) |
| `na` | 2 | 26 | 0 | 781,824 | `-6.04` | 24 | `nasın`←`basın` (`CL`), `nalık`←`balık` (`LK`), `nalar`←`anlar` (`PB`) |
| `böle` | 4 | 26 | 0 | 1,178,977 | `-6.11` | 24 | `bölece`←`böylece` (`Q2`), `bölede`←`bölgede` (`L2`), `bölesinde`←`bölgesinde` (`PU`) |
| `çakışmak` | 8 | 26 | 0 | 662,519 | `-6.38` | 2 | `çakışmak`←`çalışmak` (``), `çakışıyoruz`←`çalışıyoruz` (`VB`), `çakışanları`←`çalışanları` (`VB`) |
| `naş` | 3 | 26 | 0 | 1,219,397 | `-6.46` | 32 | `naşına`←`başına` (`PS`), `naşta`←`başta` (`L1`), `naşında`←`başında` (`PS`) |
| `oymak` | 5 | 26 | 0 | 827,017 | `-6.79` | 18 | `oyucular`←`oyuncular` (`VR`), `oymamak`←`oynamak` (`VR`), `oyucuların`←`oyuncuların` (`VR`) |
| `orun` | 4 | 26 | 0 | 1,200,732 | `-7.07` | 24 | `orunda`←`zorunda` (`L1`), `orunu`←`sorunu` (`PT`), `orunları`←`sorunları` (`PB`) |
| `hasa` | 4 | 25 | 2 | 781,813 | `-5.13` | 24 | `hasam`←`hasan` (`P1`), `hasalığı`←`hastalığı` (`LK+PS`), `hasalık`←`hastalık` (`LK`) |
| `hak` | 3 | 25 | 0 | 2,936,444 | `-2.80` | 24 | `hakkınsa`←`hakkında` (`G1+P5`), `hakkınca`←`hakkında` (`G1+PS`), `hakın`←`yakın` (`P5`) |
| `doru` | 4 | 25 | 0 | 1,196,785 | `-4.48` | 24 | `dorun`←`sorun` (`P6`), `dorudan`←`doğrudan` (`R1`), `dorunu`←`sorunu` (`P6`) |
| `tün` | 3 | 25 | 0 | 1,906,271 | `-4.72` | 24 | `tünü`←`günü` (`PV`), `tünlük`←`günlük` (`LK`), `tünlerde`←`günlerde` (`PF`) |
| `üre` | 3 | 25 | 0 | 1,604,320 | `-5.38` | 24 | `üreyim`←`üretim` (`cl`), `üresi`←`süresi` (`PU`), `ürede`←`sürede` (`L2`) |
| `oma` | 3 | 25 | 0 | 2,197,834 | `-6.83` | 24 | `oması`←`olması` (`PS`), `omadan`←`olmadan` (`R1`), `omasına`←`olmasına` (`PS`) |
| `ok` | 2 | 24 | 0 | 1,215,276 | `-5.35` | 25 | `oksa`←`olsa` (`CL`), `oktur`←`yoktur` (`CL`), `okmuş`←`olmuş` (`CL`) |
| `hal` | 3 | 24 | 0 | 1,180,858 | `-5.55` | 40 | `halse`←`halde` (`cl`), `halce`←`halde` (`Q2`), `halda`←`halde` (`L1`) |
| `ören` | 4 | 24 | 0 | 942,010 | `-5.99` | 24 | `örenci`←`öğrenci` (`CI`), `örenciler`←`öğrenciler` (`CI+cl`), `örencilerin`←`öğrencilerin` (`CI+PF`) |
| `ala` | 3 | 24 | 0 | 1,048,569 | `-6.54` | 24 | `alamda`←`alanda` (`P1`), `alamı`←`alanı` (`P1`), `alaları`←`alanları` (`PB`) |
| `yaş` | 3 | 24 | 0 | 1,191,018 | `-6.91` | 24 | `yaştı`←`yaptı` (`CL`), `yaşınsa`←`yaşında` (`P5`), `yaşınca`←`yaşında` (`PS`) |

## 5. Edit-Distance-1 Real-Typo FN Traps Breakdown & Top 40 High-Impact Traps
- **Mutation Breakdown (top 15k traps)**: `{'keyboard': 9278, 'delete': 4440, 'transpose': 933, 'diacritic': 279, 'harmony_flip': 70}`
- **Top Attributable `.aff` Flag Causes**: `{'PB': 1022, 'VB': 829, 'PS': 730, 'cl': 678, 'PF': 660, 'VF': 656, 'P7': 533, 'PU': 529, 'P5': 528, '(bare_stem)': 524, 'CL': 499, 'P1': 406, 'P3': 357, 'LI': 348, 'DE+VB': 273}`

| Rank | Real Word | Corpus Freq | Accepted Typo (FN!) | Type | Bilge Δ Mean | Bilge Δ Sum | Attributed Stem & Flags |
|---:|---|---:|---|---|---:|---:|---|
| 1 | `daha` | 4,500,546 | `dah` | `delete` | `+6.00` | `+6.00` | `dah` / `` |
| 2 | `daha` | 4,500,546 | `daya` | `keyboard` | `+1.43` | `+12.92` | `dayamak` / `VA` |
| 3 | `zaman` | 1,620,174 | `azman` | `transpose` | `+1.55` | `+11.56` | `azman` / `` |
| 4 | `önemli` | 1,288,946 | `öneli` | `delete` | `+1.49` | `+11.45` | `önel` / `PU` |
| 5 | `para` | 1,134,851 | `pafa` | `keyboard` | `+3.16` | `+15.79` | `paf` / `Y1` |
| 6 | `para` | 1,134,851 | `pata` | `keyboard` | `+0.66` | `+10.79` | `pata` / `` |
| 7 | `farklı` | 1,120,947 | `farkçı` | `keyboard` | `+8.32` | `+23.10` | `fark` / `CI` |
| 8 | `farklı` | 1,120,947 | `arklı` | `delete` | `+4.27` | `+15.01` | `ark` / `LI` |
| 9 | `farklı` | 1,120,947 | `fakrlı` | `transpose` | `+4.26` | `+25.72` | `fakr` / `LI` |
| 10 | `farklı` | 1,120,947 | `fraklı` | `transpose` | `+3.05` | `+12.56` | `fraklı` / `` |
| 11 | `farklı` | 1,120,947 | `garklı` | `keyboard` | `+2.99` | `+21.89` | `gark` / `LI` |
| 12 | `içinde` | 1,105,646 | `içide` | `delete` | `+2.59` | `+17.64` | `içid` / `Y2` |
| 13 | `yüksek` | 1,020,156 | `yükse` | `delete` | `+10.00` | `+10.00` | `yük` / `cl` |
| 14 | `genel` | 1,007,497 | `genle` | `transpose` | `+0.54` | `+10.54` | `gen` / `I2` |
| 15 | `yapılan` | 967,609 | `yağılan` | `keyboard` | `+2.39` | `+14.24` | `yağmak` / `VB` |
| 16 | `yapılan` | 967,609 | `tapılan` | `keyboard` | `+1.25` | `+11.97` | `tapılmak` / `VB` |
| 17 | `kendi` | 947,918 | `jendi` | `keyboard` | `+0.89` | `+14.24` | `je` / `P7` |
| 18 | `ayrıca` | 932,312 | `ayrıda` | `keyboard` | `+0.78` | `+12.03` | `ayrı` / `L1` |
| 19 | `ayrıca` | 932,312 | `yarıca` | `transpose` | `+0.67` | `+11.81` | `yarı` / `Q1` |
| 20 | `eden` | 893,417 | `edem` | `keyboard` | `+5.00` | `+5.00` | `ede` / `P3` |
| 21 | `hakkında` | 892,545 | `hakkınsa` | `keyboard` | `+2.31` | `+17.09` | `hak` / `G1+P5` |
| 22 | `hakkında` | 892,545 | `haklında` | `keyboard` | `+1.43` | `+15.33` | `haklı` / `P5` |
| 23 | `karşı` | 873,513 | `arşı` | `delete` | `+0.75` | `+12.56` | `arş` / `PS` |
| 24 | `gelen` | 870,170 | `elen` | `delete` | `+1.59` | `+1.59` | `elenmek` / `VF` |
| 25 | `bazı` | 847,626 | `nazı` | `keyboard` | `+3.30` | `+14.65` | `naz` / `PS` |
| 26 | `bazı` | 847,626 | `vazı` | `keyboard` | `+2.04` | `+12.14` | `vaz` / `PS` |
| 27 | `eğitim` | 837,623 | `eğirim` | `keyboard` | `+1.95` | `+14.36` | `eğir` / `cl` |
| 28 | `doğru` | 833,028 | `doğur` | `transpose` | `+6.00` | `+6.00` | `doğurmak` / `VR` |
| 29 | `uzun` | 759,373 | `uzum` | `keyboard` | `+0.87` | `+13.21` | `uz` / `P2` |
| 30 | `ortaya` | 710,957 | `oryaya` | `keyboard` | `+6.34` | `+20.14` | `orya` / `y1` |
| 31 | `ortaya` | 710,957 | `otaya` | `delete` | `+4.22` | `+15.91` | `otamak` / `VS` |
| 32 | `üzerinde` | 705,303 | `üzeride` | `delete` | `+2.67` | `+14.82` | `üzeri` / `L2` |
| 33 | `üzerinde` | 705,303 | `üzerince` | `keyboard` | `+2.25` | `+13.97` | `üzeri` / `P7` |
| 34 | `neden` | 692,719 | `jeden` | `keyboard` | `+0.89` | `+13.24` | `je` / `R2` |
| 35 | `neden` | 692,719 | `enden` | `transpose` | `+0.61` | `+12.68` | `en` / `R2` |
| 36 | `özellikle` | 674,750 | `özellikçe` | `keyboard` | `+3.72` | `+15.91` | `özellik` / `Q2` |
| 37 | `bütün` | 616,568 | `bürün` | `keyboard` | `+6.00` | `+6.00` | `bürün` / `` |
| 38 | `kabul` | 606,689 | `kabl` | `delete` | `+1.41` | `+1.41` | `kabl` / `` |
| 39 | `içerisinde` | 582,267 | `içerisince` | `keyboard` | `+1.83` | `+16.13` | `içerisi` / `P7` |
| 40 | `içerisinde` | 582,267 | `içeriside` | `delete` | `+0.83` | `+14.13` | `içerisi` / `L2` |

## 6. Targeted Linguistic Stress Probe Leaks (Stream C)
| Probe Category | Leaked Count | Mean Δ Mean NLL | `Δ >= 1.0` | Top High-Penalty Leaks (Attributed Stem + Flags) |
|---|---:|---:|---:|---|
| `C_chained_deriv` | 838 | `-0.92` | 230 | `yerlikli` (`yer`/`LK+LI`, `+12.68`), `geçenlikli` (`geçen`/`LK+LI`, `+9.67`), `birkaçlıklı` (`birkaç`/`LK+LI`, `+9.19`), `temellikli` (`temellik`/`LI`, `+9.15`) |
| `C_func_word` | 233 | `-2.23` | 63 | `peksiz` (`pek`/`SZ`, `+9.57`), `oldukçayı` (`oldukça`/`a1`, `+8.13`), `oldukçalı` (`oldukça`/`LI`, `+7.63`), `oldukçalar` (`oldukça`/`PB`, `+7.07`) |
| `C_impossible_tense_stack` | 140 | `-5.66` | 3 | `rahatlamışmış` (`rahatlamak`/`VA+uA`, `+5.55`), `yedimim` (`yedi`/`P3+cl`, `+2.83`), `anlatmışmış` (`anlatmak`/`VB+uA`, `+2.04`), `karşılaşmışmış` (`karşılaşmak`/`VB+uA`, `+0.47`) |
| `C_proper_no_apos` | 92 | `-3.56` | 10 | `Çinte` (`çinte`/``, `+6.72`), `Açarda` (`açar`/`L1`, `+3.30`), `Açardan` (`açar`/`R1`, `+3.30`), `Amerikandan` (`amerikan`/`R1`, `+2.85`) |
| `C_aorist_2sg` | 80 | `-5.49` | 2 | `bayırsın` (`bayırmak`/`VB`, `+4.00`), `bayarsın` (`baymak`/`wa`, `+3.00`), `odaklanırsın` (`odaklanmak`/`wi`, `-0.67`), `sevişirsin` (`sevişmek`/`wj`, `-0.95`) |
| `C_bare_virtual` | 69 | `+1.00` | 41 | `akıncılığ` (`akın`/`CI+LK`, `+4.29`), `akımcılığ` (`akım`/`CI+LK`, `+4.22`), `akışlılığ` (`akış`/`LI+LK`, `+3.95`), `adalılığ` (`ada`/`LI+LK`, `+3.81`) |
| `C_aorist_1sg` | 20 | `-5.06` | 2 | `bayarım` (`baymak`/`wa`, `+3.50`), `bayırım` (`bayır`/`P1`, `+3.00`), `karşılaştırırım` (`karşılaştırmak`/`wi`, `-1.21`), `kullanılırım` (`kullanılmak`/`wi`, `-2.95`) |
| `C_aorist_probe` | 8 | `-9.13` | 0 | `çıkır` (`çıkır`/``, `-5.74`), `ırar` (`ıramak`/`VA`, `-6.57`), `kılır` (`kılır`/``, `-7.88`), `çekiler` (`çeki`/`cl`, `-8.91`) |
| `C_verb_voicing_probe` | 3 | `-5.97` | 0 | `çağıyor` (`çağmak`/`VB`, `-4.36`), `çağacak` (`çağmak`/`VB`, `-4.86`), `yığacak` (`yığmak`/`VB`, `-8.69`) |
| `C_illegal_passive_l_v` | 1 | `-3.99` | 0 | `alildi` (`alil`/`cl`, `-3.99`) |

---

## 7. Phase 6B Applied Fixes & Verification

### 7.1 Surgical Overgeneration Fixes Applied in [`tools/build.py`](../tools/build.py)
1. **Killed 2-Hop `NEEDAFFIX` (`X`) Bare `-ğ` Leaks & Chained Derivations**:
   - In `build_hardened_aff`: stripped `DT/DL/DE/CI/LCI/LK/LFK/LI/LF/SZ/LSZ` from `LK`/`LFK` rules; stripped `CI/LCI/LI/LF/SZ/LSZ/LK/LFK/SL/CK/DL/DT/DE` from `CI`/`LCI`; stripped `CI/LCI/LI/LF/SZ/LSZ/LK/LFK/SL/CK` from `LI`/`LF`/`SZ`/`LSZ` (preserving `DL/DT/DE` for `-lılaşmak`/`-sızlanmak` verbs).
   - In `build_sanitized_dic`: stripped `CI/LCI/LI/LF/SZ/LSZ/SL` from standalone `len >= 5` heads ending in `sız`/`siz`/`suz`/`süz` (preserving `LK/LFK` for `evsizlik`/`evsizliği` and `DL/DT/DE` for `silahsızlanmak`).
2. **Hardened Pure Bound `NEEDAFFIX` (`X`) Virtual Stems**:
   - Stripped consonant-initial and derivational flags (`CI/LCI/CK/CL/cl/DE/DL/DT/LI/LF/LK/LFK/SZ/LSZ/SL/PB/PF/L1/L2/R1/R2`) from `17` pure vowel-only bound virtual stems (`fakr`, `mahv`, `nakz`, `hıfz`, `rızk`, `ritm`, `cebrinefs`, `kifafınefs`, `çakırkeyf`, `yoğ`, `yarlığ`, `ıklığ`, `tuyuğ`, `ms`, `ns`, `cr`, `sm`), blocking `fakrlı`, `rızklar`, `ritmler`, `mahvlar` while preserving `fakrı`, `rızkı`, `ritmi`, `mahvı`.
3. **Restricted Uninflectable Function Words, Adverbs, Determiners, & Pronouns**:
   - Restricted `41` pure function words/adverbs/determiners/accusative pronouns (`ancak`, `henüz`, `hâlâ`, `sadece`, `yalnızca`, `tamamen`, `kısmen`, `mutlaka`, `galiba`, `neredeyse`, `oldukça`, `gayet`, `her`, `niçin`, `oysa`, `meğer`, `daha`, `onu`, `bunu`, `şunu`, `hatta`, `yoksa`, `zaten`, `şayet`, `eğer`, `madem`, `mademki`, `halbuki`, `sanki`, `keşke`, `bari`, `lakin`, `fakat`, `çünkü`, `zira`, `yahut`, `veyahut`, `bile`, `acaba`, `hani`) to bare stems via `HEAD_FLAG_OVERRIDES`, set `bu`/`şu` to `CL` (`budur`, `buydu`, `şudur`, `şuydu`), and set `böyle`/`şöyle`/`öyle` to `cl+PU` (`öyledir`, `şöyledir`, `böylesi`, `öylesi`), while preserving nominalized `niye` and polysemous `en`, `bir`, `ne`, `çok`, `pek`.
4. **Expanded [`tests/test_overgeneration.py`](../tests/test_overgeneration.py)**:
   - Added 4 permanent regression tests (`test_bare_derived_soft_g_virtual_stems_rejected`, `test_step6_chained_derivations_rejected`, `test_bound_x_stem_consonant_suffix_rejected`, `test_uninflectable_function_words_and_pronouns_hardened`).

### 7.2 Build, `pytest`, & Step 6 Fuzzer Leak Reduction
- **`python tools/build.py --compile-base` & `validate_build`**: **`0` errors, `0` warnings** across all 3 compiled profiles (`universal`, `tdk`, `dd`) and deployed `tr.*`.
- **`pytest`**: **`89 / 89` passed** in `37.76s` (`85` existing + `4` new Step 6 tests).
- **Step 6 Fuzzer Leak Reduction (`raw_data/step6_fuzz_queue.json.gz`, `36,484` items)**:
  - **Total Fuzzer Leaks**: `36,484 → 33,092` (**`-3,392`**, `-9.3%`)
  - **Stream A (Affix Rules & 2-Hop Edges)**: `20,000 → 17,462` (**`-2,538`**, `-12.7%`)
  - **Stream B (Ed-1 Real-Typo FN Traps)**: `15,000 → 14,828` (**`-172` traps eliminated**)
  - **Stream C (Targeted Linguistic Probes)**: `1,484 → 802` (**`-682`**, **`-46.0%`**), including:
    - `C_bare_virtual`: `69 → 1` (**`-68`**)
    - `C_chained_deriv`: `838 → 395` (**`-443`**)
    - `C_func_word`: `233 → 62` (**`-171`**)

### 7.3 Clean Out-of-Sample Benchmark Comparison (Post-Step 5 vs Post-Step 6)
| Clean Benchmark Suite | Profile | Post-Step 5 | Post-Step 6 |
|---|---|---:|---:|
| **Abbreviations & Boundaries (Combined)** | Universal | P `100.00%`, F1 `90.23%`, Top-1 `50.42%`, FP `0` | P **`100.00%`**, F1 **`90.23%`**, Top-1 **`50.42%`**, FP **`0`** |
| **Proper Nouns & Apostrophe (Combined)** | Universal | P `100.00%`, F1 `85.21%`, Top-1 `71.70%`, FP `0` | P **`100.00%`**, F1 **`85.21%`**, Top-1 **`71.70%`**, FP **`0`** |
| **Mukayese V1 (Clean)** | Universal | F1 `99.77%`, Top-1 `74.00%`, FP `19` | F1 **`99.77%`**, Top-1 **`74.00%`**, FP **`19`** |
| **Mukayese V2 (Clean)** | Universal | F1 `99.77%`, Top-1 `64.70%`, FP `22` | F1 **`99.77%`**, Top-1 **`64.80%`**, FP **`22`** |
| **Deep Affixation Stress Test** | Universal | P `100.00%`, F1 `100.00%`, Top-1 `77.60%`, FP `0` | P **`100.00%`**, F1 **`100.00%`**, Top-1 **`77.60%`**, FP **`0`** |
| **Benchmark v3 (Flagship TDK)** | Universal | P `100.00%`, F1 `99.35%`, Top-1 `80.20%`, FP `0`, FN `650` | P **`100.00%`**, F1 **`99.35%`**, Top-1 **`80.30%`**, FP **`0`**, FN **`649`** |
| **Benchmark v3 (Flagship TDK)** | TDK | P `100.00%`, F1 `99.99%`, Top-1 `81.90%`, FP `0` | P **`100.00%`**, F1 **`99.99%`**, Top-1 **`82.10%`**, FP **`0`** |
| **Benchmark v3 (Dual-Standard / DD)** | Universal | P `100.00%`, F1 `99.35%`, Top-1 `80.20%`, FP `0` | P **`100.00%`**, F1 **`99.35%`**, Top-1 **`80.50%`**, FP **`0`** |
| **Benchmark v3 (Affix Overgeneration Traps)** | Universal / TDK / DD | P `100.00%`, F1 `100.00%`, FP `0` | P **`100.00%`**, F1 **`100.00%`**, FP **`0`** |
| **`trwiki` Case-Preserving Coverage** | Universal | `96.06%` tokens / `88.19%` unique | **`96.06%`** tokens / **`88.19%`** unique |
| **Multi-Domain Corpus Suite (`trwiki`, lowercased)** | Universal | P `88.08%`, R `78.72%`, F1 `83.13%` | P **`88.07%`**, R **`78.71%`**, F1 **`83.13%`** |

