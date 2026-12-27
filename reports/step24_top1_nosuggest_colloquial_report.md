# Step 24 — Phase 24A Audit Report (Review-Only, Zero Benchmark Leakage)

> **Scope:** Review-only analysis. Zero changes were made to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, or `tests/`. Zero benchmark files (`turkspell-benchmarks`) were accessed.

## 1. Modal Compute Spend

| Run | Hardware | Wall Time | Est. Cost |
| --- | --- | ---: | ---: |
| Prior cumulative (Steps 0–23A) | — | — | $10.37 |
| Step 24A timed-out CPU sweep (`ap-yj42sqKc605Bmb6cwgWzDM`, upper bound) | 11× 2 vCPU | 900s cap | ≤$0.2594 |
| Step 24A parallel CPU sweep (11 configs) | 11× 4 vCPU | 450.5s | $0.2313 |
| Step 24A Qwen4-35B audit (589/589 items) | H100 | 176.8s | $0.1940 |
| Step 24A Bilge-9B-base log-prob (2,011 sentences) | L4 | 32.8s | $0.0073 |
| **Step 24A total (successful / incl. timed-out upper bound)** | — | — | **$0.4326 / ≤$0.6920** |
| **Estimated remaining budget (of $30.00)** | — | — | **~$18.94** |

## 2. Track 1 — Dead-Stem `NoSuggest` (`∰`) & `TRY` String Pareto Sweep

- **Current `TRY`:** `aeinrlıkdtmsyuobüzşgvhcçğpöfjâîû'’AEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ`
- **FineWeb-2 `TRY`:** `aeinrlıkdtmsyuobüzşgvhçcğpöfjâîû'’AEİRLIKDTMSYUOBÜZŞGVHCÇĞPÖFJÂÎÛ`

| Config | NS Added (TDK/Univ) | TDK Gen T1 (Δ) | TDK Gen T5 | TDK MRR (Δ) | Univ Gen T1 (Δ) | Univ MRR | Reg TDK/Univ (/338) | Rare Guard T1 (Δ) | Spoken Dev T1 (Δ) | Wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 0/0 | 78.03% (0.00) | 90.81% | 0.8341 (0.0000) | 78.80% (0.00) | 0.8435 | 337/338 | 71.01% (0.00) | 22.00% (0.00) | 424.9 |
| `ns_zero_ed1_len8` | 2,822/3,512 | 78.33% (+0.30) | 91.00% | 0.8365 (+0.0024) | 79.08% (+0.28) | 0.8456 | 337/338 | 71.64% (+0.63) | 22.00% (0.00) | 379.1 |
| `ns_zero_ed1_len10` | 4,130/5,021 | 78.29% (+0.26) | 90.94% | 0.8361 (+0.0020) | 79.07% (+0.27) | 0.8454 | 337/338 | 71.64% (+0.63) | 22.00% (0.00) | 401.9 |
| `ns_zero_all_len8` | 7,034/9,281 | 78.41% (+0.38) | 91.05% | 0.8371 (+0.0030) | 79.05% (+0.25) | 0.8449 | 337/338 | 72.27% (+1.26) | 22.00% (0.00) | 367.5 |
| `ns_zero_all` | 26,567/33,854 | 78.37% (+0.34) | 90.88% | 0.8362 (+0.0021) | 78.86% (+0.06) | 0.8425 | 337/338 | 72.48% (+1.47) | 22.00% (0.00) | 365.8 |
| `ns_lt10_ed1_len8` | 3,294/4,078 | 78.27% (+0.24) | 90.93% | 0.8358 (+0.0017) | 79.05% (+0.25) | 0.8452 | 337/338 | 71.85% (+0.84) | 22.00% (0.00) | 428.4 |
| `ns_lt20_ed1_len8` | 3,830/4,711 | 78.27% (+0.24) | 90.89% | 0.8357 (+0.0016) | 79.13% (+0.33) | 0.8457 | 337/338 | 67.65% (-3.36) | 22.00% (0.00) | 424.7 |
| `ns_lt50_ed1_len8` | 4,706/5,745 | 78.30% (+0.27) | 90.83% | 0.8357 (+0.0016) | 79.08% (+0.28) | 0.8449 | 337/338 | 63.24% (-7.77) | 22.00% (0.00) | 445.6 |
| `ns_lt20_all_len8` | 9,102/11,765 | 78.37% (+0.34) | 90.91% | 0.8361 (+0.0020) | 78.99% (+0.19) | 0.8437 | 337/338 | 62.18% (-8.83) | 22.00% (0.00) | 367.3 |
| `try_fineweb` | 0/0 | 78.15% (+0.12) | 90.93% | 0.8353 (+0.0012) | 78.86% (+0.06) | 0.8442 | 337/338 | 71.01% (0.00) | 22.00% (0.00) | 387.4 |
| `spoken_suffix_reps` | 0/0 | 78.14% (+0.11) | 90.93% | 0.8352 (+0.0011) | 78.81% (+0.01) | 0.8436 | 337/338 | 71.01% (0.00) | 23.00% (+1.00) | 420.6 |

