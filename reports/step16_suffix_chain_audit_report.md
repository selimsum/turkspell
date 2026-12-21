# Step 16 — Phase 16A: Systematic Suffix-Chain & Participle Paradigm Audit

**Date:** 2026-12-19
**Mode:** **Review-only** (zero edits to `lexicons/`, `build/`, `tools/build.py`, `tr.*`, `dist/*`, or `tests/`)
**Branch / Base:** `master` at `6d7b7bd` (local `tdk` at `f6959ae`)
**Zero Benchmark Leakage:** Queue built strictly from `dist/turkspell-universal/tr.{dic,aff}` and `raw_data/fineweb2_full_vocab_freq.json.gz`. `c:\gemini\turkspell-benchmarks` was not read.

---

## 1. Modal GPU Spend & Cumulative Budget

| Job | Model / GPU | Volume | Wall Time | Est. Spend (USD) |
| --- | --- | --- | ---: | ---: |
| `tools/modal_step16_qwen4_morph.py` (`ap-AnGHxWmdbY3w9C6XqtTwmK`) | `Qwen/Qwen4-35B-A3B-FP8` (H100) | 1,694 / 1,694 items (`init_partial=0, retry_fail=0`) | 212.3 s | `$0.2329` |
| `tools/modal_step16_bilge_morph.py` (`ap-sKwk01mKEzgLidhgpLUM44`) | `BILGEM-AI/Bilge-9B-base` (L4, `bfloat16` log-prob only) | 1,600 / 1,600 unique sentences (800 minimal pairs) | 59.2 s | `$0.0132` |
| **Step 16A Total** | | | **271.5 s** | **`$0.2461`** |

- **Cumulative Modal spend (Steps 0–16A):** `$7.62 + $0.25 = $7.87 / $30.00`
- **Remaining credits:** ~**`$22.13`**
- **Note on Bilge-9B-base:** Used strictly for summed sequence token log-probability scoring on minimal pairs (harmony-preserving candidate vs harmony-violating foil); zero chat/QA prompting.

### Queue Construction Summary (`tools/prepare_step16_suffix_queue.py`)
- Loaded `12,659` verb stems, `81,393` noun stems, `783,731` vocab tokens (`FW2 >= 5`).
- Screened `744,949` lowercase Turkish alpha tokens (`FW2 >= 5, len >= 5`) → `293,245` rejected lowercase.
- Track B filtering: `98,509` pre-candidates (`FW2 >= 15, len >= 7`) → `87,976` after Title-case filter → `86,457` after joined-clitic filter → `78,598` after proper/spam/colloquial tail filter → `407,746` 1-/2-char diacritic restoration checks → **`69,306`** clean residual tokens.
- Adjudication payload (`raw_data/step16_suffix_queue.json`): **`1,694` Qwen4 items**, **`800` Bilge minimal pairs** (`1,600` unique sentences).

---

## 2. Track A Paradigm Families & Negative Controls

All metrics below are copied directly from `raw_data/step16_findings.json` (`12` Track A entries: `8` Tier 1 approved, `1` rejected family, `3` rejected controls).

