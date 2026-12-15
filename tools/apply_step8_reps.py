"""Apply strictly audited Step 8 REP rules (Families A-D) into lexicons/extra_rep_rules.json.

Audit decisions (Phase 8B):
- Family A (Multi-diacritic prefix & suffix patterns): keep all 200/200 rules.
- Family B (Joined-compound splits): keep only the 89/310 hand-audited genuine Turkish splits.
- Family C (Dotted abbreviations): keep 67/107 live rules (drop 38 dead `.$` rules + `^mac$` + `^rus$`).
- Family D (Single-word typos): keep only the 173/399 hand-audited genuine typos & proper-noun fixes.

Idempotent: preserves existing rules in exact order and appends only genuinely new normalized rules.
"""

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPOSED_PATH = ROOT_DIR / "raw_data" / "step8_proposed_reps.json"
EXTRA_REP_PATH = ROOT_DIR / "lexicons" / "extra_rep_rules.json"
SUMMARY_PATH = ROOT_DIR / "raw_data" / "step8_applied_summary.json"

FAMILY_B_ALLOWLIST = [
    # All 11 prefix rules
    "REP ^reklamvere reklam_vere",
    "REP ^oyunseve oyun_seve",
    "REP ^biribiri biri_biri",
    "REP ^hanehalk hane_halk",
    "REP ^teröristbaşı terörist_başı",
    "REP ^mirasbıra miras_bıra",
    "REP ^yurtdisi yurt_dışı",
    "REP ^yolaçtı yol_açtı",
    "REP ^seyahatseve seyahat_seve",
    "REP ^başkanveki başkan_veki",
    "REP ^blokzinc blok_zinc",
    # 78 exact splits
    "REP ^onuda$ onu_da",
    "REP ^ondokuz$ on_dokuz",
    "REP ^köyişleri$ köy_işleri",
    "REP ^bunuda$ bunu_da",
    "REP ^durbakayım$ dur_bakayım",
    "REP ^liselerarası$ liseler_arası",
    "REP ^ortadoğuda$ Orta_Doğu'da",
    "REP ^başsavcıvekili$ başsavcı_vekili",
    "REP ^öylede$ öyle_de",
    "REP ^birebin$ bire_bin",
    "REP ^böylede$ böyle_de",
    "REP ^onbin$ on_bin",
    "REP ^degilde$ değil_de",
    "REP ^fiberoptik$ fiber_optik",
    "REP ^düzcam$ düz_cam",
    "REP ^anagayrimenkulün$ ana_gayrimenkulün",
    "REP ^yeralıyor$ yer_alıyor",
    "REP ^kırkbeş$ kırk_beş",
    "REP ^çipseti$ çip_seti",
    "REP ^enyakın$ en_yakın",
    "REP ^cokta$ çok_da",
    "REP ^hiçbirzaman$ hiçbir_zaman",
    "REP ^heyetlerarası$ heyetler_arası",
    "REP ^bilgievi$ bilgi_evi",
    "REP ^nedemek$ ne_demek",
    "REP ^halkbankası$ Halk_Bankası",
    "REP ^günyüzüne$ gün_yüzüne",
    "REP ^kişibaşı$ kişi_başı",
    "REP ^yolaçan$ yol_açan",
    "REP ^süperlig$ Süper_Lig",
    "REP ^önplana$ ön_plana",
    "REP ^biliminsanları$ bilim_insanları",
    "REP ^heryöne$ her_yöne",
    "REP ^onyedinci$ on_yedinci",
    "REP ^hepbirlikte$ hep_birlikte",
    "REP ^onyıllardır$ on_yıllardır",
    "REP ^hizmetleride$ hizmetleri_de",
    "REP ^ortadogu$ Orta_Doğu",
    "REP ^buana$ bu_ana",
    "REP ^onbinde$ on_binde",
    "REP ^dörtyüz$ dört_yüz",
    "REP ^bahsekonu$ bahse_konu",
    "REP ^herkesde$ herkes_de",
    "REP ^ırklararası$ ırklar_arası",
    "REP ^ikibuçuk$ iki_buçuk",
    "REP ^olduğuda$ olduğu_da",
    "REP ^üçbin$ üç_bin",
    "REP ^ortadoğuya$ Orta_Doğu'ya",
    "REP ^yeralır$ yer_alır",
    "REP ^kartlarıda$ kartları_da",
    "REP ^işçievleri$ işçi_evleri",
    "REP ^rahimağzı$ rahim_ağzı",
    "REP ^ikibinli$ iki_binli",
    "REP ^bakıyorumda$ bakıyorum_da",
    "REP ^gemiadamları$ gemi_adamları",
    "REP ^basbasa$ baş_başa",
    "REP ^bilgievleri$ bilgi_evleri",
    "REP ^oldukçada$ oldukça_da",
    "REP ^kullanıcıadı$ kullanıcı_adı",
    "REP ^kaçtane$ kaç_tane",
    "REP ^ortacizgi$ orta_çizgi",
    "REP ^bahsedeğer$ bahse_değer",
    "REP ^kurumiçi$ kurum_içi",
    "REP ^yediyüz$ yedi_yüz",
    "REP ^futbolseverlerle$ futbol_severlerle",
    "REP ^kaliteside$ kalitesi_de",
    "REP ^yirmibin$ yirmi_bin",
    "REP ^isyerinde$ iş_yerinde",
    "REP ^karbonfiber$ karbon_fiber",
    "REP ^düşünüyorumda$ düşünüyorum_da",
    "REP ^nedersiniz$ ne_dersiniz",
    "REP ^üzerindende$ üzerinden_de",
    "REP ^atıksuyun$ atık_suyun",
    "REP ^altpikseli$ alt_pikseli",
    "REP ^unutmayınki$ unutmayın_ki",
    "REP ^işinsanları$ iş_insanları",
    "REP ^yurtdısı$ yurt_dışı",
    "REP ^şöylede$ şöyle_de",
]

