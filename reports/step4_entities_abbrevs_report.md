# Turkspell Step 4 Phase 4A Report: Entity, Abbreviation & Step 1 Audit Synthesis

> **Status**: Phase 4A proposal generated (review-only; `lexicons/` and `tools/build.py` NOT modified yet).

## 1. Mined Candidate Counts
- **Proper Nouns (Qwen4 high-conf)**: **3,277** (`2,633` not lowercase in `tr.dic`, `644` lowercase homographs)
- **Compound Proper Headwords (Qwen4 high-conf)**: **474** (e.g., `Bölgesi`, `Günü`, `İlçesi`, `Bayramı`, `Bey`, `Paşa`)
- **Acronyms (Qwen4 high-conf)**: **465** (reconciled via Corpus suffixes + `Bilge-9B-base` 12-way scoring)
- **Typo-Abbrev `REP`s (verified in all 3 profiles)**: **10** (out of `57` Qwen4 high-conf)
- **Dotted Lowercase Abbrevs missing `KC` (`KEEPCASE`)**: **111** (fixes `VB.`, `VD.`, `VS.`, `YY.`, `SF.`, `BKZ.`, etc.)

## 2. Step 1 Audit High-Confidence Fixes
- **Voicing ONLY-A -> NoVoicing (`Bilge <= -6.0`)**: **242** (`{'other (-t)': 109, 'other (-k)': 27, '-ist': 27, 'other (-p)': 21, '-st': 14, '-iyet': 10, '-nt': 9, 'other (-ç)': 7, '-rt': 7, '-plast': 3, '-devlet': 2, '-kt': 2, '-perest': 2, '-blast': 1, '-ticaret': 1}`)
- **Spurious Virtual Voiced Stems (`teşkilad`, `kontrasd`, etc.)**: **2**
- **Voicing ONLY-B -> Voicing (`A >= 100, Bilge >= +6.0`)**: **2** (`['steroit', 'pomat']`)
- **InverseHarmony B -> A (`Bilge >= +6.0`)**: **13** (`['pürmelal', 'optimal', 'genital', 'ketokonazol', 'hasbıhal', 'albendazol', 'behemehal', 'bisfenol', 'kolekalsiferol', 'muattal', 'mmol', 'endometriyal', 'aktüeryal']`)
- **Existing Abbrev Harmony Mismatches (`TDK or freq >= 50`)**: **202**