| Status | Family | Stem | Stems | FW2 | Qwen `n` | `Q_tdk%` | `Q_safe%` | Bilge `n` | Bilge med Δ | `pos%` | Representative Examples |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `TIER_1` | `verb_kenki` | verb | 12 | 283 | 14 | 100.0% | 100.0% | 14 | +8.835 | 100.0% | `yaparkenki`, `çalışırkenki`, `alırkenki`, `söylerkenki`, `izlerkenki` |
| `TIER_1` | `verb_an_instr_ki` | verb | 35 | 1,084 | 30 | 93.3% | 93.3% | 30 | +5.356 | 100.0% | `bitenle`, `yapanla`, `ölenle`, `edilenle`, `yapanız` |
| `TIER_1` | `verb_dik_dandir_ki` | verb | 5 | 186 | 8 | 100.0% | 100.0% | 8 | +7.016 | 100.0% | `olduğundandır`, `olduğumdandır`, `geldiğindendir`, `yapmadığındandır`, `bilmediğindendir` |
| `TIER_1` | `verb_mis_poss_case` | verb | 7 | 74 | 15 | 100.0% | 100.0% | 15 | +7.814 | 93.3% | `gelmişini`, `gelmişine`, `eskimişine`, `genişletilmişine`, `inmişini` |
| `TIER_1` | `verb_amayis` | verb | 12 | 124 | 19 | 100.0% | 100.0% | 19 | +8.947 | 100.0% | `olamayışı`, `olamayışımız`, `çıkamayışı`, `edilemeyişi`, `olamayışının` |
| `TIER_1` | `verb_maz_poss` | verb | 1 | 815 | 4 | 100.0% | 100.0% | 4 | +9.144 | 100.0% | `vazgeçilmezim`, `vazgeçilmezimiz`, `vazgeçilmezlerimiz`, `vazgeçilmezlerim` |
| `TIER_1` | `verb_acak_poss_ki` | verb | 3 | 0 | 4 | 100.0% | 100.0% | 4 | +8.263 | 100.0% | `yapacaklarımdaki`, `yapacaklarımızdaki`, `edeceklerimdeki`, `göreceklerimizdeki` |
| `TIER_1` | `noun_daki_ext` | noun | 2 | 0 | 6 | 100.0% | 100.0% | 6 | +6.923 | 100.0% | `evdekindendir`, `evdekilerdendir`, `evdekimiz`, `evdekilerimiz`, `evdekilerimizi` |
| `REJECTED` | `noun_kinship_gil` | noun | 5 | 24 | 7 | 0.0% | 0.0% | 7 | +8.539 | 85.7% | `efemgil`, `annemgil`, `dayımgil`, `annemgiller`, `annemgile` |
| `REJECTED` | `ctrl_arakten` *(ctrl)* | verb | 13 | 1,433 | 13 | 0.0% | 0.0% | 13 | +3.107 | 92.3% | `olaraktan`, `düşünerekten`, `ederekten`, `alaraktan`, `yaparaktan` |
| `REJECTED` | `ctrl_maga` *(ctrl)* | verb | 113 | 4,878 | 20 | 0.0% | 0.0% | 20 | +11.053 | 100.0% | `etmeğe`, `yapmağa`, `vermeğe`, `olmağa`, `almağa` |
| `REJECTED` | `ctrl_ilabilinir` *(ctrl)* | verb | 30 | 1,447 | 20 | 0.0% | 0.0% | 20 | +6.842 | 100.0% | `kullanılabilinir`, `yapılabilinir`, `edilebilinir`, `alınabilinir`, `ulaşılabilinir` |

### Key Control Validation Finding (Why Dual Gating Is Essential)
- `Bilge-9B-base` alone scored **all three negative controls and `noun_kinship_gil` strongly positive** against harmony-violating foils (e.g., `etmeğe` vs `*etmeğa`: median Δ `+11.053`, `100%` positive; `kullanılabilinir`: `+6.842`, `100%`). It measures *phonotactic naturalness and vowel harmony*, **not** TDK normative correctness.
- `Qwen4-35B-A3B-FP8` cleanly separated all controls and `noun_kinship_gil` at **`Q_tdk = 0.0%, Q_safe = 0.0%`**, while scoring 7 of 8 approved families at `100.0%` and `verb_an_instr_ki` at `93.3%` (`28/30 valid_tdk_morphology`; 1 `valid_nonstandard_or_archaic` on `yapanız` and 1 `typo_or_clitic_split`). Note on `yapanız`: Qwen4's rationale actually misclassified `-ız` as possessive rather than the valid (if rare) 1pl predicate copula.
- Note on `verb_mis_poss_case`: `14/15` Bilge pairs were positive (`93.3%`), with one negative outlier (`genişletilmişine`: Δ `-1.4795`), while Qwen4 scored `15/15` valid TDK morphology.

---

## 3. Track B Open-Discovery Audit (`176` Clusters Total)

Distribution in `raw_data/step16_findings.json`: **`16 TIER_1`**, **`68 TIER_2`**, **`92 REJECTED`**.

### 3.1 Genuine TDK Rule Candidates Found in Track B (`TIER_2`, not in top-80 Bilge slice)