### Slice Breakdown (TDK `step18_dev_suite` T1%, Baseline vs Top 3 Configs)

| Slice | n | `baseline` | `ns_zero_all_len8` | `ns_zero_all` | `ns_lt20_all_len8` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `abbreviations_guard` | 250 | 100.00% | 100.00% (0.00) | 100.00% (0.00) | 100.00% (0.00) |
| `ascii_stripped` | 1,000 | 85.10% | 86.90% (+1.80) | 86.50% (+1.40) | 86.80% (+1.70) |
| `circumflex_guard` | 500 | 92.20% | 91.80% (-0.40) | 91.00% (-1.20) | 92.00% (-0.20) |
| `clean_colloquial_loan` | 400 | 82.25% | 82.25% (0.00) | 82.00% (-0.25) | 82.00% (-0.25) |
| `clean_common_ed1` | 1,000 | 67.90% | 68.30% (+0.40) | 68.30% (+0.40) | 68.70% (+0.80) |
| `clean_fw2_ed1_natural` | 1,500 | 72.20% | 72.60% (+0.40) | 72.67% (+0.47) | 72.87% (+0.67) |
| `clean_modern_ed1` | 1,000 | 92.30% | 92.80% (+0.50) | 92.70% (+0.40) | 92.80% (+0.50) |
| `compound_guard` | 500 | 78.00% | 78.00% (0.00) | 78.40% (+0.40) | 75.00% (-3.00) |
| `diacritic` | 499 | 94.19% | 94.59% (+0.40) | 94.59% (+0.40) | 94.39% (+0.20) |
| `edit_ops` | 1,000 | 74.30% | 74.80% (+0.50) | 74.70% (+0.40) | 75.00% (+0.70) |
| `empirical` | 1,496 | 66.84% | 66.84% (0.00) | 66.84% (0.00) | 66.91% (+0.07) |
| `q_keyboard` | 1,000 | 86.80% | 87.20% (+0.40) | 87.50% (+0.70) | 87.30% (+0.50) |
| `tdk_circumflex_compound_guard` | 500 | 51.80% | 51.60% (-0.20) | 51.60% (-0.20) | 51.60% (-0.20) |

### Regression Guard Failures (338-item guard)

- **`baseline`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_zero_ed1_len8`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_zero_ed1_len10`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_zero_all_len8`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_zero_all`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_lt10_ed1_len8`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_lt20_ed1_len8`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_lt50_ed1_len8`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`ns_lt20_all_len8`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`try_fineweb`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`
- **`spoken_suffix_reps`** (TDK 337/338, Univ 338/338):
  - `heralde` → expected `herhalde` (max_rank=1), got `['herhâlde', 'helalde']`

## 3. Bilge-9B-base Sanity Check (Top 1,000 Dead-Stem ED≤1 Spoilers)

- **Scored:** 1,000 pairs (`family_freq == 0`, `len <= 8`, `ED <= 1`)
- **Median `logp(neighbor) - logp(dead)`:** `+8.1351`
- **Mean `logp(neighbor) - logp(dead)`:** `+7.9976`
- **Bilge prefers common neighbor (`delta > 0`):** **983 / 1,000 (98.30%)**
- **Outliers (`delta <= 0`, Bilge prefers dead stem):** 17

### High-Impact Dead-Stem Spoilers (by neighbor frequency)