## 3. Top Proper Noun Candidates (Top 20)
| Entity | Freq | Lower in dic? | Final Harmony | Source | Bilge | Top Corpus Suffixes |
|---|---:|:---:|:---:|:---:|:---:|---|
| `Erdoğan` | 149,595 | no | `back_unrounded` (`B`) | `corpus` | `-` | `ın`:92449, `a`:26239, `dan`:13743 |
| `Galatasaray` | 49,328 | no | `back_unrounded` (`B`) | `corpus` | `-` | `ın`:19760, `da`:11871, `a`:8244 |
| `Fenerbahçe` | 44,227 | no | `front_unrounded` (`F`) | `corpus` | `-` | `nin`:18696, `de`:9546, `ye`:7294 |
| `Kılıçdaroğlu` | 34,483 | no | `back_rounded` (`O`) | `corpus` | `-` | `nun`:18585, `na`:8432, `ndan`:3762 |
| `Trump` | 34,179 | no | `back_unrounded` (`B`) | `corpus` | `back_unrounded` | `ın`:23717, `a`:4488, `tan`:2376 |
| `Bitcoin` | 32,870 | no | `front_unrounded` (`F`) | `corpus` | `front_unrounded` | `in`:17317, `i`:5139, `e`:4119 |
| `York` | 19,921 | no | `back_unrounded` (`B`) | `corpus` | `back_rounded` | `ta`:9851, `taki`:3110, `a`:2523 |
| `Bahçeli` | 17,862 | yes | `front_unrounded` (`F`) | `corpus` | `-` | `nin`:9388, `den`:3541, `ye`:3238 |
| `Euro` | 17,629 | yes | `back_rounded` (`O`) | `bilge` | `back_rounded` | `ya`:6047, `luk`:4485, `nun`:2091 |
| `Store` | 17,211 | no | `back_unrounded` (`B`) | `corpus` | `back_rounded` | `dan`:7106, `da`:5769, `a`:1599 |
| `Kerim` | 16,515 | yes | `front_unrounded` (`F`) | `corpus` | `-` | `in`:5619, `de`:5409, `i`:2846 |
| `Gülen` | 14,473 | no | `front_unrounded` (`F`) | `corpus` | `-` | `in`:9180, `e`:2126, `i`:1817 |
| `Putin` | 14,413 | no | `front_unrounded` (`F`) | `corpus` | `front_unrounded` | `in`:8852, `e`:2543, `i`:1060 |
| `Öcalan` | 13,872 | no | `back_unrounded` (`B`) | `corpus` | `-` | `ın`:9032, `a`:2043, `ı`:1238 |
| `Muhammed` | 13,777 | yes | `front_unrounded` (`F`) | `corpus` | `-` | `in`:8558, `e`:2944, `i`:1342 |
| `Demirtaş` | 10,053 | no | `back_unrounded` (`B`) | `corpus` | `-` | `ın`:6093, `a`:1924, `ı`:1031 |
| `Biden` | 9,644 | no | `back_unrounded` (`B`) | `corpus` | `back_unrounded` | `ın`:6296, `a`:1024, `in`:959 |
| `İdlib` | 9,382 | no | `front_unrounded` (`F`) | `corpus` | `-` | `de`:4178, `e`:1330, `deki`:1327 |
| `Obama` | 9,331 | no | `back_unrounded` (`B`) | `corpus` | `back_unrounded` | `nın`:6454, `ya`:1467, `yı`:659 |
| `Akşener` | 9,144 | no | `front_unrounded` (`F`) | `corpus` | `-` | `in`:5148, `e`:1831, `den`:965 |

## 4. Top Acronym Candidates (Top 20)
| Acronym | Freq | Final Harmony | Vowel End? | Source | Qwen4 | Bilge | Top Corpus Suffixes |
|---|---:|:---:|:---:|:---:|:---:|:---:|---|
| `FETÖ` | 42,327 | `front_rounded` (`U`) | yes | `bilge` | `front_rounded` | `front_rounded` | `nün`:17713, `den`:6642, `cü`:6573 |
| `YPG` | 9,083 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `nin`:3010, `ye`:2749, `li`:1279 |
| `URL` | 8,506 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `yi`:1434, `sini`:1263, `si`:1143 |
| `DEAŞ` | 8,304 | `back_unrounded` (`B`) | no | `corpus` | `back_unrounded` | `back_unrounded` | `ın`:2344, `a`:1844, `tan`:1115 |
| `SEO` | 4,431 | `back_rounded` (`O`) | yes | `bilge` | `back_rounded` | `back_rounded` | `nun`:2030, `ya`:804, `yu`:479 |
| `NFT` | 4,163 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `lerin`:981, `leri`:892, `nin`:442 |
| `FED` | 3,445 | `front_unrounded` (`F`) | no | `corpus` | `front_unrounded` | `front_unrounded` | `in`:3111, `den`:167, `e`:97 |
| `VİOP` | 3,355 | `back_unrounded` (`B`) | no | `corpus` | `back_rounded` | `back_rounded` | `ta`:2594, `un`:334, `da`:137 |
| `NBA` | 3,276 | `front_unrounded` (`F`) | no | `corpus` | `front_unrounded` | `front_unrounded` | `de`:1903, `in`:613, `e`:286 |
| `USD` | 3,234 | `front_unrounded` (`F`) | yes | `corpus` | `back_rounded` | `front_unrounded` | `ye`:613, `nin`:548, `dir`:531 |
| `SMS` | 2,995 | `front_unrounded` (`F`) | no | `corpus` | `front_unrounded` | `front_unrounded` | `ler`:523, `i`:482, `leri`:453 |
| `EYT` | 2,478 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `liler`:537, `li`:413, `lilerin`:375 |
| `ETF` | 2,211 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `ler`:499, `si`:238, `leri`:237 |
| `GPU` | 2,168 | `back_rounded` (`O`) | yes | `bilge` | `back_rounded` | `back_rounded` | `lar`:356, `nun`:257, `ya`:252 |
| `HES` | 2,099 | `front_unrounded` (`F`) | no | `corpus` | `front_unrounded` | `front_unrounded` | `ler`:451, `lerin`:319, `lere`:299 |
| `SEC` | 1,979 | `front_unrounded` (`F`) | no | `corpus` | `front_unrounded` | `front_unrounded` | `in`:1106, `e`:327, `nin`:320 |
| `API` | 1,943 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `leri`:420, `si`:392, `sini`:192 |
| `KAP` | 1,827 | `back_unrounded` (`B`) | no | `corpus` | `back_unrounded` | `back_unrounded` | `a`:1560, `ta`:252, `ın`:15 |
| `CFD` | 1,755 | `front_unrounded` (`F`) | yes | `corpus` | `front_unrounded` | `front_unrounded` | `ler`:807, `leri`:323, `lerin`:172 |
| `BİST` | 1,673 | `front_unrounded` (`F`) | no | `corpus` | `front_unrounded` | `front_unrounded` | `e`:1273, `in`:158, `te`:147 |

