# Step 12 Phase 12A — Generalized `REP` Patterns, Surgical `NoSuggest` & `.aff` Suggestion Optimization

**Status:** Review-only Phase 12A complete (zero changes applied to `lexicons/`, `build/`, `tr.*`, `dist/`, or `tests/`).

## 1. Modal Runs & Budget

| Stage | Hardware | Scope | Wall Time | Cost (USD) |
|---|---|---|---|---|
| Bilge-9B Spoiler & REP Scoring | `NVIDIA L4` (`bfloat16`, pure log-prob) | `4,584` sentences (`1,036` spoilers + `800` REPs) | `54.9s` | `\$0.0122` |
| Parallel `.aff` + `REP` + `NoSuggest` Sweep | Modal CPU (`4 vCPU`/worker) | `36` configs × `5,995` pairs + `338` reg | `381.6s` (`5031.1s` worker-s) | `\$0.2807` |
| **Step 12A Total** | — | — | `436.5s` | **`\$0.2929`** |

**Cumulative Modal Spend (Steps 0–12A):** `\$6.01` / `$30.00` (~`\$23.99` remaining).

## 2. Major Discovery: Disjoint `MAP` Merge + Generalized `REP` Synergy

Inspecting `dist/turkspell-universal/tr.aff` revealed a structural `MAP` bug: `u` appeared in two separate `MAP` lines (`MAP uûUÛ` and `MAP uüUÜ`) and `i` appeared in two separate `MAP` lines (`MAP iîİÎ` and `MAP ıiIİ`). Because Hunspell maps each character to a single equivalence class, separate overlapping `MAP` lines broke `u↔ü` and `i↔ı` suggestion equivalences on multi-diacritic ASCII-stripped words.

Merging those into disjoint equivalence classes (`MAP uüûUÜÛ` and `MAP iıîİIÎ`) combined with our FineWeb-2 generalized `REP` rules (`^prefix`, `suffix$`, `mid`) and diacritic-first `TRY` yielded:
- **Overall 5,995-pair Dev Top-1:** `69.56% → 80.95%` (**`+11.39 pp`**)
- **Overall Top-5:** `79.97% → 92.38%` (**`+12.41 pp`**)
- **Overall MRR:** `0.7402 → 0.8594` (**`+0.1192`**)
- **`ascii_stripped` Top-1:** `25.70% → 85.70%` (**`+60.00 pp`**; Top-5 `27.60% → 91.50%`)
- **`diacritic` Top-1:** `81.16% → 95.19%` (**`+14.03 pp`**; Top-5 `81.76% → 97.80%`)
- **`empirical` Top-1:** `65.24% → 66.18%` (**`+0.94 pp`**)
- **Guard Slices & Latency:** `circumflex_guard` `99.20% → 99.20%` (`+0.00`), `compound_guard` `85.60% → 85.60%` (`+0.00`), `regression_pairs` **`338/338`**, and `sug_time_s` dropped **`127.09s → 115.33s`** (`-11.76s` faster).

## 3. Full Ablation Results (5,995-Pair Step 12 Dev Suite + 338 Regression Pairs)

