# Turkspell Değişiklik Günlüğü (Changelog)

Tüm önemli değişiklikler bu dosyada belgelenmektedir. Proje [Semantic Versioning](https://semver.org/) prensiplerini takip eder.

## [Unreleased]

### 🧠 FineWeb-2 / AI Destekli Denetim ve Sertleştirme (Adım 16–26 Özeti)
- **Adım 16** ([rapor](reports/step16_suffix_chain_audit_report.md)): Doğrulanan 9 ek zinciri/ortaç ailesi eklendi (*-kenki*, *-anla/-enle*, *-dığındandır*, *-mışını/-mışine*, *-amayış/-emeyiş*, edilgen *-mAz* iyelikleri, *-acaklarımdaki*, genişletilmiş *-daki/-deki* ve *-iyorsunuzdur*).
- **Adım 17** ([rapor](reports/step17_proper_abbrev_audit_report.md)): 504 dinamik olarak yinelenen kesme işaretli kısaltma temizlenerek çift kesme sızıntıları `0 / 2.016` düzeyine indirildi; noktalı küçük harfli kısaltmalarda `FORBIDDENWORD` ile `BKZ.`/`ÇEV.`/`ÖRN.`/`SF.`/`NO.` engellenirken hem küçük hem başlık biçimi korundu.
- **Adım 18** ([rapor](reports/step18_nosuggest_ranking_report.md)): `bilim_sanat_lexicon.json` içinden 21 OCR hatası temizlendi, 100 OCR/yabancı teknik kök `bad_stems.json` listesine eklendi ve `Bilge Δ ≥ 10` ile doğrulanan 175 OCR/arkaik öneri çalıcı `NoSuggest` ile bastırıldı.
- **Adım 19** ([rapor](reports/step19_circumflex_abbrev_audit_report.md)): `bl.`/`Bl.` düzeltildi, 32 etkili büyük harfli noktalı kısaltma `FORBIDDENWORD` ile engellendi; 81 ad çekimi eşyazımlısı korunarak 5 evrensel + 20 TDK-özgü şapkasız hatalı biçim yasaklandı; 8 öncelikli TDK şapka `REP` kuralı, 154 noktalı kısaltma ve 787 çok noktalı kısaltma `REP` kuralı eklendi.
- **Adım 20** ([rapor](reports/step20_ranking_and_proper_audit_report.md)): 10 gerçek özel addan sızan cins isim hâl bayrakları temizlendi (`Kolombiya`, `Peru`, `Şili`, `Paraguay`, `Uruguay`, `Venezuela`, `Karaçi`, `Urumçi`, `Misakımilli`, `Misakımillî`); `"Şi"` yapım ekleri temizlenerek `*Şilide` engellendi; 61 yüksek frekanslı (`uzunluk ≥ 5`) özel adın `NoSuggest` kilidi açılarak 66 küçük harfli eksik kesme, 72 genelleştirilmiş kök öneki ve 112 FineWeb-2 sözcük `REP` kuralı eklendi.
- **Adım 21** ([rapor](reports/step21_proper_nosuggest_audit_report.md)): `Qwen4` ile doğrulanan 2.914 Türkçe ve küresel özel adın (`cap_ge5 ≥ 500`, `uzunluk ≥ 4`) `NoSuggest` kilidi kaldırıldı (özel ad geliştirme setinde `+85,57 puan`, Yanlış Kesme Tuzakları testinde `+1,61 puan Top-1 / +3,23 puan Top-5`).
- **Adım 22** ([rapor](reports/step22_entities_modern_circumflex_audit_report.md)): `+234` denetlenmiş eksik özel ad, `143` yüksek frekanslı kısaltmanın `NoSuggest` kilidinin açılması (`BNB` `Bnb.` çakışmasını önlemek için kilitli tutuldu), TDK/DD'ye sıfır sızıntıyla Universal-özel `+375` bilimsel/tıbbi/modern terim ve 17 arkaik şapka `REP` kuralı (*İslâm → İslam*, *Resûl → Resul*, *Lâkin → Lakin*, *Yâni → Yani*, *Medenî → Medeni*, *İlâhî → İlahi*) eklendi.
- **Adım 23** ([rapor](reports/step23_proper_nouns_harmony_audit_report.md)): `pF*` joker nokta kuralı temizlenerek 14.537 TDK / 14.595 Universal ince ünlü özel ad korundu; `pB/pO/pU` `[eE]` sessiz `-e` düzeltmesi, `COPULAS_PROP` ünsüz benzeşmesi/ünlü düşmesi korumaları ve `BRAND_FLAG_MAP` `L1`/`L2` temizliği yapıldı; 67 Bilge-doğrulamalı ince sessiz `-e` tam kök kuralı, 59 türememiş ilçe/yer adı, 77 TDK-dışı küçük harfli özel ad sızıntısı ve `+31` yeni / `3` revize ünlü uyumu istisnası (toplam 312) uygulandı.
- **Adım 24** ([rapor](reports/step24_top1_nosuggest_colloquial_report.md)): FineWeb-2 `TRY` `c↔ç` değişimi, 6 eski `REP` hatasının düzeltilmesi (`^oyüzden$ → o_yüzden`, `^nolurr$ → ne_olur`, `^almıcam$ → almayacağım`, `^ariyom$ → arıyorum`, `^görüyon$ → görüyorsun`, `^bakıyon$ → bakıyorsun`), 3 gölgelenmiş kuralın öne alınması (`^bıcak$`, `^denicem$`, `^aksıyon$`), 25 konuşma dili ek `REP` kuralı ve `^birgün$ → bir_gün` dâhil 13 doğrulanmış konuşma dili/ayrı birleşik `REP` kuralı eklendi (`colloquial_spoken`: `%81,08 → %91,89`, `v3` Flagship TDK: `%82,50 Top-1 / %95,60 Top-5`, `0,882 MRR`). Toplu gerçek-TDK `NoSuggest` stratejisi `v3` Top-5 koruması için bilinçli olarak elendi.
- **Adım 25** ([rapor](reports/step25_comprehensive_4track_audit_report.md)): 7.848 `extra_rep_rules.json` kuralının tam `Qwen4` + `Bilge-9B-base` denetimi sonucunda 27 hatalı/geçersiz kural düzeltildi (`^temelkuran$`, `^emeklı$`, `^şemşipaşa$`, `^tiktokta$/^tiktoktan$`, `^insuflasyon$`, `^düşünüyom$`, `^gidiyon$`, `^oyuzden$`, `^ayçicek$ → ayçiçeği`, `^istesende$`, `^hükumetimiz$ → hükûmetimiz`, `^gökcek$/^gocek$ → Göcek`, TDK ayrı birleşikler vb.), 11 bozuk/yinelenen kural kaldırıldı, 6 yüksek etkili kural öne alındı (`^türkiyenin$`, `^türk$`, `^türkçe$`, `^iphone$`, `^kavrami$`, `^beenim$`) ve 10 noktalı kısaltma `REP` kuralı eklendi; çıplak `Ltd`/`Korg` sızıntıları temizlenip `Şemsi` eklendi, `Göcek` `NoSuggest` kilidi açıldı ve Universal-özel `premium`/`admin` eklendi (`Kısaltmalar Birleşik`: `%91,74 F1 / %80,93 Top-1` [+1,27 puan], `Noktalı Kısaltmalar`: `+2,63 puan Top-1`, `Yanlış Kesme Tuzakları`: `%96,77 Top-5` [+1,61 puan], `Gold V4 TDK`: `%88,30 Top-1`, `trwiki`: `%83,38 F1`).
- **Adım 26**: `tools/build.py` içindeki TDK temizleme koruması `head not in custom_names_orig` olarak düzeltildi ve özel ad `LI`/`LK`/`SZ` yapım eki farkı `universal` ile `tdk` arasında **675 → 1**'e indirildi (`Amsterdamlı`, `Beyrutlu`, `Bangkoklu`, `Afganistanlı`, `Andorralı`, `Bişkekli`, `Aşkabatlı`, `Almanyalı` vb. TDK'de geri kazanıldı); çıplak noktasız kısaltma sızıntıları `dk`, `sn`, `kr`, `krş`, `Or` `custom_abbreviations.json` (`10.325 → 10.320`) listesinden çıkarılıp `UNDOTTED_ABBREV_PURGE` listesine eklendi (IUPAC elementleri, SI birimleri ve gerçek Türkçe sözcükler/fiiller korundu) ve 5 noktalı `REP` kuralı (`^dk$`, `^sn$`, `^kr$`, `^krş$`, `^Or$`) eklendi; `tools/apply_step26.py` ile `extra_rep_rules.json` (`7.852 → 7.857`) üzerinde 14 hatalı/bozuk tam `REP` kuralı yerinde düzeltildi (`^gorusmek$`, `^geliyon$`, `^bayılıyom$`, `^olsalarda$`, `^biliyon$`, `^herşeyimi$`, `^istiyon$`, `^aşagıda$`, `^diyoz$`, `^bahcede$`, `^bitenekadar$`, `^ınsanların$`, `^ınsallah$`, `^bulûğ$`), 12 gölgelenmiş kural `REP ıcak$ acak` önüne alındı ve çakışmasız 6 özel adın `NoSuggest` kilidi açıldı (`custom_abbreviations.json` içinde `TÜVTÜRK`; `custom_names.json` içinde `Abdüsselam`, `Acıbadem`, `Citroen`, `Wagner`, `Çerkesya`). Doğrulama `0 hata / 0 uyarı`, 3 profilde `116/116` pytest (`90/90` morfoloji+öneri, `1.000 MRR | 25/25 Top-1`) ve 5 çekirdek benchmark paketinde (`v3`, `mukayese`, `proper_nouns`, `abbreviations`, `circumflex`) sıfır F1/Precision/Recall regresyonu ile tamamlandı.

