# -*- coding: utf-8 -*-
"""
Turkspell Suggestion Ranking & Accuracy Test Suite
Validates that Hunspell's REP / MAP suggestion engine ranks the intended correction
at Top-1, Top-3, or Top-5, computing Mean Reciprocal Rank (MRR).
"""

import os
import sys
import subprocess
import unittest
from pathlib import Path

import shutil

ROOT_DIR = Path(__file__).resolve().parent.parent
DICT_PATH = os.environ.get("TURKSPELL_DICT", str(ROOT_DIR / "tr"))

sys.path.insert(0, str(ROOT_DIR / "build"))
from build_common import find_hunspell

HUNSPELL_BIN = find_hunspell() or "hunspell"


def is_tdk_profile(dict_path: str = None) -> bool:
    target = dict_path or os.environ.get("TURKSPELL_DICT", DICT_PATH)
    dic_path = target if target.endswith(".dic") else (target + ".dic")
    if os.path.exists(dic_path):
        with open(dic_path, "r", encoding="utf-8") as f:
            return not any(line.split('/')[0] == "zanaat" for line in f)
    return False


def get_batch_suggestions(words: list[str], dict_path: str = DICT_PATH) -> dict[str, list[str]]:
    """Runs hunspell -a for a list of words in a single fast process invocation."""
    aff_file = Path(f"{dict_path}.aff")
    dic_file = Path(f"{dict_path}.dic")
    if not aff_file.exists() or not dic_file.exists():
        raise FileNotFoundError(f"Dictionary files not found at {dict_path} (.aff/.dic)")
    p = subprocess.run(
        [HUNSPELL_BIN, "-d", dict_path, "-a"],
        input="\n".join(words) + "\n",
        text=True,
        capture_output=True,
        encoding="utf-8"
    )
    if p.returncode != 0:
        raise RuntimeError(f"hunspell process failed with code {p.returncode}: {p.stderr.strip()}")
    result = {w: [] for w in words}
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith("&"):
            parts = line.split(":", 1)
            header = parts[0].split()
            w = header[1]
            if len(parts) > 1:
                result[w] = [s.strip() for s in parts[1].split(",") if s.strip()]
    return result


def get_suggestions(word: str, dict_path: str = DICT_PATH) -> list[str]:
    """Runs hunspell -a for a single word and returns the ordered list of suggestions."""
    return get_batch_suggestions([word], dict_path=dict_path).get(word, [])