| Track | Config | Overall T1 | Δ T1 | Top-5 | MRR | `empirical` | `ascii_strip` | `diacritic` | `cir_guard` | `cmp_guard` | Reg | Time |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Base | `baseline` | **69.56%** | `+0.00` | 79.97% | 0.7402 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 127.09s |
| A | `spoilers_gap8` | **69.56%** | `+0.00` | 79.97% | 0.7401 | 65.17% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 146.04s |
| A | `spoilers_gap6` | **69.61%** | `+0.05` | 79.98% | 0.7404 | 65.24% | 25.70% | 81.16% | 99.20% | 85.80% | 338/338 | 138.06s |
| A | `spoilers_gap5` | **69.61%** | `+0.05` | 79.98% | 0.7404 | 65.24% | 25.70% | 81.16% | 99.20% | 85.80% | 338/338 | 137.27s |
| A | `spoilers_gap4` | **69.64%** | `+0.08` | 80.03% | 0.7407 | 65.24% | 25.80% | 81.16% | 99.20% | 85.80% | 338/338 | 131.86s |
| A | `spoilers_gap3` | **69.59%** | `+0.03` | 79.97% | 0.7402 | 65.24% | 25.60% | 81.16% | 99.20% | 85.80% | 338/338 | 149.49s |
| A | `spoilers_gap4_len5` | **69.59%** | `+0.03` | 79.97% | 0.7404 | 65.24% | 25.80% | 81.16% | 99.20% | 85.60% | 338/338 | 126.94s |
| A | `spoilers_all_p0` | **69.61%** | `+0.05` | 79.95% | 0.7402 | 65.24% | 25.60% | 81.16% | 99.40% | 85.80% | 338/338 | 162.9s |
| B | `rep_P100` | **70.29%** | `+0.73` | 80.65% | 0.7474 | 65.51% | 29.00% | 82.57% | 99.20% | 85.60% | 338/338 | 135.89s |
| B | `rep_P250` | **70.54%** | `+0.98` | 80.90% | 0.7500 | 65.51% | 30.30% | 82.97% | 99.20% | 85.60% | 338/338 | 125.86s |
| B | `rep_P400` | **70.74%** | `+1.18` | 81.08% | 0.7519 | 65.57% | 31.10% | 83.77% | 99.20% | 85.60% | 338/338 | 142.73s |
| B | `rep_S100` | **70.36%** | `+0.80` | 80.78% | 0.7483 | 65.24% | 29.90% | 82.36% | 99.20% | 85.60% | 338/338 | 147.65s |
| B | `rep_S200` | **70.54%** | `+0.98` | 80.98% | 0.7502 | 65.24% | 30.80% | 82.77% | 99.20% | 85.60% | 338/338 | 124.33s |
| B | `rep_S300` | **70.73%** | `+1.17` | 81.15% | 0.7520 | 65.24% | 31.60% | 83.37% | 99.20% | 85.60% | 338/338 | 139.53s |
| B | `rep_M50` | **70.19%** | `+0.63` | 80.57% | 0.7465 | 65.24% | 29.20% | 81.96% | 99.20% | 85.60% | 338/338 | 152.1s |
| B | `rep_M100` | **70.54%** | `+0.98` | 80.95% | 0.7501 | 65.24% | 30.70% | 82.97% | 99.20% | 85.60% | 338/338 | 139.24s |
| B | `rep_P150_S100_M50` | **71.39%** | `+1.83` | 81.73% | 0.7584 | 65.51% | 35.20% | 83.77% | 99.20% | 85.60% | 338/338 | 128.65s |
| B | `rep_P250_S150_M50` | **71.68%** | `+2.12` | 82.07% | 0.7615 | 65.51% | 36.40% | 84.37% | 99.20% | 85.60% | 338/338 | 133.38s |
| B | `rep_P300_S200_M75` | **71.89%** | `+2.33` | 82.27% | 0.7636 | 65.51% | 37.40% | 84.97% | 99.20% | 85.60% | 338/338 | 124.95s |
| B | `rep_P400_S250_M100` | **72.14%** | `+2.58` | 82.52% | 0.7661 | 65.57% | 38.50% | 85.57% | 99.20% | 85.60% | 338/338 | 124.18s |
| C | `ngram_4` | **69.54%** | `-0.02` | 79.85% | 0.7395 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 145.99s |
| C | `ngram_6` | **69.56%** | `+0.00` | 79.95% | 0.7400 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 142.66s |
| C | `ngram_10` | **69.56%** | `+0.00` | 79.95% | 0.7402 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 147.41s |
| C | `ngram_12` | **69.56%** | `+0.00` | 79.95% | 0.7402 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 147.58s |
| C | `maxdiff_6` | **69.49%** | `-0.07` | 79.90% | 0.7394 | 65.17% | 25.60% | 81.16% | 99.20% | 85.60% | 338/338 | 146.92s |
| C | `maxdiff_8` | **69.56%** | `+0.00` | 79.95% | 0.7401 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 137.68s |
| C | `maxdiff_9` | **69.54%** | `-0.02` | 79.93% | 0.7399 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 145.3s |
| C | `onlymaxdiff_on` | **69.54%** | `-0.02` | 79.93% | 0.7400 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 133.29s |
| C | `try_diac_early` | **69.57%** | `+0.01` | 79.97% | 0.7406 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 141.45s |
| C | `try_apos_early` | **69.56%** | `+0.00` | 79.95% | 0.7401 | 65.24% | 25.70% | 81.16% | 99.20% | 85.60% | 338/338 | 145.15s |
| C | `map_merge_ui` | **80.07%** | `+10.51` | 91.44% | 0.8500 | 66.18% | 81.40% | 93.79% | 99.20% | 85.60% | 338/338 | 155.56s |
| C | `map_add_e` | **69.16%** | `-0.40` | 79.52% | 0.7360 | 65.24% | 23.90% | 80.56% | 99.20% | 85.60% | 338/338 | 172.55s |
| S2 | `stage2_rep_P400_S250_M100_ranks` | **72.13%** | `+2.57` | 82.50% | 0.7659 | 65.57% | 38.40% | 85.57% | 99.20% | 85.60% | 338/338 | 129.58s |
| S2 | `combo_spoilers_gap4_rep_P400_S250_M100` | **72.13%** | `+2.57` | 82.49% | 0.7656 | 65.57% | 38.30% | 85.57% | 99.20% | 85.80% | 338/338 | 156.14s |
| S2 | `combo_rep_P400_S250_M100_Cwin` | **80.95%** | `+11.39` | 92.38% | 0.8594 | 66.18% | 85.70% | 95.19% | 99.20% | 85.60% | 338/338 | 115.33s |
| S2 | `combo_ABC_all` | **80.90%** | `+11.34` | 92.31% | 0.8585 | 66.18% | 84.90% | 95.39% | 99.20% | 85.80% | 338/338 | 122.33s |