FAMILY_C_DROP = {"REP ^mac$ Mac.", "REP ^rus$ Rus."}

FAMILY_D_ALLOWLIST = [
    "REP ^cafe$ kafe",
    "REP ^ıkili$ ikili",
    "REP ^turkiye$ Türkiye",
    "REP ^osmanli$ Osmanlı",
    "REP ^türkiyeden$ Türkiye'den",
    "REP ^islama$ İslam'a",
    "REP ^antalyada$ Antalya'da",
    "REP ^abdnin$ ABD'nin",
    "REP ^ıste$ işte",
    "REP ^dolaysıyla$ dolayısıyla",
    "REP ^eskisehir$ Eskişehir",
    "REP ^çuraçao$ Curaçao",
    "REP ^akpnin$ AKP'nin",
    "REP ^meraba$ merhaba",
    "REP ^mıdı$ mıydı",
    "REP ^bılgı$ bilgi",
    "REP ^misir$ mısır",
    "REP ^kürdlerin$ Kürtlerin",
    "REP ^rusyaya$ Rusya'ya",
    "REP ^chpnin$ CHP'nin",
    "REP ^ayrca$ ayrıca",
    "REP ^turkıye$ Türkiye",
    "REP ^vagner$ Wagner",
    "REP ^turkiyenin$ Türkiye'nin",
    "REP ^japonyada$ Japonya'da",
    "REP ^fransiz$ Fransız",
    "REP ^suriyeye$ Suriye'ye",
    "REP ^islâmı$ İslam'ı",
    "REP ^suriyedeki$ Suriye'deki",
    "REP ^ıstanbulda$ İstanbul'da",
    "REP ^kadikoy$ Kadıköy",
    "REP ^ıdris$ İdris",
    "REP ^gözel$ güzel",
    "REP ^şayir$ şair",
    "REP ^huseyin$ Hüseyin",
    "REP ^suriyeden$ Suriye'den",
    "REP ^özellike$ özellikle",
    "REP ^türkiyemizin$ Türkiye'mizin",
    "REP ^ınstagramdaki$ Instagram'daki",
    "REP ^yunanistanın$ Yunanistan'ın",
    "REP ^zman$ zaman",
    "REP ^kullarak$ kullanarak",
    "REP ^insalar$ insanlar",
    "REP ^dicem$ diyeceğim",
    "REP ^türkıye$ Türkiye",
    "REP ^turkler$ Türkler",
    "REP ^actim$ açtım",
    "REP ^terceme$ tercüme",
    "REP ^itibarıyle$ itibarıyla",
    "REP ^trabzona$ Trabzon'a",
    "REP ^turkiyeye$ Türkiye'ye",
    "REP ^kovuşturmaçi$ kovuşturmacı",
    "REP ^huseyn$ Hüseyin",
    "REP ^çifçi$ çiftçi",
    "REP ^trkiye$ Türkiye",
    "REP ^findik$ fındık",
    "REP ^azerbaycanda$ Azerbaycan'da",
    "REP ^gonullu$ gönüllü",
    "REP ^yapılabilinir$ yapılabilir",
    "REP ^kucukbakkalköy$ Küçükbakkalköy",
    "REP ^egzost$ egzoz",
    "REP ^aciyor$ açıyor",
    "REP ^akiş$ akış",
    "REP ^aykiri$ aykırı",
    "REP ^dusen$ düşen",
    "REP ^makinasıyla$ makinesiyle",
    "REP ^yapcam$ yapacağım",
    "REP ^mhpnin$ MHP'nin",
    "REP ^agzi$ ağzı",
    "REP ^asyadan$ Asya'dan",
    "REP ^alltaki$ alttaki",
    "REP ^dıgıtal$ dijital",
    "REP ^açsından$ açısından",
    "REP ^kagidi$ kâğıdı",
    "REP ^oturu$ ötürü",
    "REP ^telfon$ telefon",
    "REP ^flemenkçe$ Flamanca",
    "REP ^kaçinci$ kaçıncı",
    "REP ^yarisini$ yarısını",
    "REP ^tbmmde$ TBMM'de",
    "REP ^fayiz$ faiz",
    "REP ^turkçe$ Türkçe",
    "REP ^hrıstiyan$ Hıristiyan",
    "REP ^sodıum$ sodyum",
    "REP ^kavrami$ kavramı",
    "REP ^turizim$ turizm",
    "REP ^tbmmnin$ TBMM'nin",
    "REP ^çikip$ çıkıp",
    "REP ^bulgaristanın$ Bulgaristan'ın",
    "REP ^kocaelide$ Kocaeli'de",
    "REP ^flüoresan$ floresan",
    "REP ^kapisini$ kapısını",
    "REP ^hastasiyim$ hastasıyım",
    "REP ^agzini$ ağzını",
    "REP ^piril$ pırıl",
    "REP ^lüküs$ lüks",
    "REP ^altn$ altın",
    "REP ^fotoğrafğrafları$ fotoğrafları",
    "REP ^acilir$ açılır",
    "REP ^kiliç$ kılıç",
    "REP ^karli$ karlı",
    "REP ^italyaya$ İtalya'ya",
    "REP ^asyaya$ Asya'ya",
    "REP ^cokk$ çok",
    "REP ^filistine$ Filistin'e",
    "REP ^tasir$ taşır",
    "REP ^arasin$ arasın",
    "REP ^belcika$ Belçika",
    "REP ^poliester$ polyester",
    "REP ^şanlıurfaya$ Şanlıurfa'ya",
    "REP ^iile$ ile",
    "REP ^başlıyo$ başlıyor",
    "REP ^hiiç$ hiç",
    "REP ^erzuruma$ Erzurum'a",
    "REP ^muğlada$ Muğla'da",
    "REP ^yonlu$ yönlü",
    "REP ^meyvalar$ meyveler",
    "REP ^cilgin$ çılgın",
    "REP ^kapagi$ kapağı",
    "REP ^fransizca$ Fransızca",
    "REP ^dolayısyla$ dolayısıyla",
    "REP ^ısleri$ işleri",
    "REP ^malatyanin$ Malatya'nın",
    "REP ^azerbaycanın$ Azerbaycan'ın",
    "REP ^çikmis$ çıkmış",
    "REP ^firina$ fırına",
    "REP ^kktcde$ KKTC'de",
    "REP ^soyal$ sosyal",
    "REP ^seçenklr$ seçenekler",
    "REP ^kktcnin$ KKTC'nin",
    "REP ^tvnin$ TV'nin",
    "REP ^ümraniyede$ Ümraniye'de",
    "REP ^japonyanın$ Japonya'nın",
    "REP ^tükiye$ Türkiye",
    "REP ^kabeyi$ Kâbe'yi",
    "REP ^acin$ açın",
    "REP ^düsmani$ düşmanı",
    "REP ^tükçe$ Türkçe",
    "REP ^avustralyada$ Avustralya'da",
    "REP ^myomların$ miyomların",
    "REP ^dnya$ dünya",
    "REP ^cinar$ çınar",
    "REP ^kullanlr$ kullanılır",
    "REP ^kılıçdaroğluna$ Kılıçdaroğlu'na",
    "REP ^döğme$ dövme",
    "REP ^yürürlülüğe$ yürürlüğe",
    "REP ^parıs$ Paris",
    "REP ^avrupasında$ Avrupası'nda",
    "REP ^turklerin$ Türklerin",
    "REP ^miyon$ milyon",
    "REP ^yaşin$ yaşın",
    "REP ^arabistanda$ Arabistan'da",
    "REP ^tarıhı$ tarihi",
    "REP ^etyorum$ ediyorum",
    "REP ^asir$ asır",
    "REP ^etyoloji$ etiyoloji",
    "REP ^abdulrahman$ Abdurrahman",
    "REP ^kisik$ kısık",
    "REP ^sacli$ saçlı",
    "REP ^gunaydin$ günaydın",
    "REP ^buyu$ büyü",
    "REP ^mealına$ mealine",
    "REP ^ginko$ ginkgo",
    "REP ^guldum$ güldüm",
    "REP ^optum$ öptüm",
    "REP ^futuristik$ fütüristik",
    "REP ^icerde$ içeride",
    "REP ^tklayn$ tıklayın",
    "REP ^iranı$ İran'ı",
    "REP ^rusyayı$ Rusya'yı",
    "REP ^ıkisi$ ikisi",
    "REP ^katalunya$ Katalonya",
    "REP ^viza$ vize",
]


