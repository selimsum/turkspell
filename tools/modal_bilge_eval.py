"""
tools/modal_bilge_eval.py
=========================
Minimal-pair log-probability benchmark for BILGEM-AI/Bilge-9B-base on Modal L4.
Evaluates 60 unambiguous Turkish minimal pairs across 4 Turkspell categories:
  1. voicing (15 pairs: Voicing vs NoVoicing)
  2. inverse_harmony (15 pairs: palatal-'l' / inverse harmony)
  3. abbreviations (15 pairs: spoken-reading suffix harmony)
  4. compound_p3sg_and_overgen (15 pairs: -(s)I pronominal n, affix overgeneration, typos)

Prerequisites:
  1. Accept the license at https://huggingface.co/BILGEM-AI/Bilge-9B-base
  2. Create Modal secret: modal secret create huggingface HF_TOKEN=hf_...

Usage:
  modal run tools/modal_bilge_eval.py
"""

import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-bilge-eval")

cache_volume = modal.Volume.from_name("turkspell-cache", create_if_missing=True)

bilge_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "torch",
        "transformers>=5",
        "accelerate",
        "huggingface-hub>=0.30.0",
    )
    .env({
        "HF_HOME": "/cache/huggingface",
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
)

MODEL_ID = "BILGEM-AI/Bilge-9B-base"

# 60 unambiguous Turkish minimal pairs: (category, template, good_form, bad_form)
MINIMAL_PAIRS = [
    # 1. Voicing / NoVoicing (15 pairs)
    ("voicing", "Masadaki {w} dikkatle inceledi.", "kitabı", "kitapı"),
    ("voicing", "Gözlemevindeki dev {w} kurdular.", "teleskobu", "teleskopu"),
    ("voicing", "Kuşun kırılan {w} tedavi ettiler.", "kanadı", "kanatı"),
    ("voicing", "Ailenin en küçük {w} okula başladı.", "çocuğu", "çocuku"),
    ("voicing", "Gökyüzünün eşsiz {w} herkesi büyüledi.", "rengi", "renki"),
    ("voicing", "Bahçedeki yaşlı çınar {w} budadılar.", "ağacı", "ağaçı"),
    ("voicing", "Masanın üzerindeki {w} imzaladı.", "kâğıdı", "kâğıtı"),
    ("voicing", "Toplumun genel {w} üzerine konuştular.", "ahlakı", "ahlağı"),
    ("voicing", "Ülkenin ticaret {w} yeniden düzenlendi.", "hukuku", "hukuğu"),
    ("voicing", "Piknik için hazırladığı {w} arabaya koydu.", "sepeti", "sepedi"),
    ("voicing", "Tarih boyunca güçlü {w} temsil etti.", "devleti", "devledi"),
    ("voicing", "Kargodan gelen {w} hemen açtı.", "paketi", "pakedi"),
    ("voicing", "Başvuru için gerekli {w} teslim etti.", "evrakı", "evrağı"),
    ("voicing", "Öğrencinin bilimsel {w} öğretmenini sevindirdi.", "merakı", "merağı"),
    ("voicing", "Bu toprakların çalışkan {w} zorlukları aştı.", "milleti", "milledi"),
    # 2. Inverse Harmony / Palatal-'l' (15 pairs)
    ("inverse_harmony", "Şişedeki {w} laboratuvarda analiz ettiler.", "alkolü", "alkolu"),
    ("inverse_harmony", "Toplantının başlama {w} biraz ertelendi.", "saati", "saatı"),
    ("inverse_harmony", "Oyundaki baş {w} genç sanatçı üstlendi.", "rolü", "rolu"),
    ("inverse_harmony", "Ülke çıkardığı {w} dış pazara ihraç ediyor.", "petrolü", "petrolu"),
    ("inverse_harmony", "Pilot uçağın {w} tamamen devraldı.", "kontrolü", "kontrolu"),
    ("inverse_harmony", "Çocukluk {w} yıllar sonra gerçek oldu.", "hayali", "hayalı"),
    ("inverse_harmony", "Barışın evrensel {w} olarak kabul edilir.", "sembolü", "sembolu"),
    ("inverse_harmony", "Şehrin geleneksel müzik {w} dün başladı.", "festivali", "festivalı"),
    ("inverse_harmony", "Donanmanın deneyimli {w} törene katıldı.", "amirali", "amiralı"),
    ("inverse_harmony", "Hastanın {w} düzenli olarak atıyordu.", "kalbi", "kalbı"),
    ("inverse_harmony", "Alfabenin ilk {w} tahtaya yazdı.", "harfi", "harfı"),
    ("inverse_harmony", "Sürücünün {w} bir an bile dağılmadı.", "dikkati", "dikkatı"),
    ("inverse_harmony", "Olayın ardındaki {w} kimse gizleyemedi.", "hakikati", "hakikatı"),
    ("inverse_harmony", "Müzeye sergilenen dev {w} getirdiler.", "kristali", "kristalı"),
    ("inverse_harmony", "Hava sıcaklıkları mevsim {w} üzerinde seyretti.", "normali", "normalı"),
    # 3. Abbreviation Suffix Harmony (15 pairs)
    ("abbreviations", "Yeni imla önerisini {w} ilettiler.", "TDK'ye", "TDK'ya"),
    ("abbreviations", "Yurt dışı bileti için {w} başvurdu.", "THY'ye", "THY'ya"),
    ("abbreviations", "Bütçe görüşmeleri bugün {w} devam etti.", "TBMM'de", "TBMM'da"),
    ("abbreviations", "Belgesel çekimleri için {w} ekip geldi.", "TRT'den", "TRT'dan"),
    ("abbreviations", "Yeni yönetmelik {w} resmi sitesinde yayımlandı.", "YÖK'ün", "YÖK'ın"),
    ("abbreviations", "Bu proje {w} desteğiyle hayata geçirildi.", "TÜBİTAK'ın", "TÜBİTAK'in"),
    ("abbreviations", "Uluslararası konferans bu yıl {w} düzenlendi.", "ABD'de", "ABD'da"),
    ("abbreviations", "Türkiye ile {w} ticaret hacmi arttı.", "AB'nin", "AB'nın"),
    ("abbreviations", "Savunma toplantısı için {w} heyet gönderildi.", "NATO'ya", "NATO'ye"),
    ("abbreviations", "Okulların tatil takvimi {w} duyurusunda yer aldı.", "MEB'in", "MEB'ın"),
    ("abbreviations", "Mezunlar buluşması hafta sonu {w} yapıldı.", "ODTÜ'de", "ODTÜ'da"),
    ("abbreviations", "Genç mühendis mezuniyetten sonra {w} girdi.", "ASELSAN'a", "ASELSAN'e"),
    ("abbreviations", "Tarihi kent {w} dünya mirası listesinde.", "UNESCO'nun", "UNESCO'nün"),
    ("abbreviations", "Pazardan aldığımız elma üç {w} biraz fazlaydı.", "kg'dan", "kg'den"),
    ("abbreviations", "Çizimin uzunluğu on beş {w} geçmiyordu.", "cm'yi", "cm'yı"),
    # 4. CompoundP3sg & Overgeneration / Typo Traps (15 pairs)
    ("compound_p3sg_and_overgen", "Yağmurdan sonra çıkan {w} fotoğrafladı.", "gökkuşağını", "gökkuşağıyı"),
    ("compound_p3sg_and_overgen", "Araştırmacılar derin sularda bir {w} görev yaptı.", "denizaltında", "denizaltıda"),
    ("compound_p3sg_and_overgen", "Uzay aracı {w} yolculuğuna devam ediyor.", "yıldızlararasında", "yıldızlararasıda"),
    ("compound_p3sg_and_overgen", "Taze sebzeleri mutfaktaki {w} sakladık.", "buzdolabında", "buzdolabıda"),
    ("compound_p3sg_and_overgen", "Küçük kardeşim mahalledeki {w} eğitim görüyor.", "anaokulunda", "anaokuluda"),
    ("compound_p3sg_and_overgen", "Sporcu yarıştan önce yeni {w} bağladı.", "ayakkabısını", "ayakkabıyı"),
    ("compound_p3sg_and_overgen", "Yazar eski {w} sık sık bahsederdi.", "ilkokulundan", "ilkokuludan"),
    ("compound_p3sg_and_overgen", "Benim tek güvencem hukuk {w} ve adalettir.", "devletim", "devletüm"),
    ("compound_p3sg_and_overgen", "Bu tempoyla çalışırsan kısa sürede başarılı {w}.", "olursun", "olursın"),
    ("compound_p3sg_and_overgen", "Pencereden bakarsan tüm şehri net {w}.", "görürsün", "görürsin"),
    ("compound_p3sg_and_overgen", "Aradığınız kitabı kütüphanenin üst katında {w}.", "bulursunuz", "bulursınız"),
    ("compound_p3sg_and_overgen", "Hastanın dünyayı bulanık {w} doktoru endişelendirdi.", "görmesi", "görmesü"),
    ("compound_p3sg_and_overgen", "Öğretmen sınıftaki tüm {w} şeker dağıttı.", "çocuklara", "cocuklara"),
    ("compound_p3sg_and_overgen", "Sınavdaki bu soruyu dikkatsizlikten {w} çözdüm.", "yanlış", "yalnış"),
    ("compound_p3sg_and_overgen", "Toplantının erken başlayacağını {w} biliyordu.", "herkes", "herkez"),
]


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=1800,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def score_minimal_pairs(pairs: list[tuple[str, str, str, str]], batch_size: int = 16) -> dict:
    """Computes exact sequence log-probabilities under Bilge-9B-base on Modal L4."""
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM)...")

    t0 = time.time()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    model.eval()
    load_time = time.time() - t0
    print(f"  [{MODEL_ID}] Loaded in {load_time:.1f}s")

    sentences = []
    for _, template, good_form, bad_form in pairs:
        sentences.append(template.format(w=good_form))
        sentences.append(template.format(w=bad_form))

    sum_scores = []
    avg_scores = []
    token_counts = []

    t_score = time.time()
    with torch.no_grad():
        for i in range(0, len(sentences), batch_size):
            batch_texts = sentences[i : i + batch_size]
            enc = tokenizer(
                batch_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=256,
            ).to(model.device)

            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :]
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].to(dtype=torch.float32)

            log_probs = F.log_softmax(shift_logits.float(), dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            masked_lp = tok_lp * shift_mask

            seq_sums = masked_lp.sum(dim=-1)
            seq_lens = shift_mask.sum(dim=-1).clamp(min=1.0)
            seq_avgs = seq_sums / seq_lens

            sum_scores.extend(seq_sums.cpu().tolist())
            avg_scores.extend(seq_avgs.cpu().tolist())
            token_counts.extend([int(x) for x in seq_lens.cpu().tolist()])

    score_time = time.time() - t_score

    results = []
    for idx, (cat, template, good_form, bad_form) in enumerate(pairs):
        g_idx = 2 * idx
        b_idx = 2 * idx + 1
        sum_good = sum_scores[g_idx]
        sum_bad = sum_scores[b_idx]
        avg_good = avg_scores[g_idx]
        avg_bad = avg_scores[b_idx]
        delta = sum_good - sum_bad
        results.append({
            "category": cat,
            "template": template,
            "good_form": good_form,
            "bad_form": bad_form,
            "sum_good": round(sum_good, 4),
            "sum_bad": round(sum_bad, 4),
            "delta_sum": round(delta, 4),
            "avg_good": round(avg_good, 4),
            "avg_bad": round(avg_bad, 4),
            "delta_avg": round(avg_good - avg_bad, 4),
            "tokens_good": token_counts[g_idx],
            "tokens_bad": token_counts[b_idx],
            "passed": delta > 0.0,
        })

    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "vram_gb": round(vram, 1),
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 2),
        "total_pairs": len(pairs),
        "results": results,
    }