## 4. Marginal Safety Audit of Track B (`rep_P400_S250_M100`) & Track A (`NoSuggest`)

- **Track B Generalized REPs (`750` rules):** Alone achieved `+2.58 pp` overall (`+12.80 pp` `ascii_stripped`, `+4.41 pp` `diacritic`, `+0.33 pp` `empirical`) with **`154` Top-1 gains and `ZERO` (`0`) Top-1 regressions** (`{'empirical': 5, 'diacritic': 22, 'ascii_stripped': 127}`).
- **Track A Surgical Rare-Spoiler `NoSuggest`:** Best standalone cutoff (`spoilers_gap4`, `852` obscure FW2=0 edit-1 stems) yielded `+0.08 pp` standalone (`+0.20 pp` on `q_keyboard` & `compound_guard`, `338/338` reg), while `combo_ABC_all` scored `80.90%` vs `80.95%` without Track A (`-0.05 pp`, `+0.20 pp` on `q_keyboard`/`edit_ops`/`compound_guard` vs `-0.80 pp` on `ascii_stripped`). Because Track A's net effect alongside `MAP + REP` is negligible (`-0.05 pp`) while `combo_rep_P400_S250_M100_Cwin` is both higher (`80.95%`) and faster (`115.33s`), **we recommend applying `MAP merge + TRY + generalized REPs` first in Phase 12B** (keeping `tr.dic` untouched unless you explicitly want `spoilers_gap4` included as well).

## 5. Top Winning Generalized `REP` Rules

### 5A. Prefix Patterns (`^lhs rhs`, 400 selected) (Top 30 of 397)