## 5. Top Compound Proper Headwords (Top 20)
| Headword | Lowercase | Freq | Lower in dic? | Examples |
|---|---|---:|:---:|---|
| `Bey` | `bey` | 30,085 | yes | Bey'in, Bey'e |
| `Bölgesi` | `bölgesi` | 29,022 | no | Bölgesi'nde, Bölgesi'nin |
| `Günü` | `günü` | 19,013 | yes | Günü'nde, Günü'nü |
| `Grubu` | `grubu` | 18,938 | no | Grubu'nun, Grubu'nda |
| `Paşa` | `paşa` | 18,838 | yes | Paşa'nın, Paşa'ya |
| `İlçesi` | `ilçesi` | 18,801 | no | İlçesi'nde, İlçesi'ne |
| `Kupası` | `kupası` | 18,045 | no | Kupası'nda, Kupası'nı |
| `Bayramı` | `bayramı` | 17,916 | no | Bayramı'nda, Bayramı'nın |
| `Festivali` | `festivali` | 17,382 | no | Festivali'nde, Festivali'nin |
| `Şampiyonası` | `şampiyonası` | 14,998 | no | Şampiyonası'nda, Şampiyonası'na |
| `Gazetesi` | `gazetesi` | 14,873 | no | Gazetesi'nin, Gazetesi'nde |
| `Bölümü` | `bölümü` | 13,891 | no | Bölümü'nden, Bölümü'nde |
| `Fuarı` | `fuarı` | 13,404 | no | Fuarı'nda, Fuarı'na |
| `Köyü` | `köyü` | 13,303 | no | Köyü'nde, Köyü'ne |
| `Konseyi` | `konseyi` | 12,608 | no | Konseyi'nin, Konseyi'nde |
| `Örgütü` | `örgütü` | 11,268 | no | Örgütü'nün, Örgütü'ne |
| `Projesi` | `projesi` | 10,705 | no | Projesi'nin, Projesi'nde |
| `Komutanlığı` | `komutanlığı` | 10,563 | no | Komutanlığı'na, Komutanlığı'nda |
| `Başkanı` | `başkanı` | 10,468 | no | Başkanı'nın, Başkanı'na |
| `Kongresi` | `kongresi` | 10,100 | no | Kongresi'nde, Kongresi'nin |

## 6. Verified Typo-Abbrev `REP`s
| Rule | Freq |
|---|---:|
| `REP v.b vb.` | 8,594 |
| `REP v.s vs.` | 4,835 |
| `REP a.g.e a.g.e.` | 3,975 |
| `REP A.g.e a.g.e.` | 798 |
| `REP a.g.m a.g.m.` | 360 |
| `REP v.d v.d.` | 257 |
| `REP t.c T.C.` | 175 |
| `REP TL.dir TL'dir` | 84 |
| `REP T.c T.C.` | 80 |
| `REP TUBİTAK TÜBİTAK` | 33 |

