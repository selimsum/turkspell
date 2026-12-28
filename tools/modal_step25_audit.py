"""
tools/modal_step25_audit.py
===========================
Step 25 — Phase 25A (Review-Only, Zero Benchmark Leakage):
  1. Qwen/Qwen4-35B-A3B-FP8 (H100):
       - Pass 1A (Track 1): audits ALL 7,848 rules in lexicons/extra_rep_rules.json.
       - Pass 1B (Tracks 2B + 3 + 4): audits suspicious common-case proper flags,
         bare undotted abbreviations accepted in TDK, and top 500 FineWeb-2 OOV words.
  2. BILGEM-AI/Bilge-9B-base (L4 pure log-prob ONLY):
       - Scores ALL 5,282 anchored ^word$ REP pairs: logp(rhs) - logp(lhs).
       - Scores Track 4 Qwen4-approved valid_missing_turkish_word & typo_needs_rep
         candidates vs their top Hunspell suggestion / canonical form.

Saves:
  - raw_data/step25_qwen4_audit.json
  - raw_data/step25_bilge_audit.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step25_audit.py
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import modal

app = modal.App("turkspell-step25-audit")
cache_volume = modal.Volume.from_name("turkspell-cache", create_if_missing=True)

qwen4_image = (
    modal.Image.from_registry("vllm/vllm-openai:qwen4")
    .entrypoint([])
    .run_commands(
        "PY=$(command -v python3 || ls /opt/venv/bin/python3 /usr/bin/python3* 2>/dev/null | head -n 1) && "
        "ln -sf \"$PY\" /usr/local/bin/python && "
        "ln -sf \"$PY\" /usr/bin/python && "
        "python -c 'import sys, vllm; print(sys.executable, sys.version, vllm.__version__)'"
    )
    .env({
        "HF_HOME": "/cache/huggingface",
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
)

bilge_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("torch", "transformers>=5", "accelerate", "huggingface-hub>=0.30.0")
    .env({
        "HF_HOME": "/cache/huggingface",
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
)

QWEN_MODEL = "Qwen/Qwen4-35B-A3B-FP8"
BILGE_MODEL = "BILGEM-AI/Bilge-9B-base"

# ── Pass 1A: Track 1 REP rules audit prompt ──────────────────────────────────
REP_SYSTEM_PROMPT = """You are a strict Turkish orthography auditor reviewing Hunspell REP rules (`kind`, `lhs`, `rhs`) per official TDK (Türk Dil Kurumu) Writing Guide (2026) rules.

Note on Hunspell REP syntax:
- `_` in `rhs` represents a space (multi-word replacement, e.g., `bir_şey` = `bir şey`).
- `^word$` = anchored exact word match; `^pre` = prefix; `suf$` = suffix; neither = substring.
- TDK 2026 rules:
  * OPEN compounds: `bir şey`, `her şey`, `hiçbir şey`, `ya da`, `o yüzden`, `bu yüzden`, `şu an`, `şu anda`, `fark etmek`, `terk etmek`, `hak etmek`, `arz etmek`, `söz konusu`, `yanı sıra`, `pek çok`, `her gün`, `bir gün`, `sağ ol`, `hoş geldiniz`, `değil mi`, `ne olur`, `ne oldu`.
  * SOLID words: `birçok`, `birkaç`, `hiçbir`, `herhangi`, `birtakım`, `biraz`.
  * Circumflexes: `resmî`, `millî`, `dinî`, `hâlâ`, `kâr`, `âdeta`, `dâhil`, `lâzım`, `rüzgâr`, `hikâye`, `imkân`, `dükkân`, `kâğıt`, `mekân`, `mahkûm`, `sükût`, `herhâlde`. Archaic unhatted canonicals: `İslam`, `resul`, `lakin`, `yani`, `medeni`, `ilahi`.
  * Proper nouns take apostrophes for case/possessive (`Ahmet'in`, `İstanbul'da`, `Trabzonspor'un`); derived proper nouns do NOT (`Türkçe`, `İstanbullu`, `Atatürkçü`).
  * Colloquial verb contractions are VALID targets to map to standard Turkish (`yapıcam -> yapacağım`, `geliyon -> geliyorsun`, `oluyo -> oluyor`, `almıcam -> almayacağım`, `ariyom -> arıyorum`, `görüyon -> görüyorsun`, `bakıyon -> bakıyorsun`).