| Rule | Failing Types Fixed | Precision | Bilge Δ | Example (`ascii → correct`) |
|---|---:|---:|---:|---|
| `REP ^suru sürü` | 59 | 94.4% | +2.44 | `suruyor` → `sürüyor` |
| `REP ^gucl güçl` | 54 | 100.0% | +16.33 | `gucleri` → `güçleri` |
| `REP ^gucle güçle` | 54 | 100.0% | +16.33 | `gucleri` → `güçleri` |
| `REP ^olcu ölçü` | 38 | 99.6% | +10.51 | `olcude` → `ölçüde` |
| `REP ^hukum hüküm` | 37 | 100.0% | +6.42 | `hukumet` → `hükümet` |
| `REP ^buyu büyü` | 37 | 90.2% | +11.12 | `buyume` → `büyüme` |
| `REP ^dusm düşm` | 37 | 100.0% | +6.66 | `dusman` → `düşman` |
| `REP ^guclen güçlen` | 37 | 100.0% | +14.74 | `guclendirmek` → `güçlendirmek` |
| `REP ^orgu örgü` | 36 | 99.2% | +8.51 | `orgut` → `örgüt` |
| `REP ^yuru yürü` | 34 | 99.8% | +6.27 | `yuruten` → `yürüten` |
| `REP ^orgut örgüt` | 33 | 100.0% | +8.51 | `orgut` → `örgüt` |
| `REP ^dusunu düşünü` | 32 | 97.7% | +10.78 | `dusunuyor` → `düşünüyor` |
| `REP ^butc bütç` | 31 | 100.0% | +11.69 | `butce` → `bütçe` |
| `REP ^butce bütçe` | 31 | 100.0% | +11.69 | `butce` → `bütçe` |
| `REP ^cozu çözü` | 30 | 100.0% | +13.05 | `cozulmesi` → `çözülmesi` |
| `REP ^dusme düşme` | 28 | 100.0% | +8.88 | `dusmesi` → `düşmesi` |
| `REP ^odul ödül` | 28 | 100.0% | +9.14 | `odulleri` → `ödülleri` |
| `REP ^orgutl örgütl` | 28 | 100.0% | +8.90 | `orgutleri` → `örgütleri` |
| `REP ^orgutle örgütle` | 28 | 100.0% | +8.90 | `orgutleri` → `örgütleri` |
| `REP ^cikari çıkarı` | 27 | 100.0% | +10.82 | `cikarilan` → `çıkarılan` |
| `REP ^dusu düşü` | 27 | 98.9% | +7.70 | `dusuyor` → `düşüyor` |
| `REP ^odull ödüll` | 26 | 100.0% | +9.14 | `odulleri` → `ödülleri` |
| `REP ^odulle ödülle` | 26 | 100.0% | +9.14 | `odulleri` → `ödülleri` |
| `REP ^guclend güçlend` | 26 | 100.0% | +14.74 | `guclendirmek` → `güçlendirmek` |
| `REP ^guclendi güçlendi` | 26 | 100.0% | +14.74 | `guclendirmek` → `güçlendirmek` |
| `REP ^guclendir güçlendir` | 25 | 100.0% | +14.74 | `guclendirmek` → `güçlendirmek` |
| `REP ^duse düşe` | 24 | 98.0% | +4.57 | `duser` → `düşer` |
| `REP ^gorusu görüşü` | 24 | 94.4% | +9.67 | `gorusu` → `görüşü` |
| `REP ^yurutu yürütü` | 23 | 100.0% | +8.66 | `yurutulen` → `yürütülen` |
| `REP ^cozul çözül` | 23 | 100.0% | +13.05 | `cozulmesi` → `çözülmesi` |

### 5B. Suffix Patterns (`lhs$ rhs`, 250 selected) (Top 30 of 250)