def _normalize_rep(rule: str) -> str:
    s = rule.strip()
    while s.startswith("REP "):
        s = s[4:].strip()
    return f"REP {s}"


def main() -> None:
    with open(PROPOSED_PATH, "r", encoding="utf-8") as f:
        proposed = json.load(f)
    families = proposed["families"]

    with open(EXTRA_REP_PATH, "r", encoding="utf-8") as f:
        existing_rules = json.load(f)

    # Family A: keep all 200
    fam_a_raw = families["A_diacritic_patterns"]
    fam_a = [_normalize_rep(x["rule"]) for x in fam_a_raw]

    # Family B: assert every allowlist entry is present in proposed Family B
    fam_b_map = {_normalize_rep(x["rule"]) for x in families["B_compound_splits"]}
    missing_b = [r for r in FAMILY_B_ALLOWLIST if _normalize_rep(r) not in fam_b_map]
    assert not missing_b, f"Missing from proposed Family B: {missing_b}"
    assert len(set(FAMILY_B_ALLOWLIST)) == len(FAMILY_B_ALLOWLIST), "Duplicate in FAMILY_B_ALLOWLIST"
    fam_b = [_normalize_rep(r) for r in FAMILY_B_ALLOWLIST]

    # Family C: drop trailing `.$` dead patterns and `^mac$` / `^rus$`
    fam_c_raw = families["C_dotted_abbrevs"]
    fam_c = []
    fam_c_dropped_dot = []
    fam_c_dropped_ambig = []
    for x in fam_c_raw:
        rn = _normalize_rep(x["rule"])
        src = rn.split()[1]
        if src.endswith(".$"):
            fam_c_dropped_dot.append(rn)
        elif rn in FAMILY_C_DROP:
            fam_c_dropped_ambig.append(rn)
        else:
            fam_c.append(rn)

    # Family D: assert every allowlist entry is present in proposed Family D
    fam_d_map = {_normalize_rep(x["rule"]) for x in families["D_top_single_typos"]}
    missing_d = [r for r in FAMILY_D_ALLOWLIST if _normalize_rep(r) not in fam_d_map]
    assert not missing_d, f"Missing from proposed Family D: {missing_d}"
    assert len(set(FAMILY_D_ALLOWLIST)) == len(FAMILY_D_ALLOWLIST), "Duplicate in FAMILY_D_ALLOWLIST"
    fam_d = [_normalize_rep(r) for r in FAMILY_D_ALLOWLIST]

    existing_norm = {_normalize_rep(r) for r in existing_rules}
    seen_new = set()
    to_append = []
    per_family_added = {}

    for label, rules in [
        ("A_diacritic_patterns", fam_a),
        ("B_compound_splits", fam_b),
        ("C_dotted_abbrevs", fam_c),
        ("D_top_single_typos", fam_d),
    ]:
        added = 0
        for r in rules:
            if r not in existing_norm and r not in seen_new:
                seen_new.add(r)
                to_append.append(r)
                added += 1
        per_family_added[label] = added

    updated_rules = existing_rules + to_append
    with open(EXTRA_REP_PATH, "w", encoding="utf-8") as f:
        json.dump(updated_rules, f, ensure_ascii=False, indent=2)
        f.write("\n")

    summary = {
        "existing_before": len(existing_rules),
        "total_appended": len(to_append),
        "total_after": len(updated_rules),
        "proposed_counts": {
            "A_diacritic_patterns": len(fam_a_raw),
            "B_compound_splits": len(families["B_compound_splits"]),
            "C_dotted_abbrevs": len(fam_c_raw),
            "D_top_single_typos": len(families["D_top_single_typos"]),
            "total": len(fam_a_raw) + len(families["B_compound_splits"]) + len(fam_c_raw) + len(families["D_top_single_typos"]),
        },
        "audited_kept_counts": {
            "A_diacritic_patterns": len(fam_a),
            "B_compound_splits": len(fam_b),
            "C_dotted_abbrevs": len(fam_c),
            "D_top_single_typos": len(fam_d),
            "total": len(fam_a) + len(fam_b) + len(fam_c) + len(fam_d),
        },
        "dropped_counts": {
            "A_diacritic_patterns": len(fam_a_raw) - len(fam_a),
            "B_compound_splits": len(families["B_compound_splits"]) - len(fam_b),
            "C_dotted_abbrevs_dead_dot": len(fam_c_dropped_dot),
            "C_dotted_abbrevs_ambig": len(fam_c_dropped_ambig),
            "D_top_single_typos": len(families["D_top_single_typos"]) - len(fam_d),
        },
        "appended_per_family": per_family_added,
    }
    with open(SUMMARY_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
