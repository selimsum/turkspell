#!/usr/bin/env python3
"""Apply Step 23 — Phase 23B high-precision updates idempotently.

Updates lexicons/build_wordlists.json:
  1. step23_non_derived_proper_exceptions (57 vetted Turkish districts, towns,
     neighborhoods, dynasties & root proper names wrongly matched by
     _is_derived_proper_noun)
  2. step23_purge_lowercase_proper_only (77 strictly vetted non-TDK lowercase
     proper-only twin leaks)
  3. proper_harmony_overrides (31 new Bilge+Qwen4 consensus overrides + 3
     revisions to existing overrides)
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD_WORDLISTS_PATH = ROOT / "lexicons" / "build_wordlists.json"

STEP23_NON_DERIVED_EXCEPTIONS = sorted([
    # Districts, towns, neighborhoods, rivers
    "Turgutlu", "Salihli", "Kumluca", "Reyhanlı", "Yahyalı", "Çukurca",
    "Sungurlu", "Ortaca", "Tunca", "Kadirli", "Armutlu", "Çubuklu",
    "Muratlı", "Saruhanlı", "Ömerli", "Kirazlı", "Güllüce", "Gümüşlük",
    "Şirince", "Söğütlü", "Kaleli", "Dağlıca", "Laleli", "Sancaklı",
    "Çanakçı", "Halepçe", "Hıdırlık", "İmranlı", "İsabeyli", "Sincanlı",
    "Kırcali", "Mestanlı", "Hacıbeyli", "Şarlı",
    # Root proper names / dynasties / foreign names
    "Palace", "Alice", "Vinci", "Cumali", "Gazali", "Lance", "Rashica",
    "Rizzoli", "Ilıcalı", "Canikli", "Ataklı", "Özakça", "Bahçekapılı",
    "Ahlatcı", "Gülerce", "Çatlı", "Erkanlı", "Özdemirci", "Özkanca",
    "Çakmakcı", "Akyazıcı", "Özekinci", "Akkoyunlu", "Karakoyunlu", "Karahanlı",
])

STEP23_PURGE_LOWERCASE = sorted([
    # Non-TDK, non-DD acronym/brand lowercase leaks (45)
    "hdmi", "trbet", "ddos", "cysec", "macos", "sertab", "yezid", "rohs",
    "paco", "beın", "ınvestaz", "lidar", "lipa", "ıpsec", "paas", "mfa",
    "ppt", "europol", "pboc", "pttavm", "pubmed", "hipp", "naoh", "msi",
    "caco", "ıaas", "bafin", "ecotsı", "ııot", "bofa", "bthaber", "ledler",
    "epttavm", "kbit", "aplus", "dpos", "gimcat", "ımei", "gaas", "nicd",
    "fcov", "fıfpro", "gtech", "upnp", "zdnet",
    # Non-TDK DD-only indisputable person/city/landmark proper names (32)
    "mahmut", "meral", "melih", "kaan", "selin", "gökçen", "medine", "pekin",
    "atay", "tarhan", "aytaç", "hazal", "eray", "aral", "gürel", "ertem",
    "tiflis", "cavcav", "akdemir", "gencer", "sevr", "hüsrev", "madonna",
    "göcek", "ülgen", "arkın", "laçin", "kapalıçarşı", "akyıldız",
    "vaşington", "suva", "kızılay",
])

STEP23_FRONT_SILENT_E = sorted([
    # 52 Bilge-verified (best=F, silent_e_delta > 0.5)
    "Adele", "Adsense", "Antoine", "Binance", "Blake", "Brigitte", "Cage",
    "Caine", "Cambridge", "Caroline", "Catherine", "Chase", "Claire",
    "Coinbase", "Converse", "Dave", "Diane", "Drake", "Edge", "Elle",
    "Eugene", "Grace", "Greenpeace", "Jake", "Jane", "Kane", "Kate",
    "Lane", "Lille", "Louise", "Maine", "Maybelline", "Megane", "Michelle",
    "Nice", "Oriflame", "Payne", "Pence", "Philippe", "Pierre", "Premiere",
    "Prince", "Shakespeare", "Shane", "ShiftDelete", "Shiftdelete", "Space",
    "State", "Steve", "Tate", "VMware", "Voltaire",
    # 15 classic literary / tech silent-e front stems
    "Baudelaire", "Celine", "Christine", "Cloudflare", "Etienne",
    "FaceTime", "Firebase", "Florence", "Gene", "Jacqueline", "Moliere",
    "Pete", "Reese", "Verne", "iMessage",
])

STEP23_HARMONY_UPDATES = {
    # New vetted Bilge+Qwen4 consensus overrides (31)
    "Vodafone": "O", "Chrome": "O", "PlayStation": "B", "TikTok": "O",
    "Skype": "B", "Geforce": "O", "Oracle": "B", "Claude": "O",
    "Starbucks": "B", "Avengers": "B", "Youtuber": "B", "Razer": "B",
    "Seattle": "B", "Kyle": "B", "Simone": "O", "Valve": "B",
    "GitHub": "B", "Cole": "O", "Kindle": "B", "Louvre": "O",
    "Lacoste": "O", "Onedrive": "B", "Ashton": "B", "Toulouse": "O",
    "Hyde": "B", "Yorkshire": "B", "Loreal": "F", "Gaulle": "U",
    "Frankenstein": "B", "Monster": "B", "Guy": "B",
    # Existing override revisions (3)
    "Simon": "O", "Morrison": "O", "Busbud": "O",
}


def main() -> None:
    old_text = BUILD_WORDLISTS_PATH.read_text(encoding="utf-8")
    bw = json.loads(old_text)

    prev_exc = bw.get("step23_non_derived_proper_exceptions", [])
    bw["step23_non_derived_proper_exceptions"] = STEP23_NON_DERIVED_EXCEPTIONS

    prev_purge = bw.get("step23_purge_lowercase_proper_only", [])
    bw["step23_purge_lowercase_proper_only"] = STEP23_PURGE_LOWERCASE

    prev_se = bw.get("step23_front_silent_e_stems", [])
    bw["step23_front_silent_e_stems"] = STEP23_FRONT_SILENT_E

    pho = bw.setdefault("proper_harmony_overrides", {})
    added_pho = {}
    revised_pho = {}
    for k, v in STEP23_HARMONY_UPDATES.items():
        if k not in pho:
            pho[k] = v
            added_pho[k] = v
        elif pho[k] != v:
            revised_pho[k] = (pho[k], v)
            pho[k] = v

    new_text = json.dumps(bw, ensure_ascii=False, indent=2) + "\n"
    changed = new_text != old_text
    if changed:
        BUILD_WORDLISTS_PATH.write_text(new_text, encoding="utf-8")

    print(
        f"step23_non_derived_proper_exceptions: {len(prev_exc)} -> {len(STEP23_NON_DERIVED_EXCEPTIONS)}"
    )
    print(
        f"step23_purge_lowercase_proper_only: {len(prev_purge)} -> {len(STEP23_PURGE_LOWERCASE)}"
    )
    print(
        f"step23_front_silent_e_stems: {len(prev_se)} -> {len(STEP23_FRONT_SILENT_E)}"
    )
    print(
        f"proper_harmony_overrides: +{len(added_pho)} new, {len(revised_pho)} revised {revised_pho} (total={len(pho)})"
    )
    print(f"changed={changed}")


if __name__ == "__main__":
    main()