| Rule | Failing Types Fixed | Precision | Bilge Δ | Example (`ascii → correct`) |
|---|---:|---:|---:|---|
| `REP iklarini$ ıklarını` | 44 | 100.0% | +4.38 | `yaptiklarini` → `yaptıklarını` |
| `REP arimizi$ arımızı` | 40 | 99.8% | +8.56 | `haklarimizi` → `haklarımızı` |
| `REP arimizin$ arımızın` | 39 | 99.8% | +8.25 | `insanlarimizin` → `insanlarımızın` |
| `REP larimizi$ larımızı` | 39 | 100.0% | +8.56 | `haklarimizi` → `haklarımızı` |
| `REP larimizin$ larımızın` | 38 | 100.0% | +8.25 | `insanlarimizin` → `insanlarımızın` |
| `REP ilmasi$ ılması` | 37 | 100.0% | +9.35 | `kapatilmasi` → `kapatılması` |
| `REP malisiniz$ malısınız` | 32 | 100.0% | +6.79 | `olmalisiniz` → `olmalısınız` |
| `REP alisiniz$ alısınız` | 32 | 98.8% | +6.79 | `olmalisiniz` → `olmalısınız` |
| `REP aginiz$ ağınız` | 31 | 100.0% | +11.47 | `yapacaginiz` → `yapacağınız` |
| `REP agin$ ağın` | 30 | 100.0% | +10.55 | `topragin` → `toprağın` |
| `REP iginda$ ığında` | 30 | 100.0% | +10.47 | `tamamlandiginda` → `tamamlandığında` |
| `REP diklarini$ dıklarını` | 29 | 100.0% | +15.57 | `aldiklarini` → `aldıklarını` |
| `REP acaginiz$ acağınız` | 26 | 100.0% | +11.47 | `yapacaginiz` → `yapacağınız` |
| `REP caginiz$ cağınız` | 26 | 99.2% | +11.47 | `yapacaginiz` → `yapacağınız` |
| `REP diginda$ dığında` | 23 | 100.0% | +10.47 | `tamamlandiginda` → `tamamlandığında` |
| `REP ilmaktadir$ ılmaktadır` | 22 | 100.0% | +12.94 | `yapilmaktadir` → `yapılmaktadır` |
| `REP ilarini$ ılarını` | 22 | 100.0% | +7.67 | `kapilarini` → `kapılarını` |
| `REP ilarinin$ ılarının` | 22 | 100.0% | +11.27 | `bazilarinin` → `bazılarının` |
| `REP imina$ ımına` | 21 | 100.0% | +14.77 | `kullanimina` → `kullanımına` |
| `REP ilmasini$ ılmasını` | 21 | 100.0% | +17.04 | `yapilmasini` → `yapılmasını` |
| `REP aliyiz$ alıyız` | 20 | 100.0% | +10.55 | `olmaliyiz` → `olmalıyız` |
| `REP arinizin$ arınızın` | 20 | 100.0% | +4.04 | `bilgisayarinizin` → `bilgisayarınızın` |
| `REP agindan$ ağından` | 20 | 100.0% | +10.35 | `mutfagindan` → `mutfağından` |
| `REP gindan$ ğından` | 20 | 99.7% | +10.35 | `mutfagindan` → `mutfağından` |
| `REP imlari$ ımları` | 19 | 100.0% | +14.24 | `adimlari` → `adımları` |
| `REP toru$ törü` | 19 | 90.7% | +1.85 | `direktoru` → `direktörü` |
| `REP inizda$ ınızda` | 19 | 100.0% | +12.72 | `yaninizda` → `yanınızda` |
| `REP iklarin$ ıkların` | 19 | 100.0% | +8.64 | `hastaliklarin` → `hastalıkların` |
| `REP maliyiz$ malıyız` | 19 | 100.0% | +10.55 | `olmaliyiz` → `olmalıyız` |
| `REP larinizin$ larınızın` | 19 | 100.0% | +7.42 | `kitaplarinizin` → `kitaplarınızın` |

### 5C. Mid Patterns (`lhs rhs`, 100 selected) (Top 30 of 100)