@app.local_entrypoint()
def main():
    print("=" * 84)
    print(f"TURKSPELL BILGE-9B-BASE MINIMAL-PAIR LOGPROB EVAL ({len(MINIMAL_PAIRS)} Pairs)")
    print("=" * 84)

    try:
        payload = score_minimal_pairs.remote(MINIMAL_PAIRS)
    except Exception as exc:
        print(f"[ERROR] Failed to run Bilge-9B-base evaluation: {exc}")
        print("\nEnsure you have:")
        print("  1. Accepted the license at https://huggingface.co/BILGEM-AI/Bilge-9B-base")
        print("  2. Created the Modal secret: modal secret create huggingface HF_TOKEN=hf_...")
        return

    results = payload["results"]
    by_cat = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r)

    print(
        f"\nModel: {payload['model_id']} | GPU: {payload['gpu']} | "
        f"Load: {payload['load_time_s']}s | Score: {payload['score_time_s']}s"
    )
    print("-" * 84)
    print(f"{'Category':<28} {'Pass':>10} {'Acc':>8} {'Avg Delta':>12}")
    print("-" * 84)

    total_pass = 0
    for cat, items in by_cat.items():
        passed = sum(1 for x in items if x["passed"])
        total_pass += passed
        acc = passed / len(items) * 100
        avg_delta = sum(x["delta_sum"] for x in items) / len(items)
        print(f"{cat:<28} {passed:>4}/{len(items):<5} {acc:>7.1f}% {avg_delta:>+11.3f}")

    overall_acc = total_pass / len(results) * 100
    overall_delta = sum(x["delta_sum"] for x in results) / len(results)
    print("-" * 84)
    print(f"{'OVERALL':<28} {total_pass:>4}/{len(results):<5} {overall_acc:>7.1f}% {overall_delta:>+11.3f}")
    print("=" * 84)

    failures = [r for r in results if not r["passed"]]
    if failures:
        print(f"\nFailed Pairs ({len(failures)}):")
        for f in failures:
            print(
                f"  [{f['category']}] {f['good_form']} vs {f['bad_form']} | "
                f"delta_sum={f['delta_sum']:+.3f} (toks {f['tokens_good']}/{f['tokens_bad']})"
            )

    out_path = Path("raw_data/bilge_eval_results.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"\nFull results saved to {out_path}")