For each input object (`id`, `kind`, `lhs`, `rhs`), return a JSON object with exact fields:
- "id": exact input `id`
- "verdict": one of:
  * "valid_keep": accurate, helpful Turkish typo/orthography/dialect/split/apostrophe/abbrev rule.
  * "wrong_target_fix": `lhs` is genuinely a typo/contraction/error, BUT `rhs` is semantically, morphologically, or orthographically WRONG (e.g., wrong negation `^almıcam$ alacağım` -> `almayacağım`, wrong verb `^ariyom$ alıyorum` -> `arıyorum`, wrong person `^görüyon$ görüyor` -> `görüyorsun`, wrong word `micem$ bileceğim`, wrong space/spelling/circumflex, wrong apostrophe). Provide exact Hunspell `rhs` (with `_` for spaces) in `corrected_rhs`.
  * "harmful_or_bogus_remove": `lhs` is already valid standard Turkish, OR the mapping is nonsensical/corrupt/over-broad suffix or substring rule that would harm valid suggestions.
  * "uncertain_review": ambiguous edge case (e.g., valid proper noun vs typo homograph).
- "corrected_rhs": exact fixed `rhs` (using `_` for spaces) when verdict is "wrong_target_fix"; otherwise "".
- "note": concise 3-8 word rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

REP_FEW_SHOT_USER = json.dumps([
    {"id": "rep:1", "kind": "anchored", "lhs": "^herkez$", "rhs": "herkes"},
    {"id": "rep:2", "kind": "anchored", "lhs": "^almıcam$", "rhs": "alacağım"},
    {"id": "rep:3", "kind": "anchored", "lhs": "^ariyom$", "rhs": "alıyorum"},
    {"id": "rep:4", "kind": "anchored", "lhs": "^oyüzden$", "rhs": "yüzden"},
    {"id": "rep:5", "kind": "suffix", "lhs": "micem$", "rhs": "bileceğim"},
], ensure_ascii=False)

REP_FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "rep:1", "verdict": "valid_keep", "corrected_rhs": "", "note": "Common s/z typo for herkes"},
    {"id": "rep:2", "verdict": "wrong_target_fix", "corrected_rhs": "almayacağım", "note": "Drops negation -ma-"},
    {"id": "rep:3", "verdict": "wrong_target_fix", "corrected_rhs": "arıyorum", "note": "Wrong verb alıyorum instead of arıyorum"},
    {"id": "rep:4", "verdict": "wrong_target_fix", "corrected_rhs": "o_yüzden", "note": "Missing o in open phrase"},
    {"id": "rep:5", "verdict": "harmful_or_bogus_remove", "corrected_rhs": "", "note": "Over-broad bogus suffix replacement"},
], ensure_ascii=False)

