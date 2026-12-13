# Turkspell Step 2 Report: Hunspell `.aff` & `NOSUGGEST` Optimization

Evaluated on the independent **4,000-pair FineWeb-2 Dev Typo Suite** (`1,500` empirical, `1,000` Turkish-Q keyboard, `1,000` edit ops, `500` diacritic drops) plus **338 regression pairs** from `tests/test_suggestions.py`.

## 1. Baseline vs. Best Candidate
| Metric | Baseline | Best Candidate | Delta |
|---|---:|---:|---:|
| **Config** | `baseline` | `s2_t=baseline_k=q_full_m=baseline_d=10_n=4_o=0_ns=none` | — |
| **Top-1 (%)** | 69.33% | **70.15%** | +0.82 pp |
| **Top-3 (%)** | 80.08% | **81.20%** | +1.12 pp |
| **Top-5 (%)** | 82.90% | **84.08%** | +1.18 pp |
| **MRR** | 0.7532 | **0.7623** | +0.0091 |
| **Dev Runtime (4k)** | 418.92s | **365.22s** | -53.70s |
| **Regression Tests** | 338/338 | **338/338** | +0 |
| **NOSUGGEST Stems (`∰`)** | 0 | 0 | +0 |

### Per-Slice Breakdown (Baseline → Best)
| Slice | Baseline Top-1 | Best Top-1 | Delta | Baseline MRR | Best MRR |
|---|---:|---:|---:|---:|---:|
| `empirical` | 54.40% | **55.07%** | +0.67 pp | 0.5956 | **0.6068** |
| `q_keyboard` | 85.80% | **86.40%** | +0.60 pp | 0.9183 | **0.9236** |
| `edit_ops` | 72.40% | **74.00%** | +1.60 pp | 0.8256 | **0.8385** |
| `diacritic` | 75.00% | **75.20%** | +0.20 pp | 0.7510 | **0.7537** |

## 2. Stage 1 Single-Factor Ablation
| Config | Top-1 (%) | Δ Top-1 | MRR | Time (s) | Reg Pass | NOSUGGEST |
|---|---:|---:|---:|---:|---:|---:|
| `baseline` | 69.33% | +0.00 | 0.7532 | 418.92s | 338/338 | 0 |
| `try_fix_y_only` | 69.42% | +0.09 | 0.7546 | 389.62s | 338/338 | 0 |
| `try_fw2_exact` | 69.42% | +0.09 | 0.7546 | 367.00s | 338/338 | 0 |
| `try_fw2_apos_early` | 69.38% | +0.05 | 0.7541 | 420.56s | 338/338 | 0 |
| `key_q_rows_only` | 67.53% | -1.80 | 0.7415 | 391.32s | 338/338 | 0 |
| `key_q_rows_cols` | 68.92% | -0.41 | 0.7514 | 403.02s | 338/338 | 0 |
| `key_q_full` | 69.80% | +0.47 | 0.7583 | 400.00s | 338/338 | 0 |
| `key_q_plus_f_rows` | 67.60% | -1.73 | 0.7409 | 424.24s | 338/338 | 0 |
| `map_no_consonant_pairs` | 69.35% | +0.02 | 0.7535 | 394.36s | 338/338 | 0 |
| `map_diacritics_only` | 69.50% | +0.17 | 0.7551 | 333.17s | 338/338 | 0 |
| `map_plus_kğ` | 69.33% | +0.00 | 0.7535 | 396.52s | 338/338 | 0 |
| `maxdiff_3` | 69.33% | +0.00 | 0.7529 | 421.01s | 338/338 | 0 |
| `maxdiff_4` | 69.35% | +0.02 | 0.7531 | 415.18s | 338/338 | 0 |
| `maxdiff_6` | 69.40% | +0.07 | 0.7545 | 433.00s | 338/338 | 0 |
| `maxdiff_7` | 69.38% | +0.05 | 0.7542 | 408.53s | 338/338 | 0 |
| `maxdiff_8` | 69.40% | +0.07 | 0.7544 | 380.06s | 338/338 | 0 |
| `maxdiff_10` | 69.42% | +0.09 | 0.7549 | 373.84s | 338/338 | 0 |
| `ngramsugs_2` | 69.33% | +0.00 | 0.7526 | 389.47s | 338/338 | 0 |
| `ngramsugs_4` | 69.40% | +0.07 | 0.7539 | 354.31s | 338/338 | 0 |
| `ngramsugs_6` | 69.33% | +0.00 | 0.7533 | 393.00s | 338/338 | 0 |
| `ngramsugs_10` | 69.20% | -0.13 | 0.7518 | 467.45s | 338/338 | 0 |
| `ngramsugs_12` | 69.30% | -0.03 | 0.7530 | 417.99s | 338/338 | 0 |
| `onlymaxdiff_true` | 69.27% | -0.06 | 0.7529 | 414.75s | 338/338 | 0 |
| `nosplitsugs_false` | 69.60% | +0.27 | 0.7565 | 407.75s | 338/338 | 0 |
| `nosug_bare_0` | 69.40% | +0.07 | 0.7537 | 359.89s | 336/338 | 17,143 |
| `nosug_bare_2` | 69.25% | -0.08 | 0.7519 | 377.00s | 336/338 | 26,303 |
| `nosug_bare_5` | 69.27% | -0.06 | 0.7510 | 366.85s | 336/338 | 31,557 |
| `nosug_paradigm_0` | 69.30% | -0.03 | 0.7523 | 436.39s | 336/338 | 16,963 |
| `nosug_paradigm_2` | 69.25% | -0.08 | 0.7515 | 389.14s | 336/338 | 25,828 |
| `nosug_paradigm_5` | 69.35% | +0.02 | 0.7517 | 399.42s | 336/338 | 30,790 |
| `nosug_paradigm_10` | 69.38% | +0.05 | 0.7511 | 318.37s | 335/338 | 34,889 |
| `nosug_paradigm_25` | 68.90% | -0.43 | 0.7462 | 393.65s | 334/338 | 40,581 |