| Cluster | Stem | Stems | FW2 | `Q_tdk%` / `Q_safe%` | Bilge | Examples | Recommendation |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `tb_v_iyorsunuzdur` | verb | 6 | 1,940 | 100.0% / 100.0% | unscored (`n=0`) | `biliyorsunuzdur`, `edebiliyorsunuzdur`, `seviyorsunuzdur`, `geçiriyorsunuzdur`, `hissediyorsunuzdur` | **Strongly recommended for Phase 16B** — 2-line fix in `p_pres` + potential `iyorsunuz`. |
| `tb_v_icilerinin` | verb | 4 | 170 | 100.0% / 100.0% | unscored (`n=0`) | `değerlendiricilerinin`, `işleticilerinin`, `kirleticilerinin`, `azmettiricilerinin` | **Optional Phase 16B** — check `-IcI` plural-possessive genitive chain (`ici_forms` at lines `3760-3775`). |
| `tb_v_mışlığım` | verb | 4 | 160 | 100.0% / 100.0% | unscored (`n=0`) | `yapmışlığım`, `çalışmışlığım`, `kullanmışlığım`, `bakmışlığım` | **Optional Phase 16B** — productive `-mIşlIk` verbal noun paradigm (keep tightly scoped or evaluate overgeneration first). |

### 3.2 High-Signal Lexical / Orthographic Findings (Do **NOT** Add as Blind `.aff` Rules)

| Cluster(s) | Stem | Stems | FW2 | `Q_tdk%` | Bilge med Δ | Examples | Diagnosis |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `tb_n_lama`, `tb_n_leme` | noun | 55 / 45 | 6,218 / 3,088 (`9,306` total) | 100.0% | +10.812 / +9.053 | `oltalama`, `bloglama`, `borulama`, `dozajlama`, `önbellekleme`, `kolileme`, `kürleme`, `profilleme`, `paletleme` | Productive denominal / loanword verbal nouns — candidate for **curated lexical audit**, NOT blind `.aff` rules (high overgeneration risk on arbitrary nouns). |
| `tb_n_lerarası` | noun | 11 | 2,256 | 100.0% | +5.962 | `hükümetlerarası`, `liselerarası`, `heyetlerarası`, `bölgelerarası`, `kulüplerarası` | **TDK orthography conflict:** written separately in TDK (`hükümetler arası`, `liseler arası`). Reject as rule. |
| `tb_n_dışı` | noun | 10 | 1,846 | 100.0% | +10.086 | `sınırdışı`, `safdışı`, `tarımdışı`, `insanlıkdışı`, `konudışı` | **TDK orthography conflict:** written separately in TDK (`sınır dışı`, `saf dışı`, `insanlık dışı`). Reject as rule. |
| `tb_n_kar`, `tb_n_karlık` | noun | 21 / 8 | 23,004 / 7,497 (`30,501` total) | 0.0% | +10.284 / +5.418 | `muhafazakar`, `fedakar`, `sanatkar`, `fedakarlık`, `muhafazakarlık` | Unhatted web/DD variants of TDK `-kâr` / `-kârlık`. Correctly flagged `valid_lexical_not_rule` by Qwen4. |
| `tb_n_ler`, `tb_n_ları`, `tb_n_lar`, `tb_n_lerin`, `tb_n_ini`, `tb_n_ını`, `tb_n_dir`, `tb_n_lik`, `tb_n_enin`, `tb_n_lerine`, `tb_n_yenin` | noun | 7–31 | 399–5,824 | 87.5%–100.0% | +3.024–+16.611 | `steroidler`, `hemoroidler`, `standlar`, `metodlar`, `beraatını`, `standartını`, `şahidlik`, `hakimlik`, `emrenin`, `eminenin`, `üzerilerine`, `milliyenin` | **Lexical / voicing / proper-noun / circumflex issues** (`std` vs `standard`, `hakim` vs `hâkim`, proper names `Emre`/`Emine`, colloquial `üzerilerine`), NOT missing `.aff` rules. |

### 3.3 Explicit Qwen4 False Positives in Track B (Filter Out — Never Implement)