## 7. Filtered Spam / Forbidden Apostrophe Samples (Audit Precision Check)
- **Gambling / Spam / Noise**: `Casino` (37,592), `Mostbet` (33,439), `Forex` (14,076), `Hold` (4,765), `Up` (3,003), `Coin` (2,835), `Mü` (2,809), `MostBet` (2,530), `It` (2,468), `Poker` (2,264), `Binomo` (2,216), `Teala` (1,454), `Bettilt` (1,451), `Aviator` (1,445), `Paribahis` (1,377)
- **TDK-Forbidden Apostrophes**: `Gazete` (23,827), `Hikaye` (20,553), `Anayasa` (14,248), `Başbakan` (13,897), `Hanım` (10,487), `Peygamber` (10,452), `İslâm` (9,695), `Otel` (9,450), `Cezaevi` (9,268), `Terim` (8,783), `Holding` (8,381), `Hakk` (7,583), `Arena` (7,200), `Büyükşehir` (6,520), `Hotel` (6,317)
- **Abbrev Spam / Noise**: `Kur` (3,208), `ALICI` (2,041), `II` (1,815), `SATICI` (1,598), `ALLAH` (1,207), `ANTALYA` (1,102), `İZMİR` (988), `III` (955), `TÜRKİYE` (933), `ATATÜRK` (796), `ŞANLIURFA` (793), `TÜRK` (781), `BAL` (778), `PAR` (701), `NET` (642)

## 8. Phase 4B Applied & Verification
- **Data & Build Updates** (`raw_data/step4_applied_summary.json`):
  - **`lexicons/custom_names.json`**: **`+3,060`** curated proper nouns (`5,164` → `8,224`; excluded `38` ASCII-folded duplicates, `59` TitleCase acronyms, `16` English stopwords, `20` archaic voiced variants `Ahmed`/`Mehmed`/`Murad`/etc.; `275` pronunciation/palatal harmony overrides in `proper_harmony_overrides`; `2,861` items with `freq < 2,000` tagged `NoSuggest`).
  - **`lexicons/custom_abbreviations.json`**: **`+398`** curated acronyms including single-letter `Z` (`10,432` → `10,830`; excluded `TC`, `AY`, `DAIŞ`, bare `YY`; `183` reconciled harmony overrides in `abbrev_harmony_overrides`; `373` items with `freq < 1,000` tagged `NoSuggest`).
  - **`lexicons/build_wordlists.json`**:
    - Added **`344`** capitalized compound proper headwords (`330` → `674`, injected in `tools/build.py` with `KEEPCASE` + `NoSuggest` + `PROPER_*`).
    - Prefixed **`111`** lowercase dotted abbreviations in `dotted_abbrev_flags` with `KC` (`KEEPCASE`) and enabled `KC` on all lowercase dotted abbreviations in `_resolve_dotted_or_superscript_flags`.
    - Applied Step 1 `Bilge-9B-base` audit fixes: **`100`** `NoVoicing` stems (`teşkilat`, `kontrast`, `-ist`/`-st`/`-blast`/`-plast`/`-perest`/`-iyet`, removing `pomat`), **`1`** voicing fix (`steroid/X∂∭∴∸∿≄≆≤≽` + `compile_hunspell.py` `steroit`), and **`12`** `InverseHarmony` fixes (`5` palatal-`l` stems `bisfenol`, `kolekalsiferol`, `ketokonazol`, `mmol`, `albendazol` + `7` front-unvoiced overrides `behemehal`, `pürmelal`, `genital`, `hasbıhal`, `optimal`, `endometriyal`, `aktüeryal`), plus `and "X" not in flags` guard in `tools/build.py` so proper nouns never purge bound virtual stems (`muradını`).
  - **`lexicons/extra_rep_rules.json`**: **`+46`** rules (`1,730` → `1,776`: `^Rus'ça$ Rusça`, `10` verified typo-abbrev `REP`s, `24` lowercased-src dotted-acronym `REP`s like `t.b.m.m TBMM`, `10` wrong-apostrophe/casing `REP`s, `REP NATOnun NATO'nun`).