| Rule | Failing Types Fixed | Precision | Bilge Δ | Example (`ascii → correct`) |
|---|---:|---:|---:|---|
| `REP clari çları` | 56 | 98.4% | +17.69 | `araclarin` → `araçların` |
| `REP iklari ıkları` | 53 | 100.0% | +8.64 | `hastaliklarin` → `hastalıkların` |
| `REP agini ağını` | 51 | 100.0% | +11.47 | `yapacaginiz` → `yapacağınız` |
| `REP imlari ımları` | 40 | 100.0% | +15.98 | `adimlarin` → `adımların` |
| `REP ilari ıları` | 38 | 100.0% | +11.72 | `saygilarimla` → `saygılarımla` |
| `REP uclen üçlen` | 37 | 100.0% | +14.74 | `guclendirmek` → `güçlendirmek` |
| `REP cagini cağını` | 36 | 98.8% | +11.47 | `yapacaginiz` → `yapacağınız` |
| `REP acagini acağını` | 35 | 99.8% | +11.47 | `yapacaginiz` → `yapacağınız` |
| `REP islari ışları` | 29 | 96.9% | +14.16 | `satislarin` → `satışların` |
| `REP ilmasi ılması` | 29 | 100.0% | +13.34 | `yayilmasina` → `yayılmasına` |
| `REP animi anımı` | 27 | 98.5% | +14.77 | `kullanimina` → `kullanımına` |
| `REP smasi şması` | 27 | 93.4% | +11.67 | `konusmasinda` → `konuşmasında` |
| `REP andiri andırı` | 27 | 100.0% | +16.69 | `adlandirilan` → `adlandırılan` |
| `REP ilarini ılarını` | 25 | 100.0% | +11.27 | `bazilarinin` → `bazılarının` |
| `REP aliyi alıyı` | 25 | 98.0% | +14.16 | `yapmaliyim` → `yapmalıyım` |
| `REP ginda ğında` | 25 | 99.7% | +10.35 | `mutfagindan` → `mutfağından` |
| `REP ilmaktadi ılmaktadı` | 23 | 100.0% | +12.94 | `yapilmaktadir` → `yapılmaktadır` |
| `REP irila ırıla` | 23 | 100.0% | +16.69 | `adlandirilan` → `adlandırılan` |
| `REP clarini çlarını` | 23 | 98.6% | +12.14 | `araclarinin` → `araçlarının` |
| `REP maliyi malıyı` | 23 | 99.6% | +14.16 | `yapmaliyim` → `yapmalıyım` |
| `REP agind ağınd` | 23 | 100.0% | +10.35 | `mutfagindan` → `mutfağından` |
| `REP aginda ağında` | 23 | 100.0% | +10.35 | `mutfagindan` → `mutfağından` |
| `REP atiri atırı` | 22 | 99.0% | +13.24 | `yatirimlar` → `yatırımlar` |
| `REP lasim laşım` | 22 | 98.3% | +7.38 | `paylasimda` → `paylaşımda` |
| `REP ukume üküme` | 21 | 100.0% | +6.42 | `hukumet` → `hükümet` |
| `REP iraki ırakı` | 21 | 94.8% | +10.34 | `birakin` → `bırakın` |
| `REP ukumet ükümet` | 20 | 100.0% | +4.19 | `hukumeti` → `hükümeti` |
| `REP aldiri aldırı` | 20 | 99.7% | +13.37 | `saldirilar` → `saldırılar` |
| `REP inlari ınları` | 20 | 100.0% | +11.35 | `yakinlarinda` → `yakınlarında` |
| `REP urukl ürükl` | 20 | 96.1% | +9.41 | `surukleyici` → `sürükleyici` |

## 6. Top 30 Bilge-Verified Rare Spoilers (`gap >= 4.0`, 852 total)

| Rare Stem (`FW2=0`) | Paradigm FW2 | Top Common Neighbor (`FW2`) | Bilge Gap |
|---|---:|---|---:|
| `açkıcı` | 0 | `akıcı` (15,579) | +19.13 |
| `bopluk` | 0 | `boşluk` (22,381) | +16.55 |
| `ıbık` | 0 | `ışık` (126,826) | +15.99 |
| `fıstıki` | 0 | `fıstık` (10,869) | +15.44 |
| `önerti` | 0 | `öneri` (27,588) | +15.01 |
| `yuygu` | 0 | `duygu` (58,937) | +14.94 |
| `akdut` | 0 | `akut` (17,842) | +14.92 |
| `asarsör` | 0 | `asansör` (19,176) | +14.89 |
| `setir` | 0 | `seyir` (31,556) | +14.56 |
| `önemek` | 0 | `önlemek` (56,758) | +14.05 |
| `alkov` | 0 | `alkol` (51,636) | +13.95 |
| `fırsant` | 0 | `fırsat` (90,952) | +13.90 |
| `ısıtmaç` | 0 | `ısıtma` (29,345) | +13.85 |
| `çasat` | 0 | `hasat` (15,602) | +13.78 |
| `kıygı` | 0 | `kaygı` (22,558) | +13.41 |
| `çelmik` | 0 | `çelik` (129,338) | +13.36 |
| `tasgir` | 0 | `tasvir` (9,674) | +13.34 |
| `bavcı` | 0 | `avcı` (28,427) | +13.32 |
| `çatınma` | 0 | `çatışma` (32,186) | +13.15 |
| `yöneşme` | 0 | `yönetme` (9,849) | +13.13 |
| `latasız` | 0 | `hatasız` (7,244) | +13.12 |
| `divlek` | 0 | `dilek` (22,168) | +13.11 |
| `burutma` | 0 | `kurutma` (22,684) | +13.07 |
| `göyme` | 0 | `görme` (54,095) | +12.94 |
| `kuşmar` | 0 | `kumar` (88,130) | +12.74 |
| `everme` | 0 | `verme` (79,168) | +12.70 |
| `sünücü` | 0 | `sürücü` (56,601) | +12.67 |
| `küpeç` | 0 | `küpe` (8,920) | +12.60 |
| `üsera` | 0 | `sera` (15,191) | +12.60 |
| `sübekli` | 0 | `sürekli` (349,611) | +12.55 |