### 🛠️ Morfoloji, TDK Kısaltma Kuralları ve Kalite İyileştirmeleri
- **TDK Noktalı ve Üs İşaretli Kısaltma Desteği (`build/generate_grammar_rules.py`, `build/build_common.py`, `tools/build.py`, `lexicons/build_wordlists.json`)**:
  - Sonunda nokta bulunan kısaltmalarla (`vb.leri`, `Alm.dan`, `İng.yi`, `a.g.e.de`, `Dr.a`, `Prof.e`, `yy.da`, `T.C.nde`) üs işaretli kısaltmalara/sayılara (`cm³e`, `m²ye`, `6⁴ten`, `10⁶ya`) gelen eklerin kesme işareti olmadan okunuşa uygun bitişik yazılması sağlandı; kesmeli hatalı biçimler (`vb.'leri`, `Alm.'dan`, `cm³'e`, `m²'ye`, `6⁴'ten`) reddedilip `REP` kurallarıyla Top-1 öneriye bağlandı.
  - `WORDCHARS` başlığına üs rakamları (`⁰¹²³⁴⁵⁶⁷⁸⁹`) eklendi; noktalı kısaltmalara sızan cins isim/yapım eki ve özel ad kesme bayrakları temizlendi.
- **Morfolojik Aşırı Üretim ve Saat Düzeltmeleri (`build/generate_grammar_rules.py`, `build/build_common.py`)**:
  - Yuvarlak geniş zaman fiil köklerindeki uyumsuz 2. tekil/çoğul biçimler (`*olursın`, `*görürsin`, `*bulursınız`, `*ölürsiniz`) kaldırıldı.
  - Yumuşayan adlarda 1. tekil/çoğul ek eylem (`VC`/`vc`) kurallarına yuvarlaklık uyumu koşulları eklendi (`*devletüm`, `*pilotım`, `*stokım`, `*çöpim` engellendi).
  - 24 saatlik saat gösteriminde geçersiz `24.01`–`24.59` kökleri kaldırıldı (`24.00` korundu).
  - `tools/build.py` içindeki `seen_heads` demet uyumsuzluğu giderilerek `mat`, `zıt`, `kal`, `ark`, `tutamak` köklerine sızan fazladan bayraklar temizlendi.