class TestSuggestionRanking(unittest.TestCase):
    """Tests suggestion quality for typical typos across morphological classes."""

    def assertPairsSuggested(self, test_pairs: list[tuple]):
        words = [p[0] for p in test_pairs]
        all_sugs = get_batch_suggestions(words)
        for typo, target, max_rank in test_pairs:
            with self.subTest(typo=typo, target=target):
                sugs = all_sugs.get(typo, [])
                self.assertTrue(
                    len(sugs) > 0,
                    f"No suggestions generated for typo '{typo}' (expected '{target}')"
                )
                top_n = sugs[:max_rank]
                self.assertIn(
                    target,
                    top_n,
                    f"Target '{target}' not in Top-{max_rank} suggestions for '{typo}'. Suggestions: {sugs[:5]}"
                )

    def test_palatal_l_suggestions(self):
        """Typos with illegal back vowels must suggest thin /l/ front-rounded vowels."""
        test_pairs = [
            ("alkolun", "alkolün", 1),
            ("alkolsuz", "alkolsüz", 1),
            ("kontrolsuz", "kontrolsüz", 1),
            ("alkolu", "alkolü", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_non_softening_loanwords_suggestions(self):
        """Voiced typos for non-softening roots must suggest unvoiced forms."""
        test_pairs = [
            ("felakedi", "felaketi", 1),
            ("icatı", "icadı", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_circumflex_suggestions(self):
        """Unhatted typos must suggest circumflex forms at Top-1."""
        test_pairs = [
            ("rüzgar", "rüzgâr", 1),
            ("adeta", "âdeta", 1),
            ("mahkum", "mahkûm", 1),
            ("hikaye", "hikâye", 1),
            ("imkani", "imkânı", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_false_negative_fixes(self):
        """Verifies that reported false negative typo inputs are rejected and gold targets ranked at top."""
        test_pairs = [
            ("bakicısıyla", "bakıcısıyla", 1),
            ("etkinleştirim", "etkinleştirdim", 1),
            ("mezhebide", "mezhebinde", 1),
            ("okumamakça", "okumamakla", 1),
            ("öllüleri", "ölçüleri", 1),
            ("ayakladırmaya", "ayaklandırmaya", 1),
            ("mlla", "malla", 1),
            ("yakalamanmışız", "yakalamamışız", 1),
            ("çoğalıldı", "çoğaltıldı", 1),
            ("misafirlersen", "misafirlerden", 1),
            ("teknolojilerinsen", "teknolojilerinden", 1),
            ("topraklarınsan", "topraklarından", 1),
            ("görüntülerinsen", "görüntülerinden", 1),
            ("çiftliklersen", "çiftliklerden", 1),
            ("goya", "boya", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_compound_and_separate_suggestions(self):
        """Verifies that commonly conjoined phrases and inflected auxiliary verbs are split and suggested at Top-1."""
        test_pairs = [
            ("farketti", "fark etti", 1),
            ("farkediyor", "fark ediyor", 1),
            ("farketmedi", "fark etmedi", 1),
            ("terketti", "terk etti", 1),
            ("terkediyor", "terk ediyor", 1),
            ("hakediyor", "hak ediyor", 1),
            ("arzediyorum", "arz ediyorum", 1),
            ("teşekkürederim", "teşekkür ederim", 1),
            ("teşekkürediyoruz", "teşekkür ediyoruz", 1),
            ("kabuletmek", "kabul etmek", 1),
            ("kabuledildi", "kabul edildi", 1),
            ("ricaederim", "rica ederim", 1),
            ("merakediyorum", "merak ediyorum", 1),
            ("devamediyor", "devam ediyor", 1),
            ("ifadeediyor", "ifade ediyor", 1),
            ("eldeedildi", "elde edildi", 1),
            ("yokoluyor", "yok oluyor", 1),
            ("varoluyor", "var oluyor", 1),
            ("sağolun", "sağ olun", 1),
            ("kayıpetmek", "kaybetmek", 1),
            ("kayıpetti", "kaybetti", 1),
            ("redetti", "reddetti", 1),
            ("haletti", "halletti", 1),
            ("haledildi", "halledildi", 1),
            ("hisetti", "hissetti", 1),
            ("ayırdetmek", "ayırt etmek", 1),
            ("yanyana", "yan yana", 1),
            ("artarda", "art arda", 1),
            ("dizdize", "diz dize", 1),
            ("uçuca", "uç uca", 1),
            ("haftasonu", "hafta sonu", 1),
            ("haftasonunda", "hafta sonunda", 1),
            ("haftaiçi", "hafta içi", 1),
            ("haftaiçinde", "hafta içinde", 1),
            ("doğumgününde", "doğum gününde", 1),
            ("herşey", "her şey", 1),
            ("herşeyden", "her şeyden", 1),
            ("birşey", "bir şey", 1),
            ("birşeyler", "bir şeyler", 1),
            ("hiçbirşey", "hiçbir şey", 1),
            ("hiçbirşeyden", "hiçbir şeyden", 1),
            ("hiçkimseye", "hiç kimseye", 1),
            ("herbirimiz", "her birimiz", 1),
            ("herzamanki", "her zamanki", 1),
            ("heryerde", "her yerde", 1),
            ("biranda", "bir anda", 1),
            ("şuan", "şu an", 1),
            ("şuanda", "şu anda", 1),
            ("pekçok", "pek çok", 1),
            ("yada", "ya da", 1),
            ("hemde", "hem de", 1),
            ("bencede", "bence de", 1),
            ("sencede", "sence de", 1),
            ("tabiki", "tabii ki", 1),
            ("tabiiki", "tabii ki", 1),
            ("iyiki", "iyi ki", 1),
            ("hoşçakal", "hoşça kal", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_mrr_benchmark(self):
        """Evaluates Mean Reciprocal Rank (MRR) across a comprehensive 25-word evaluation battery."""
        battery = [
            ("alkolun", "alkolün"),
            ("alkolsuz", "alkolsüz"),
            ("kontrolsuz", "kontrolsüz"),
            ("alkolu", "alkolü"),
            ("felakedi", "felaketi"),
            ("icatı", "icadı"),
            ("rüzgar", "rüzgâr"),
            ("adeta", "âdeta"),
            ("mahkum", "mahkûm"),
            ("hikaye", "hikâye"),
            ("imkani", "imkânı"),
            ("traş", "tıraş"),
            ("tesbih", "tespih"),
            ("herkez", "herkes"),
            ("kiprik", "kirpik"),
            ("eşki", "ekşi"),
            ("şarz", "şarj"),
            ("egsoz", "egzoz"),
            ("yanısıra", "yanı sıra"),
            ("farketmek", "fark etmek"),
            ("sağol", "sağ ol"),
            ("hoşgeldiniz", "hoş geldiniz"),
            ("sayili", "sayılı"),
            ("numarali", "numaralı"),
            ("klavuz", "kılavuz"),
        ]
        
        words_to_query = [b[0] for b in battery]
        all_sugs = get_batch_suggestions(words_to_query)
        
        rr_sum = 0.0
        top1_count = 0

        for typo, target in battery:
            suggestions = all_sugs.get(typo, [])
            if target in suggestions:
                rank = suggestions.index(target) + 1
                rr_sum += 1.0 / rank
                if rank == 1:
                    top1_count += 1

        mrr = rr_sum / len(battery)
        top1_pct = (top1_count / len(battery)) * 100

        print(f"\nSuggestion Battery MRR: {mrr:.3f} | Top-1 Accuracy: {top1_pct:.1f}% ({top1_count}/{len(battery)})")
        self.assertGreaterEqual(mrr, 0.90, f"MRR {mrr:.3f} fell below threshold 0.90")
        self.assertGreaterEqual(top1_pct, 90.0, f"Top-1 accuracy {top1_pct:.1f}% fell below 90%")

    def test_tdk_common_misspellings_top1(self):
        """Verifies Top-1 suggestion accuracy across TDK 'Sıkça Yapılan Yazım Yanlışları' and circumflex inflections."""
        test_pairs = [
            ("herkez", "herkes", 1),
            ("herkezden", "herkesten", 1),
            ("yalnış", "yanlış", 1),
            ("yanlız", "yalnız", 1),
            ("orjinal", "orijinal", 1),
            ("antreman", "antrenman", 1),
            ("muhattap", "muhatap", 1),
            ("espiri", "espri", 1),
            ("stajer", "stajyer", 1),
            ("poaça", "poğaça", 1),
            ("maydonoz", "maydanoz", 1),
            ("kolanya", "kolonya", 1),
            ("kanbur", "kambur", 1),
            ("penbe", "pembe", 1),
            ("perşenbe", "perşembe", 1),
            ("çarşanba", "çarşamba", 1),
            ("tiskinmek", "tiksinmek", 1),
            ("tesbit", "tespit", 1),
            ("isbat", "ispat", 1),
            ("malesef", "maalesef", 1),
            ("metod", "metot", 1),
            ("standard", "standart", 1),
            ("katalok", "katalog", 1),
            ("psikolok", "psikolog", 1),
            ("şarter", "şalter", 1),
            ("tazzik", "tazyik", 1),
            ("tenefüs", "teneffüs", 1),
            ("usül", "usul", 1),
            ("zıttı", "zıddı", 1),
            ("zıttına", "zıddına", 1),
            ("ahçı", "aşçı", 1),
            ("idda", "iddia", 1),
            ("iddea", "iddia", 1),
            ("müslüman", "Müslüman", 1),
            ("hristiyan", "Hristiyan", 1),
            ("yahudi", "Yahudi", 1),
            ("zekası", "zekâsı", 1),
            ("rüzgarlı", "rüzgârlı", 1),
            ("kağıdı", "kâğıdı", 1),
            ("mekanlar", "mekânlar", 1),
            ("şikayetçi", "şikâyetçi", 1),
            ("mahkumiyet", "mahkûmiyet", 1),
            ("imkansızlık", "imkânsızlık", 1),
            ("hikayeler", "hikâyeler", 1),
            ("muhafazakarlık", "muhafazakârlık", 1),
            ("hakimiyeti", "hâkimiyeti", 1),
            ("bekarlık", "bekârlık", 1),
            ("amalık", "âmâlık", 1),
            ("ademcilik", "âdemcilik", 1),
            ("mahkukat", "mahkûkât", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_morphological_error_suggestions_top1(self):
        """Verifies Top-1 suggestion accuracy for voicing, vowel-drop, and consonant assimilation errors."""
        test_pairs = [
            ("kitapı", "kitabı", 1),
            ("kitapım", "kitabım", 1),
            ("çocuka", "çocuğa", 1),
            ("sokakı", "sokağı", 1),
            ("kalpi", "kalbi", 1),
            ("kurtu", "kurdu", 1),
            ("gençi", "genci", 1),
            ("hukuğu", "hukuku", 1),
            ("cumhuriyedi", "cumhuriyeti", 1),
            ("pilodu", "pilotu", 1),
            ("zehiri", "zehri", 1),
            ("şehiri", "şehri", 1),
            ("oğulu", "oğlu", 1),
            ("kitapda", "kitapta", 1),
            ("yapdı", "yaptı", 1),
            ("gitdi", "gitti", 1),
            ("gitdiği", "gittiği", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_number_and_clock_time_suggestions_top1(self):
        """Verifies Top-1 suggestion accuracy for invalid ordinal, year, and clock-time suffixes."""
        test_pairs = [
            ("2'inci", "2'nci", 1),
            ("6'ıncı", "6'ncı", 1),
            ("6'nci", "6'ncı", 1),
            ("7'inci", "7'nci", 1),
            ("20'inci", "20'nci", 1),
            ("50'inci", "50'nci", 1),
            ("3'ncü", "3'üncü", 1),
            ("4'ncü", "4'üncü", 1),
            ("100'ncü", "100'üncü", 1),
            ("1923'de", "1923'te", 1),
            ("1923'den", "1923'ten", 1),
            ("1453'de", "1453'te", 1),
            ("2023'de", "2023'te", 1),
            ("2024'de", "2024'te", 1),
            ("2025'de", "2025'te", 1),
            ("2026'ta", "2026'da", 1),
            ("15.00'da", "15.00'te", 1),
            ("15.00'de", "15.00'te", 1),
            ("13.00'da", "13.00'te", 1),
            ("09.00'de", "09.00'da", 1),
            ("2'er", "2'şer", 1),
            ("6'ar", "6'şar", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_clitics_particles_and_conjunctions_top1(self):
        """Verifies Top-1 suggestion accuracy for joined question particles (mı/mi/mu/mü) and conjunctions (da/de, ki)."""
        test_pairs = [
            ("geldimi", "geldi mi", 1),
            ("oldumu", "oldu mu", 1),
            ("verdimi", "verdi mi", 1),
            ("gördünmü", "gördün mü", 1),
            ("biliyormu", "biliyor mu", 1),
            ("biliyormusun", "biliyor musun", 1),
            ("istiyormusun", "istiyor musun", 1),
            ("yaparmısın", "yapar mısın", 1),
            ("gelecekmisin", "gelecek misin", 1),
            ("olurmu", "olur mu", 1),
            ("olmazmı", "olmaz mı", 1),
            ("varmı", "var mı", 1),
            ("varmıydı", "var mıydı", 1),
            ("yokmu", "yok mu", 1),
            ("değilmi", "değil mi", 1),
            ("değilmiydi", "değil miydi", 1),
            ("güzelmi", "güzel mi", 1),
            ("iyimi", "iyi mi", 1),
            ("iyimisin", "iyi misin", 1),
            ("doğrumu", "doğru mu", 1),
            ("değilde", "değil de", 1),
            ("isede", "ise de", 1),
            ("vede", "ve de", 1),
            ("yinede", "yine de", 1),
            ("belkide", "belki de", 1),
            ("sankide", "sanki de", 1),
            ("bilede", "bile de", 1),
            ("zatende", "zaten de", 1),
            ("hiçde", "hiç de", 1),
            ("hiçte", "hiç de", 1),
            ("pekde", "pek de", 1),
            ("pekte", "pek de", 1),
            ("gelsede", "gelse de", 1),
            ("yapsada", "yapsa da", 1),
            ("olsada", "olsa da", 1),
            ("olursada", "olursa da", 1),
            ("olsamda", "olsam da", 1),
            ("bilsemde", "bilsem de", 1),
            ("geldimde", "geldim de", 1),
            ("yaptımda", "yaptım da", 1),
            ("evdede", "evde de", 1),
            ("buradada", "burada da", 1),
            ("bendede", "bende de", 1),
            ("aslındada", "aslında da", 1),
            ("içindede", "içinde de", 1),
            ("üzerindede", "üzerinde de", 1),
            ("biliyorumki", "biliyorum ki", 1),
            ("diyorumki", "diyorum ki", 1),
            ("anladımki", "anladım ki", 1),
            ("gördümki", "gördüm ki", 1),
            ("olurki", "olur ki", 1),
            ("olduki", "oldu ki", 1),
            ("dediki", "dedi ki", 1),
            ("demişki", "demiş ki", 1),
            ("biliyorsunki", "biliyorsun ki", 1),
            ("tutki", "tut ki", 1),
            ("yeterki", "yeter ki", 1),
            ("bilmemki", "bilmem ki", 1),
            ("nasılki", "nasıl ki", 1),
            ("öyleki", "öyle ki", 1),
            ("demekki", "demek ki", 1),
            ("kaldıki", "kaldı ki", 1),
            ("iyiki", "iyi ki", 1),
            ("tabiki", "tabii ki", 1),
            ("belliki", "belli ki", 1),
            ("elbetteki", "elbette ki", 1),
            ("neyseki", "neyse ki", 1),
            ("keşkeki", "keşke ki", 1),
        ]
        self.assertPairsSuggested(test_pairs)



    def test_fineweb2_pool2_rep_suggestions(self):
        """Validates that newly mined FineWeb-2 Pool 2 typos correctly suggest TDK forms at Top-1."""
        test_pairs = [
            ("asvalt", "asfalt", 1),
            ("çeket", "ceket", 1),
            ("diagram", "diyagram", 1),
            ("kurdela", "kurdele", 1),
            ("kimsayal", "kimyasal", 1),
            ("rengarek", "rengârenk", 1),
            ("beyeniyorum", "beğeniyorum", 1),
            ("geçikmeyi", "gecikmeyi", 1),
            ("yerlebir", "yerle bir", 1),
            ("azçok", "az çok", 1),
            ("gökgürültüsü", "gök gürültüsü", 1),
            ("vaadettiği", "vadettiği", 1),
            ("vaadetmek", "vadetmek", 1),
            ("okadar", "o kadar", 1),
            ("şuana", "şu ana", 1),
            ("nekadar", "ne kadar", 1),
            ("ozaman", "o zaman", 1),
            ("ikiside", "ikisi de", 1),
            ("sarfedip", "sarf edip", 1),
            ("alırmıyım", "alır mıyım", 1),
            ("zorundamıyım", "zorunda mıyım", 1),
            ("elimlede", "elimle de", 1),
            ("sektörüde", "sektörü de", 1),
            ("olucak", "olacak", 1),
            ("yapıcak", "yapacak", 1),
            ("gidicek", "gidecek", 1),
            ("süpriz", "sürpriz", 1),
            ("inşaa", "inşa", 1),
            ("çünki", "çünkü", 1),
            ("heralde", "herhâlde" if is_tdk_profile() else "herhalde", 1),
            ("felan", "filan", 1),
            ("şöfor", "şoför", 1),
            ("metod", "metot", 1),
            ("kalb", "kalp", 1),
            ("sebeb", "sebep", 1),
            ("vaadeder", "vadeder", 1),
            ("vaadeden", "vadeden", 1),
            ("birarada", "bir arada", 1),
            ("bukadar", "bu kadar", 1),
            ("olurmu", "olur mu", 1),
            ("değilmi", "değil mi", 1),
            ("olmasada", "olmasa da", 1),
            ("benide", "beni de", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_fineweb2_large_batches_rep_suggestions(self):
        """Validates that newly approved FineWeb-2 large batch typos/clitics/compounds suggest TDK forms at Top-1."""
        test_pairs = [
            ("plartform", "platform", 1),
            ("ünüversite", "üniversite", 1),
            ("sezeryan", "sezaryen", 1),
            ("original", "orijinal", 1),
            ("tenbel", "tembel", 1),
            ("müsayit", "müsait", 1),
            ("taahütname", "taahhütname", 1),
            ("kalbten", "kalpten", 1),
            ("labratuvar", "laboratuvar", 1),
            ("pozesyon", "pozisyon", 1),
            ("hastahane", "hastane", 1),
            ("meyva", "meyve", 1),
            ("yanlızca", "yalnızca", 1),
            ("iyrenç", "iğrenç", 1),
            ("psikyatri", "psikiyatri", 1),
            ("coronavirüs", "koronavirüs", 1),
            ("yaparmı", "yapar mı", 1),
            ("biliyormusun", "biliyor musun", 1),
            ("zayıflatırmı", "zayıflatır mı", 1),
            ("mümkünmü", "mümkün mü", 1),
            ("harammıdır", "haram mıdır", 1),
            ("kalktımı", "kalktı mı", 1),
            ("düşündünmü", "düşündün mü", 1),
            ("yeralan", "yer alan", 1),
            ("yeterki", "yeter ki", 1),
            ("çörekotu", "çörek otu", 1),
            ("bilimadamları", "bilim adamları", 1),
            ("sodyumklorür", "sodyum klorür", 1),
            ("dönmedolap", "dönme dolap", 1),
            ("saol", "sağ ol", 1),
            ("bişey", "bir şey", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_dotted_and_superscript_abbreviation_suggestions(self):
        """Apostrophed typos on dotted abbreviations & superscripts must suggest apostrophe-less TDK forms at Top-1."""
        test_pairs = [
            ("vb.'leri", "vb.leri", 1),
            ("Alm.'dan", "Alm.dan", 1),
            ("İng.'yi", "İng.yi", 1),
            ("cm³'e", "cm³e", 1),
            ("cm³'te", "cm³te", 1),
            ("m²'ye", "m²ye", 1),
            ("6⁴'ten", "6⁴ten", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_proper_apostrophe_colloquial_and_abbrev_top1(self):
        """Missing-apostrophe proper nouns, colloquial contractions, and undotted abbrevs suggest gold at Top-1."""
        test_pairs = [
            ("Antarktikayı", "Antarktika'yı", 1),
            ("Danimarkayı", "Danimarka'yı", 1),
            ("Hindistanı", "Hindistan'ı", 1),
            ("Mardinin", "Mardin'in", 1),
            ("Musanın", "Musa'nın", 1),
            ("Polonyayı", "Polonya'yı", 1),
            ("anlamıycak", "anlamayacak", 1),
            ("arıycam", "arayacağım", 1),
            ("anlatmıycaz", "anlatmayacağız", 1),
            ("Dr", "Dr.", 1),
            ("Prof", "Prof.", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step12_disjoint_map_and_generalized_reps(self):
        """Step 12: disjoint MAP 8 (uüû / iıî) + generalized multi-diacritic REP patterns rank Top-1."""
        test_pairs = [
            ("guclendirmek", "güçlendirmek", 1),
            ("cozulmesi", "çözülmesi", 1),
            ("olcude", "ölçüde", 1),
            ("orgutleri", "örgütleri", 1),
            ("yurutulen", "yürütülen", 1),
            ("yaptiklarini", "yaptıklarını", 1),
            ("haklarimizi", "haklarımızı", 1),
            ("kapatilmasi", "kapatılması", 1),
            ("insanlarimizin", "insanlarımızın", 1),
            ("ucuncu", "üçüncü", 1),
            ("duzenlenmesi", "düzenlenmesi", 1),
            ("gunluk", "günlük", 1),
            ("dusman", "düşman", 1),
            ("hukumet", "hükûmet" if is_tdk_profile() else "hükümet", 1),
            ("odulleri", "ödülleri", 1),
            ("pekala", "pekâlâ", 1),
            ("kabe", "Kâbe", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step14_splits_nosuggest_and_colloquial_loanword_reps(self):
        """Step 14: non-core acronym NoSuggest, preserved homographs, and Bilge-verified colloquial/loan/OCR REPs."""
        test_pairs = [
            # Colloquial spoken splits & contractions
            ("noldu", "ne oldu", 1),
            ("nolcak", "ne olacak", 1),
            ("bişeye", "bir şeye", 1),
            # Suppressed non-core ALLCAPS acronyms
            ("guc", "güç", 1),
            ("ıkı", "iki", 1),
            ("stj", "staj", 1),
            ("bın", "bin", 1),
            # Homograph-safe protection (must NOT hide surface words)
            ("one", "öne", 1),
            ("sozler", "sözler", 1),
            ("ibzle", "bizle", 1),
            ("dilioruz", "diliyoruz", 1),
            # Bilge-verified colloquial, loanword, OCR, and circumflex REPs
            ("şöför", "şoför", 1),
            ("orjinali", "orijinali", 1),
            ("vericem", "vereceğim", 1),
            ("ozliyicem", "özleyeceğim", 1),
            ("simulasyon", "simülasyon", 1),
            ("arkadafllar", "arkadaşlar", 1),
            ("imkansızdı", "imkânsızdı", 1),
            ("vekaletname", "vekâletname", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step15_multiword_pruning_and_joined_compound_splits(self):
        """Step 15: multi-word pruning preserves REP splits while guarded joined-compound REPs rank cleanly."""
        test_pairs = [
            # Joined-compound splits recovered by Step 15 REPs
            ("herneyse", "her neyse", 1),
            ("herhangibir", "herhangi bir", 1),
            ("anamuhalefet", "ana muhalefet", 1),
            ("birsürü", "bir sürü", 1),
            ("kremşanti", "krem şanti", 1),
            ("birtane", "bir tane", 1),
            ("dişhekimi", "diş hekimi", 1),
            ("anaakım", "ana akım", 1),
            ("allahaşkına", "allah aşkına", 1),
            ("yaşgünü", "yaş günü", 1),
            ("özbakım", "öz bakım", 1),
            ("busefer", "bu sefer", 1),
            ("sıksık", "sık sık", 1),
            ("omuzomuza", "omuz omuza", 1),
            ("dahada", "daha da", 1),
            ("arkaplan", "arka plan", 1),
            ("evsahibi", "ev sahibi", 1),
            # Edit-1 single-word place name Enez may rank 1 ahead of split
            ("enaz", "en az", 2),
            # Proper-noun & 1-char diacritic guards must not be hijacked
            ("akyazılı", "Akyazılı", 2 if is_tdk_profile() else 1),
            ("taki", "takı", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step17_proper_and_dotted_abbrev_suggestions(self):
        """Step 17B: dotted-abbrev false apostrophes & lowercase-clone hijacks rank gold at Top-1 (Top-2 where Hunspell twowords/capchars precedes REP)."""
        test_pairs = [
            ("Dr.'a", "Dr.a", 1),
            ("yy.'da", "yy.da", 1),
            ("a.g.e.'de", "a.g.e.de", 1),
            ("ATMda", "ATM'da", 1),
            ("ATMde", "ATM'de", 1),
            ("iPadda", "iPad'da", 1),
            ("iCloudda", "iCloud'da", 1),
            ("BMWda", "BMW'da", 1),
            # Hunspell 1.7.0 twowords/capchars runs before REP (lowercase TDK words exist for NATO/TÜFE/MOBESE, T. splits T.C.)
            ("T.C.'de", "T.C.de", 2),
            ("NATOya", "NATO'ya", 2),
            ("TÜFEde", "TÜFE'de", 2),
            ("MOBESEde", "MOBESE'de", 2),
            # Forbidden ALL-CAPS dotted abbreviations suggest lowercase Top-1
            ("BKZ.", "bkz.", 1),
            ("ÇEV.", "çev.", 1),
            ("SF.", "sf.", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step18_ocr_hygiene_suggestions(self):
        """Step 18B: purged OCR typos & NoSuggest spoilers never hijack everyday Turkish suggestions."""
        test_pairs = [
            ("asarsör", "asansör", 1),
            ("kilumetre", "kilometre", 1),
            ("kulometre", "kilometre", 1),
            ("taraktör", "traktör", 1),
            ("façizm", "faşizm", 1),
            ("ıpık", "ışık", 1),
            # Valid neighboring words (hipopityalizm, tomofil, firsant, kaysam) may tie/lead; gold stays in Top-3
            ("apityalizm", "kapitalizm", 2),
            ("otomofil", "otomobil", 2),
            ("fırsant", "fırsat", 3),
            ("kağsam", "kapsam", 4 if is_tdk_profile() else 3),
        ]
        self.assertPairsSuggested(test_pairs)
        sugs = get_batch_suggestions(["yava", "karde", "kağsam", "ıpık"])
        banned_pairs = [("yava", "yave"), ("karde", "kerde"), ("ıpık", "ıbık")]
        if not is_tdk_profile():
            banned_pairs.append(("kağsam", "kaksam"))
        for typo, banned in banned_pairs:
            self.assertNotIn(banned, sugs.get(typo, []), f"NoSuggest spoiler '{banned}' leaked for '{typo}': {sugs.get(typo, [])}")

    def test_step19_multidot_dotted_and_circumflex_suggestions(self):
        """Step 19B: multi-dot acronyms, dotted abbrevs, & TDK circumflex REPs rank gold at Top-1."""
        test_pairs = [
            # Track 2C: multi-dot acronyms -> compact ALL-CAPS
            ("K.P.S.S.", "KPSS", 1),
            ("K.D.V.", "KDV", 1),
            ("U.E.F.A.", "UEFA", 1),
            ("K.K.T.C.", "KKTC", 1),
            ("T.L.", "TL", 1),
            ("T.O.K.İ.", "TOKİ", 1),
            ("A.V.M.", "AVM", 1),
            ("T.F.F.", "TFF", 1),
            ("D.N.A.", "DNA", 1),
            ("V.I.P.", "VIP", 1),
            # Track 2B: safe missing-dot & wrong-case dotted abbrevs
            ("Bşk", "Bşk.", 1),
            ("Adr", "Adr.", 1),
            ("Asb", "Asb.", 1),
            ("Bld", "Bld.", 1),
            ("Blv", "Blv.", 1),
            ("Ecz", "Ecz.", 1),
            ("Ank", "Ank.", 1),
        ]
        if is_tdk_profile():
            test_pairs.extend([
                ("halen", "hâlen", 1),
                ("fanilik", "fânilik", 1),
                ("millilik", "millîlik", 1),
                ("halsizlik", "hâlsizlik", 1),
                ("dahiliye", "dâhiliye", 1),
                ("halet", "hâlet", 1),
                ("rükua", "rükûya", 1),
            ])
        self.assertPairsSuggested(test_pairs)

    def test_step20_generalized_and_apostrophe_suggestions(self):
        """Step 20B: generalized stem-prefix REPs, filtered word REPs, and missing-apostrophe REPs rank gold Top-1."""
        test_pairs = [
            # Track 1B generalized stem-prefix REPs
            ("gerçeklefltirilen", "gerçekleştirilen", 1),
            ("oncelikle", "öncelikle", 1),
            ("keşıfet", "keşfet", 1),
            ("ögrencileri", "öğrencileri", 1),
            ("ınsanları", "insanları", 1),
            ("gerçeklestirdi", "gerçekleştirdi", 1),
            # Track 1B precision-filtered word REPs
            ("balikesir", "Balıkesir", 1),
            ("antalyaya", "Antalya'ya", 1),
            ("alanyada", "Alanya'da", 1),
            ("fethiyede", "Fethiye'de", 1),
            ("romanyada", "Romanya'da", 1),
            ("rastgeldiğiniz", "rast geldiğiniz", 1),
            ("tesekürler", "teşekkürler", 1),
            ("televiyon", "televizyon", 1),
            ("elekrik", "elektrik", 1),
            ("ücresiz", "ücretsiz", 1),
            # Track 2C vetted missing-apostrophe REPs
            ("Trabzonsporun", "Trabzonspor'un", 1),
            ("Dostoyevskinin", "Dostoyevski'nin", 1),
            ("Aristotelesin", "Aristoteles'in", 1),
            ("Shakespearein", "Shakespeare'in", 1),
            ("Tolstoyun", "Tolstoy'un", 1),
            ("Bahçeşehirde", "Bahçeşehir'de", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step21_proper_nosuggest_unlock_suggestions(self):
        """Step 21B (Option 3): unlocked high-freq proper nouns suggest gold Top-1 without hijacking 'taha -> daha'."""
        test_pairs = [
            # Tier 1 (cap >= 2000, len >= 5)
            ("Selahattinin", "Selahattin'in", 1),
            ("Çernobilde", "Çernobil'de", 1),
            ("Yeditepede", "Yeditepe'de", 1),
            ("faruk", "Faruk", 1),
            ("tayyip", "Tayyip", 1),
            # Tier 2 (500 <= cap < 2000, len >= 5)
            ("Mozartın", "Mozart'ın", 1),
            ("Çayyolunda", "Çayyolu'nda", 1),
            ("Basmanede", "Basmane'de", 1),
            # Tier 3 (cap >= 500, len == 4)
            ("Tahaya", "Taha'ya", 1),
            ("Saitin", "Sait'in", 1),
            ("Akifin", "Akif'in", 1),
            ("Nurinin", "Nuri'nin", 1),
            ("Fuatın", "Fuat'ın", 1),
            ("Zeusun", "Zeus'un", 1),
            ("Soçide", "Soçi'de", 1),
            ("Ağvada", "Ağva'da", 1),
            # Collision guard: ultra-common lowercase word stays Top-1
            ("taha", "daha", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step22_archaic_hat_and_acronym_suggestions(self):
        """Step 22B: archaic-hat REPs (İslâm -> İslam) and unlocked Title-case acronyms rank Top-1."""
        test_pairs = [
            # Archaic circumflexes -> TDK 2026 unhatted canonical
            ("İslâm", "İslam", 1),
            ("Resûl", "Resul", 1),
            ("resûl", "resul", 1),
            ("Lâkin", "Lakin", 1),
            ("Yâni", "Yani", 1),
            ("Medenî", "Medeni", 1),
            ("İlâhî", "İlahi", 1),
            # Unlocked high-frequency acronyms
            ("Pkk", "PKK", 1),
            ("Fetö", "FETÖ", 1),
            ("Hdp", "HDP", 1),
            ("Sms", "SMS", 1),
            ("Işid", "IŞİD", 1),
            ("İbb", "İBB", 1),
            ("Bıst", "BIST", 1),
            ("Yks", "YKS", 1),
            ("Ohal", "OHAL", 1),
            ("Deaş", "DEAŞ", 1),
            ("Pubg", "PUBG", 1),
            ("Müsiad", "MÜSİAD", 1),
            # Dotted-abbrev collision guard: BNB stays NoSuggest so Bnb. wins
            ("Bnb", "Bnb.", 1),
            ("bnb.", "Bnb.", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step24_spoken_and_compound_suggestions(self):
        """Step 24B: spoken suffix & -yo$ REPs, legacy bug/shadowing fixes, vetted open compounds, and loanword guard."""
        test_pairs = [
            # Spoken suffix & -yo$ Top-1 checks
            ("geliyon", "geliyorsun", 1),
            ("yapıyoz", "yapıyoruz", 1),
            ("bilmiyom", "bilmiyorum", 1),
            ("biliyon", "biliyorsun", 1),
            ("bakıyo", "bakıyor", 1),
            ("acıyo", "acıyor", 1),
            ("arıyo", "arıyor", 1),
            ("ağrıyo", "ağrıyor", 1),
            ("anlatıyo", "anlatıyor", 1),
            ("açılıyo", "açılıyor", 1),
            ("gelicen", "geleceksin", 1),
            ("yapıcan", "yapacaksın", 1),
            # Legacy bug & shadowing fixes
            ("oyüzden", "o yüzden", 1),
            ("nolurr", "ne olur", 1),
            ("nolur", "ne olur", 1),
            ("almıcam", "almayacağım", 1),
            ("ariyom", "arıyorum", 1),
            ("görüyon", "görüyorsun", 1),
            ("bakıyon", "bakıyorsun", 1),
            ("denicem", "deneyeceğim", 1),
            ("bıcak", "bıçak", 1),
            # Vetted spoken & fused open compounds
            ("napıyon", "ne yapıyorsun", 1),
            ("napiyon", "ne yapıyorsun", 1),
            ("napcam", "ne yapacağım", 1),
            ("napcaz", "ne yapacağız", 1),
            ("nehaber", "ne haber", 1),
            ("yapiyo", "yapıyor", 1),
            ("anlatcam", "anlatacağım", 1),
            ("birgün", "bir gün", 1),
            ("birtek", "bir tek", 1),
            ("pekgüzel", "pek güzel", 1),
            ("ikibin", "iki bin", 1),
            ("biryer", "bir yer", 1),
            # Loanword guard (REP ıyon$ iyon unaffected)
            ("aksıyon", "aksiyon", 1),
            ("tansıyon", "tansiyon", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step25_rep_fixes_abbrevs_and_oov_top1(self):
        """Step 25B: Track 1 REP fixes/promotions, Track 3 bare->dotted REPs, Track 4 high-impact Top-1 fixes."""
        test_pairs = [
            # Track 1 fixed & promoted REPs
            ("temelkuran", "temel kural", 1),
            ("emeklı", "emekli", 1),
            ("şemşipaşa", "Şemsi Paşa", 1),
            ("tiktokta", "TikTok'ta", 1),
            ("insuflasyon", "enflasyon", 1),
            ("düşünüyom", "düşünüyorum", 1),
            ("gidiyon", "gidiyorsun", 1),
            ("oyuzden", "o yüzden", 1),
            ("ayçicek", "ayçiçeği", 1),
            ("cikaracak", "çıkaracak", 1),
            ("Atgm", "Atğm.", 1),
            ("istesende", "istesen de", 1),
            ("hükumetimiz", "hükûmetimiz", 1),
            ("gocek", "Göcek", 1),
            ("kavrami", "kavramı", 1),
            ("beenim", "benim", 1),
            # Track 3 bare -> dotted REPs
            ("Ltd", "Ltd.", 1),
            ("Korg", "Korg.", 1),
            ("Bl", "Bl.", 1),
            ("bl", "bl.", 1),
            ("Ort", "Ort.", 1),
            ("huk", "huk.", 2),
            ("fiz", "fiz.", 1),
            ("telg", "telg.", 1),
            ("tic", "tic.", 1),
            ("zool", "zool.", 1),
            ("işl", "işl.", 1),
            # Track 4 high-impact Top-1 fixes
            ("türkiyenin", "Türkiye'nin", 1),
            ("türk", "Türk", 1),
            ("türkçe", "Türkçe", 1),
            ("iphone", "iPhone", 1),
        ]
        self.assertPairsSuggested(test_pairs)

    def test_step26_undotted_abbrevs_and_unshadowed_reps(self):
        """Step 26: bare->dotted abbrev REPs, promoted unshadowed REPs, unlocked proper REPs, and fixed wrong-target REPs."""
        test_pairs = [
            # Option 2A: pure undotted abbreviation REPs
            ("dk", "dk.", 1),
            ("sn", "sn.", 1),
            ("kr", "kr.", 1),
            ("krş", "krş.", 1),
            ("Or", "Or.", 1),
            # Option 2B: 12 promoted unshadowed exact REPs
            ("devami", "devamı", 1),
            ("ıkili", "ikili", 1),
            ("ıkisi", "ikisi", 1),
            ("arasin", "arasın", 1),
            ("yaslarinda", "yaşlarında", 1),
            ("yasamadim", "yaşamadım", 1),
            ("haslanmis", "haşlanmış", 1),
            ("yasiyor", "yaşıyor", 1),
            ("yasiyorum", "yaşıyorum", 1),
            ("kisminin", "kısmının", 1),
            ("cokta", "çok da", 1),
            ("nasilda", "nasıl da", 1),
            # Option 2B: 6 unlocked zero-collision NoSuggest proper nouns
            ("tüvturk", "TÜVTÜRK", 1),
            ("cıtroen", "Citroen", 1),
            ("vagner", "Wagner", 1),
            ("acibadem", "Acıbadem", 1),
            ("abdusselam", "Abdüsselam", 1),
            ("çerkesya", "Çerkesya", 1),
            # Option 2B: fixed wrong-target exact REPs
            ("gorusmek", "görüşmek", 1),
            ("bayılıyom", "bayılıyorum", 1),
            ("olsalarda", "olsalar da", 1),
            ("herşeyimi", "her şeyimi", 1),
            ("istiyon", "istiyorsun", 1),
            ("diyoz", "diyoruz", 1),
            ("aşagıda", "aşağıda", 1),
            ("bahcede", "bahçede", 1),
        ]
        self.assertPairsSuggested(test_pairs)


if __name__ == "__main__":
    unittest.main()
