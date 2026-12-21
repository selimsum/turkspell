# Step 17 — Phase 17A: Proper-Noun Apostrophe & Abbreviation Audit

**Date:** 2026-12-21
**Mode:** **Review-only** (zero edits to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/*`, or `tests/`)
**Branch / Base:** `master` at `66f4ff8` (`tdk` at `2688086`, pushed to `origin`)
**Zero Benchmark Leakage:** Built exclusively from workspace files (`dist/turkspell-{universal,tdk}/tr.{dic,aff}`, `lexicons/*`, `raw_data/tdk_words.txt`, `raw_data/dil_dernegi_words.txt`, `raw_data/fineweb2_full_vocab_freq.json.gz`, and `raw_data/step1_mined_entities_abbrevs.json`). `c:\gemini\turkspell-benchmarks` was not read.

---

## 1. Modal GPU Spend & Cumulative Budget

| Job | Model / GPU | Volume | Wall Time | Est. Spend (USD) |
| --- | --- | --- | ---: | ---: |
| `tools/modal_step17_qwen4_proper_abbrev.py` (`ap-PY3i1T1yEB3R5g5iENfROu`) | `Qwen/Qwen4-35B-A3B-FP8` (H100) | `1,143 / 1,143` items (`init_partial=0, retry_fail=0`) | `217.6 s` (`17.8 s` gen) | `$0.2388` |
| `tools/modal_step17_bilge_proper_abbrev.py` (`ap-2bmUoIYZWcz56LUPm1MAbv`) | `BILGEM-AI/Bilge-9B-base` (L4, `bfloat16` log-prob only) | `680 / 680` unique sentences (`340` pairs) | `55.2 s` (`96.7 sent/s`) | `$0.0123` |
| **Step 17A Total** | | | **`272.8 s`** | **`$0.2511`** |

- **Cumulative Modal spend (Steps 0–17A):** `$7.87 + $0.25 = $8.12 / $30.00`
- **Remaining credits:** ~**`$21.88`**
- **Note on `Bilge-9B-base`:** Pure summed sequence token log-prob scoring only; zero chat/QA prompting.
- **Note on FineWeb-2 tokenization:** `raw_data/fineweb2_full_vocab_freq.json.gz` holds lowercase pure-alpha tokens only (`0` dots, `0` apostrophes, `0` uppercase). Therefore Tracks 3–5 used `raw_data/step1_mined_entities_abbrevs.json` (real FineWeb-2 cased entities & dotted/apostrophed tokens with frequencies) and re-verified **every** token live against current `dist/turkspell-universal/tr` and `dist/turkspell-tdk/tr`.

---

## 2. Track 1 — Pre-Inflected Apostrophe Lemmas & Double-Apostrophe Leaks (`CRITICAL BUG`)

| Metric | `universal` | `tdk` |
| --- | ---: | ---: |
| Entries containing `'` in `tr.dic` | **`1,531`** | **`1,528`** |
| Entries containing `'` **AND** `p*` proper-noun flags | **`499`** | **`499`** |
| Double-apostrophe probes (`X'de'de`, `X'de'ye`) leaked | **`136 / 200` (`68.0%`)** | — |

### Source Breakdown (`universal`)
- `title_clone_of_custom_abbrevs`: **`922`** (e.g., `Aassm'de`, `Aihm'ye`, `Ap'ler`, `Aesob'a`, `Aet'ye`, `Aosb'de`, `Aoç'den`)
- `exact_custom_abbrevs`: **`559`** (e.g., `AASSM'de`, `AESOB'a`, `AET'ye`, `AOSB'de`, `AOÇ'den`, `AP'deki`, `API'ı`, `APK'yı`)
- `exact_custom_names`: **`23`** (e.g., `Anıtkabir'i`, `Colin's`, `Domino's`, `Hellmann's`, `Kellogg's`, `Dunkin'`)
- `title_clone_of_custom_names`: **`16`**
- `other_injected`: **`11`**

### Root Cause (`tools/build.py:1689`)
```python
elif n and (n[0].isupper() or any(c.isupper() for c in n)) and not any(c in n for c in "0123456789."):
```
The guard excludes digits and `.`, **but NOT `'`**. As a result, pre-inflected apostrophe entries (e.g., `Aassm'de`, `Aet'ye`, `Aihm'ye`, `Anıtkabir'i`, `Aosb'de`) receive full proper-noun apostrophe flags (`pBN pBL pBR pBY pBA pBI pBP pBC` / `pFN...`), causing live leaks like:
- **`Aassm'de'de`**, **`Aassm'de'ye`**, **`Aet'ye'de`**, **`Aet'ye'ye`**, **`Aihm'ye'de`**, **`Aihm'ye'ye`**, **`Anıtkabir'i'de`**, **`Anıtkabir'i'ye`**, **`Aosb'de'de`**, **`Aosb'de'ye`**.

---

## 3. Track 2 — Lowercase Acronym / Proper-Noun Clones (`NATOya → Natoya` Bug Class)

- **Total collisions in `universal` `tr.dic`:** `1,037` (`142` ALL-CAPS acronym collisions, `895` proper-noun collisions).
- **Live missing-apostrophe hijacks detected:** **`63`** (lowercase clone outranks the apostrophed acronym/proper noun).
- **Qwen4 adjudication (`450` queued):**
  - `valid_common_noun_homonym`: `220`
  - `pure_proper_or_acronym_leak`: **`147`** (`25` live hijacks; **`136` NOT in `tdk_words.txt` lowercase**, **`11` ARE in `tdk_words.txt` lowercase**)
  - `uncertain`: `83`

### High-Signal Non-TDK Lowercase Hijacks (`in_tdk_exact_lc = False`, safe to purge or `NoSuggest`)
| Lowercase Clone | Target | FW2 (lc / ent) | Live Failure (`hunspell -a`) |
| --- | --- | ---: | --- |
| `mü` | `MÜ` | `50,400 / 2,809` | `MÜde → Müde` (`MÜ'de` ranked #2) |
| `ipad` | `iPad` | `23,059 / 30` | `iPadda → ipadda` (`iPad'da` ranked #2) |
| `pm` | `PM` | `14,967 / 0` | `PMda → Pmda` |
| `atm` | `ATM` | `9,521 / 228` | `ATMda → Atmda` |
| `lm` | `LM` | `7,862 / 0` | `LMda → Lmda` |
| `tüfe` | `TÜFE` | `6,360 / 0` | `TÜFEde → Tüfede` (`TÜFE'de` ranked #2) |
| `db` | `DB` | `6,351 / 0` | `DBda → Dbda` |
| `sü` | `SÜ` | `4,386 / 0` | `SÜde → Süde` (`SÜ'de` ranked #2) |
| `tü` | `TÜ` | `4,284 / 0` | `TÜye → Tüye` (`TÜ'ye` ranked #2) |
| `icloud` | `iCloud` | `4,035 / 0` | `iCloudda → icloudda` (`iCloud'da` ranked #2) |
| `hm` | `HM` | `1,925 / 0` | `HMda → Hmda` |
| `ppm` | `PPM` | `1,591 / 0` | `PPMda → Ppmda` |
| `şa` | `ŞA` | `1,065 / 326` | `ŞAya → Şaya` |
| `ppi` | `PPİ` | `1,036 / 0` | `PPİde → Ppide` |
| `cbd` | `CBD` | `953 / 0` | `CBDda → Cbdda` |
| `bmw` | `BMW` | `0 / 0` | `BMWda → Bmwda` (`BMW'da` ranked #2) |
| `kw`, `fow` | `KW`, `FOW` | `0 / 0` | `KWda → Kwda`, `FOWda → Fowda` |

> **Important guardrail:** Qwen4 also flagged `nato`, `fa`, `ab`, `be`, `cc`, `mobese`, `aksa`, `iham` despite `in_tdk_exact_lc = True` (e.g., `fa` = musical note, `be` = interjection, `ab` = Persian loanword, `samsun`/`arjantin` in TDK list). In Phase 17B, **never blindly delete genuine TDK common nouns**; restrict deletion to verified non-TDK acronym/brand clones, or use `NoSuggest` on rare homonyms like `nato` (`NATOya → Natoya`) only after TDK verification.

---

## 4. Track 3 — Zero-Leakage Proper-Noun Apostrophe Diagnostic

| Probe Set | Profile | `n` | Leak Rate | Top-1 | Top-5 | Main Failure Modes |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Missing Apostrophe (`Xda → X'da`) | `universal` | `289` | `45.67%` (`132`) | `51.21%` | `51.90%` | `false_accepted_leak=132`, `not_in_top5=7`, `lc_clone=2` |
| Missing Apostrophe (`Xda → X'da`) | `tdk` | `289` | `43.94%` (`127`) | `51.90%` | `52.60%` | `false_accepted_leak=127`, `not_in_top5=10`, `lc_clone=2` |
| False Apostrophe (`X'lar → Xlar`, `X'lı → Xlı`) | `universal` | `200` | **`0.00%`** | `71.50%` | `73.50%` | `not_in_top5=53` |
| False Apostrophe (`X'lar → Xlar`, `X'lı → Xlı`) | `tdk` | `200` | **`0.00%`** | `70.00%` | `72.00%` | `not_in_top5=56` |

- **Caveat on Track 3 missing-apostrophe leaks:** Most of the `132` leaks in this automatically mined FineWeb-2 set are **sentence-initial capitalized common nouns** (`Bey`, `Bölgesi`, `Günü`, `Grubu`, `Paşa`, `İlçesi`, `Kupası`, `Bayramı`, `Festivali`, `Şampiyonası`, `Gazetesi`, `Fuarı`, `Köyü`, `Konseyi`, `Örgütü`) rather than true proper nouns like `Ankara`/`İstanbul`. The **real actionable bugs** are the lowercase acronym/brand clones from Track 2 (`NATOya`, `TÜFEde`, `iPadda`, `iCloudda`, `BMWda`) and the `7–10` `not_in_top5` suggestion misses.
- **False-apostrophe traps:** `0.00%` false acceptance across all `200` cases!

---

## 5. Track 4 — Dotted Abbreviations & Acronym Harmony Audit

### 5.1 Actual `N5..ND` Definitions (`build/generate_grammar_rules.py:5005–5013`)
*(Verified directly from source — important because several `dotted_abbrev_flags` entries combine contradictory flags.)*
- `N5` (`e/i`, cons, soft), `N6` (`e/i`, vowel, soft), `N7` (`e/ü`, cons, hard), `N8` (`e/i`, cons, hard), `N9` (`a/ı`, vowel, soft), `NA` (`a/u`, cons, soft), `NB` (`a/ı`, cons, hard), `NC` (`a/ı`, cons, soft), `ND` (`e/ü`, cons, soft).

### 5.2 Confirmed Dotted-Abbreviation Bugs (`lexicons/build_wordlists.json::dotted_abbrev_flags`)
| Abbrev | Current Flags | Issue Found | Recommended Fix (Phase 17B) |
| --- | --- | --- | --- |
| **`Prof.`** | `KC ND NA` | Contradictory dual harmony (`ND` = *profesör* front rounded vs `NA` = back rounded `Prof.un`). Bilge strongly prefers **`Prof.ün`** (`+4.701`). | Keep **`KC ND`** (verify `Prof.e` / `Prof.ün` / `Prof.ten`). |
| **`Doç.`** | `KC N8 NA` | Contradictory dual harmony (`N8` = *doçent* front unrounded hard vs `NA` = back rounded `Doç.un` leak!). Live probe showed `Doç.ün → ['Doç.un', 'Doç.in']`. | Keep **`KC N8`** (remove `NA`). |
| **`No.`** | `N9` | **Missing `KC` flag** → lowercase **`no.`** is rejected (`['on', 'No', 'mo']`)! Bilge `No.lu vs No.lı` = **`+9.248`**. | Change to **`KC N9`** (check `No.lu` / `no.`). |
| **`T.C.'de`** | *(REP gap)* | Live probe: **`T.C.'de → ["T. C.'de", "T.C.de", "T.C.nde"]`** (space-split bug outranks `T.C.de`!). | Add explicit `REP` rules for dotted-abbrev false apostrophes (`T.C.' → T.C.`, `Dr.' → Dr.`, `Prof.' → Prof.`, `yy.' → yy.`, `vb.' → vb.`, `a.g.e.' → a.g.e.`). |
| **`Arap.` / `Rus.` / `mad.`** | `KC N9 NB` / `KC N9 NB` / `KC NC N6` | Dual flag pairs (`Arapça` vs `Arap`, `Rusça` vs `Rus`, `madde` vowel-final). | Review individually: `mad.` (*madde*) → `KC N6`; keep `Arap.`/`Rus.` single-standard if needed. |
| **Missing common dotted abbrevs** | *(absent)* | Live probe rejected: **`Blv.`**, **`St.`**, **`Fax.`**, **`Sf.`**, **`Sh.`**, **`Tlf.`**, **`Bkz.`**, **`Çev.`**, **`Örn.`**, **`Ed.`**, **`Akt.`**, **`Yy.`**, **`no.`**, **`apt.`**, **`blv.`**, **`st.`**, **`cad.`**, **`dr.`**, **`prof.`**, **`doç.`**, **`tlf.`**, **`şb.`** (Qwen4 confirmed `Tlf.`, `Bkz.`, `Çev.`, `Örn.`, `no.`, `apt.`, `cad.`, `dr.`, `prof.`, `doç.`, `tlf.`, `P.tesi`). *(Note: Qwen4 also accepted `M.Ö.`, `M.S.`, `A.Ş.`, `A.B.D.`, which **must NOT** be added in TDK profile — TDK 2026 uses undotted `MÖ`, `MS`, `AŞ`, `ABD`!)* | Add confirmed TDK-valid entries (`Tlf.`, `Bkz.`, `Çev.`, `Örn.`, `P.tesi`, `Blv.`, `St.`, `Sf.`, etc.) + `KC` on existing capitalized entries (`No.`, `Apt.`, `Cad.`, `Dr.`, `Prof.`, `Doç.`). |

### 5.3 Track 4a — Missing High-FW2 Acronyms & Qwen4-vs-Bilge Harmony Disagreements
- **Missing from `universal` `tr.dic` (both Qwen4 & Bilge confirmed!):**
  - **`DAEŞ`** (`fw2=4,141`, observed `DAEŞ'in: 1,550`, `DAEŞ'e: 1,145`, `DAEŞ'ten: 395`; Bilge `DAEŞ'in` vs `DAEŞ'ın` = **`+4.78`** → front unrounded **`F`**!)
  - **`DAİŞ`** (`fw2=1,454`, observed `DAİŞ'in: 552`, `DAİŞ'e: 426`; Bilge `DAİŞ'in` vs `DAİŞ'ın` = **`+3.58`** → front unrounded **`F`**!)
  - **`ALS`** (`fw2=139`, observed `ALS'nin: 61`, `ALS'ye: 29`, `ALS'de: 20`; Bilge `ALS'nin` vs `ALS'nın` = **`+7.99`** → front unrounded **`F`**!)
- **34 Qwen4-vs-Bilge harmony disagreements** — **Bilge-9B-base caught major Qwen4 pronunciation errors**:
  - `YPG` (`fw2=9,083`): Qwen4 `B` vs Bilge **`YPG'nin` (`+5.54`, `F` — *ye-pe-ge*)** ✅ Bilge right!
  - `TÜSİAD` (`fw2=1,468`): Qwen4 `U` vs Bilge **`TÜSİAD'ın` (`+3.60`, `B` — *tü-si-ad*)** ✅ Bilge right!
  - `ASUS` (`fw2=470`): Qwen4 `U` vs Bilge **`ASUS'un` (`+6.00`, `O` — current override `O`)** ✅ Bilge right!
  - `IKEA` (`fw2=450`): Qwen4 `F` vs Bilge **`IKEA'nın` (`+5.05`, `B` — *i-ke-a*)** ✅ Bilge right!
  - `FETÖ` (`fw2=42,327`): Qwen4 `O` vs Bilge **`FETÖ'nün` (`+4.95`, `U` — *fe-tö*)** ✅ Bilge right!
  - `KOAH` (`fw2=736`): Qwen4 `O` vs Bilge **`KOAH'ın` (`+3.93`, `B` — *ko-ah*)** ✅ Bilge right!
  - `SMA` (`fw2=561`): Qwen4 `F` vs Bilge **`SMA'nın` (`+7.80`, `B` — *se-me-a*)** ✅ Bilge right!
  - `NBA` (`fw2=3,276`): Qwen4 `B` vs Bilge **`NBA'de` (`+3.04`, `F` — *en-bi-ey*)** ✅ (current override `FB` covers both!).
  - *Lesson:* Just like Step 16A, **dual Qwen4 + Bilge-9B-base verification** is essential before changing any `abbrev_harmony_overrides` entry!

---

## 6. Track 5 — High-FW2 Missing Proper Nouns & Acronyms (`183` queued)

- Qwen4 verdicts: `valid_proper_noun=58`, `valid_acronym=2`, `common_noun=30`, `spam_or_foreign_junk=93`.
- **Cleanest high-FW2 candidates (filtering out ASCII typos like `Istanbul`/`Turkiye` and non-TDK hatted/double-consonant variants like `İslâm`/`Hakk`/`Rabb`):**
  - `Forex` (`14,076`), `Fed` (`7,419`), `Hamas` (`6,303`), `English` (`4,778`), `Telekom` (`4,692`), `Şeria` (`4,343`), `Sputnik` (`3,422`), `Kabe` (`2,937`), `Abdülhamid` (`2,772`), `Excel` (`2,398`), `Max` (`2,268`), `Resulullah` (`1,888`), `Mehmed` (`1,787`), plus acronyms `DAEŞ` (`4,141`), `DAİŞ` (`1,454`), `ALS` (`139`) from Track 4a.
  - *(Verify `Kabe` vs `Kâbe` and `Resulullah`/`Şeria` against TDK 2026 before adding to `tdk` profile!)*

---

## 7. Prioritized Phase 17B Implementation Plan

| Priority | Item | Exact Target File / Lines | Est. Impact | Negative Canaries |
| :---: | --- | --- | --- | --- |
| **P1** | **Fix `'` guard to kill `499` double-apostrophe leaks (`136/200` probed!)** | `tools/build.py:1689` (`"0123456789."` → `"0123456789.'"`) + audit/prune redundant pre-inflected entries in `lexicons/custom_abbreviations.json` (`559` entries) and Title-case cloning (`922` entries) | Eliminates `*Aassm'de'ye`, `*Aihm'ye'de`, `*Anıtkabir'i'de`, `*Aosb'de'de` + shrinks `.dic` by `~1,400` redundant lines | Reject `*Aassm'de'de`, `*Aet'ye'ye`, `*Anıtkabir'i'de`; keep `Colin's`, `Domino's`, `AASSM'de` (if base `AASSM` accepts `'de`) |
| **P2** | **Dotted-abbrev flag cleanup & `REP` fixes** | `lexicons/build_wordlists.json::dotted_abbrev_flags` (`Prof.` → `KC ND`, `Doç.` → `KC N8`, `No.` → `KC N9`, `mad.` → `KC N6`; add `Tlf.`, `Bkz.`, `Çev.`, `Örn.`, `Blv.`, `St.`, `P.tesi`) + `lexicons/extra_rep_rules.json` (`T.C.' → T.C.`, `Dr.' → Dr.`, `Prof.' → Prof.`, `yy.' → yy.`, `vb.' → vb.`, `a.g.e.' → a.g.e.`) | Fixes `T.C.'de → T. C.'de`, `Prof.un`, `Doç.un`, missing `no.`/`apt.`/`cad.`/`dr.`/`prof.`/`doç.` | Reject `*Prof.un`, `*Doç.un`, `*T.C.'de`, `*Dr.'a`, `*A.Ş.`, `*M.Ö.` (in TDK) |
| **P3** | **Purge/`NoSuggest` non-TDK lowercase acronym & brand clones** | `lexicons/bad_stems.json` or `NOSUGGEST_EXACT_HEADS` in `tools/build.py` for verified non-TDK clones (`tüfe`, `atm`, `pm`, `lm`, `db`, `hm`, `ppm`, `ppi`, `cbd`, `ipad`, `icloud`, `bmw`, `kw`, `fow`, `mü`, `sü`, `tü`, `şa`) | Fixes `TÜFEde → TÜFE'de`, `ATMda → ATM'da`, `iPadda → iPad'da`, `iCloudda → iCloud'da`, `BMWda → BMW'da`, `MÜde → MÜ'de` | Keep genuine TDK words (`fa`, `be`, `ab`, `kar`, `at`, `ay`, `el`) intact |
| **P4** | **Add verified missing acronyms & proper nouns (with harmony check)** | `lexicons/custom_abbreviations.json` (`DAEŞ`, `DAİŞ`, `ALS` — all **`F`** per Bilge+data) + curated subset of Track 5 (`Forex`, `Fed`, `Hamas`, `Sputnik`, `Excel`, `Abdülhamid`, `Telekom`, etc.) + `abbrev_harmony_overrides` audit (`FETÖ`→`U`, `YPG`→`F`, `TÜSİAD`→`B`, `IKEA`→`B`, `KOAH`→`B`, `SMA`→`B`) | Fixes `DAEŞ'in`, `DAİŞ'in`, `ALS'nin`, `FETÖ'nün`, `YPG'nin`, `SMA'nın`, `IKEA'nın` | Reject `*DAEŞ'ın`, `*YPG'nın`, `*FETÖ'nun`, `*SMA'nin`, `*ALS'nın` |

---

## 8. Open Decision Before Phase 17B

Please confirm which items to implement in **Phase 17B**:
1. **P1 + P2 + P3 + P4** *(recommended — fixes all 4 root-cause classes in one clean pass, with full tests + benchmark verification on `Proper Nouns & Apostrophe` and `Abbreviations`)*
2. **P1 + P2 only** (minimal surgical bugfix first: double-apostrophe leak + dotted abbrevs/`REP`s)
3. Should **`No.`/`Apt.`/`Cad.`/`Dr.`/`Prof.`/`Doç.`** accept lowercase (`no.`, `apt.`, `cad.`, `dr.`, `prof.`, `doç.`) via `KC` across **all profiles** (standard TDK uses lowercase for common abbreviations like `no.`, `dr.`, `prof.`, `cad.`, `apt.`)?