- **Tekrarlanabilir Derleme, CI ve Kod Temizliği**:
  - Ortak Türkçe harf dönüştürme (`tr_lower`/`tr_upper`/`tr_title`), `find_hunspell()`, sayı/üs üretimi ve `noun_chain` yardımcıları `build/build_common.py` modülünde birleştirilerek `build/` ↔ `tools/build.py` döngüsel bağımlılığı kaldırıldı.
  - Temiz klonlarda `--compile-base` derlemesinin eksiksiz çalışması için `raw_data/tdk_dizin_2026.json` ve `raw_data/custom_entries.json` sürüm kontrolüne alındı ve eksik girdi sessizce atlanmak yerine hata fırlatacak şekilde sertleştirildi.
  - CI iş akışı (`.github/workflows/test.yml`) `--compile-base` tekrarlanabilirliğini ve `TDK`/`DD` profilleri için tam morfoloji + fiil regresyon testlerini doğrulayacak şekilde genişletildi (`tests/test_morphology.py` içindeki `görmemezlik` TDK profili koruması eklendi).
  - `README.md` içindeki 44 yerel `file:///` bağlantısı göreli depo yollarıyla değiştirildi, metrikler güncellendi, `tools/profile_affix_rules.py` UTF-8 BOM'u ve araçlardaki sabit yerel makine yolları temizlendi.

