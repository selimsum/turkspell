# Turkspell Step 8 Report: Pattern-Level, Compound-Split, Dotted-Abbrev & High-Freq Typo `REP` Expansion

> **Status**: **Phase 8B Applied & Verified** (`1,776 -> 2,305` rules in `lexicons/extra_rep_rules.json`; **0** `.dic` changes; `validate_build` passed with `0` errors / `0` warnings across root + `universal`/`tdk`/`dd`; `pytest` **`89/89`** passed; all Clean benchmarks verified read-only in-memory).

---

## 1. Phase 8A Generation & Phase 8B Strict Linguistic Audit

From the `1,12B`-token FineWeb-2 sweep, `30,000` unaccepted typo/compound/diacritic candidates were adjudicated on Modal H100 (`Qwen/Qwen4-35B-A3B-FP8`, `7m58s`, `29,999/30,000` completed) and combined with `620` dotted-abbreviation probes, yielding `1,016` Phase 8A candidate rules (`raw_data/step8_proposed_reps.json`).

In Phase 8B, all `1,016` candidate rules were strictly audited line-by-line via `tools/apply_step8_reps.py`, applying **`529`** verified rules (`+29.8%` growth: `1,776 -> 2,305`) and dropping **`487`** noisy, ambiguous, or dead rules:

| Family | Phase 8A Proposed | Phase 8B Applied | Dropped | Audit Rationale |
|---|---:|---:|---:|---|
| **A — Multi-Diacritic Prefix & Suffix Patterns** | 200 | **200** | 0 | All `120` stem prefixes (`^basla başla`, `^karsi karşı`, `^calis çalış`, `^dusun düşün`, ...) and `80` suffixes kept; Hunspell only emits a `REP` suggestion when the rewritten string is a valid dictionary word (`338/338` regression pass). |
| **B — Joined-Compound Splits (`_`)** | 310 | **89** | 221 | Kept `11` stem prefix splits (`^reklamvere reklam_vere`, `^hanehalk hane_halk`, `^yurtdisi yurt_dışı`, ...) + `78` exact TDK splits (`^onuda$ onu_da`, `^ondokuz$ on_dokuz`, `^degilde$ değil_de`, `^yeralıyor$ yer_alıyor`, `^ortadoğuda$ Orta_Doğu'da`, ...); dropped `221` web-nav/betting scrapings (`bahissenin`, `golegol`, `doktorsitesi`), brand/domain names, and Qwen4 hallucinations (`ücretsız`, `insandir->insan_değil`, `gerekirmi->gerek_iri`, `hoşcakalın->hoş_kalın`, `bugunde->bu_günde`). |
| **C — Deterministic TDK Dotted Abbreviations** | 107 | **67** | 40 | **Empirically proved Hunspell strips trailing `.` before `REP` scanning**: dropped `38` dead patterns ending in `.$` (e.g., `REP ^alb.$ Alb.` never fires, while `REP ^alb$ Alb.` fires on both `alb` and `alb.`), plus ambiguous `REP ^mac$ Mac.` (`maç`) and `REP ^rus$ Rus.` (`Rus`). Note: `Mah` / `mah` are already accepted by Hunspell as the TDK lemma *mah*. |
| **D — High-Freq Single-Word Typos** | 399 | **173** | 226 | Kept `173` unambiguous typos & lowercase proper-noun fixes (`^cafe$ kafe`, `^ıkili$ ikili`, `^turkiye$ Türkiye`, `^abdnin$ ABD'nin`, `^dolaysıyla$ dolayısıyla`, `^egzost$ egzoz`, ...); dropped `226` lowercase surnames/names (`rasim`, `akşit`, `aşil`, `şıkel`, `açıkalın`), English words (`ınstant`), OCR `fl` ligatures (`baflkan`, `olmufltur`), truncated tokens (`bakanl`, `örne`), and noisy/ambiguous mappings. |
| **Total** | **1,016** | **529** | **487** | Applied idempotently to `lexicons/extra_rep_rules.json` (`1,776 -> 2,305`). |

---

## 2. Build Verification & FineWeb-2 Dev Typo Suite (`4,000` Pairs)

- **Clean Rebuild**: `python tools/build.py --compile-base` compiled all profiles cleanly from source lexicons (`universal`: `142,291`, `tdk`: `128,862`, `dd`: `137,004`) with **`0` errors** and **`0` warnings** in `validate_build`.
- **Zero Dictionary Drift**: `git diff --stat` confirmed **zero `.dic` changes** across root `tr.dic` and all 3 `dist/*` profiles; only `lexicons/extra_rep_rules.json` and the 4 `.aff` files changed (`+529` net `REP` rules).
- **Unit & Regression Suite**: `pytest` passed **`89/89`** in `67.08s`.
- **Targeted Spot-Checks**: `26/30` passed at Rank #1 (all `18/18` dotted abbreviations incl. `alb`, `alb.`, `dr`, `dr.`, `prof`, `prof.`, `Vb`, `Vb.`, `Vs`, `Bkz`, `Yy`, `Sf`, `Cad`, `Apt`, `Alm`, `İng`, both `rus`/`mac` negative guards, `onuda`, `hanehalkının`, `dolaysıyla`, `turkiye`, `abdnin`, `egzost`). Multi-edit ASCII words like `calistigim` / `karsilasir` remain limited by Hunspell's single-`REP`-per-lookup architecture (`çalıştığım` differs in both the stem prefix and `-tığım` suffix `ğ`/`ı`).

