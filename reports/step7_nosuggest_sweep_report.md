# Turkspell Step 7 Report: Category-Aware `NOSUGGEST` (`∰`) & Suggestion-Spoiler Audit

> **Status**: Phase 7A & Phase 7B evaluated; **Phase 7B (`18,433` low-frequency `∰` stems) ROLLED BACK to `d4d2533`** due to `-7.20 pp` Top-1 regression on `Benchmark v3`. Keep for historical evidence.

Evaluated **16 configurations** on Modal CPU across the **4,000-pair FineWeb-2 Dev Typo Suite** + **338 regression pairs** in `380.9s`.

## 1. Category-Aware `NOSUGGEST` Ablation Results (Ranked by Top-1)
| Config | +`∰` Added | Top-1 (%) | Δ Top-1 | Top-3 (%) | Top-5 (%) | MRR | Reg Pass | Time (s) | Empirical Top-1 | EditOps Top-1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `combo_balanced` | 15,366 | **74.40%** | `+0.18` | 84.95% | 87.72% | 0.8018 | 333/338 | 312.1s | 64.47% | 74.50% |
| `lower_all_0` | 16,400 | **74.40%** | `+0.18` | 84.90% | 87.70% | 0.8016 | 338/338 | 296.1s | 64.53% | 74.10% |
| `combo_full_zero` | 27,079 | **74.40%** | `+0.18` | 84.90% | 87.70% | 0.8016 | 333/338 | 302.5s | 64.53% | 74.10% |
| `lower_short_lt20` | 2,561 | **74.38%** | `+0.16` | 84.92% | 87.70% | 0.8014 | 338/338 | 317.5s | 64.47% | 74.50% |
| `combo_conservative` | 9,058 | **74.25%** | `+0.03` | 84.90% | 87.67% | 0.8008 | 333/338 | 287.5s | 64.40% | 74.20% |
| `combo_zero` | 4,960 | **74.25%** | `+0.03` | 84.88% | 87.65% | 0.8007 | 333/338 | 308.5s | 64.40% | 74.20% |
| `bilim_lt20` | 3,856 | **74.22%** | `+0.00` | 84.88% | 87.65% | 0.8007 | 338/338 | 271.0s | 64.40% | 74.20% |
| `baseline` | 0 | **74.22%** | `+0.00` | 84.85% | 87.62% | 0.8005 | 338/338 | 310.1s | 64.40% | 74.20% |
| `names_lt200` | 1,262 | **74.22%** | `+0.00` | 84.85% | 87.62% | 0.8005 | 338/338 | 323.3s | 64.40% | 74.20% |
| `abbrevs_0` | 1,982 | **74.22%** | `+0.00` | 84.85% | 87.62% | 0.8005 | 333/338 | 320.3s | 64.40% | 74.20% |
| `abbrevs_lt50` | 5,522 | **74.22%** | `+0.00` | 84.85% | 87.62% | 0.8005 | 333/338 | 317.2s | 64.40% | 74.20% |
| `abbrevs_lt200` | 7,802 | **74.22%** | `+0.00` | 84.85% | 87.65% | 0.8005 | 333/338 | 315.5s | 64.40% | 74.20% |
| `names_0` | 295 | **74.22%** | `+0.00` | 84.85% | 87.62% | 0.8004 | 338/338 | 310.0s | 64.40% | 74.20% |
| `names_lt50` | 853 | **74.22%** | `+0.00` | 84.85% | 87.62% | 0.8004 | 338/338 | 335.8s | 64.40% | 74.20% |
| `bilim_0` | 2,231 | **74.20%** | `-0.02` | 84.82% | 87.60% | 0.8003 | 338/338 | 322.6s | 64.40% | 74.20% |
| `lower_short_0` | 528 | **74.17%** | `-0.05` | 84.80% | 87.55% | 0.7998 | 338/338 | 352.4s | 64.40% | 74.20% |