## [0.7.26] - [0.7.40] - 2026-10-24 / 2026-11-26

### ✨ Öne Çıkan Değişiklikler (Git Geçmişi Özeti)
- **FineWeb-2 Derlem Madenciliği ve Öneri (`REP`) Genişletmeleri**: Büyük Türkçe derlemlerden doğrulanmış yüzlerce ortografik yazım yanlışı, ayrı/bitişik bileşik ve bağlaç (`de`/`da`, `ki`, `mı`) düzeltme kuralı eklendi.
- **Derleme Boru Hattı ve Bayrak Hijyeni**: Satır içi kelime listeleri ve istisnalar `lexicons/build_wordlists.json` dosyasına taşındı; cins isim bayrak şişkinliği ve ara derleme uyarıları giderildi; `--compile-base` ve artımlı derlemeler %100 bayt-özdeş (idempotent) hâle getirildi.
- **Özel Ad Kesme Sözleşmesi**: Özel adlardan kesmesiz cins isim hal/iyelik bayrakları ayrıştırıldı; sürüm otomasyonu ve çoklu profil CI doğrulamaları eklendi.

## [0.7.25] - 2026-10-23

### 🧹 Sözlük Hijyeni, Morfolojik Kural Sertleştirmesi & Kalite Kapıları
- **Bilim ve Sanat Terimleri Sözlüğü Arıtması (`lexicons/bilim_sanat_lexicon.json`)**:
  - `tools/extract_bilim_sanat_terms.py` çıkarım hattındaki Python `re.IGNORECASE` Türkçe `i`/`ı` eşleşme hatası ve tekilleştirme öncesi erken süzgeç hatası giderildi.
  - Kaynak veritabanına karışmış Anadolu ağızları (*Derleme Sözlüğü*: `ağrısık`, `babcük`, `cibillik`, `gıllik` vb.) ve Türk lehçeleri/Rusça alıntılar (*Lehçeler Sözlüğü*: `abajurcu`, `astronotluk` vb.) ile standart kelimelerin bozuk yazımları (`antreman`, `gardrop`, `ataç`, `mütevazi`) tamamen temizlendi; doğrulanmış **4.955** saf bilim, tıp, kimya, biyoloji, felsefe ve sanat terimi korundu.