## 7. Concrete Step 12 Phase 12B Application Plan (Pending User Approval)

1. **`build/generate_grammar_rules.py` (Disjoint `MAP` & `TRY` Update):**
   - Fix the overlapping `u`/`i` `MAP` definitions (`MAP uûUÛ` + `MAP uüUÜ` → `MAP uüûUÜÛ`; `MAP iîİÎ` + `MAP ıiIİ` → `MAP iıîİIÎ`, updating `MAP 8`) so Hunspell searches all Turkish rounded/dotted/hatted variants uniformly.
   - Update `TRY` to `try_diac_early` (`aeinrlıdkçşüğöıtmsyuobzgvhcpfjâîû'’...`).
2. **`lexicons/extra_rep_rules.json` (+750 Generalized Multi-Diacritic REPs):**
   - Idempotently append the `750` Bilge-verified generalized rules from `rep_P400_S250_M100` (`400` `^prefix` + `250` `suffix$` + `100` `mid` rules, every rule `bilge_delta > 0` and `0` regressions across all `5,995` Step 12 dev pairs).
3. **Full Rebuild & Clean Verification Gate:**
   - Rebuild all 3 profiles (`python tools/build.py --compile-base`), add unit tests in `tests/test_suggestions.py` / `tests/test_morphology.py` covering multi-diacritic `MAP` + generalized `REP` Top-1 ranking, run `pytest -v`, and run ALL clean benchmarks (`Mukayese V1/V2 Clean`, `Deep Affixation`, `Proper Nouns`, `Abbreviations`, `Benchmark v3`, `trwiki`) read-only with `max_workers=4`.

---

## 8. Phase 12B Applied & Benchmark Verification

### Applied Changes
- **`build/generate_grammar_rules.py` & `tools/build.py`**: Replaced overlapping `MAP 10` (`MAP uûUÛ` + `MAP uüUÜ`; `MAP iîİÎ` + `MAP ıiIİ`) with strictly disjoint **`MAP 8`** (`MAP uüûUÜÛ` and `MAP iıîİIÎ`) across `universal`, `tdk`, `dd`, and root `tr.aff`. Kept proven FineWeb-2 `TRY` string intact (`try_diac_early` had only `+0.01 pp` standalone variance). Track A (`NoSuggest`) was omitted to keep `tr.dic` untouched.
- **`lexicons/extra_rep_rules.json` (`tools/apply_step12.py`)**: Applied strict mathematical subsumption pruning to the `747` Bilge-verified rules (`217` prefix, `97` suffix, `23` mid strictly subsumed rules dropped) and appended **`+410`** non-redundant generalized multi-diacritic `REP` rules (**`180` `^prefix` + `153` `suffix$` + `77` `mid`**; total `3,127` custom REPs).

### Compiled Profiles & Unit Tests
- **`python tools/build.py --compile-base`**: **`Validation passed (0 warning(s))`**
  - `universal` (root & `dist/turkspell-universal`): `148,423` `.dic` entries (`8.74 MB`), `1.27 MB` `.aff`, `10.00 MB` total
  - `tdk` (`dist/turkspell-tdk`): `134,936` `.dic` entries (`7.82 MB`), `1.34 MB` `.aff`, `9.16 MB` total
  - `dd` (`dist/turkspell-dd`): `143,079` `.dic` entries (`8.32 MB`), `1.27 MB` `.aff`, `9.59 MB` total
- **`pytest -v`**: **`93 passed, 349 subtests passed in 51.71s`** (including `test_step12_disjoint_map_and_generalized_reps`).