| Cluster | Tier | Stems | FW2 | `Q_tdk%` / `Q_safe%` | Examples | Why It Is a False Positive |
| --- | --- | ---: | ---: | ---: | --- | --- |
| `tb_v_mas` | `TIER_1` | 61 | 5,019 | 100.0% / 100.0% | `uygulamas`, `uygulanmas`, `bulunmas`, `korunmas`, `kurulmas` | **Truncated tokens** missing trailing `ı` (`uygulaması`, `bulunması`). Likely artifacts from encoding/tokenization clipping in web text. |
| `tb_v_amaya` | `TIER_1` | 10 | 666 | 100.0% / 100.0% | `yapamaya`, `kullanamaya`, `çalışamaya`, `anlatamaya`, `yazamaya` | **Typos** missing a syllable `m` for `-amamaya` (or stray `a` for `-maya`). |
| `tb_n_lad` | `TIER_2` | 12 | 1,220 | 100.0% / 0.0% | `vurgulad`, `tamamlad`, `uygulad`, `imzalad`, `yakalad` | **Truncated tokens** missing trailing `ı` (`vurguladı`). Qwen4 correctly set `Q_safe=0%` and Bilge Δ was `-0.628`. |
| `tb_v_may` | `TIER_2` | 7 | 498 | 100.0% / 100.0% | `uygulamay`, `kullanmay`, `unutmay`, `oynamay`, `bulunmay` | **Truncated tokens** missing trailing `ı`/`a`. |
| `tb_v_duklar` | `TIER_2` | 5 | 424 | 100.0% / 100.0% | `bulunduklar`, `duyduklar`, `sunduklar`, `bulduklar`, `koyduklar` | **Truncated tokens** missing trailing `ı` (`bulundukları`). |
| `tb_v_ığı` | `TIER_2` | 4 | 78 | 100.0% / 100.0% | `başlatığı`, `azaltığı`, `çıkartığı`, `bayılığı` | **Typos** (single `t` instead of `tt`: `başlattığı`, `azalttığı`, `çıkarttığı`). |

---

## 4. Concrete Phase 16B Implementation Plan (`build/generate_grammar_rules.py`)

All targets below were read directly in `build/generate_grammar_rules.py` (5,076 lines). Checked `tests/test_overgeneration.py` (lines 1–279): **no existing test blocks any of the 8 Track A Tier 1 families or `-iyorsunuzdur` / `-icilerinin` / `-mışlığım`**.