## 2. Baseline Rank-#1 Suggestion-Spoiler Attribution (`baseline`)
- **Total Dev Rank-#1 Misses**: `1,029` (of which near-misses where true target is rank #2–#10: **`638`**)
- **All Rank-#1 Spoilers by Stem Category**: `{'lower_common': 755, 'lower_lt50': 131, 'lower_zero_freq': 50, 'multiword_or_unattributed': 44, 'abbrev': 28, 'bilim_sanat': 13, 'name': 8}`
- **Near-Miss (#2–#10) Spoilers by Stem Category**: `{'lower_common': 515, 'lower_lt50': 66, 'lower_zero_freq': 24, 'abbrev': 16, 'multiword_or_unattributed': 15, 'name': 2}`

### Top 30 Spoiler Stems Costing Rank-#1 Slots
| Rank | Stem [Category] | Rank-1 Wins | Example (`typo -> spoiler`) |
|---:|---|---:|---|
| 1 | `kullanmak [lower_common]` | 5 | `kulland -> kullan (want kullandı)` |
| 2 | `olmak [lower_common]` | 4 | `olmal -> olmak (want olmalı)` |
| 3 | `kat [lower_common]` | 3 | `kad -> kat (want kadın)` |
| 4 | `olma [lower_common]` | 3 | `olmad -> olma (want olmadı)` |
| 5 | `kay [lower_common]` | 3 | `kayd -> kay (want kayıt)` |
| 6 | `him [lower_common]` | 3 | `jimliktir -> himliktir (want kimliktir)` |
| 7 | `zait [lower_common]` | 2 | `sait -> zait (want saat)` |
| 8 | `ayrıcinsten [lower_zero_freq]` | 2 | `ayrıyeten -> ayrıcinsten (want ayrıca)` |
| 9 | `olarak da [multiword_or_unattributed]` | 2 | `olarakta -> olarak da (want olarak ta)` |
| 10 | `akil [lower_common]` | 2 | `ekilde -> akilde (want şekilde)` |
| 11 | `fark [lower_common]` | 2 | `farkl -> fark (want farklı)` |
| 12 | `nar [lower_common]` | 2 | `nlar -> nar (want neler)` |
| 13 | `basın [lower_common]` | 2 | `basina -> basına (want başına)` |
| 14 | `hükûmet [lower_common]` | 2 | `hükumet -> hükûmet (want hükümet)` |
| 15 | `sim [lower_common]` | 2 | `ism -> sim (want isim)` |
| 16 | `iç [lower_common]` | 2 | `ici -> içi (want iç)` |
| 17 | `kast [lower_common]` | 2 | `task -> kast (want taş)` |
| 18 | `yar [lower_common]` | 2 | `yarg -> yar (want yargı)` |
| 19 | `et [lower_common]` | 2 | `etmis -> etmiş (want etti)` |
| 20 | `yan [lower_common]` | 2 | `yanl -> yan (want yanlış)` |
| 21 | `co [lower_common]` | 2 | `çocu -> cocu (want çocuk)` |
| 22 | `iğ [lower_common]` | 2 | `iyle -> iğle (want ile)` |
| 23 | `yal [lower_common]` | 2 | `yaln -> yal (want yalnız)` |
| 24 | `cin [lower_common]` | 2 | `çinde -> cinde (want Çin'de)` |
| 25 | `oral [lower_common]` | 2 | `olara -> orala (want olarak)` |
| 26 | `ti [lower_common]` | 2 | `diyim -> tiyim (want diyem)` |
| 27 | `manika [lower_lt50]` | 2 | `makinaya -> manikaya (want makineye)` |
| 28 | `kampanya [lower_common]` | 2 | `kampanlayarını -> kampanyalarını (want kampanya yarısını)` |
| 29 | `yapmak [lower_common]` | 2 | `yapm -> yap (want yapmak)` |
| 30 | `dik [lower_common]` | 2 | `diğ -> dik (want diğer)` |

---

## 3. Phase 7B Full Clean Benchmark Trial & Rollback Decision
Applying `lower_all_0 | lower_short_lt20` (`18,433` lowercase stems tagged `∰`) preserved 100% recognition invariance (`89/89` pytest, `0` warnings, `0` new FPs) and raised `Mukayese V1 (Clean)` Top-1 (`+0.50 pp`), **but severely degraded Top-1 suggestion accuracy on `Benchmark v3` and `Mukayese V2 (Clean)`**:

| Clean Benchmark Suite | Profile | Step 6 (`d4d2533`) | Step 7B Trial (`+18,433 ∰`) | Delta |
|---|---|---:|---:|---:|
| **Mukayese V1 (Clean)** | Universal | `74.00%` (FP `19`) | `74.50%` (FP `19`) | `+0.50 pp` |
| **Mukayese V2 (Clean)** | Universal | `64.80%` (FP `22`) | `64.10%` (FP `22`) | **`-0.70 pp`** |
| **Deep Affixation Stress Test** | Universal | `77.60%` (FP `0`) | `77.40%` (FP `0`) | `-0.20 pp` |
| **Proper Nouns (Combined)** | Universal | `71.70%` (FP `0`) | `71.70%` (FP `0`) | `+0.00 pp` |
| **Abbreviations (Combined)** | Universal | `50.42%` (FP `0`) | `50.42%` (FP `0`) | `+0.00 pp` |
| **Benchmark v3 (Flagship TDK)** | Universal | `80.30%` (FP `0`) | `73.10%` (FP `0`) | **`-7.20 pp`** |
| **Benchmark v3 (Flagship TDK)** | TDK | `82.10%` (FP `0`) | `75.00%` (FP `0`) | **`-7.10 pp`** |
| **Benchmark v3 (Dual-Standard / DD)** | Universal | `80.50%` (FP `0`) | `73.40%` (FP `0`) | **`-7.10 pp`** |

### Why It Regressed (`Benchmark v3` Slice Breakdown)
- `orthography_circumflex`: `74.19% → 58.06%` (**`-16.13 pp`**) — web text in FineWeb-2 often drops `â`/`î`/`û`, making legitimate TDK hatted words look unattested or `< 20` and hiding them from suggestions.
- `compound_segmentation`: `87.41% → 75.52%` (**`-11.89 pp`**) — valid TDK compound words (`milyonuncu`, etc.) have `< 5` web occurrences.
- `phonological_confusable`: `90.00% → 80.00%` (**`-10.00 pp`**)
- `morpho_agglutination`: `79.56% → 71.82%` (**`-7.73 pp`**)
- `natural_human`: `74.93% → 70.30%` (**`-4.63 pp`**)

**Conclusion**: Broad web-frequency `NoSuggest` on standard lowercase Turkish stems harms rare, circumflexed, and compound TDK lemmas and was **cleanly rolled back to `d4d2533`**. Target Top-1 gains via **Step 8 (`REP` rules: multi-diacritic prefixes, compound splits, & dotted abbreviations)** instead.