### Clean Benchmarks (Step 11 → Step 12, Read-Only, `max_workers=4`)
| Clean Benchmark Suite [Profile] | Precision | Recall | Top-1 | Top-5 | MRR | FP → FP | FN → FN | Sug Time |
|---|---:|---:|---:|---:|---:|---|---|---:|
| **Mukayese V1 (Clean)** [`univ`] | `99.57% → 99.57%` | `99.98% → 99.98%` | `74.10% → 74.00%` (`-0.10`) | `97.60% → 97.50%` | `0.840 → 0.839` | `19 → 19` | `1 → 1` | `46.4 → 47.0s` |
| **Mukayese V2 (Clean)** [`univ`] | `99.55% → 99.55%` | `100.00% → 100.00%` | `65.00% → 65.80%` (**`+0.80`**) | `77.20% → 78.00%` (**`+0.80`**) | `0.700 → 0.708` | `22 → 22` | `0 → 0` | `37.4 → 39.5s` |
| **Abbreviations (Combined)** [`univ`] | `100.00% → 100.00%` | `82.20% → 82.20%` | `64.83% → 64.83%` | `69.07% → 69.07%` | `0.669 → 0.669` | `0 → 0` | `42 → 42` | `3.7 → 4.0s` |
| **Proper Nouns (Combined)** [`univ`] | `100.00% → 100.00%` | `74.23% → 74.23%` | `71.80% → 71.80%` | `73.60% → 73.50%` | `0.726 → 0.726` | `0 → 0` | `385 → 385` | `18.1 → 18.3s` |
| **Deep Affixation** [`univ`] | `100.00% → 100.00%` | `100.00% → 100.00%` | `78.30% → 85.90%` (**`+7.60`**) | `85.20% → 93.50%` (**`+8.30`**) | `0.814 → 0.893` | `0 → 0` | `0 → 0` | **`40.0 → 38.0s`** |
| **Benchmark v3 (Flagship TDK)** [`univ`] | `99.88% → 99.88%` | `98.70% → 98.70%` | `80.50% → 80.80%` (**`+0.30`**) | `93.70% → 94.20%` (**`+0.50`**) | `0.862 → 0.866` | `61 → 61` | `651 → 651` | `32.4 → 37.7s` |
| **Benchmark v3 (Flagship TDK)** [`tdk`] | `99.88% → 99.88%` | `99.97% → 99.97%` | `81.90% → 82.40%` (**`+0.50`**) | `95.30% → 96.00%` (**`+0.70`**) | `0.877 → 0.883` | `61 → 61` | `14 → 14` | **`32.2 → 30.9s`** |
| **Benchmark v3 (Dual-Standard / DD)** [`dd`] | `99.67% → 99.67%` | `98.70% → 98.70%` | `80.30% → 80.70%` (**`+0.40`**) | `93.40% → 94.00%` (**`+0.60`**) | `0.860 → 0.865` | `162 → 162` | `651 → 651` | `31.0 → 35.7s` |
| **Benchmark v3 (Overgen Traps)** [`univ/tdk/dd`] | `100.00% → 100.00%` | `100.00% → 100.00%` | — | — | — | `0 → 0` | `0 → 0` | — |
| **Corpus Coverage (`trwiki`)** [`univ`] | `88.14% → 88.14%` | `78.88% → 78.88%` | — | — | — | `7,838 → 7,838` unrec | — | — |

### Slice Breakthrough Highlights
- **`Deep Affixation` [`univ`]**:
  - `ascii_stripped`: Top-1 **`64.75% → 91.01%` (`+26.26 pp`)**, Top-5 **`67.63% → 96.40%` (`+28.78 pp`)**, MRR `0.663 → 0.935`
  - `real_wiki_typo`: Top-1 **`62.24% → 64.29%` (`+2.04 pp`)**, Top-5 `73.47% → 75.51%` (`+2.04 pp`)
- **`Benchmark v3 (Flagship TDK)` [`tdk`]**:
  - `morpho_agglutination`: Top-1 `80.11% → 81.22%` (**`+1.10 pp`**), Top-5 `96.13% → 97.24%` (`+1.10 pp`)
  - `compound_segmentation`: Top-1 `88.11% → 88.81%` (**`+0.70 pp`**), Top-5 `96.50% → 98.60%` (**`+2.10 pp`**)
  - `proper_apostrophe`: Top-1 `86.67% → 88.33%` (**`+1.67 pp`**), Top-5 `93.33% → 95.00%` (`+1.67 pp`)
  - `natural_human`: Top-1 `74.93% → 75.20%` (**`+0.27 pp`**), Top-5 `95.37% → 95.64%` (`+0.27 pp`)
