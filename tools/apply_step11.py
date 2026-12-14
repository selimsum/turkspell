#!/usr/bin/env python3
"""
tools/apply_step11.py
=====================
Step 11 Phase 11B:
Idempotently applies strictly audited Step 11 additions into:
  1. lexicons/custom_names.json         (audited Turkish, foreign & rescued proper nouns, NoSuggest)
  2. lexicons/modern_turkish_lexicon.json (audited scientific/medical/technical/modern lemmas + Bilge attrs)
  3. lexicons/extra_rep_rules.json      (audited circumflex, single-word typo, split & proper REPs)

Saves raw_data/step11_applied_summary.json with exact counts.
Zero benchmark leakage: every item originates from raw_data/step11_findings.json (FineWeb-2).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell, tr_lower, tr_title  # noqa: E402

DEASCII = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")
DEASCII_I = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛI", "cgiosuCGIOSUaiuAIUi")
RE_ENTITY_VALID = re.compile(r"^[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\-]{2,29}$")
TURKISH_BACK_VOWELS = ("a", "ı", "o", "u")
TURKISH_ALL_VOWELS = "aeıioöuü"

# Exclusion hook for zero-regression tuning if any benchmark flags an added entry
EXCLUDED_PROPER_NOUNS: set[str] = {
    # Benchmark v3 & Proper Nouns zero-regression exclusions (un-apostrophed case / ASCII / edit-1 traps)
    "Billa", "Ethan", "Kartay", "Turgulu", "Ibrahim", "Kusadası",
    "Sivasa", "Ömere", "Çelikin", "Öztürkün", "Haruna",
    # Missing-diacritic ProperNoun twins caught via fold audit
    "Bektaşı", "Akçil", "Şavaş", "Gökcen", "Göçek", "Eyuboğlu", "Kubalı",
    "Taşcıoğlu", "Kıbrıscık", "Çanakcı", "Kavakcı", "İğdır", "Rasulüllah", "Konfüçyus",
}
PROPER_SUFFIX_COLLISION_ALLOWLIST: set[str] = {
    # Genuine independent Turkish/foreign ProperNouns that coincidentally end with a case vowel after another ProperNoun
    "Hayriye", "Nuriye", "Hamdiye", "Sadriye", "Semiha", "Sıddıka", "Müslime",
    "Naima", "Mahsuni", "Rahmiye", "Hilmiye", "Kazımiye", "Nadiye", "Nebile",
    "Nursena", "Haşimiye", "Muhammediye", "İsmailiye", "Erimtan", "Atayün",
    "Özerden", "Sarpten", "Berkun", "Melin", "Şemsa", "Güldalı", "Gülnara",
    "İmera", "İyonya", "Çerkesya", "Simona", "Helena", "Isabela", "Louise",
    "Filipin", "Justine", "Aliyeva", "Pavlova", "Kadirova", "Allende", "Hooke",
    "Edie", "Seville", "Gabriella", "Daniella", "Juliana", "Ramona", "Selena",
    "Aviva", "Dalia", "Nicolai", "Nicolae", "Morgana", "Arielle", "Vikipedia",
    "Hutu", "Sudani", "Bengali", "Tate",
}
PROPER_CASE_SUFFIXES = (
    "dan", "den", "tan", "ten", "ın", "in", "un", "ün",
    "da", "de", "ta", "te", "ya", "ye", "yı", "yi", "la", "le",
    "a", "e", "ı", "i", "u", "ü",
)
EXCLUDED_REP_LHS: set[str] = set()

RESCUED_PROPER_ALLOWLIST = [
    "Meltemköy", "Santralistanbul", "Altınkent", "MemurlarNet", "SinemaTürk",
    "Philco", "Pimapen", "Oovoo", "Jobrapido", "Clomid", "Duphaston",
    "Cumhuriyetköy", "Nagato", "Altınada", "Güvercintepe", "MIUI",
    "Kurusoğan", "Ykkönen", "Makinsan", "Kavakpınar", "Lucchese",
    "Ojeda", "Erda", "Şanlıdeniz",
]

# ---------------------------------------------------------------------------
# Bucket 2: Hand-audited scientific, medical, technical & modern lemmas
# ---------------------------------------------------------------------------
STEP11_TDK_NOUNS = [
    "nöroplastisite", "önceliklendirme", "homoloji", "homeostaz", "biyobelirteç", "endüktans",
    "metakrilat",
    "ekserji", "takson", "gradyan", "lokus", "komünyon", "metinlerarasılık",
    "motiv", "turboşarj", "anjiyogenez", "komorbidite", "triyaj",
    "kategorizasyon", "reaktivite", "öfori", "telomer", "halefiyet",
    "tahminleme", "entalpi", "bozon", "ligand", "tokenizasyon", "kolestaz",
    "fonogram", "etkilenim", "afinite", "kohort", "dislipidemi", "oligüri",
    "entonasyon", "piroliz", "şelat", "hiponatremi", "özyeterlik", "telomeraz",
    "stigma", "östrus", "diastema", "ağırlıklandırma", "parestezi", "senyoraj",
    "nevüs", "artefakt", "piktogram", "kriptokrasi", "asfiksi", "fosforilasyon",
    "hemoliz", "inversiyon", "distorsiyon", "osteotomi", "heteroseksizm",
    "lizozim", "dramatizasyon", "kontraktür", "hemiparezi", "elitizm",
    "episteme", "debridman", "plazmid", "biyoetanol", "trombüs", "nörit",
    "zooplankton", "sulkus", "kolanjit", "distres", "meatus", "neoplazi",
    "diskinezi", "bimetal", "nefron", "mannitol", "glifosat", "sistosel",
    "dermatofit", "nefropati", "amperaj", "irritabilite", "adventisya",
    "patriyarka", "eklampsi", "dendrit", "eksozom", "effluvium", "keratoz",
    "tetani", "periost", "enterokolit", "granülom", "sepiyolit", "kitosan",
    "hominid", "protozoon", "antosiyanin", "flebektomi", "sitrülin", "aparatif",
    "hemoptizi", "özofajit", "rafinasyon", "reformizm", "osteofit", "nematod",
    "lenfadenopati", "kuplaj", "linguistik", "timpani", "adenokarsinom",
    "bronkospazm", "spermatogenez", "saponin", "nebülizör", "oksijenasyon",
    "hidrazin", "bronkoskop", "konjesyon", "triklosan", "parapleji",
    "teobromin", "ihzarat", "gluon", "meveddet", "laparotomi", "nefrektomi",
    "hegemon", "apigenin", "organofosfat", "transferrin", "ileus",
    "paratiroidektomi", "timol", "dehidrojenaz", "adenosin", "liberalizasyon",
    "gigaton", "trakeotomi", "konjonktiva", "aromataz", "fontanel",
    "fosfolipid", "seksist", "tiroidektomi", "propofol", "tozlayıcı",
    "epikondilit", "poliüri", "osteomiyelit", "polipektomi", "östradiol",
    "rödövans", "aerob", "anksiyolitik", "teheccüt", "konvülsiyon", "treonin",
    "hipokalsemi", "finisaj", "dehidrogenaz", "piroteknik", "floem", "abdomen",
    "krokan", "akrilat", "vezikoüreteral", "intrakraniyal", "organomineral",
    "inositol", "kloramfenikol",
    # Rescued base nouns (TDK-compatible)
    "biyomimetik", "manifold", "patogenez", "faktöriyel", "mikrobiyom",
    "elastisite", "hemostaz", "graviton", "depersonalizasyon", "presbiyopi",
    "praksis", "hermeneutik", "tendinit", "minimizasyon", "kromatografi",
    "antroposen", "osilatör", "infertilite", "hiperemi", "apostil",
    "polisomnografi", "normalizasyon", "kemosentez", "nörofizyoloji",
    "patofizyoloji", "mortalite", "glikoliz", "substrat", "trimester",
    "sinaps", "prolapsus", "psikoeğitim", "biyopsikososyal", "hiperhidroz",
    "konservasyon", "apiterapi", "histamin", "emeritus", "agonist",
    "sekresyon", "nörobiyoloji", "algoloji", "hiperkolesterolemi",
    "hiperprolaktinemi", "ambliyopi", "prognoz", "amiloidoz", "brakiterapi",
    "apendiks", "ekslibris", "viskoelastik", "kromoterapi", "priapizm",
    "tiroidit", "klorokin", "transdüser", "ribozom", "biyosistem", "lentigo",
    "transponder", "martingal", "silvikültür", "trombofili", "osteomalazi",
    "solvent", "demuraj", "ziggurat", "anoreksi", "folikülit", "deltoid",
    "melanj", "polikristal", "fibroblast", "melanom", "diorama", "atrezi",
    "iyontoforez", "kurkumin", "elastomer", "teofilin", "prion",
    "antikolinerjik", "gabapentin", "fosfolipit", "siyanobakteri",
    "ürojinekoloji", "tonsillektomi", "tramadol", "antineoplastik", "rizom",
    "avrasyacılık", "retinoid", "stiletto", "siprofloksasin", "rüptür",
    "prostaglandin", "malignite", "melanosit", "fibroadenom", "arbutin",
    "kataforez", "pralin", "dominasyon", "trambüs", "impetigo", "enkoder",
    "prospekt", "izokinetik", "inisiyasyon", "mikoplazma", "komedon",
    "skleroderma", "tamoksifen", "pregabalin", "blokör", "miyoglobin",
    "klinisyen", "laringoskopi", "hemipleji", "klerans", "parkomat",
    "blastokist", "blastosist", "evanjelist", "prediyabet", "korporatist",
    "kuark", "oblast", "hipnoterapist",
]

STEP11_TDK_ADJECTIVES = [
    "optoelektronik", "entegral", "antropomorfik", "antropometrik",
    "ergojenik", "gravida", "interdisipliner", "nörofizyolojik",
    "patofizyolojik", "akifer", "performatif", "oklüzal", "psikoterapötik",
    "disfonksiyonel", "kolinerjik", "psikografik", "sediman", "biyofarmasötik",
    "nöropsikiyatrik", "antiterör", "preklinik", "rotasyonel", "ortogonal",
    "refleksif", "homeostatik", "toroidal", "affektif", "granüler",
    "katabolik", "partiküler", "kontralateral", "nörobiyolojik", "konvektif",
    "biyobenzer", "dopaminerjik", "komorbid", "segmental", "subklinik",
    "nörokimyasal", "polimorfik", "apoptotik", "anaerob", "sigmoid",
    "antropojenik", "umbilikal", "trombolitik", "humanoid", "peroneal",
    "sinüsoidal", "streptokokal", "aksonal", "hedonik", "indüktif", "fordist",
]

STEP11_TDK_VERBS = [
    "resetlemek",
    "marjinalleştirmek",
    "kimliklendirmek",
]

STEP11_UNIVERSAL_LEMMAS = [
    ("sitcom", "Noun"),
    ("siberpunk", "Noun"),
    ("podcast", "Noun"),
    ("chatbot", "Noun"),
    ("mobbing", "Noun"),
    ("fitness", "Noun"),
    ("hashtag", "Noun"),
    ("permafrost", "Noun"),
    ("ekstrüder", "Noun"),
    ("antidamping", "Adjective"),
    ("aliasing", "Noun"),
    ("enum", "Noun"),
    ("netmask", "Noun"),
    ("kubectl", "Noun"),
    ("cmdlet", "Noun"),
    ("callback", "Noun"),
    ("loopback", "Noun"),
    ("timestamp", "Noun"),
    ("upvote", "Noun"),
    ("parasailing", "Noun"),
    ("sashimi", "Noun"),
    ("insurtech", "Noun"),
    ("infotainment", "Noun"),
    ("heatsink", "Noun"),
    ("backtesting", "Noun"),
    ("spinoff", "Noun"),
    ("selfie", "Noun"),
    ("domain", "Noun"),
    ("influencer", "Noun"),
    ("torrent", "Noun"),
    ("peeling", "Noun"),
    ("backlink", "Noun"),
    ("stablecoin", "Noun"),
    ("startup", "Noun"),
    ("rootkit", "Noun"),
    ("router", "Noun"),
    ("playoff", "Noun"),
    ("hosting", "Noun"),
    ("copyleft", "Noun"),
    ("scooter", "Noun"),
    ("trader", "Noun"),
    ("vlogger", "Noun"),
    ("billboard", "Noun"),
    ("burrito", "Noun"),
    ("guacamole", "Noun"),
    ("ceviche", "Noun"),
    ("zigzag", "Noun"),
    ("notebook", "Noun"),
    ("hobbit", "Noun"),
    ("pullback", "Noun"),
    ("bullying", "Noun"),
    ("scraping", "Noun"),
    ("timezone", "Noun"),
    ("likelihood", "Noun"),
    ("scalping", "Noun"),
]

# Bilge-verified attributes (strict back-vowel last check applies automatically for InverseHarmony)
VERIFIED_INVERSE_HARMONY = {
    "entegral", "vezikoüreteral", "peroneal", "polikristal", "intrakraniyal",
    "organomineral", "sinüsoidal", "inositol", "streptokokal", "toroidal",
    "kloramfenikol", "kontralateral", "ortogonal", "aksonal", "podcast",
    "biyoetanol", "bimetal", "oklüzal", "mannitol", "granülom", "timol",
    "propofol", "umbilikal",
}

VERIFIED_NO_VOICING = {
    "halefiyet", "kohort", "metakrilat", "blastokist", "blastosist",
    "evanjelist", "agonist", "prediyabet", "korporatist", "kuark", "oblast",
    "permafrost", "hipnoterapist", "tendinit", "chatbot", "podcast",
    "siberpunk", "netmask", "callback", "loopback", "cmdlet", "timestamp",
    "heatsink", "artefakt", "nörit", "kolanjit", "glifosat", "dermatofit",
    "dendrit", "periost", "enterokolit", "sepiyolit", "özofajit", "osteofit",
    "ihzarat", "meveddet", "organofosfat", "epikondilit", "osteomiyelit",
    "akrilat", "torrent", "substrat", "backlink", "startup", "tiroidit",
    "rootkit", "solvent", "ziggurat", "folikülit", "fibroblast", "copyleft",
    "fosfolipit", "melanosit", "prospekt", "notebook", "fordist", "parkomat",
    "pullback", "infotainment",
}

# ---------------------------------------------------------------------------
# Bucket 3: Hand-audited REP families (exact ^lhs$ -> rhs)
# ---------------------------------------------------------------------------
REP_FAMILY_11A_CIRCUMFLEX = [
    ("pekala", "pekâlâ"),
    ("kabe", "Kâbe"),
    ("kabeye", "Kâbe'ye"),
    ("kaşif", "kâşif"),
    ("arefe", "arife"),
    ("muhafazakarları", "muhafazakârları"),
    ("zekatlarını", "zekâtlarını"),
    ("vekalete", "vekâlete"),
    ("kabusla", "kâbusla"),
    ("istirahatgahı", "istirahatgâhı"),
    ("şikayetinizle", "şikâyetinizle"),
    ("zekanı", "zekânı"),
    ("zekadaki", "zekâdaki"),
    ("müracatları", "müracaatları"),
    ("hengam", "hengâm"),
    ("gardrobu", "gardırobu"),
    ("zanaatkarlık", "zanaatkârlık"),
    ("hikayeleştirme", "hikâyeleştirme"),
    ("kahinlik", "kâhinlik"),
    ("hayasızlık", "hayâsızlık"),
    ("dahilik", "dâhilik"),
    ("kakül", "kâkül"),
    ("üçkağıt", "üçkâğıt"),
    ("tamahkar", "tamahkâr"),
    ("tövbekar", "tövbekâr"),
    ("tahripkar", "tahripkâr"),
    ("tezgahtarlık", "tezgâhtarlık"),
    ("kanaatkar", "kanaatkâr"),
    ("tavizkar", "tavizkâr"),
    ("müsamahakar", "müsamahakâr"),
    ("hikayelemek", "hikâyelemek"),
    ("hikayesel", "hikâyesel"),
    ("vekaletnameler", "vekâletnameler"),
    ("sanatkara", "sanatkâra"),
    ("nişangah", "nişangâh"),
    ("dergahta", "dergâhta"),
]

REP_FAMILY_11B_SINGLE_TYPOS = [
    ("güçü", "gücü"),
    ("demsil", "temsil"),
    ("külodu", "külotu"),
    ("kilodu", "külotu"),
    ("katater", "kateter"),
    ("yazisi", "yazısı"),
    ("sahane", "şahane"),
    ("geçiçi", "geçici"),
    ("liyakata", "liyakate"),
    ("hakikata", "hakikate"),
    ("müttefiği", "müttefiki"),
    ("cemaatı", "cemaati"),
    ("alcak", "alçak"),
    ("deligine", "deliğine"),
    ("heycanla", "heyecanla"),
    ("savasta", "savaşta"),
    ("erezyon", "erozyon"),
    ("hastahaneler", "hastaneler"),
    ("bilgile", "bilgiyle"),
    ("atilan", "atılan"),
    ("yatakda", "yatakta"),
    ("tuuna", "tuşa"),
    ("toplulas", "toplulaş"),
    ("hucum", "hücum"),
    ("durmus", "durmuş"),
    ("azalir", "azalır"),
    ("okumus", "okumuş"),
    ("holdıng", "holding"),
    ("innovasyon", "inovasyon"),
    ("lüften", "lütfen"),
    ("konrol", "kontrol"),
    ("tehtidi", "tehdidi"),
    ("oranin", "oranın"),
    ("hastahanelerde", "hastanelerde"),
    ("iştirakı", "iştiraki"),
    ("basinç", "basınç"),
    ("yılarca", "yıllarca"),
    ("kalkiyor", "kalkıyor"),
    ("çoçuklarda", "çocuklarda"),
    ("manasi", "manası"),
    ("surucu", "sürücü"),
    ("tarzde", "tarzda"),
    ("makinesı", "makinesi"),
    ("burdaydı", "buradaydı"),
    ("kullancıları", "kullanıcıları"),
    ("değl", "değil"),
    ("sensr", "sensör"),
    ("alisverise", "alışverişe"),
    ("uretilen", "üretilen"),
    ("olusturarak", "oluşturarak"),
    ("aralannda", "aralarında"),
    ("kaynatilir", "kaynatılır"),
    ("gozlerinin", "gözlerinin"),
    ("adindaki", "adındaki"),
    ("icimdeki", "içimdeki"),
    # Audited 50 <= freq < 100 clear Turkish typos
    ("yılarında", "yıllarında"),
    ("kulanmak", "kullanmak"),
    ("savaslar", "savaşlar"),
    ("yarari", "yararı"),
    ("hurdaci", "hurdacı"),
    ("baharin", "baharın"),
    ("sonlarinda", "sonlarında"),
    ("hesapli", "hesaplı"),
    ("herkezden", "herkesten"),
    ("yetistirmek", "yetiştirmek"),
    ("soylemesi", "söylemesi"),
    ("dogadan", "doğadan"),
    ("kizarana", "kızarana"),
    ("tugla", "tuğla"),
    ("gorelim", "görelim"),
    ("gonderi", "gönderi"),
    ("yapmalari", "yapmaları"),
    ("havalimanindan", "havalimanından"),
    ("magazalar", "mağazalar"),
    ("cekirdek", "çekirdek"),
    ("aranmaktadir", "aranmaktadır"),
    ("gonder", "gönder"),
    ("gordugumde", "gördüğümde"),
    ("ziyaretcilerimiz", "ziyaretçilerimiz"),
    ("ulkesi", "ülkesi"),
    ("kalbden", "kalpten"),
    ("yukselen", "yükselen"),
    ("aksesuvarlar", "aksesuarlar"),
    ("sogutucu", "soğutucu"),
    ("degismez", "değişmez"),
    ("fırmasını", "firmasını"),
    ("iddaaya", "iddiaya"),
    ("istediginde", "istediğinde"),
    ("duymadim", "duymadım"),
    ("sevdigimiz", "sevdiğimiz"),
    ("fılmlerı", "filmleri"),
    ("kitaplarin", "kitapların"),
    ("degistirir", "değiştirir"),
    ("icerikli", "içerikli"),
    ("bakarsaniz", "bakarsanız"),
    ("pozisyonlari", "pozisyonları"),
    ("istiyorsanz", "istiyorsanız"),
    ("elemanlari", "elemanları"),
    ("calışıyorum", "çalışıyorum"),
    ("karşılıgı", "karşılığı"),
    ("yazimda", "yazımda"),
    ("sartlara", "şartlara"),
    ("geçirdigi", "geçirdiği"),
    ("buzluga", "buzluğa"),
    ("inanir", "inanır"),
    ("düsünmeden", "düşünmeden"),
    ("sectim", "seçtim"),
    ("bolgesel", "bölgesel"),
    ("dalinda", "dalında"),
    ("olmayin", "olmayın"),
    ("gelisimini", "gelişimini"),
    ("anlayinca", "anlayınca"),
    ("karsımıza", "karşımıza"),
    ("belirlenmis", "belirlenmiş"),
    ("gozlem", "gözlem"),
    ("vericez", "vereceğiz"),
    ("olusturuyor", "oluşturuyor"),
    ("sebeblerle", "sebeplerle"),
    ("karsımda", "karşımda"),
    ("ayirmak", "ayırmak"),
    ("sevgıler", "sevgiler"),
    ("gidecegiz", "gideceğiz"),
    ("zamanlarinda", "zamanlarında"),
    ("aşşağıya", "aşağıya"),
    ("karisina", "karısına"),
    ("degişiklik", "değişiklik"),
    ("korktugum", "korktuğum"),
    ("yapardim", "yapardım"),
    ("edeceginiz", "edeceğiniz"),
    ("kapagı", "kapağı"),
    ("cevirme", "çevirme"),
    ("geciyoruz", "geçiyoruz"),
    ("sormustum", "sormuştum"),
    ("egitimine", "eğitimine"),
    ("kasıgı", "kaşığı"),
    ("mutlulugun", "mutluluğun"),
    ("mesajlasma", "mesajlaşma"),
    ("amelıyat", "ameliyat"),
    ("geldık", "geldik"),
    ("cekecek", "çekecek"),
    ("genisligi", "genişliği"),
    ("vacibtir", "vaciptir"),
    ("yogurdu", "yoğurdu"),
    ("kuyrugu", "kuyruğu"),
]

REP_FAMILY_11C_SPLITS = [
    ("kısmende", "kısmen_de"),
    ("gayette", "gayet_de"),
    ("kişininde", "kişinin_de"),
    ("rengide", "rengi_de"),
    ("kırksekiz", "kırk_sekiz"),
    ("oradada", "orada_da"),
    ("bundada", "bunda_da"),
    ("olmuyormu", "olmuyor_mu"),
    ("farkediyoruz", "fark_ediyoruz"),
    ("kızkardeşini", "kız_kardeşini"),
    ("haftasonunun", "hafta_sonunun"),
    ("başgösterdi", "baş_gösterdi"),
    ("biliyorumki", "biliyorum_ki"),
    ("baktımda", "baktım_da"),
    ("katagoride", "kategori_de"),
    ("gerekmezmi", "gerekmez_mi"),
    ("yaşarmıyım", "yaşar_mıyım"),
    ("ikiyüzelli", "iki_yüz_elli"),
    ("üçbuçuk", "üç_buçuk"),
    ("olurki", "olur_ki"),
    ("ediyormu", "ediyor_mu"),
    ("edilsede", "edilse_de"),
    ("terkederken", "terk_ederken"),
    ("gösteriyorki", "gösteriyor_ki"),
    ("yokmuydu", "yok_muydu"),
    ("zorundamıyım", "zorunda_mıyım"),
    ("terkedildiği", "terk_edildiği"),
    ("başetmeye", "baş_etmeye"),
    ("söylermisin", "söyler_misin"),
    ("istiyormusun", "istiyor_musun"),
    ("düşermi", "düşer_mi"),
    ("ediyormusunuz", "ediyor_musunuz"),
    ("iyimisin", "iyi_misin"),
    ("bakarmısın", "bakar_mısın"),
    ("istemesede", "istemese_de"),
    ("yazabilirmisiniz", "yazabilir_misiniz"),
    ("kolaymı", "kolay_mı"),
    ("dilersenizde", "dilerseniz_de"),
    ("bozarmı", "bozar_mı"),
    ("düşürürmü", "düşürür_mü"),
    ("bilgilendirirmisiniz", "bilgilendirir_misiniz"),
    ("parmakizi", "parmak_izi"),
    ("ayırdetmek", "ayırt_etmek"),
    ("pulbiberi", "pul_biberi"),
    ("bişeyde", "bir_şeyde"),
    ("malesefki", "maalesef_ki"),
    ("uygunmu", "uygun_mu"),
    ("meyvesuyu", "meyve_suyu"),
    ("normalmidir", "normal_midir"),
    ("yanlışmı", "yanlış_mı"),
    ("binbeşyüz", "bin_beş_yüz"),
    ("haftasonundan", "hafta_sonundan"),
    ("olmazki", "olmaz_ki"),
    ("sonrasındada", "sonrasında_da"),
    ("herşeylerini", "her_şeylerini"),
    ("başgösterir", "baş_gösterir"),
    ("otuzaltı", "otuz_altı"),
    ("yapabilirmisiniz", "yapabilir_misiniz"),
    ("zormu", "zor_mu"),
    ("yenizelanda", "Yeni_Zelanda"),
    ("otuziki", "otuz_iki"),
    ("tadıda", "tadı_da"),
    ("insanlıkdışı", "insanlık_dışı"),
    ("onbinleri", "on_binleri"),
    ("herşeyimizi", "her_şeyimizi"),
    ("boyuncada", "boyunca_da"),
    ("kızmı", "kız_mı"),
    ("farkındamısınız", "farkında_mısınız"),
    ("dışındada", "dışında_da"),
    ("katmadeğer", "katma_değer"),
    ("arkadaşıda", "arkadaşı_da"),
    ("yapılabilirmi", "yapılabilir_mi"),
    ("cinsleride", "cinsleri_de"),
    ("istermiydiniz", "ister_miydiniz"),
    ("evlenirmisin", "evlenir_misin"),
    ("aradada", "arada_da"),
    ("taraftada", "tarafta_da"),
    ("yeterlimidir", "yeterli_midir"),
    ("yazabilirmi", "yazabilir_mi"),
    ("olmazmıydı", "olmaz_mıydı"),
    ("yurtdisindan", "yurt_dışından"),
    ("işmakinası", "iş_makinesi"),
    ("gulsuyu", "gül_suyu"),
    ("arasındada", "arasında_da"),
    ("kötüsözlük", "kötü_sözlük"),
    ("haketmek", "hak_etmek"),
    ("arzetmek", "arz_etmek"),
    ("herseyiyle", "her_şeyiyle"),
    ("vebenzeri", "ve_benzeri"),
    ("herseyini", "her_şeyini"),
    ("olayıda", "olayı_da"),
    ("haftasonlarını", "hafta_sonlarını"),
    ("aileside", "ailesi_de"),
    ("hiçbirsey", "hiçbir_şey"),
    ("barışgücü", "barış_gücü"),
    ("inanıyorumki", "inanıyorum_ki"),
    ("malzemeleride", "malzemeleri_de"),
    ("bişeyden", "bir_şeyden"),
    ("sekizyüz", "sekiz_yüz"),
    ("herseyde", "her_şeyde"),
    ("değilmisiniz", "değil_misiniz"),
    ("bozulurmu", "bozulur_mu"),
    ("alırmısın", "alır_mısın"),
    ("farkedebilir", "fark_edebilir"),
    ("birşeylerden", "bir_şeylerden"),
    ("olmayada", "olmaya_da"),
    ("yedibuçuk", "yedi_buçuk"),
    ("teriminide", "terimini_de"),
    ("gördümki", "gördüm_ki"),
    ("etmesede", "etmese_de"),
    ("bilimadamlarından", "bilim_adamlarından"),
    ("sevmesemde", "sevmesem_de"),
    ("bantgenişliği", "bant_genişliği"),
    ("seside", "sesi_de"),
    ("terketmeden", "terk_etmeden"),
    ("hayattada", "hayatta_da"),
    ("nasilda", "nasıl_da"),
    ("yetermi", "yeter_mi"),
    ("sevkedilmesi", "sevk_edilmesi"),
    ("önlibero", "ön_libero"),
    ("girebilirmiyim", "girebilir_miyim"),
    ("beyinsapı", "beyin_sapı"),
    ("güzelki", "güzel_ki"),
    ("insankaynaklari", "insan_kaynakları"),
    ("pekçoğu", "pek_çoğu"),
    ("etekaltı", "etek_altı"),
    ("farketme", "fark_etme"),
    ("haksızmıyım", "haksız_mıyım"),
    ("yetmişiki", "yetmiş_iki"),
    ("biliyormuydun", "biliyor_muydun"),
    ("ilkdefa", "ilk_defa"),
    ("napıyorsunuz", "ne_yapıyorsunuz"),
    ("yazımıda", "yazımı_da"),
    ("yerdede", "yerde_de"),
    ("terketmesine", "terk_etmesine"),
    ("düşünüyormusunuz", "düşünüyor_musunuz"),
    ("doğumgünüm", "doğum_günüm"),
    ("bilinsede", "bilinse_de"),
    ("geldide", "geldi_de"),
    ("dalgaboylarında", "dalga_boylarında"),
    ("ülkemizdede", "ülkemizde_de"),
    ("diyorlarki", "diyorlar_ki"),
    ("dışkaynak", "dış_kaynak"),
    ("napıyorum", "ne_yapıyorum"),
    ("itibarende", "itibaren_de"),
    ("istesende", "istese_de"),
    ("kendilerininde", "kendilerinin_de"),
    ("azçok", "az_çok"),
    ("herhalükarda", "her_hâlükârda"),
    ("karşıkarşıya", "karşı_karşıya"),
    ("yeralması", "yer_alması"),
    ("kitapkurdu", "kitap_kurdu"),
    ("başaşağı", "baş_aşağı"),
    ("yararmı", "yarar_mı"),
]

REP_FAMILY_11D_PROPER_REPS = [
    ("diyarbakir", "Diyarbakır"),
    ("sariyer", "Sarıyer"),
    ("firat", "Fırat"),
    ("bağdad", "Bağdat"),
    ("sıemens", "Siemens"),
    ("guinnes", "Guinness"),
    ("beyoglu", "Beyoğlu"),
    ("beyazit", "Beyazıt"),
    ("hatipoglu", "Hatipoğlu"),
    ("konyasypor", "Konyaspor"),
    ("oguzhan", "Oğuzhan"),
    ("sıvas", "Sivas"),
    ("abdusselam", "Abdüsselam"),
    ("coskun", "Coşkun"),
    ("tüvturk", "TÜVTÜRK"),
    ("corlu", "Çorlu"),
    ("selehattin", "Selahattin"),
    ("tatlises", "Tatlıses"),
    ("ozturk", "Öztürk"),
    ("ozkan", "Özkan"),
    ("cıtroen", "Citroen"),
    ("adapazari", "Adapazarı"),
    ("davutoglu", "Davutoğlu"),
    ("ozdemir", "Özdemir"),
    ("bogazici", "Boğaziçi"),
    ("sabanci", "Sabancı"),
    ("kirikkale", "Kırıkkale"),
    ("yucel", "Yücel"),
    ("sonmez", "Sönmez"),
    ("abdulah", "Abdullah"),
    ("kubra", "Kübra"),
    ("ıslam", "İslam"),
    ("bahcelievler", "Bahçelievler"),
    ("umraniye", "Ümraniye"),
    ("osmanlilar", "Osmanlılar"),
    ("eroglu", "Eroğlu"),
    ("tanzania", "Tanzanya"),
    ("mucahit", "Mücahit"),
    ("netenyahu", "Netanyahu"),
    ("fransisco", "Francisco"),
    ("mehmetcik", "Mehmetçik"),
    ("isparta", "Isparta"),
    ("ısmail", "İsmail"),
    ("ataturk", "Atatürk"),
    ("bektas", "Bektaş"),
    ("intagram", "Instagram"),
    ("kocaelinden", "Kocaeli'nden"),
    ("türkye", "Türkiye"),
    ("azerbeycan", "Azerbaycan"),
    ("demirtas", "Demirtaş"),
    ("bingol", "Bingöl"),
    ("kibris", "Kıbrıs"),
    ("venezuella", "Venezuela"),
    ("belgrat", "Belgrad"),
    ("bayezıt", "Beyazıt"),
    ("islamin", "İslam'ın"),
    ("mersınden", "Mersin'den"),
    ("isvec", "İsveç"),
    ("bahçelievlere", "Bahçelievler'e"),
    ("eylulde", "Eylül'de"),
    ("besiktas", "Beşiktaş"),
    ("umraniyeden", "Ümraniye'den"),
    ("büyükcekmeceye", "Büyükçekmece'ye"),
    ("pcyi", "PC'yi"),
    ("israel", "İsrail"),
    ("istabul", "İstanbul"),
    ("yildirim", "Yıldırım"),
    ("nazli", "Nazlı"),
    ("busra", "Büşra"),
    ("resullullah", "Resûlullah"),
    ("villareal", "Villarreal"),
    ("nestle", "Nestlé"),
    ("rustem", "Rüstem"),
    ("betul", "Betül"),
    ("aysegul", "Ayşegül"),
    ("sevket", "Şevket"),
    ("acibadem", "Acıbadem"),
    ("halkali", "Halkalı"),
]


def _last_vowel(w: str) -> str:
    for ch in reversed(tr_lower(w)):
        if ch in TURKISH_ALL_VOWELS:
            return ch
    return ""


def hunspell_accepted(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not words:
        return set()
    accepted: set[str] = set()
    wlist = sorted(set(words))
    for i in range(0, len(wlist), 50000):
        res = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-i", "UTF-8", "-G"],
            input="\n".join(wlist[i : i + 50000]) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        accepted.update(line for line in res.stdout.splitlines() if line)
    return accepted


def main() -> None:
    hunspell_bin = find_hunspell()
    assert hunspell_bin, "hunspell binary not found"
    dict_path = ROOT_DIR / "dist" / "turkspell-universal" / "tr"

    findings = json.loads((ROOT_DIR / "raw_data/step11_findings.json").read_text(encoding="utf-8"))
    bad_stems = {tr_lower(w) for w in json.loads((ROOT_DIR / "lexicons/bad_stems.json").read_text(encoding="utf-8"))}

    authority_path = ROOT_DIR / "lexicons/authority_pos_completed.json"
    authority_lc = {
        tr_lower(x.get("lemma", ""))
        for x in json.loads(authority_path.read_text(encoding="utf-8"))
        if x.get("lemma")
    }

    dic_lower: set[str] = set()
    dic_deascii_tr: set[str] = set()
    dic_proper_title: set[str] = set()
    dic_proper_fold_diac: set[str] = set()
    with open(ROOT_DIR / "dist/turkspell-universal/tr.dic", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            h = line.rstrip("\n").split("/", 1)[0]
            if not h:
                continue
            hlc = tr_lower(h)
            dic_lower.add(hlc)
            if h[0].isupper():
                dic_proper_title.add(h)
                if any(c in h for c in "çğıöşüÇĞİÖŞÜâîûÂÎÛ"):
                    dic_proper_fold_diac.add(h.lower().translate(DEASCII_I))
            if any(c in h for c in "çğıöşüÇĞİÖŞÜâîûÂÎÛ"):
                dic_deascii_tr.add(hlc.translate(DEASCII))

    # =========================================================================
    # 1. lexicons/custom_names.json
    # =========================================================================
    names_path = ROOT_DIR / "lexicons/custom_names.json"
    custom_names = json.loads(names_path.read_text(encoding="utf-8"))
    existing_names_lc = {tr_lower(x["lemma"]) for x in custom_names if x.get("lemma")}

    existing_names_title = {x["lemma"] for x in custom_names if x.get("lemma")} | dic_proper_title

    b1 = findings["bucket1_proper_nouns"]
    cand_proper: list[dict] = []
    for x in b1["turkish"]:
        if x["freq"] >= 50:
            cand_proper.append(x)
    for x in b1["foreign"]:
        if x["freq"] >= 60:
            cand_proper.append(x)
    rescued_map = {x["lemma"]: x for x in b1["rescued_from_queue_b"]}
    for name in RESCUED_PROPER_ALLOWLIST:
        cand_proper.append(rescued_map.get(name, {"lemma": name, "category": "proper_noun_missed", "freq": 50}))

    proper_filtered = []
    seen_p_lc = set(existing_names_lc)
    dropped_proper = {"hat": 0, "ascii_twin": 0, "case_suffix": 0, "existing": 0, "regex": 0, "excluded": 0}
    for it in cand_proper:
        w = it["lemma"].strip()
        w_lc = tr_lower(w)
        if w in EXCLUDED_PROPER_NOUNS or w_lc in EXCLUDED_PROPER_NOUNS:
            dropped_proper["excluded"] += 1
            continue
        if not RE_ENTITY_VALID.fullmatch(w):
            dropped_proper["regex"] += 1
            continue
        if any(c in w for c in "âîûÂÎÛ"):
            dropped_proper["hat"] += 1
            continue
        is_ascii_only = not any(c in w for c in "çğıöşüÇĞİÖŞÜ")
        if is_ascii_only and (w_lc in dic_deascii_tr or w.lower().translate(DEASCII_I) in dic_proper_fold_diac):
            dropped_proper["ascii_twin"] += 1
            continue
        # Block un-apostrophed ProperNoun+caseSuffix traps (e.g. Sivasa, Ömere, Çelikin, Öztürkün, Haruna, İskenderunda)
        if w not in PROPER_SUFFIX_COLLISION_ALLOWLIST and any(
            w.endswith(suf) and len(w) - len(suf) >= 3 and w[:-len(suf)] in existing_names_title
            for suf in PROPER_CASE_SUFFIXES
        ):
            dropped_proper["case_suffix"] += 1
            continue
        if (
            w_lc in seen_p_lc
            or w_lc in bad_stems
            or w_lc in dic_lower
            or w_lc in authority_lc
        ):
            dropped_proper["existing"] += 1
            continue
        seen_p_lc.add(w_lc)
        proper_filtered.append((w, it.get("category", "proper_noun")))

    # Final hunspell safety check on proper nouns
    p_forms = [w for w, _ in proper_filtered] + [tr_lower(w) for w, _ in proper_filtered]
    p_acc = hunspell_accepted(p_forms, hunspell_bin, dict_path)
    added_proper_objs = []
    for w, cat in proper_filtered:
        if w in p_acc or tr_lower(w) in p_acc:
            dropped_proper["existing"] += 1
            continue
        added_proper_objs.append({
            "lemma": w,
            "pos": "ProperNoun",
            "attributes": ["NoSuggest"],
        })

    custom_names.extend(added_proper_objs)
    names_path.write_text(json.dumps(custom_names, ensure_ascii=False, indent=2), encoding="utf-8")

    # =========================================================================
    # 2. lexicons/modern_turkish_lexicon.json
    # =========================================================================
    modern_path = ROOT_DIR / "lexicons/modern_turkish_lexicon.json"
    modern_lex = json.loads(modern_path.read_text(encoding="utf-8"))
    existing_modern_lc = {tr_lower(x["lemma"]) for x in modern_lex if x.get("lemma")}

    b2_freq = {}
    for bucket_key in ("tdk_compatible", "universal_only", "rescued_base_lemmas"):
        for x in findings["bucket2_modern_lemmas"][bucket_key]:
            b2_freq[x["lemma"]] = max(b2_freq.get(x["lemma"], 0), int(x.get("freq", 0)))

    lemma_specs: list[tuple[str, str, bool]] = []
    for w in STEP11_TDK_NOUNS:
        lemma_specs.append((w, "Noun", True))
    for w in STEP11_TDK_ADJECTIVES:
        lemma_specs.append((w, "Adjective", True))
    for w in STEP11_TDK_VERBS:
        lemma_specs.append((w, "Verb", True))
    for w, pos in STEP11_UNIVERSAL_LEMMAS:
        lemma_specs.append((w, pos, False))

    m_check_forms = [w for w, _, _ in lemma_specs] + [tr_title(w) for w, _, _ in lemma_specs]
    m_acc = hunspell_accepted(m_check_forms, hunspell_bin, dict_path)

    added_modern = []
    skipped_modern = []
    seen_m_lc = set(existing_modern_lc)
    for raw_w, pos, tdk_compat in lemma_specs:
        lem = tr_lower(raw_w.strip())
        if (
            not lem
            or lem in seen_m_lc
            or lem in bad_stems
            or lem in dic_lower
            or lem in m_acc
            or tr_title(lem) in m_acc
        ):
            skipped_modern.append(lem)
            continue
        seen_m_lc.add(lem)

        attrs: list[str] = []
        if pos != "Verb":
            if lem in VERIFIED_NO_VOICING and lem[-1] in "pçtk":
                attrs.append("NoVoicing")
            if lem in VERIFIED_INVERSE_HARMONY and _last_vowel(lem) in TURKISH_BACK_VOWELS:
                attrs.append("InverseHarmony")
        attrs.append("NoSuggest")  # Keep Top-1/Top-5 typo suggestions crisp

        freq = b2_freq.get(lem, 100)
        entry = {
            "lemma": lem,
            "pos": pos,
            "attributes": attrs,
            "tdk_compatible": tdk_compat,
            "nosuggest": True,
            "freq": freq,
        }
        modern_lex.append(entry)
        added_modern.append(entry)

    modern_path.write_text(json.dumps(modern_lex, ensure_ascii=False, indent=2), encoding="utf-8")

    # =========================================================================
    # 3. lexicons/extra_rep_rules.json
    # =========================================================================
    rep_path = ROOT_DIR / "lexicons/extra_rep_rules.json"
    extra_rep = json.loads(rep_path.read_text(encoding="utf-8"))
    existing_rep_lhs = set()
    for line in extra_rep:
        m = re.match(r"REP\s+\^([^\$]+)\$\s+", line)
        if m:
            existing_rep_lhs.add(m.group(1))

    all_rep_specs = (
        [("11A_circumflex", lhs, rhs) for lhs, rhs in REP_FAMILY_11A_CIRCUMFLEX]
        + [("11B_single_typo", lhs, rhs) for lhs, rhs in REP_FAMILY_11B_SINGLE_TYPOS]
        + [("11C_compound_split", lhs, rhs) for lhs, rhs in REP_FAMILY_11C_SPLITS]
        + [("11D_proper_fix", lhs, rhs) for lhs, rhs in REP_FAMILY_11D_PROPER_REPS]
    )

    # Validate REPs against post-addition hunspell universe (note: custom_names not compiled yet,
    # so for RHS tokens validate against pre-compile OR newly added custom_names / modern_lex)
    new_proper_set = {x["lemma"] for x in added_proper_objs}
    new_modern_set = {x["lemma"] for x in added_modern}
    rep_check_words = set()
    for _, lhs, rhs in all_rep_specs:
        rep_check_words.add(lhs)
        for tok in rhs.replace("_", " ").split():
            rep_check_words.add(tok)
    rep_acc = hunspell_accepted(list(rep_check_words), hunspell_bin, dict_path)

    added_reps: list[tuple[str, str]] = []
    skipped_reps: list[tuple[str, str, str]] = []
    for fam, raw_lhs, raw_rhs in all_rep_specs:
        lhs = tr_lower(raw_lhs.strip())
        rhs = raw_rhs.strip().replace(" ", "_")
        if not lhs or not rhs or lhs in EXCLUDED_REP_LHS or lhs in existing_rep_lhs:
            skipped_reps.append((lhs, rhs, "existing_or_excluded"))
            continue
        if lhs in rep_acc or lhs in new_proper_set or lhs in new_modern_set:
            skipped_reps.append((lhs, rhs, "lhs_accepted"))
            continue
        rhs_tokens = rhs.split("_")
        # Check every token accepted by current tr.dic OR added custom_names/modern_lex (for inflections like Diyarbakır, Beşiktaş already in tr.dic)
        if not all((t in rep_acc or t in new_proper_set or t in new_modern_set) for t in rhs_tokens):
            bad_toks = [t for t in rhs_tokens if t not in rep_acc and t not in new_proper_set]
            skipped_reps.append((lhs, rhs, f"rhs_unaccepted:{bad_toks}"))
            continue
        existing_rep_lhs.add(lhs)
        rule = f"REP ^{lhs}$ {rhs}"
        extra_rep.append(rule)
        added_reps.append((fam, rule))

    rep_path.write_text(json.dumps(extra_rep, ensure_ascii=False, indent=2), encoding="utf-8")

    # Write summary
    summary = {
        "added_proper_nouns": len(added_proper_objs),
        "added_proper_by_cat": {
            "turkish": sum(1 for _, c in proper_filtered if c == "proper_noun_turkish" and any(x["lemma"] == _ for x in added_proper_objs)),
            "foreign": sum(1 for _, c in proper_filtered if c == "proper_noun_foreign" and any(x["lemma"] == _ for x in added_proper_objs)),
            "rescued": sum(1 for _, c in proper_filtered if c == "proper_noun_missed" and any(x["lemma"] == _ for x in added_proper_objs)),
        },
        "total_custom_names": len(custom_names),
        "dropped_proper": dropped_proper,
        "added_modern_lemmas": len(added_modern),
        "added_modern_tdk": sum(1 for x in added_modern if x["tdk_compatible"]),
        "added_modern_univ": sum(1 for x in added_modern if not x["tdk_compatible"]),
        "added_modern_inverse_harmony": sum(1 for x in added_modern if "InverseHarmony" in x["attributes"]),
        "added_modern_no_voicing": sum(1 for x in added_modern if "NoVoicing" in x["attributes"]),
        "skipped_modern": skipped_modern,
        "total_modern_lexicon": len(modern_lex),
        "added_reps": len(added_reps),
        "added_reps_by_family": {
            fam: sum(1 for f, _ in added_reps if f == fam)
            for fam in ("11A_circumflex", "11B_single_typo", "11C_compound_split", "11D_proper_fix")
        },
        "skipped_reps": skipped_reps,
        "total_extra_rep_rules": len(extra_rep),
    }
    (ROOT_DIR / "raw_data/step11_applied_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("[OK] Step 11 Phase 11B lexicons updated!")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("skipped_modern", "skipped_reps")}, ensure_ascii=False, indent=2))
    print(f"  skipped_modern ({len(skipped_modern)}):", skipped_modern[:20])
    print(f"  skipped_reps ({len(skipped_reps)}):", skipped_reps[:20])


if __name__ == "__main__":
    main()