- **`.aff` Ünlü Uyumu ve Morfoloji Düzeltmeleri (`tr.aff`, `tools/build.py`)**:
  - Olumsuz isim-fiil eklerinden (`-ma`/`-me`) sonra yuvarlak ünlü türeten 144 bozuk kural (`*görmesü`, `*ölmesü`, `*okumasu`, `*bulmamuz`, `*düşünmemüz` vb.) kaldırıldı.
  - Ek yazım ve ünlü uyumu hataları düzeltildi (`laryla` ➔ `larıyla`, `leryle` ➔ `leriyle`, `kilar` ➔ `kiler`) ve geçersiz `X` koşullu kurallar budandı.
  - Kendi kendini değiştiren etkisiz `REP lardan lardan` kuralı ve kullanılmayan ölü `VL` (`≛`) bayrak bloğu temizlendi.
- **`.dic` Yetim Bayrak ve Yanlış Türetim Temizliği (`tr.dic`, `lexicons/custom_names.json`)**:
  - `tr.dic` içinde karşılığı olmayan 15 yetim bayrak (`K`, `L`, `∞` ve 12 adet `≰..≼` `u1..uY` bayrağı) temizlendi.
  - `co`/`Co` kısaltma köklerinden küçültme eki bayrağı (`∍` / `CK`) kaldırılarak `*cocuklara`, `*Cocukken` gibi şapkasız/çengelsiz yazım yanlışlarının kabul edilmesi engellendi.
  - `lexicons/custom_names.json` içindeki mükerrer kayıtlar ve şapkasız `Elazığlı`/`Elazığlılık` varyantları temizlendi; `Misakımilli`/`Misakımillî` özel adına `KEEPCASE` (`∥`) bayrağı eklendi.
- **Doğrulama ve Test Altyapısı (`build/validate_build.py`, `tests/test_golden_verbs.py`)**:
  - `build/validate_build.py` aracına `.dic`/`.aff` çapraz bayrak denetimi (yetim bayraklar, kullanılmayan `SFX`/`PFX` blokları ve etkisiz `REP` kuralları) eklendi; tüm profiller **0 hata ve 0 uyarı** ile doğrulandı.
  - `tools/generate_golden_verbs.py` ve `tests/golden_verbs_baseline.json` güncellenerek 66/66 pytest birim testi ve 240 alt test %100 başarıyla geçti.

## [0.7.0] - 2026-10-07

### 🚀 Öne Çıkan Başarılar & Metrikler (Milestones)
- **Öneri Motorunda Büyük Sıçrama**: Flagship Benchmark V2 testlerinde Top-1 öneri doğruluğu **%79.40'tan %87.20'ye**, MRR (Mean Reciprocal Rank) skoru **0.843'ten 0.904'e** yükseldi (0.90 psikolojik eşiği aşıldı).
- **TDK Doğruluğu**: Turkspell (TDK) profilinde Top-1 doğruluğu **%73.30'dan %80.90'a**, MRR **0.780'den 0.840'a** ulaştı.
- **Sıfır Yanlış Alarm**: %99.99 - %100.00 Precision ile temiz ve doğru yazılmış Türkçe metinlerde meşru kelimeleri hata saymama standardı korundu.
- **Tam Test Başarısı**: 47/47 pytest birim testi ve 25/25 öneri bataryası (%100 Top-1, 1.000 MRR) ile sıfır regresyon sağlandı.

