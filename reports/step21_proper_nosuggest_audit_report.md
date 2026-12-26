# Step 21 Phase 21A — High-Frequency Proper-Noun `NoSuggest` (`∰`) Unlocking Audit

> **Status:** Review-only Phase 21A complete (zero modifications to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/`, `tests/`, or `README.md`).
> **Zero benchmark leakage:** Dev suites built exclusively from `fineweb2_full_vocab_freq.json.gz`, `step18_dev_suite.json`, `english_words_large.txt`, and `dist/turkspell-*/tr.{aff,dic}`.

## 1. Modal Runs & Spend
| Stage | Hardware | Scope | Wall Time | Est. Cost (USD) |
|---|---|---|---:|---:|
| `Qwen/Qwen4-35B-A3B-FP8` | H100 (vLLM) | `3783/3783` items (`retry_fail=0`) | `206.3s` | `\$0.2263` |
| Modal CPU Pareto Sweep | 2 vCPU × `9` cfgs | `10,645` gen + `338` reg + proper dev | `896.7s` | `\$0.1920` |
| **Step 21A Total** | — | — | — | **`\$0.4183`** |

**Cumulative Modal Spend (Steps 0–21A):** `\$9.91 / \$30.00` (~`\$20.09` remaining).

## 2. Qwen4 Verdict Breakdown
- **`unlock_safe_proper`:** `2,914`
- **`keep_ns_english_or_common_risk`:** `557`
- **`keep_ns_obscure_or_ambiguous`:** `178`
- **`keep_ns_misspelled_or_variant`:** `134`

## 3. Pareto Ablation Sweep (General Turkish vs. Proper-Noun Dev)
| Config | Unlocked | Gen T1 (Δ) | Gen MRR | Reg | Prop T1 (Δ) | Prop T5 | Prop MRR | MissApos T1 | Lower T1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | 0 | 78.78% (`+0.00`) | 0.8435 | 338/338 | **0.30%** (`+0.00`) | 0.30% | 0.0030 | 0.00% | 0.80% |
| `cap5000_len5_no_ed1` | 134 | 78.83% (`+0.05`) | 0.8440 | 338/338 | **19.82%** (`+19.52`) | 20.64% | 0.2019 | 22.30% | 15.60% |
| `cap2000_len5_no_ed1` | 580 | 78.67% (`-0.11`) | 0.8424 | 338/338 | **61.98%** (`+61.68`) | 64.87% | 0.6331 | 62.79% | 60.60% |
| `cap1000_len5_no_ed1` | 1,250 | 78.78% (`+0.00`) | 0.8435 | 338/338 | **61.91%** (`+61.61`) | 64.87% | 0.6327 | 62.79% | 60.40% |
| `cap500_len5_no_ed1` | 2,377 | 78.82% (`+0.04`) | 0.8439 | 338/338 | **61.91%** (`+61.61`) | 64.87% | 0.6327 | 62.79% | 60.40% |
| `cap2000_len5_all` | 738 | 78.92% (`+0.14`) | 0.8449 | 338/338 | **83.51%** (`+83.21`) | 91.12% | 0.8688 | 89.32% | 73.60% |
| `cap1000_len5_all` | 1,531 | 78.76% (`-0.02`) | 0.8433 | 338/338 | **83.43%** (`+83.13`) | 91.12% | 0.8685 | 89.32% | 73.40% |
| `cap500_len5_all` | 2,820 | 78.87% (`+0.09`) | 0.8445 | 338/338 | **83.43%** (`+83.13`) | 91.12% | 0.8685 | 89.32% | 73.40% |
| `cap500_len4_all` | 2,914 | 78.78% (`+0.00`) | 0.8434 | 338/338 | **85.87%** (`+85.57`) | 93.64% | 0.8932 | 93.19% | 73.40% |

## 4. Sample `unlock_safe_proper` (Top 25 by `cap_freq`)
`Tayyip` (106,518), `Suudi` (46,793), `John` (37,926), `Faruk` (36,256), `David` (25,828), `Kenan` (25,433), `Nuri` (25,148), `Akif` (24,428), `Nihat` (23,989), `Ayhan` (23,889), `Turgut` (23,412), `Michael` (23,113), `James` (22,761), `Selahattin` (20,133), `Sedat` (20,005), `Donald` (19,958), `Robert` (19,563), `Erdal` (18,891), `Paul` (18,386), `Alper` (18,198), `Fuat` (18,097), `George` (18,075), `Şenol` (17,752), `Fikret` (16,471), `Fahrettin` (16,088)

## 5. Sample `keep_ns_english_or_common_risk` (Top 25 by `cap_freq`)
`Real` (24,554), `Server` (18,024), `Turkey` (17,047), `Peter` (15,514), `Jean` (14,241), `Jack` (12,895), `House` (11,788), `Harry` (11,619), `Richard` (10,837), `Nobel` (10,560), `Bill` (9,380), `League` (9,161), `Bonanza` (9,055), `Mike` (8,278), `Phone` (8,268), `Java` (7,789), `Anna` (7,564), `Vista` (7,241), `Lady` (7,235), `Kevin` (7,169), `Rasim` (7,068), `Cloud` (7,011), `Justin` (6,981), `Messenger` (6,938), `Hayri` (6,918)

## 6. Sample `keep_ns_misspelled_or_variant` (Top 25 by `cap_freq`)
`Altun` (8,046), `Betist` (5,961), `Sadi` (5,829), `Masterchef` (5,611), `Adsense` (4,570), `İmran` (3,811), `Alıcık` (3,441), `Citroen` (3,250), `Ergun` (3,168), `Suud` (2,465), `Tümer` (2,450), `Yenigün` (2,435), `Bozok` (2,404), `Zeydan` (2,239), `Büyükekşi` (2,233), `Haşdi` (2,220), `Haksöz` (2,190), `Bosphorus` (2,143), `Tanal` (2,067), `Megane` (1,956), `İdmanyurdu` (1,876), `İsra` (1,781), `VitrA` (1,765), `İlter` (1,741), `Derne` (1,653)