# ── Pass 1B: Tracks 2B + 3 + 4 audit prompt ──────────────────────────────────
MULTI_SYSTEM_PROMPT = """You are a strict Turkish orthography expert following official TDK (Türk Dil Kurumu) Writing Guide (2026) rules.

Each input JSON object has `id`, `track`, `token`, and track-specific fields. Return a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict":
  * track="track2_proper" (capitalized entry from custom_names currently carrying plain common-case flags without apostrophe):
    - "derived_keep_plain": genuine derived proper noun / nationality / language / ideology / demonym / pluralized term that legitimately inflects without apostrophe (e.g., `Türkçe`, `İstanbullu`, `Atatürkçü`, `Müslüman`, `Hristiyan`, `Osmanlı`, `Fenerbahçeli`).
    - "proper_only_strip_plain": genuine proper name / city / person / brand / organization that MUST require an apostrophe before case suffixes (strip plain common-case flags).
    - "homograph_common_keep": also a genuine lowercase common Turkish noun/adjective (keep plain flags only if lower exists; note it).
  * track="track3_undotted_abbrev" (bare undotted form of a TDK 2026 dotted abbreviation currently accepted as valid):
    - "forbidden_undotted_abbrev": ONLY an abbreviation that TDK requires to carry a period (e.g., `Korg`, `Org`, `Alb`, `Yzb`, `Av`, `Sn`, `Ltd`, `Md`, `dk`, `kr`, `krş`, `vb`, `vs`, `bkz`), NOT a real standalone Turkish word or SI unit.
    - "keep_real_word_or_unit": ALSO a legitimate standalone Turkish word, proper noun, Roman numeral, chemical/SI unit, or valid undotted symbol (e.g., `is`, `as`, `ad`, `ek`, `no`, `cm`, `kg`, `gr` if unit, `atm` if ATM, `db` if dB).
    - "uncertain_review": genuinely ambiguous.
  * track="track4_oov" (high-frequency FineWeb-2 lowercase Turkish word rejected by Turkspell):
    - "valid_missing_turkish_word": legitimate standard Turkish word, valid morphological derivation, or widely established modern/technical term that Turkspell should accept (give canonical form in `canonical`).
    - "proper_noun_needs_cap": genuine proper noun (person, place, brand, org) that should be capitalized (put Title-case form in `canonical`).
    - "typo_needs_rep": clear spelling typo, missing diacritic, fused open compound, or colloquial contraction (put exact TDK 2026 canonical form in `canonical`).
    - "foreign_or_slang_skip": raw English/foreign word, internet slang, spam, username, or garbled OCR/fragment.
- "canonical": canonical TDK 2026 form (for track4_oov), or original `token` if skip/other track.
- "note": brief 3-8 word rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

MULTI_FEW_SHOT_USER = json.dumps([
    {"id": "t2:Osmanlı", "track": "track2_proper", "token": "Osmanlı", "freq": 50000, "leaked_flags": ["B3"], "lower_in_tdk": False},
    {"id": "t2:Turgutlu", "track": "track2_proper", "token": "Turgutlu", "freq": 2000, "leaked_flags": ["B3"], "lower_in_tdk": False},
    {"id": "t3:Korg", "track": "track3_undotted_abbrev", "token": "Korg", "dotted": ["Korg."], "tdk_meaning": "Korgeneral", "freq": 500},
    {"id": "t3:dk", "track": "track3_undotted_abbrev", "token": "dk", "dotted": ["dk."], "tdk_meaning": "Dakika", "freq": 12000},
    {"id": "t4:teşekürler", "track": "track4_oov", "token": "teşekürler", "freq": 5000, "cur_top3": ["teşekkürler"]},
    {"id": "t4:kriptopara", "track": "track4_oov", "token": "kriptopara", "freq": 2500, "cur_top3": ["kripto para"]},
], ensure_ascii=False)

MULTI_FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "t2:Osmanlı", "verdict": "derived_keep_plain", "canonical": "Osmanlı", "note": "Derived dynasty/people noun inflects without apostrophe"},
    {"id": "t2:Turgutlu", "verdict": "proper_only_strip_plain", "canonical": "Turgutlu", "note": "District name requires apostrophe Turgutlu'da"},
    {"id": "t3:Korg", "verdict": "forbidden_undotted_abbrev", "canonical": "Korg.", "note": "TDK military rank abbreviation requires period"},
    {"id": "t3:dk", "verdict": "forbidden_undotted_abbrev", "canonical": "dk.", "note": "TDK requires period for dakika abbreviation"},
    {"id": "t4:teşekürler", "verdict": "typo_needs_rep", "canonical": "teşekkürler", "note": "Missing second k in teşekkürler"},
    {"id": "t4:kriptopara", "verdict": "typo_needs_rep", "canonical": "kripto para", "note": "Open compound written separately"},
], ensure_ascii=False)


def _extract_json_array(text: str) -> list[dict]:
    if not text:
        return []
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, list) else []
    except Exception:
        pass
    m = re.search(r"\[.*\]", text, flags=re.S)
    if not m:
        return []
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, list) else []
    except Exception:
        return []


def _carrier(word: str) -> str:
    return f"Bu cümlede {word} ifadesi doğru kullanılmıştır."


@app.function(
    image=qwen4_image,
    gpu="H100",
    cpu=4.0,
    memory=65536,
    timeout=2400,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def run_qwen4_two_pass(rep_items: list[dict], multi_items: list[dict], batch_size: int = 35) -> dict:
    from vllm import LLM, SamplingParams

    t0 = time.time()
    print(f"[*] Loading {QWEN_MODEL} on H100 (Pass 1A: {len(rep_items):,}, Pass 1B: {len(multi_items):,})...")
    llm = LLM(
        model=QWEN_MODEL,
        dtype="auto",
        max_model_len=8192,
        gpu_memory_utilization=0.90,
        trust_remote_code=True,
    )
    tokenizer = llm.get_tokenizer()
    load_s = time.time() - t0
    print(f"[+] Loaded in {load_s:.1f}s")

    def run_pass(label: str, items: list[dict], sys_p: str, fs_u: str, fs_a: str, bs: int) -> tuple[list[dict], dict]:
        if not items:
            return [], {"total": 0, "returned": 0, "init_partial": 0, "retry_fail": 0, "gen_s": 0.0}

        def build_prompts(batch_items: list[dict], cur_bs: int) -> list[str]:
            prompts = []
            for i in range(0, len(batch_items), cur_bs):
                chunk = batch_items[i : i + cur_bs]
                msgs = [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": fs_u},
                    {"role": "assistant", "content": fs_a},
                    {"role": "user", "content": json.dumps(chunk, ensure_ascii=False)},
                ]
                try:
                    p = tokenizer.apply_chat_template(
                        msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False
                    )
                except TypeError:
                    p = tokenizer.apply_chat_template(
                        msgs, tokenize=False, add_generation_prompt=True
                    )
                prompts.append(p)
            return prompts

        sp = SamplingParams(temperature=0.0, max_tokens=2048)
        t_gen = time.time()
        outputs = llm.generate(build_prompts(items, bs), sp)
        by_id: dict[str, dict] = {}
        for out in outputs:
            for rec in _extract_json_array(out.outputs[0].text):
                if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                    by_id[rec["id"]] = rec

        missing = [it for it in items if it["id"] not in by_id]
        init_partial = len(missing)
        if missing:
            print(f"[*] {label}: Retrying {len(missing)} missing items in batches of 10...")
            for out in llm.generate(build_prompts(missing, 10), sp):
                for rec in _extract_json_array(out.outputs[0].text):
                    if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                        by_id[rec["id"]] = rec
        missing2 = [it for it in items if it["id"] not in by_id]
        if missing2:
            print(f"[*] {label}: Second retry on {len(missing2)} missing items in batches of 5...")
            for out in llm.generate(build_prompts(missing2, 5), sp):
                for rec in _extract_json_array(out.outputs[0].text):
                    if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                        by_id[rec["id"]] = rec
        retry_fail = sum(1 for it in items if it["id"] not in by_id)
        gen_s = time.time() - t_gen
        meta = {
            "total": len(items),
            "returned": len(by_id),
            "init_partial": init_partial,
            "retry_fail": retry_fail,
            "gen_s": round(gen_s, 1),
        }
        print(f"[+] {label} done: {len(by_id)}/{len(items)} (init_partial={init_partial}, retry_fail={retry_fail}) in {gen_s:.1f}s")
        return list(by_id.values()), meta

    rep_res, rep_meta = run_pass("Pass 1A (Track 1 REPs)", rep_items, REP_SYSTEM_PROMPT, REP_FEW_SHOT_USER, REP_FEW_SHOT_ASSISTANT, batch_size)
    multi_res, multi_meta = run_pass("Pass 1B (Tracks 2B/3/4)", multi_items, MULTI_SYSTEM_PROMPT, MULTI_FEW_SHOT_USER, MULTI_FEW_SHOT_ASSISTANT, 25)

    wall_s = time.time() - t0
    est_cost = wall_s * (3.95 / 3600.0)
    print(f"[+] Qwen4 total wall={wall_s:.1f}s est_cost=${est_cost:.4f}")
    return {
        "meta": {
            "model": QWEN_MODEL,
            "gpu": "H100",
            "load_s": round(load_s, 1),
            "wall_s": round(wall_s, 1),
            "est_cost_usd": round(est_cost, 4),
            "pass1a_rep": rep_meta,
            "pass1b_multi": multi_meta,
        },
        "rep_results": rep_res,
        "multi_results": multi_res,
    }


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=2400,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def run_bilge(sentences: list[str], batch_size: int = 128) -> dict:
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    t0 = time.time()
    print(f"[*] Loading {BILGE_MODEL} on L4 for {len(sentences):,} sentences...")
    tokenizer = AutoTokenizer.from_pretrained(BILGE_MODEL)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    model = AutoModelForCausalLM.from_pretrained(
        BILGE_MODEL, dtype=torch.bfloat16, device_map="auto"
    )
    model.eval()
    load_s = time.time() - t0

    t_sc = time.time()
    scores: dict[str, float] = {}
    with torch.no_grad():
        for i in range(0, len(sentences), batch_size):
            batch = sentences[i : i + batch_size]
            enc = tokenizer(
                batch, return_tensors="pt", padding=True, truncation=True, max_length=64
            ).to(model.device)
            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :].float()
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].float()
            log_probs = F.log_softmax(shift_logits, dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            seq_lp = (tok_lp * shift_mask).sum(dim=-1)
            for s, lp in zip(batch, seq_lp.tolist()):
                scores[s] = round(lp, 4)

    score_s = time.time() - t_sc
    wall_s = time.time() - t0
    est_cost = wall_s * (0.80 / 3600.0)
    print(f"[+] Bilge Done: {len(scores):,}/{len(sentences):,} in {score_s:.1f}s (wall={wall_s:.1f}s, est_cost=${est_cost:.4f})")
    return {
        "meta": {
            "model": BILGE_MODEL,
            "gpu": "L4",
            "total_sentences": len(sentences),
            "scored": len(scores),
            "load_s": round(load_s, 1),
            "score_s": round(score_s, 1),
            "wall_s": round(wall_s, 1),
            "est_cost_usd": round(est_cost, 4),
        },
        "scores": scores,
    }


@app.local_entrypoint()
def main() -> None:
    root = Path(__file__).resolve().parent.parent
    q = json.loads((root / "raw_data" / "step25_queue.json").read_text(encoding="utf-8"))

    # Compact payloads for Qwen4 to maximize throughput & JSON reliability
    rep_items = [
        {"id": it["id"], "kind": it["kind"], "lhs": it["lhs"], "rhs": it["rhs"]}
        for it in q["track1_rep_items"]
    ]
    multi_items = (
        list(q["track2"]["suspicious_common_case"])
        + list(q["track3"]["undotted_accepted_items"])
        + list(q["track4_oov_items"])
    )

    print(f"[*] Stage 1: Submitting {len(rep_items):,} Track 1 REPs + {len(multi_items):,} Tracks 2B/3/4 items to Qwen4-35B on H100...")
    qwen_res = run_qwen4_two_pass.remote(rep_items, multi_items)
    qwen_out = root / "raw_data" / "step25_qwen4_audit.json"
    qwen_out.write_text(json.dumps(qwen_res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved {qwen_out} | meta={qwen_res['meta']}")

    # Stage 2: Bilge pure log-prob scoring on ALL anchored ^word$ REP pairs + Track 4 approved items
    words: set[str] = set()
    anchored_pairs = []
    for it in q["track1_rep_items"]:
        if it["kind"] == "anchored":
            src = it["lhs"][1:-1]
            tgt = it["rhs"].replace("_", " ")
            anchored_pairs.append((it["id"], src, tgt))
            words.add(src)
            words.add(tgt)

    # Also include any Qwen4 corrected_rhs for anchored wrong_target_fix
    rep_qmap = {r["id"]: r for r in qwen_res["rep_results"]}
    for rid, src, tgt in anchored_pairs:
        rec = rep_qmap.get(rid)
        if rec and rec.get("verdict") == "wrong_target_fix" and rec.get("corrected_rhs"):
            words.add(rec["corrected_rhs"].replace("_", " "))

    t4_map = {it["id"]: it for it in q["track4_oov_items"]}
    t4_pairs = []
    for rec in qwen_res["multi_results"]:
        rid = rec.get("id", "")
        if rid not in t4_map:
            continue
        v = rec.get("verdict", "")
        if v in ("valid_missing_turkish_word", "typo_needs_rep", "proper_noun_needs_cap"):
            it = t4_map[rid]
            tok = it["token"]
            canon = (rec.get("canonical") or "").strip()
            top1 = it["cur_top3"][0] if it.get("cur_top3") else ""
            words.add(tok)
            if canon:
                words.add(canon)
            if top1:
                words.add(top1)
            t4_pairs.append({"id": rid, "token": tok, "canonical": canon, "top1": top1, "verdict": v})

    sentences = sorted({_carrier(w) for w in words if w})
    print(f"[*] Stage 2: Submitting {len(sentences):,} sentences ({len(anchored_pairs):,} anchored REPs + {len(t4_pairs):,} Track 4 items) to Bilge-9B-base on L4...")
    bilge_res = run_bilge.remote(sentences)
    sc = bilge_res["scores"]

    rep_deltas = {}
    rep_fix_deltas = {}
    for rid, src, tgt in anchored_pairs:
        ls = sc.get(_carrier(src), -999.0)
        lt = sc.get(_carrier(tgt), -999.0)
        rep_deltas[rid] = round(lt - ls, 4)
        rec = rep_qmap.get(rid)
        if rec and rec.get("verdict") == "wrong_target_fix" and rec.get("corrected_rhs"):
            fix_txt = rec["corrected_rhs"].replace("_", " ")
            lf = sc.get(_carrier(fix_txt), -999.0)
            rep_fix_deltas[rid] = round(lf - lt, 4)

    t4_deltas = {}
    for p in t4_pairs:
        ltok = sc.get(_carrier(p["token"]), -999.0)
        lcan = sc.get(_carrier(p["canonical"]), -999.0) if p["canonical"] else None
        ltop = sc.get(_carrier(p["top1"]), -999.0) if p["top1"] else None
        t4_deltas[p["id"]] = {
            "lp_token": ltok,
            "lp_canonical": lcan,
            "lp_top1": ltop,
            "delta_canon_minus_token": round(lcan - ltok, 4) if lcan is not None else None,
            "delta_token_minus_top1": round(ltok - ltop, 4) if ltop is not None else None,
        }

    bilge_out = root / "raw_data" / "step25_bilge_audit.json"
    bilge_out.write_text(
        json.dumps(
            {
                "meta": bilge_res["meta"],
                "rep_deltas": rep_deltas,
                "rep_fix_deltas": rep_fix_deltas,
                "track4_deltas": t4_deltas,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[+] Saved {bilge_out} | meta={bilge_res['meta']}")


if __name__ == "__main__":
    main()