### ✨ Yeni Özellikler & İyileştirmeler (Added & Improved)
1. **TDK 2026 Resmî Morfoloji Entegrasyonu (`tdk_dizin_2026.json`)**:
   - TDK'nin resmî 2026 dizinindeki `e` (çekim eki) alanları otomatik analiz edilerek derleyiciye entegre edildi:
     - **9.765 kelimede** resmî ünsüz yumuşaması (`Voicing`: `p, ç, t, k` ➔ `b, c, d, ğ`).
     - **360 kelimede** ince 'l' ve alıntı sözcük ters ünlü uyumu (`InverseHarmony`: *alkol*, *saat*, *petrol*, *kontrol*, *terminal*, *festival*, *kristal* vb.).
     - **256 kelimede** orta hece ünlü düşmesi (`LastVowelDrop`: *akıl*, *şehir*, *fikir*, *resim*, *cisim*, *metcezir* vb.).
     - **239 fiilde** geniş zaman aorist eki (`Aorist_A`: `-ar`/`-er`).
     - **56 kelimede** ünsüz ikizleşmesi (`Doubling`: *ad ➔ addi*, *af ➔ affı*, *hat ➔ hattı*, *tıp ➔ tıbbı*, *hak ➔ hakkı*).
2. **Kapsamlı Birleşik ve Ayrı Yazım Kural Seti**:
   - Ses olayı olmayan yardımcı fiillerin hem mastar hem çekimli formları (`farketti`, `terketti`, `ayırdetmek`, `arzetmek`, `haketmek`, `yokoldu`, `varoldu` vb.) öneri motoruna eklendi.
   - Sıkça bitişik yazılan ikilemeler (`yanyana`, `başbaşa`, `gözgöze`, `dizdize`, `omuzomuza`, `içiçe`, `üstüste`, `altalta`, `adımadım`, `arkaarkaya` vb.) ayrıştırılarak Top-1 öneriye bağlandı.
   - Zaman, miktar ve nezaket öbekleri (`haftasonu`, `haftaiçi`, `herşey`, `birşey`, `pekçok`, `sağol`, `hoşçakal`, `hoşgeldin`, `tabiki`, `iyiki` vb.) için kural seti genişletildi.
3. **Klavye Komşuluk Matrisi (`KEY`) ve `MAP` Optimizasyonu**:
   - Türkçe Q ve Türkçe F klavyelerinin komşuluk grupları yatay/dikey/çapraz eksiksiz matris haline getirildi.
   - `MAP` tablosundaki 14 eşdeğerlik grubu klavye matrisine senkronize edildi.
4. **TDK Terim ve İkileme Köklerinin Kurtarılması**:
   - TDK tamlamalarında geçen fakat bağımsız madde listelenmediği için hata sayılan **347 temiz TDK kökü** (*adezyon*, *amino*, *kamkat*, *allak*, *bullak*, *abur*, *cubur*, *afra*, *tafra*, *börtü*, *bıngıl*, *cayır*, *cızır*, *derli*, *dulavrat*, *eften*, *süklüm*, *tiril*, *ıvır*, *zıvır*, *paratiroit*, *onikiparmak*, *tatlısu*, *sendeci* vb.) sözlüğe kazandırıldı.
5. **Fiil ve İsim Morfolojisi Genişletmesi**:
   - Fiil çekim ağacı faktörize edilerek kurallı fiil çekimleri tamamlandı.
   - Ek eylem (copula) ve isim morfolojisi uyumlandırıldı.

### 🧹 Temizlik & Düzeltmeler (Fixed & Removed)
- `circumflex_typos` içindeki bozuk/uydurma 669 hatalı kural (`kasâp`, `insân`, `kültûr`, `ê`, `ô`) ayıklandı; doğrulanmış tekil TDK çiftleri korundu.
- Hunspell `REP` motorunda boşluk içeren önerilerin ilk kelimeden sonrasını budamasına neden olan sentaks hatası düzeltildi (`_` alt tire kuralı uygulandı).
- Eski ve atıl yedek dosyası `tdk_words_old.txt` kaldırıldı; tüm kaynaklar en güncel `tdk_dizin_2026.json` standardına bağlandı.