| # | Family | Exact Location in `build/generate_grammar_rules.py` | Root Cause & Exact Proposed Change | Est. `.aff` Rule Delta | Overgeneration Guard / Negative Canaries |
| --- | --- | --- | --- | --- | --- |
| 1 | `verb_kenki` | `cA/cE/cU/cI` (`2984, 2998, 3017, 3036`), `uA/uE/uO/uU` (`3095, 3109, 3126, 3143`), `vA/vE` (`3157, 3171`), `-yorken` (`3338-3368`), `-rken` (`3639-3677`), neg `-mıyorken`/`-mazken` (`4092, 4098, 4167`), inab (`4277, 4318`), pot (`4445, 4469`), alt (`4797, 4823`) | Currently emits bare `ken`/`yken`/`rken`/`yorken`/`larken`/`lerken` only. Add compact relative `-ki` helper `KEN_KI = ["ki", "kiler", "kini", "kine", "kinde", "kinden", "kinin", "kiyle"]` (front invariant) on converbial `-ken` rules (`yaparkenki`, `çalışırkenki`, `olmuşkenki`, `yapacakkenki`, `geliyorkenki`). | ~+250–350 lines (smaller if only `ki`/`kiler`/`kini`/`kine`/`kinde`/`kinden`/`kinin`/`kiyle` on primary blocks) | Reject `*yaparkenkı`, `*yaparkenlar`, `*yaparkenkiya`, `*yaparkende` |
| 2 | `verb_an_instr_ki` | `part_endings` (`3686-3710`) | Line `3690` has `f"yl{v_low}"` (invalid for consonant-final `-an/-en`) and lacks bare `f"l{v_low}"` (`bitenle`, `yapanla`, `ölenle`, `edilenle`). Add `l{v_low}`, `d{v_low}ki`, `d{v_low}kiler`, `d{v_low}nd{unrounded_high}r`, `l{v_low}rd{v_low}ki`, `l{v_low}r{unrounded_high}nd{v_low}ki`. *(Leave existing `yl{v_low}` cleanup as a separate verified item or fix carefully after golden-verb check.)* | ~+35–50 lines per verb class | Reject `*bitenla`, `*yapanle`, `*yapanınla`, `*bitendaki`; verify `yapanız` policy decision before adding `unrounded_high + "z"` |
| 3 | `verb_dik_dandir_ki` | `rules_pA/pE/pO/pU` (`3176-3227`), `rules_qA/qE/qO/qU` (`3230-3279`) | `pA/pE/pO/pU` have `ndan`/`nden` but lack `ndandır`/`ndendir` (`olduğundandır`, `geldiğindendir`, `yapmadığındandır`) and `ndakindendir`/`ndakilerdendir`. `qA/qE/qO/qU` have `dan`/`den` but lack `dandır`/`dendir` (`olduğumdandır`) and `dakindendir`/`dakilerdendir`. Add them symmetrically to all 8 blocks (note `pO` covers `-duğu`, `qO` covers `-duğum`). | ~+24 lines total | Reject `*olduğundandir`, `*geldiğindendır`, `*olduğumdanlar` |
| 4 | `verb_mis_poss_case` | `_participle_substantive_rules` (`3073-3081`, condition `"ş"`) | Currently adds only bare singular cases (`-a/-ı/-ın/-ta/-tan/-la/-taki...`) on `-mış/-miş/-muş/-müş`. Add 3sg possessive chains (`{s}n{v_low}`, `{s}n{s}`, `{s}nd{v_low}`, `{s}nd{v_low}n`, `{s}n{s}n`, `{s}yl{v_low}`, `{s}d{s}r`, where `s = sing_v_high`) and plural-possessive cases (`{pl}{pl_high}n{v_low}`, `{pl}{pl_high}n{pl_high}`, `{pl}{pl_high}nd{v_low}`, `{pl}{pl_high}nd{v_low}n`, `{pl}{pl_high}n{pl_high}n`). Covers `gelmişini`, `gelmişine`, `eskimişine`, `genişletilmişine`, `inmişini`. | ~+48 lines total (12 × 4 flags `uA/uE/uO/uU`) | Reject `*gelmişını`, `*olmuşine`, `*görmüşını`, `*gelmişinı` |
| 5 | `verb_amayis` | Inability block (`4368-4390`), reusing helper `add_is_verbal_noun` (`3789-3820`) | Negative block line `4218` calls `add_is_verbal_noun(strip, f"{neg_suf}y{unrounded_high}ş", strip, unrounded_high)`, but the inability block (`-ama/-eme`) never calls it. Add **1 line**: `add_is_verbal_noun(inab_strip, f"{inab_p}{v_low}y{unrounded_high}ş", inab_cond, unrounded_high)`. | ~+150 lines across verb classes (1 code line) | Reject `*olamayışa` mismatch `*olamayışıne`, `*edilemayış`, `*çıkamayışla` wrong harmony |
| 6 | `verb_maz_poss` | Passive `-mAz/-mEz` substantives (`4700-4710`) | Already covers 3sg (`vazgeçilmezi`, `vazgeçilmezleri`, `vazgeçilmezlerindendir`). Add 1sg/2sg/1pl/2pl possessives (`{u}m`, `{u}n`, `{u}m{u}z`, `{u}n{u}z`, `l{v_low}r{u}m`, `l{v_low}r{u}n`, `l{v_low}r{u}m{u}z`, `l{v_low}r{u}n{u}z` + optional core cases) **strictly on passive `-IlmAz/-InmAz`**, NOT on all active `-maz` verbs. | ~+60–100 lines across passive blocks | Reject active non-substantive `*yapmazım` / `*gelmezimiz` and harmony errors `*vazgeçilmezım` |
| 7 | `verb_acak_poss_ki` | `add_pl_part_poss` (`3779-3787`) | Currently emits `["", i, a, da, dan, in, la]` — lacks `d{v_low}ki` (and core inflections). Extending `add_pl_part_poss` with `d{v_low}ki`, `d{v_low}kiler`, `d{v_low}kini`, `d{v_low}kine`, `d{v_low}kinde`, `d{v_low}kinden`, `d{v_low}kinin`, `d{v_low}kiyle` fixes `-acaklarımdaki/-eceklerimdeki`, `-dıklarımdaki/-diklerimdeki`, `-madıklarımdaki`, and `-mayacaklarımdaki` together. | ~+120–160 lines across verb classes | Reject `*yapacaklarımdakı`, `*edeceklerimdaki`, `*yapacaklarımdanler` |
| 8 | `noun_daki_ext` | `sfx_ki` (`176-181`) **and** `gen_ki_flag` (`1052-1064`) *(note duplicated `ki_inflections` list!)* | Add `'ndendir'`, `'lerdendir'`, `'miz'`, `'mizin'`, `'mize'`, `'mizde'`, `'mizden'`, `'mizi'`, `'mizle'`, `'lerimiz'`, `'lerimizi'`, `'lerimize'`, `'lerimizde'`, `'lerimizden'`, `'lerimizin'`, `'lerimizle'` (all front unrounded, since `-ki` is invariant except `dünkü/bugünkü`). | ~+250–350 lines (applied to both `sfx_ki` callers & `KI`) | Reject `*evdekindendır`, `*evdekimız`, `*evdekilerdendır`, `*evdene` (already guarded) |
| **B1** *(Bonus Track B)* | **`-iyorsunuzdur`** | `p_pres` (`3333`) + potential present cont (`4467`) | `p_pres = ["", "um", "sun", "uz", "sunuz", "lar", "lardır"]` lacks `"sunuzdur"`; line `4467` lacks `f"{pot_p}iyorsunuzdur"`. **2-line edit** covers regular, negative, inability, passive, and potential (`biliyorsunuzdur`, `edebiliyorsunuzdur`, `seviyorsunuzdur`, `geçiriyorsunuzdur`, `hissediyorsunuzdur`). | ~+25 lines total | Reject `*biliyorsunuzdır`, `*edebiliyorsunuzdür` |
| **B2** *(Optional Track B)* | `-icilerinin` | `ici_forms` (`3760-3775`) | Line `3769` stops at `{ici_base}s{ici_high}n{ici_high}n` (singular 3sg poss+gen); add plural possessive `{ici_base}l{ici_low}r{ici_unrounded}`, `...n{ici_unrounded}`, `...n{ici_low}`, `...nd{ici_low}`, `...nd{ici_low}n`, `...n{ici_unrounded}n` (`değerlendiricilerinin`, `işleticilerinin`). | ~+50 lines | Reject `*işleticilerının`, `*değerlendiricilerın` |
| **B3** *(Optional Track B)* | `-mışlığım` | Evidential participle block | Defer or verify with Bilge-9B-base first; lower FW2 (`160`) and higher `.aff` expansion cost than B1/B2. | TBD | Needs dedicated overgeneration review |

### Estimated Total `.aff` Footprint Impact
- Items 1–8 + B1: estimated **`+0.08–0.14 MB` `.aff`**, **`0` `.dic` entry growth**, all guarded by front/back/rounding harmony and strict stem attachment.
- Phase 16B should also run the full `validate_build.py` suite (including `tests/test_overgeneration.py` and `tests/golden_verbs_baseline.json`) and add targeted positive + negative assertions for every implemented family.

---

## 5. Open Decision Before Phase 16B

Please confirm how you would like to proceed to **Phase 16B**:
1. Implement **all 8 Tier 1 Track A families + Bonus B1 (`-iyorsunuzdur`)** (recommended — highest precision-to-size ratio).
2. Also include **B2 (`-icilerinin`)** and/or **B3 (`-mışlığım`)**.
3. Whether to run a small **separate lexical audit** later for productive `-lama/-leme` verbal nouns (`9,306` FW2 combined, e.g. `oltalama`, `bloglama`, `önbellekleme`, `profilleme`).