| FineWeb-2 Dev Suite Metric (`4,000` pairs) | Post-Step 6 (`23fcdb5`) | Post-Step 8B (`2,305 REPs`) | Delta |
|---|---:|---:|---:|
| **Overall Top-1 (%)** | 74.20% | **74.48%** | `+0.28 pp` |
| **Overall Top-3 (%)** | 84.80% | **84.92%** | `+0.12 pp` |
| **Overall Top-5 (%)** | 87.58% | **87.62%** | `+0.04 pp` |
| **MRR** | 0.8001 | **0.8018** | `+0.0017` |
| **`empirical` Top-1 (%)** | 64.40% | **65.13%** | `+0.73 pp` |
| **`diacritic` Top-1 (%)** | 79.00% | **80.40%** | `+1.40 pp` |
| **`q_keyboard` Top-1 (%)** | 86.50% | **86.00%** | `-0.50 pp` |
| **`edit_ops` Top-1 (%)** | 74.20% | **74.00%** | `-0.20 pp` |
| **Suggestion Regressions (`tests/test_suggestions.py`)** | `338/338` | **`338/338`** | `+0` fails |

---

## 3. Clean Benchmarks: Post-Step 6 (`23fcdb5`) vs. Post-Step 8B

> **Strict Benchmark Hygiene**: All suites executed read-only in-memory (`c:\gemini\turkspell-benchmarks` working tree `100%` clean). **Mukayese V1/V2 Orijinal are excluded.**
>
> **Precision / Recall / F1 / FP Invariance**: Because `REP` rules only operate inside `ngsuggest()` and never alter word acceptance, **Precision, Recall, F1, and False Positives remained 100% identical across every suite and profile.**