- **Build, Tests & Spot-Checks**:
  - `python tools/build.py --compile-base`: **PASSED** (`0` warnings across `universal`, `tdk`, `dd`; morphological regression tests `100% OK`).
  - `pytest`: **85 passed in 37.51s** (`0` failures).
  - **Spot-Checks**: `29/29` accepted (`Erdoğan'ın`, `Trump'ın`, `York'un`, `Store'un`, `FETÖ'nün`, `VİOP'un`, `Bölgesi'nde`, `A'dan`, `Z'ye`, `steroidi`, `pomadı`, `bisfenolü`, `behemehali`, `hasbıhali`, `odontoblastı`, `kompostu`, `teşkilatı`, `kontrastı`, `muradını`, `nato`, `II'de`, `III'de`, `QR'da`, `NBA'de`, `API'si`), `14/14` rejected (`VB.`, `VS.`, `YY.`, `BKZ.`, `SF.`, `Ahmed'e`, `Mehmed'in`, `Murad'ı`, `teşkiladı`, `kontrasdı`, `odontoblasdı`, `komposdu`, `Casino'da`, `Mostbet'te`), `7/8` #1 `REP` (`T.B.M.M.` → `TBMM`, `T.D.K.` → `TDK`, `Rus'ça` → `Rusça`, `v.b` → `vb.`, `v.s` → `vs.`, `Yzb'a` → `Yzb.a`, `vb'leri` → `vb.leri`; `NATOnun` gives `NATO'nun` at #2 behind valid `Natonun`).
- **Clean Out-of-Sample Benchmarks (`c:\gemini\turkspell\tr`)**:

| Benchmark | Pre-Step 4 (Step 3 Final) | Post-Step 4 | Delta |
|---|---:|---:|---:|
| **Abbreviations & Boundaries (Combined)** | P `100%` / R `74.58%` / **F1 `85.44%`** / Top-1 `33.90%` | P `100%` / R `82.20%` / **F1 `90.23%`** / Top-1 **`50.42%`** | **`+4.79 pp` F1**, **`+16.52 pp` Top-1** |
| **↳ Dotted Abbreviations (`vb.`, `Dr.`, `Prof.`)** | F1 `68.97%` / Top-1 `8.77%` | **F1 `81.25%`** / Top-1 `12.28%` | **`+12.28 pp` F1** |
| **↳ Acronym Punctuation (`TBMM` vs `T.B.M.M.`)** | F1 `97.52%` / Top-1 `46.77%` | F1 `97.52%` / **Top-1 `80.65%`** | **`+33.88 pp` Top-1** |
| **↳ Abbreviation Suffix Traps (`yy.da` vs `yy.'da`)** | F1 `96.91%` / Top-1 `64.00%` | F1 `96.91%` / **Top-1 `92.00%`** | **`+28.00 pp` Top-1** |
| **↳ Sentence Boundary Casing Controls** | F1 `100%` / Top-1 `90.00%` | F1 `100.00%` / Top-1 `90.00%` | `0.00 pp` |
| **Proper Nouns (Combined)** | F1 `85.30%` / Top-1 `71.80%` | F1 `85.30%` / Top-1 `71.70%` | `-0.10 pp` |
| **Mukayese V1 (Clean)** | F1 `99.78%` (`19` FP) / Top-1 `74.10%` | F1 `99.78%` (`19` FP) / Top-1 `74.00%` | `-0.10 pp` |
| **Mukayese V2 (Clean)** | F1 `99.77%` (`22` FP) / Top-1 `65.00%` | F1 `99.77%` (`22` FP) / Top-1 `65.00%` | `0.00 pp` |
| **Deep Affixation** | F1 `100.00%` / Top-1 `77.70%` | F1 `100.00%` / Top-1 `77.70%` | `0.00 pp` |
| **Turkspell Benchmark v3 (Flagship TDK)** | P `100%` / F1 `99.36%` / Top-1 `80.50%` | P `100.00%` / F1 `99.35%` / Top-1 `80.30%` | `-0.20 pp` |
| **Turkspell Benchmark v3 (Dual-Standard / DD)** | P `100%` / F1 `99.35%` / Top-1 `80.50%` | P `100.00%` / F1 `99.35%` / Top-1 `80.30%` | `-0.20 pp` |

