"""
tools/modal_step11_bilge_verify.py
================================
Step 11 Phase 11A:
Cross-verifies Qwen4 outputs (raw_data/step11_qwen4_results.json) using
BILGEM-AI/Bilge-9B-base on Modal L4 (pure log-probability scoring ONLY in
bfloat16; zero generation / zero chat prompting) across three verification jobs:
  1. Proper-Noun Harmony (12-frame locative+genitive paradigm)
  2. Scientific/Modern Lemma Morphology & Naturalness (harmony & voicing pairs)
  3. Missed Circumflex / Typo / Compound-Split REP minimal pairs

Saves scored results + derived Bilge metrics to raw_data/step11_bilge_verify.json.

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step11_bilge_verify.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

ROOT_DIR = Path(__file__).resolve().parent.parent


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower() if s else ""


def tr_title(s: str) -> str:
    if not s:
        return s
    if s[0] == "i":
        return "İ" + s[1:]
    if s[0] == "ı":
        return "I" + s[1:]
    return s[0].upper() + s[1:]

app = modal.App("turkspell-step11-bilge-verify")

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

LOC_SUFS = ["da", "de", "ta", "te"]
GEN_CONS_SUFS = ["ın", "in", "un", "ün"]
GEN_VOW_SUFS = ["nın", "nin", "nun", "nün"]
ALL_GEN_SUFS = GEN_CONS_SUFS + GEN_VOW_SUFS

VOWEL_TO_HARMONY = {
    "ı": "back_unrounded",
    "i": "front_unrounded",
    "u": "back_rounded",
    "ü": "front_rounded",
}

VOICED_MAP = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}
RE_ENTITY_VALID = re.compile(r"^[A-ZÇĞİÖŞÜÂÎÛ][A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû\-]{1,29}$")
RE_TR_LC = re.compile(r"^[a-zçğıöşüâîû]{3,28}$")
TURKISH_VOWELS = "aeıioöuüâîû"


def _last_vowel(word: str) -> str:
    for ch in reversed(tr_lower(word)):
        if ch in TURKISH_VOWELS:
            return ch
    return ""


def _acc_vowel(last_v: str, inverse_harmony: bool) -> str:
    if inverse_harmony:
        return "ü" if last_v in ("o", "ö", "u", "ü") else "i"
    return {
        "a": "ı", "ı": "ı", "â": "ı",
        "e": "i", "i": "i", "î": "i",
        "o": "u", "u": "u", "û": "u",
        "ö": "ü", "ü": "ü",
    }.get(last_v, "i")


def _gen_suf_to_harmony(suf: str) -> str:
    for ch in suf:
        if ch in VOWEL_TO_HARMONY:
            return VOWEL_TO_HARMONY[ch]
    return "front_unrounded"


def hunspell_accepted(words: list[str], hunspell_bin: str, dict_path: Path) -> set[str]:
    if not words:
        return set()
    accepted: set[str] = set()
    for i in range(0, len(words), 50000):
        chunk = words[i : i + 50000]
        res = subprocess.run(
            [hunspell_bin, "-d", str(dict_path), "-i", "UTF-8", "-G"],
            input="\n".join(chunk) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        accepted.update(line for line in res.stdout.splitlines() if line)
    return accepted


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=2400,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def score_sentences_l4(sentences: list[str], batch_size: int = 128) -> dict:
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(sentences):,} unique sentences...")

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

    n = len(sentences)
    order = sorted(range(n), key=lambda idx: len(sentences[idx]))
    scores_out = [0.0] * n
    total_batches = (n + batch_size - 1) // batch_size

    t_score = time.time()
    processed = 0
    with torch.no_grad():
        for b_idx, start in enumerate(range(0, n, batch_size), 1):
            idxs = order[start : start + batch_size]
            batch_texts = [sentences[i] for i in idxs]
            enc = tokenizer(
                batch_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=40,
            ).to(model.device)

            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :]
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].to(dtype=torch.float32)

            log_probs = F.log_softmax(shift_logits.float(), dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            seq_sums = (tok_lp * shift_mask).sum(dim=-1).cpu().tolist()

            for pos, orig_idx in enumerate(idxs):
                scores_out[orig_idx] = round(seq_sums[pos], 4)

            processed += len(idxs)
            if b_idx % 100 == 0 or b_idx == total_batches:
                elapsed = time.time() - t_score
                rate = processed / elapsed if elapsed > 0 else 0.0
                print(f"  [Batch {b_idx}/{total_batches}] {processed:,}/{n:,} ({rate:.1f} sent/s)", flush=True)

    score_time = time.time() - t_score
    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 1),
        "scores": scores_out,
    }


@app.local_entrypoint()
def main(batch_size: int = 128):
    sys.path.insert(0, str(ROOT_DIR / "build"))
    from build_common import find_hunspell

    hunspell_bin = find_hunspell()
    assert hunspell_bin, "hunspell binary not found"
    dict_path = ROOT_DIR / "dist" / "turkspell-universal" / "tr"

    qwen = json.loads((ROOT_DIR / "raw_data/step11_qwen4_results.json").read_text(encoding="utf-8"))
    qa = qwen["queue_a_results"]
    qb = qwen["queue_b_results"]

    custom_names = json.loads((ROOT_DIR / "lexicons/custom_names.json").read_text(encoding="utf-8"))
    existing_names_lc = {tr_lower(x["lemma"]) for x in custom_names if x.get("lemma")}

    modern_lex = json.loads((ROOT_DIR / "lexicons/modern_turkish_lexicon.json").read_text(encoding="utf-8"))
    existing_modern_lc = {tr_lower(x["lemma"]) for x in modern_lex if x.get("lemma")}

    extra_rep = json.loads((ROOT_DIR / "lexicons/extra_rep_rules.json").read_text(encoding="utf-8"))
    existing_rep_lhs = set()
    for line in extra_rep:
        m = re.match(r"REP\s+\^([^\$]+)\$\s+", line)
        if m:
            existing_rep_lhs.add(m.group(1))

    # -------------------------------------------------------------------------
    # Job 1: Proper-noun harmony verification
    # -------------------------------------------------------------------------
    proper_map: dict[str, dict] = {}
    for r in qa:
        if r.get("confidence") != "high":
            continue
        cat = r.get("category")
        if cat == "proper_noun_foreign" or (cat == "proper_noun_turkish" and r.get("needs_bilge_harmony")):
            can = (r.get("canonical") or r.get("entity") or "").strip()
            if can and RE_ENTITY_VALID.fullmatch(can) and tr_lower(can) not in existing_names_lc:
                proper_map[can] = {
                    "canonical": can,
                    "source_category": cat,
                    "qwen_harmony": r.get("harmony"),
                }
    for r in qb:
        if r.get("confidence") == "high" and r.get("category") == "proper_noun_missed":
            can = (r.get("canonical") or "").strip()
            if can and RE_ENTITY_VALID.fullmatch(can) and tr_lower(can) not in existing_names_lc:
                if can not in proper_map:
                    proper_map[can] = {
                        "canonical": can,
                        "source_category": "proper_noun_missed",
                        "qwen_harmony": None,
                    }

    # Verify proper targets are still unaccepted in canonical casing
    p_acc = hunspell_accepted(list(proper_map.keys()), hunspell_bin, dict_path)
    proper_targets = [v for k, v in proper_map.items() if k not in p_acc]

    # -------------------------------------------------------------------------
    # Job 2: Common / scientific lemma morphology & naturalness verification
    # -------------------------------------------------------------------------
    lemma_map: dict[str, dict] = {}
    for r in qb:
        if r.get("confidence") != "high":
            continue
        cat = r.get("category")
        if cat in ("valid_tdk_compatible_lemma", "valid_universal_loanword"):
            w = tr_lower(r["word"].strip())
            if RE_TR_LC.fullmatch(w) and w not in existing_modern_lc:
                lemma_map[w] = {
                    "lemma": w,
                    "source_category": cat,
                    "pos": r.get("pos") or "Noun",
                    "qwen_attributes": r.get("attributes") or [],
                }
        elif cat == "inflected_of_missing_lemma":
            bl = tr_lower((r.get("base_lemma") or "").strip())
            if RE_TR_LC.fullmatch(bl) and bl not in existing_modern_lc and bl not in lemma_map:
                lemma_map[bl] = {
                    "lemma": bl,
                    "source_category": "rescued_from_inflected",
                    "pos": r.get("pos") or "Noun",
                    "qwen_attributes": r.get("attributes") or [],
                }
    for r in qa:
        if r.get("confidence") == "high" and r.get("category") == "valid_lowercase_or_inflected":
            bl = tr_lower((r.get("base_lemma") or "").strip())
            if RE_TR_LC.fullmatch(bl) and bl not in existing_modern_lc and bl not in lemma_map:
                lemma_map[bl] = {
                    "lemma": bl,
                    "source_category": "rescued_from_queue_a",
                    "pos": "Noun",
                    "qwen_attributes": [],
                }

    # Keep only still-unrecognized lemmas
    l_forms = set(lemma_map.keys()) | {tr_title(w) for w in lemma_map}
    l_acc = hunspell_accepted(sorted(l_forms), hunspell_bin, dict_path)
    lemma_targets = [
        v for w, v in lemma_map.items()
        if w not in l_acc and tr_title(w) not in l_acc
    ]

    # -------------------------------------------------------------------------
    # Job 3: Missed typo / circumflex / compound-split REP pairs
    # -------------------------------------------------------------------------
    rep_candidates: list[dict] = []
    seen_rep_lhs = set()
    all_rep_raw = [("queue_a", x) for x in qa] + [("queue_b", x) for x in qb]
    check_words = set()
    prelim_reps = []
    for src, r in all_rep_raw:
        if r.get("confidence") != "high":
            continue
        cat = r.get("category")
        if cat not in ("missed_typo_or_circumflex", "missed_typo_or_compound_split"):
            continue
        raw_tok = (r.get("entity") or r.get("word") or "").strip()
        corr = " ".join((r.get("correction") or "").split())
        if not raw_tok or not corr:
            continue
        # Compare lowercased raw unless correction is capitalized proper noun
        surface_lhs = raw_tok if corr[0].isupper() else tr_lower(raw_tok)
        rep_lhs = tr_lower(raw_tok)
        if rep_lhs == tr_lower(corr) or surface_lhs == corr:
            continue
        if rep_lhs in existing_rep_lhs or rep_lhs in seen_rep_lhs:
            continue
        seen_rep_lhs.add(rep_lhs)
        check_words.add(surface_lhs)
        check_words.add(rep_lhs)
        for part in corr.split():
            check_words.add(part)
        prelim_reps.append({
            "source": src,
            "category": cat,
            "raw_input": raw_tok,
            "rep_lhs": rep_lhs,
            "surface_lhs": surface_lhs,
            "correction": corr,
        })

    r_acc = hunspell_accepted(sorted(check_words), hunspell_bin, dict_path)
    rep_targets = []
    for item in prelim_reps:
        if item["surface_lhs"] in r_acc or item["rep_lhs"] in r_acc:
            continue
        parts = item["correction"].split()
        if not all(p in r_acc for p in parts):
            continue
        rep_targets.append(item)

    # -------------------------------------------------------------------------
    # Build deduplicated sentence list
    # -------------------------------------------------------------------------
    unique_sentences: list[str] = []
    sent_to_idx: dict[str, int] = {}

    def _add_sent(s: str) -> str:
        if s not in sent_to_idx:
            sent_to_idx[s] = len(unique_sentences)
            unique_sentences.append(s)
        return s

    for t in proper_targets:
        w = t["canonical"]
        for s in LOC_SUFS:
            _add_sent(f"Bu durum {w}'{s} geçerli.")
        for s in ALL_GEN_SUFS:
            _add_sent(f"Şimdi {w}'{s} etkisi büyük.")

    for t in lemma_targets:
        w = t["lemma"]
        pos = t["pos"]
        is_verb = pos == "Verb" and w.endswith(("mak", "mek"))
        if is_verb:
            _add_sent(f"Bu işlemi {w} gerekiyor.")
        else:
            _add_sent(f"Bu çalışmada {w} kavramı incelendi.")
            lv = _last_vowel(w)
            if w[-1] in ("l", "r", "t", "k", "n", "m", "s") and lv in ("a", "o", "u"):
                t["test_harmony"] = True
                _add_sent(f"Bu {w}a bakıldı.")
                _add_sent(f"Bu {w}e bakıldı.")
            if w[-1] in VOICED_MAP:
                t["test_voicing"] = True
                inv_h = "InverseHarmony" in t["qwen_attributes"] or w.endswith(("at", "et", "it", "ot"))
                # Use both back & front or vowel-matched accusative; match stem vowel (+ InverseHarmony)
                v_acc = _acc_vowel(lv, "InverseHarmony" in t["qwen_attributes"])
                voiced_ch = "g" if w.endswith("nk") else VOICED_MAP[w[-1]]
                voiced_form = w[:-1] + voiced_ch + v_acc
                unvoiced_form = w + v_acc
                t["voiced_form"] = voiced_form
                t["unvoiced_form"] = unvoiced_form
                _add_sent(f"Bu {voiced_form} inceledi.")
                _add_sent(f"Bu {unvoiced_form} inceledi.")

    for t in rep_targets:
        _add_sent(f"Bu {t['correction']} çok önemli.")
        _add_sent(f"Bu {t['surface_lhs']} çok önemli.")

    print("=" * 84)
    print("TURKSPELL STEP 11A: BILGE-9B CROSS-VERIFICATION (L4, pure log-prob)")
    print(f"  Job 1 Proper nouns  : {len(proper_targets):,} ({len(proper_targets)*12:,} frames)")
    print(f"  Job 2 Common lemmas : {len(lemma_targets):,}")
    print(f"  Job 3 REP pairs     : {len(rep_targets):,}")
    print(f"  Unique sentences    : {len(unique_sentences):,}")
    print("=" * 84)

    t_wall = time.time()
    res = score_sentences_l4.remote(unique_sentences, batch_size=batch_size)
    wall_s = round(time.time() - t_wall, 1)
    # Modal L4 rate: $0.80/hr = $0.0002222/s
    est_cost = round(wall_s * (0.80 / 3600.0), 4)

    score_map = dict(zip(unique_sentences, res["scores"]))

    # Reconstruct Job 1 results
    proper_out = []
    for t in proper_targets:
        w = t["canonical"]
        loc_scores = {s: score_map[f"Bu durum {w}'{s} geçerli."] for s in LOC_SUFS}
        gen_scores = {s: score_map[f"Şimdi {w}'{s} etkisi büyük."] for s in ALL_GEN_SUFS}
        loc_sorted = sorted(loc_scores.items(), key=lambda kv: -kv[1])
        gen_sorted = sorted(gen_scores.items(), key=lambda kv: -kv[1])
        best_loc, best_loc_val = loc_sorted[0]
        loc_margin = round(best_loc_val - loc_sorted[1][1], 4)
        best_gen, best_gen_val = gen_sorted[0]
        gen_margin = round(best_gen_val - gen_sorted[1][1], 4)
        ends_vowel_sound = best_gen.startswith("n")
        bilge_harmony = _gen_suf_to_harmony(best_gen)
        proper_out.append({
            **t,
            "bilge_harmony": bilge_harmony,
            "ends_vowel_sound": ends_vowel_sound,
            "best_gen": best_gen,
            "gen_margin": gen_margin,
            "best_loc": best_loc,
            "loc_margin": loc_margin,
        })

    # Reconstruct Job 2 results
    lemma_out = []
    for t in lemma_targets:
        w = t["lemma"]
        pos = t["pos"]
        is_verb = pos == "Verb" and w.endswith(("mak", "mek"))
        nat_sent = f"Bu işlemi {w} gerekiyor." if is_verb else f"Bu çalışmada {w} kavramı incelendi."
        item = {
            **t,
            "naturalness_lp": score_map[nat_sent],
            "harmony_delta_front_minus_back": None,
            "voicing_delta_unvoiced_minus_voiced": None,
        }
        if t.get("test_harmony"):
            lp_back = score_map[f"Bu {w}a bakıldı."]
            lp_front = score_map[f"Bu {w}e bakıldı."]
            item["harmony_delta_front_minus_back"] = round(lp_front - lp_back, 4)
        if t.get("test_voicing"):
            lp_v = score_map[f"Bu {t['voiced_form']} inceledi."]
            lp_u = score_map[f"Bu {t['unvoiced_form']} inceledi."]
            item["voicing_delta_unvoiced_minus_voiced"] = round(lp_u - lp_v, 4)
        lemma_out.append(item)

    # Reconstruct Job 3 results
    rep_out = []
    for t in rep_targets:
        lp_corr = score_map[f"Bu {t['correction']} çok önemli."]
        lp_lhs = score_map[f"Bu {t['surface_lhs']} çok önemli."]
        rep_out.append({
            **t,
            "lp_correction": lp_corr,
            "lp_lhs": lp_lhs,
            "delta": round(lp_corr - lp_lhs, 4),
        })

    out_path = ROOT_DIR / "raw_data/step11_bilge_verify.json"
    out_path.write_text(
        json.dumps(
            {
                "model_id": res["model_id"],
                "gpu": res["gpu"],
                "wall_time_s": wall_s,
                "est_cost_usd": est_cost,
                "load_time_s": res["load_time_s"],
                "score_time_s": res["score_time_s"],
                "unique_sentences": len(unique_sentences),
                "proper_results": proper_out,
                "lemma_results": lemma_out,
                "rep_results": rep_out,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    agree_h = sum(1 for x in proper_out if x["qwen_harmony"] and x["qwen_harmony"] == x["bilge_harmony"])
    q_has_h = sum(1 for x in proper_out if x["qwen_harmony"])
    rep_pos = sum(1 for x in rep_out if x["delta"] > 0)
    print(f"\n[DONE] Saved {out_path} in {wall_s}s (~${est_cost:.4f} L4)")
    print(f"  Proper harmony Qwen==Bilge: {agree_h}/{q_has_h} ({agree_h/max(q_has_h,1)*100:.1f}%)")
    print(f"  Lemma count scored: {len(lemma_out):,}")
    print(f"  REP Bilge delta > 0: {rep_pos}/{len(rep_out)} ({rep_pos/max(len(rep_out),1)*100:.1f}%)")