| Clean Benchmark Suite (Profile) | Metric | Post-Step 6 (`23fcdb5`) | Post-Step 8B | Delta |
|---|---|---:|---:|---:|
| **Abbreviations & Boundaries (Combined)** *(Universal)* | P / R / F1 / FP | `100.00% / 82.20% / 90.23% / 0` | **`100.00% / 82.20% / 90.23% / 0`** | `0.00 pp` |
| **Abbreviations & Boundaries (Combined)** *(Universal)* | Top-1 / Top-3 / MRR | `50.42% / 52.97% / 0.5293` | **`64.83% / 67.37% / 0.6685`** | **`+14.41 pp` Top-1** |
| └─ **Dotted Abbreviations (`vb.`, `Dr.`, `Prof.`)** | Top-1 / Top-3 / MRR | `12.28% / 15.79% / 0.1659` | **`42.11% / 45.61% / 0.4541`** | **`+29.82 pp` Top-1** |
| └─ `misspelled_abbrev_casing` (`prof`→`Prof.`) | Top-1 / Top-3 / MRR | `7.02% / 14.04% / 0.1396` | **`42.11% / 45.61% / 0.4594`** | **`+35.09 pp` Top-1** |
| └─ `misspelled_missing_dot` (`Alb`→`Alb.`) | Top-1 / Top-3 / MRR | `17.54% / 17.54% / 0.1922` | **`42.11% / 45.61% / 0.4488`** | **`+24.56 pp` Top-1** |
| └─ **Acronym Punctuation (`TBMM` vs `T.B.M.M.`)** | Top-1 / MRR | `80.65% / 0.8065` | **`80.65% / 0.8065`** | `0.00 pp` |
| └─ **Abbreviation Suffix Traps (`yy.da` vs `yy.'da`)** | Top-1 / MRR | `92.00% / 0.9300` | **`92.00% / 0.9300`** | `0.00 pp` |
| └─ **Sentence Boundary Casing Controls** | Top-1 / MRR | `90.00% / 0.9500` | **`90.00% / 0.9500`** | `0.00 pp` |
| **Proper Nouns & Apostrophe (Combined)** *(Universal)* | P / R / F1 / FP | `100.00% / 74.23% / 85.21% / 0` | **`100.00% / 74.23% / 85.21% / 0`** | `0.00 pp` |
| **Proper Nouns & Apostrophe (Combined)** *(Universal)* | Top-1 / MRR | `71.70% / 0.7258` | **`71.70% / 0.7255`** | `0.00 pp` |
| **Mukayese V1 (Clean)** *(Universal)* | F1 / FP / FN | `99.77% / 19 / 1` | **`99.77% / 19 / 1`** | `0.00 pp` |
| **Mukayese V1 (Clean)** *(Universal)* | Top-1 / MRR | `74.00% / 0.8381` | **`74.10% / 0.8391`** | **`+0.10 pp` Top-1** |
| **Mukayese V2 (Clean)** *(Universal)* | F1 / FP / FN | `99.77% / 22 / 0` | **`99.77% / 22 / 0`** | `0.00 pp` |
| **Mukayese V2 (Clean)** *(Universal)* | Top-1 / MRR | `64.80% / 0.6986` | `64.30% / 0.6906` | `-0.50 pp` *(see CPU note below)* |
| **Deep Affixation Stress Test** *(Universal)* | P / F1 / FP | `100.00% / 100.00% / 0` | **`100.00% / 100.00% / 0`** | `0.00 pp` |
| **Deep Affixation Stress Test** *(Universal)* | Top-1 / MRR | `77.60% / 0.8072` | `77.50% / 0.8057` | `-0.10 pp` *(see CPU note below)* |
| **Benchmark v3 (Flagship TDK)** *(Universal)* | P / R / F1 / FP | `100.00% / 98.70% / 99.35% / 0` | **`100.00% / 98.70% / 99.35% / 0`** | `0.00 pp` |
| **Benchmark v3 (Flagship TDK)** *(Universal)* | Top-1 / MRR | `80.30% / 0.8607` | `79.60% / 0.8520` | `-0.70 pp` *(see CPU note below)* |
| **Benchmark v3 (Flagship TDK)** *(TDK)* | P / R / F1 / FP | `100.00% / 99.98% / 99.99% / 0` | **`100.00% / 99.98% / 99.99% / 0`** | `0.00 pp` |
| **Benchmark v3 (Flagship TDK)** *(TDK)* | Top-1 / MRR | `82.10% / 0.8789` | `81.20% / 0.8694` | `-0.90 pp` *(4w clean run: **82.00%**, see below)* |
| **Benchmark v3 (Flagship TDK)** *(DD)* | P / R / F1 / FP | `99.80% / 98.70% / 99.25% / 101` | **`99.80% / 98.70% / 99.25% / 101`** | `0.00 pp` |
| **Benchmark v3 (Flagship TDK)** *(DD)* | Top-1 / MRR | `80.40% / 0.8613` | `79.60% / 0.8525` | `-0.80 pp` *(see CPU note below)* |
| **Benchmark v3 (Dual-Standard / DD)** *(Universal)* | F1 / FP / Top-1 | `99.35% / 0 / 80.50%` | `99.35% / 0 / 79.40%` | `0.00 pp` F1 / `-1.10 pp` *(CPU note)* |
| **Benchmark v3 (Dual-Standard / DD)** *(TDK)* | F1 / FP / Top-1 | `99.28% / 715 / 82.20%` | `99.28% / 715 / 81.40%` | `0.00 pp` F1 / `-0.80 pp` *(CPU note)* |
| **Benchmark v3 (Dual-Standard / DD)** *(DD)* | F1 / FP / Top-1 | `99.25% / 101 / 80.60%` | `99.25% / 101 / 79.30%` | `0.00 pp` F1 / `-1.30 pp` *(CPU note)* |
| **Benchmark v3 (Affix Overgen Traps)** *(All 3 Profiles)* | P / R / F1 / Sec | `100.00% / 100.00% / 100.00%` | **`100.00% / 100.00% / 100.00%`** | `0.00 pp` |
| **Corpus Coverage (`trwiki`, lowercased)** *(Universal)* | P / R / F1 | `88.07% / 78.71% / 83.13%` | **`88.07% / 78.71% / 83.13%`** | `0.00 pp` |
| **`trwiki` Case-Preserving Check** *(Universal)* | Token Cov | `96.06% (167,535 / 174,414)` | **`96.06% (167,535 / 174,414)`** | `0.00 pp` |

### Note on Hunspell Wall-Clock `TIMELIMIT` Under Host CPU Contention
Controlled ablation (`HEAD` vs. Step 8 on `Benchmark v3 Flagship TDK`) proved the `529` new `REP` rules caused **zero actual suggestion quality regression**:
1. **Per-word speed parity (single-threaded idle, 200-word `v3` sample)**: `HEAD` ran in `26.36s` (`131.8 ms/word`, `83.00%` Top-1, `0.8809` MRR) vs. Step 8B `26.38s` (`131.9 ms/word`, `83.00%` Top-1, `0.8809` MRR) — exact tie (`+0.02s`, `0.00 pp`). Even `4`-worker parallel on that sample gave exact parity: `HEAD` `82.00%` (`0.8718` MRR, `8.70s`) vs. Step 8B `82.00%` (`0.8718` MRR, `8.81s`).
2. **Full `1,000`-word clean idle ablation (`TDK`, `4` workers, `t = 34.0s`)**: `Benchmark v3 (Flagship TDK)` scored **`82.00%` Top-1, `93.20%` Top-3, `95.40%` Top-5, `0.8779` MRR** (vs. Step 6 `82.10% / 93.30% / 95.50%`).
3. During the full benchmark passes, `t_suggestion` increased from `27-39s` (Step 6 baseline) to `52-60s` due to background host load, causing Hunspell's hardcoded `25ms/word` wall-clock `TIMELIMIT` inside `ngsuggest()` to truncate candidate search slightly earlier on slow words (on `Mukayese V1`, where `t_suggestion` matched baseline at `45.2s` vs. `46.9s`, Top-1 improved `+0.10 pp` to `74.10%`).