| Dead Stem | Common Neighbor | Neighbor Freq | Bilge Δ (`neighbor - dead`) |
| --- | --- | ---: | ---: |
| `enir` | `yeni` | 2,712,760 | `+12.0799` |
| `sokra` | `sonra` | 2,635,871 | `+1.8871` |
| `geldek` | `gelmek` | 2,593,973 | `+9.4325` |
| `emcek` | `etmek` | 2,315,774 | `+5.2717` |
| `bürük` | `büyük` | 1,934,434 | `+7.8351` |
| `everme` | `vermek` | 1,882,075 | `+10.0817` |
| `ivgi` | `ilgi` | 1,725,900 | `+8.7737` |
| `eşilmek` | `edilmek` | 1,553,963 | `+11.7488` |
| `gedilme` | `edilmek` | 1,553,963 | `+11.2946` |
| `yedilme` | `edilmek` | 1,553,963 | `+2.5631` |
| `omça` | `olma` | 1,497,077 | `+13.7057` |
| `çoma` | `olma` | 1,497,077 | `+8.1658` |
| `onma` | `olma` | 1,497,077 | `+4.8937` |
| `ağnak` | `ancak` | 1,387,340 | `+7.4412` |
| `parpa` | `para` | 1,354,288 | `+9.7461` |
| `intan` | `insan` | 1,315,387 | `+4.3385` |
| `çıvmak` | `çıkmak` | 1,303,066 | `+13.8142` |
| `çıkak` | `çıkmak` | 1,303,066 | `+3.5276` |
| `anasıl` | `nasıl` | 1,299,238 | `+6.6447` |
| `aysı` | `aynı` | 1,273,407 | `+7.6120` |

### Bilge Outliers (Dead Stem Preferred — Protect / Review Before `NoSuggest`)

| Dead Stem | Common Neighbor | Neighbor Freq | Bilge Δ (`neighbor - dead`) |
| --- | --- | ---: | ---: |
| `datif` | `aktif` | 193,783 | `-2.4080` |
| `ağılama` | `sağlama` | 103,394 | `-2.2852` |
| `eleniş` | `geleni` | 34,581 | `-2.1299` |
| `ünleme` | `önleme` | 34,695 | `-1.9597` |
| `ellenmek` | `eklenmek` | 115,469 | `-1.7560` |
| `kerti` | `kerim` | 37,051 | `-1.4613` |
| `soluş` | `olmuş` | 143,510 | `-1.3994` |
| `yüzleme` | `yükleme` | 55,029 | `-1.1770` |
| `doğrusuz` | `doğrusu` | 37,836 | `-0.9899` |
| `havil` | `hamil` | 46,775 | `-0.8050` |
| `yanşak` | `yaşmak` | 109,285 | `-0.4697` |
| `savlama` | `sağlama` | 103,394 | `-0.4237` |
| `belenmek` | `beklenmek` | 184,967 | `-0.3454` |
| `irkme` | `girme` | 98,654 | `-0.2535` |
| `ekleşme` | `eklemek` | 123,563 | `-0.2343` |
| `ekleşmek` | `eklemek` | 123,563 | `-0.2226` |
| `karmık` | `karmak` | 615,508 | `-0.2178` |

## 4. Track 2 — Spoken Contractions & Fused 2-Word Open Compounds

### 4.1 Missing Spoken-Contraction Suffix `REP`s (21 rules)

```text
REP iyon$ iyorsun
REP ıyon$ ıyorsun
REP uyon$ uyorsun
REP üyon$ üyorsun
REP iyoz$ iyoruz
REP ıyoz$ ıyoruz
REP uyoz$ uyoruz
REP üyoz$ üyoruz
REP iyom$ iyorum
REP ıyom$ ıyorum
REP uyom$ uyorum
REP üyom$ üyorum
REP yom$ yorum
REP yon$ yorsun
REP yoz$ yoruz
REP ıcan$ acaksın
REP icen$ eceksin
REP ucan$ acaksın
REP ücen$ eceksin
REP ucam$ acağım
REP ücem$ eceğim
```

### 4.2 Qwen4-35B + Bilge-9B-base Audit Summary

- **Qwen4 returned:** 589 / 589 (init_partial=25, retry_fail=0)
- **Verdict breakdown:**
  - `fused_open_compound:junk_skip`: **150**
  - `fused_open_compound:safe_open_compound_rep`: **9**
  - `fused_open_compound:should_be_solid_skip`: **11**
  - `fused_open_compound:valid_word_or_proper_skip`: **169**
  - `spoken_contraction:junk_skip`: **49**
  - `spoken_contraction:safe_spoken_rep`: **185**
  - `spoken_contraction:valid_word_or_proper_skip`: **16**
- **Spoken contractions — Qwen4 `safe_spoken_rep` & Bilge `Δ > 0`:** **173** (19 not already Top-1); non-positive Δ: 12
- **Fused open compounds — Qwen4 `safe_open_compound_rep` & Bilge `Δ > 0`:** **6** (5 not already Top-1); non-positive Δ: 3