## 3. Top 12 Overall Configs (Accuracy & Speed Pareto)
| Rank | Config | Top-1 (%) | Top-3 (%) | MRR | Time (s) | Reg Pass | NOSUGGEST |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=4_o=0_ns=none` | 70.15% | 81.20% | 0.7623 | 365.22s | 338/338 | 0 |
| 2 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=8_o=0_ns=bare_0` | 70.15% | 81.12% | 0.7622 | 342.67s | 336/338 | 17,143 |
| 3 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=4_o=1_ns=none` | 70.12% | 81.17% | 0.7620 | 350.73s | 338/338 | 0 |
| 4 | `s2_t=baseline_k=q_full_m=baseline_d=5_n=8_o=1_ns=bare_0` | 70.12% | 81.08% | 0.7613 | 355.79s | 336/338 | 17,143 |
| 5 | `s2_t=baseline_k=q_full_m=baseline_d=5_n=4_o=0_ns=bare_0` | 70.12% | 81.08% | 0.7611 | 351.22s | 336/338 | 17,143 |
| 6 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=8_o=1_ns=bare_0` | 70.10% | 81.10% | 0.7617 | 394.87s | 336/338 | 17,143 |
| 7 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=4_o=1_ns=bare_0` | 70.10% | 81.10% | 0.7611 | 379.36s | 336/338 | 17,143 |
| 8 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=4_o=0_ns=bare_0` | 70.10% | 81.10% | 0.7610 | 379.22s | 336/338 | 17,143 |
| 9 | `s2_t=baseline_k=q_full_m=baseline_d=10_n=8_o=0_ns=none` | 70.08% | 81.15% | 0.7619 | 431.36s | 338/338 | 0 |
| 10 | `s2_t=baseline_k=q_full_m=baseline_d=5_n=8_o=1_ns=none` | 70.08% | 81.10% | 0.7614 | 396.05s | 338/338 | 0 |
| 11 | `s2_t=baseline_k=q_full_m=baseline_d=5_n=4_o=1_ns=bare_0` | 70.08% | 81.03% | 0.7606 | 368.74s | 336/338 | 17,143 |
| 12 | `s2_t=baseline_k=q_full_m=baseline_d=5_n=8_o=0_ns=none` | 70.05% | 81.08% | 0.7611 | 398.17s | 338/338 | 0 |