### 4.3 Top Vetted Spoken-Contraction `REP`s (`safe_spoken_rep` & Bilge `Δ > 0`)

| Token | Canonical | Freq | Current Top-3 | Bilge Δ | Note |
| --- | --- | ---: | --- | ---: | --- |
| `bişey` | `bir şey` | 12,601 | `bir şey, birey, bişek` | `+11.0227` | Colloquial contraction of bir şey |
| `olucak` | `olacak` | 3,965 | `olacak, okluca` | `+5.9554` | Colloquial -ucak for -acak suffix |
| `oluyo` | `oluyor` | 2,954 | `oluyor, yoluyla, suyolu` | `+1.8965` | Colloquial -yor drop of oluyor |
| `biyo` | `biliyo` | 2,495 | `biye, biyopsi, biyotop` | `+0.1585` | Colloquial short for biliyor |
| `bişeyler` | `bir şeyler` | 2,298 | `bir şeyler, bileyler, bireyler` | `+11.8583` | Colloquial contraction of bir şeyler |
| `bisey` | `bir şey` | 2,137 | `bir şey, bise, birey` | `+10.0783` | Colloquial spelling of bir şey |
| `olcak` | `olacak` | 2,008 | `olacak, ocak, kolca` | `+6.6777` | Colloquial -lcak for -lacak |
| `değilmi` | `değil mi` | 1,966 | `değil mi, değimli, değilim` | `+3.2745` | Fused question particle mi |
| `geliyo` | `geliyor` | 1,824 | `geliyor, geliye, geliyi` | `+1.5509` | Colloquial -yor drop of geliyor |
| `gelicek` | `gelecek` | 1,122 | `gelecek, gelecik, gelice` | `+11.5184` | Colloquial -ecek drop of gelecek |
| `alıcam` | `alacağım` | 1,020 | `alacağım, alacım, alıca` | `+6.3307` | Colloquial dropping ğ |
| `edicem` | `edeceğim` | 854 | `edeceğim, edecim, edice` | `+0.6483` | Colloquial dropping ğ |
| `olucam` | `olacağım` | 851 | `olacağım, omluca` | `+4.6211` | Colloquial -ucam for -acağım |
| `olmuyo` | `olmuyor` | 821 | `olmuyor, olmuş, yoluyla` | `+3.3686` | Colloquial -yo drop of olmuyor |
| `çalışcak` | `çalışacak` | 793 | `çalışacak, çalışmak, çalışsak` | `+6.2719` | Colloquial dropping ı in -acak |
| `vericem` | `vereceğim` | 737 | `vereceğim, verecim, verice` | `+3.1255` | Colloquial dropping ğ |
| `gidicem` | `gideceğim` | 728 | `gideceğim, gidice, gidimce` | `+6.1569` | Colloquial -icem for -eceğim |
| `yapıyo` | `yapıyor` | 728 | `yapıyor, yapıyı, yapıya` | `+8.1999` | Colloquial -yo drop of yapıyor |
| `gidiyo` | `gidiyor` | 683 | `gidiyor, gidiye, gidiyi` | `+3.8256` | Colloquial -yo drop of gidiyor |
| `anlatıcam` | `anlatacağım` | 663 | `anlatacağım, anlatıca, anlatımca` | `+8.2687` | Colloquial dropping ğ |
| `edicek` | `edecek` | 594 | `edecek, edecik, edice` | `+1.5430` | Colloquial i for a in suffix |
| `yapacam` | `yapacağım` | 574 | `yapacağım, yapacak, yapmaca` | `+5.1495` | Colloquial dropping ı and ğ |
| `degilmi` | `değil mi` | 537 | `değil mi, delgimi` | `+3.1199` | Missing diacritics and fused particle |
| `duruyo` | `duruyor` | 523 | `duruyor, doruyu, duruya` | `+8.6105` | Colloquial -yo drop of duruyor |
| `veriyo` | `veriyor` | 522 | `veriyor, veriye, veriyi` | `+5.5352` | Colloquial -yo drop of veriyor |
| `çıkıyo` | `çıkıyor` | 495 | `çıkıyor, çıkıyı, çıkıya` | `+3.9341` | Colloquial -yo drop of çıkıyor |
| `diyosun` | `diyorsun` | 487 | `diyorsun, diyodun, diyotsun` | `+3.5018` | Colloquial -yo for -yor suffix |
| `gerekiyo` | `gerekiyor` | 469 | `gerekiyor, gerekirci, gerektir` | `+4.9618` | Colloquial -yor drop of r |
| `anlatacam` | `anlatacağım` | 447 | `anlatacağım, anlatacak, anlatmaca` | `+7.2953` | Colloquial ğ-drop of -acağım |
| `yapıcak` | `yapacak` | 438 | `yapacak, yapıca, yapıncak` | `+4.8300` | Colloquial a→ı vowel shift |
| `istiyo` | `istiyor` | 438 | `istiyor, histiyosit, istimbot` | `+3.9234` | Colloquial -yor drop of r |
| `yazıcam` | `yazacağım` | 436 | `yazacağım, yazıca, yazımca` | `+2.9223` | Colloquial ğ-drop of -acağım |
| `yapıcaz` | `yapacağız` | 419 | `yapacağız, yapıca` | `+1.1281` | Colloquial ğ-drop of -acağız |
| `sikiyo` | `sikiyor` | 416 | `sikiyor, Kiyosaki, diksiyon` | `+0.8700` | Colloquial -yor drop of r |
| `biliyo` | `biliyor` | 409 | `biliyor, biliye, biliyi` | `+2.2424` | Colloquial -yor drop of r |

### 4.4 Top Vetted Fused 2-Word Open-Compound `REP`s (`safe_open_compound_rep` & Bilge `Δ > 0`)

| Token | Canonical | Freq | Current Top-3 | Bilge Δ | Note |
| --- | --- | ---: | --- | ---: | --- |
| `birgün` | `bir gün` | 11,084 | `Birgün, bürgün, Bizans` | `+4.4978` | TDK 2026 open phrase |
| `hiçte` | `hiç de` | 3,018 | `hiç de, hitçe, hişte` | `+2.6144` | Particle 'de' written separately |
| `birtek` | `bir tek` | 736 | `bertik, biftek, bitek` | `+1.9203` | bir tek ayrı yazılır TDK |
| `pekgüzel` | `pek güzel` | 682 | `güpgüzel, güzellik, güzelleşmek` | `+4.1466` | pek is adverb, written separately |
| `ikibin` | `iki bin` | 361 | `ikinin, ekibin, ikilin` | `+0.4639` | Numeral compound, TDK open |
| `biryer` | `bir yer` | 284 | `birer, birler, biberiye` | `+5.4524` | bir yer is written separately |

### 4.5 Qwen4-Approved But Bilge `Δ <= 0` (Review / Exclude)

| Track | Token | Canonical | Freq | Bilge Δ | Note |
| --- | --- | --- | ---: | ---: | --- |
| `spoken_contraction` | `nolur` | `ne olur` | 1,946 | `-3.1061` | Colloquial contraction of ne olur |
| `spoken_contraction` | `diyo` | `diyor` | 1,798 | `-0.1946` | Colloquial -yor drop of diyor |
| `spoken_contraction` | `yapıcam` | `yapacağım` | 1,275 | `-0.5900` | Colloquial -acağım to -ıcam |
| `spoken_contraction` | `naber` | `ne haber` | 808 | `-2.4661` | Colloquial contraction of ne haber |
| `spoken_contraction` | `ediyo` | `ediyor` | 790 | `-0.6131` | Colloquial -yo drop of ediyor |
| `spoken_contraction` | `izocam` | `izleyeceğim` | 565 | `-1.3018` | Colloquial contraction of izleyeceğim |
| `spoken_contraction` | `düzcam` | `düzceğim` | 362 | `-2.4140` | Colloquial ğ-drop of -eceğim |
| `spoken_contraction` | `dicem` | `diyeceğim` | 362 | `-2.1078` | Colloquial contraction of diyeceğim |
| `spoken_contraction` | `soğucak` | `soğuyacak` | 314 | `-1.9551` | Colloquial contraction of soğuyacak |
| `spoken_contraction` | `küçücek` | `küçülecek` | 246 | `-3.3791` | Colloquial contraction of küçülecek |
| `spoken_contraction` | `diyon` | `diyorsun` | 229 | `-0.4950` | Colloquial -yon for -yorsun |
| `spoken_contraction` | `ediyom` | `ediyorum` | 146 | `-0.8226` | Colloquial -m drop of ediyorum |
| `fused_open_compound` | `pekte` | `pek de` | 1,692 | `-1.4160` | pek + de particle written separately |
| `fused_open_compound` | `hakverdi` | `hak verdi` | 394 | `-2.4270` | hak etmek compound, verb form |
| `fused_open_compound` | `altbilgi` | `alt bilgi` | 269 | `-2.9387` | alt bilgi written separately |

