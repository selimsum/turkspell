"""
tools/modal_step24_qwen4_and_bilge_audit.py
===========================================
Step 24 Phase 24A — Step 3 (Review-Only, Zero Benchmark Leakage):
  1. Qwen/Qwen4-35B-A3B-FP8 (H100): audits ~589 Track 2 OOV spoken-contraction
     and fused 2-word open-compound REP candidates strictly per TDK 2026 rules.
  2. BILGEM-AI/Bilge-9B-base (L4 pure log-prob):
       - Scores every Qwen4-approved Track 2 REP pair: logp(canonical) - logp(typo)
       - Scores a 1,000-stem sample of the dead-stem NoSuggest candidates
         (family_freq == 0, len <= 8, ED<=1) vs their top common neighbor to
         flag any modern Turkish stem that accidentally had family_freq == 0.

Saves:
  - raw_data/step24_qwen4_audit.json
  - raw_data/step24_bilge_audit.json

Usage:
  $env:PYTHONIOENCODING="utf-8"; modal run tools/modal_step24_qwen4_and_bilge_audit.py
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

app = modal.App("turkspell-step24-qwen4-bilge-audit")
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

SYSTEM_PROMPT = """You are a strict Turkish orthography expert following official TDK (Türk Dil Kurumu) Writing Guide (2026) rules.

CRITICAL TDK 2026 COMPOUND RULES:
- SOLID (bitişik): `birçok`, `birkaç`, `hiçbir`, `herhangi`, `birtakım`, `biraz`, `birşey` NO -> `bir şey` is OPEN!
- OPEN (ayrı): `bir şey`, `her şey`, `hiçbir şey`, `ya da`, `o yüzden`, `bu yüzden`, `şu an`, `şu anda`, `fark etmek`, `terk etmek`, `hak etmek`, `arz etmek`, `söz konusu`, `yanı sıra`, `pek çok`, `her gün`, `bir gün`, `bir sürü`, `bir arada`, `sağ ol`, `hoş geldiniz`, `değil mi`, `ne oldu`, `ne olur`, `ne yapıyorsun`.

For each input JSON object (`id`, `track`, `token`, `freq`, `cur_top3`, `guess`), return a JSON array of objects with exact fields:
- "id": exact input `id`
- "verdict":
  * track="spoken_contraction":
    - "safe_spoken_rep": unambiguous colloquial Turkish verb/contraction typo (e.g., `olucak -> olacak`, `oluyo -> oluyor`, `yapıcam -> yapacağım`, `gelicem -> geleceğim`, `bilmiyom -> bilmiyorum`, `napıyon -> ne yapıyorsun`, `bişey -> bir şey`, `değilmi -> değil mi`, `nolur -> ne olur`).
    - "valid_word_or_proper_skip": legitimate Turkish word, place name, brand, or proper noun (e.g., `alsancak`, `kuyucak`, `şişecam`, `göcek`, `kardiyo`, `mayoz`).
    - "junk_skip": spam, foreign word, ambiguous fragment, or wrong correction.
  * track="fused_open_compound":
    - "safe_open_compound_rep": genuine fused 2-word TDK 2026 open compound whose exact canonical form is in "canonical" (e.g., `birgün -> bir gün`, `hergün -> her gün`, `oyüzden -> o yüzden`, `farketmek -> fark etmek`, `sözkonusu -> söz konusu`, `şuanda -> şu anda`, `pekçok -> pek çok`).
    - "should_be_solid_skip": actually a valid solid word (e.g., `birçok`, `hiçbir`, `herhangi`).
    - "valid_word_or_proper_skip": legitimate Turkish/proper/foreign word (NOT a fused open compound).
    - "junk_skip": wrong split, nonsense, or ambiguous.
- "canonical": exact TDK 2026 standard form (space-separated for open compounds, or original token if skip).
- "note": brief 3-7 word TDK rationale.

Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"id": "sp:oluyo", "track": "spoken_contraction", "token": "oluyo", "freq": 2954, "cur_top3": ["oluyor"], "guess": ""},
    {"id": "sp:alsancak", "track": "spoken_contraction", "token": "alsancak", "freq": 6015, "cur_top3": [], "guess": ""},
    {"id": "fc:oyüzden", "track": "fused_open_compound", "token": "oyüzden", "freq": 4000, "cur_top3": ["yüzden"], "guess": "o yüzden"},
    {"id": "fc:hiçbirşey", "track": "fused_open_compound", "token": "hiçbirşey", "freq": 2500, "cur_top3": [], "guess": "hiçbir şey"},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"id": "sp:oluyo", "verdict": "safe_spoken_rep", "canonical": "oluyor", "note": "Colloquial -yo drop of oluyor"},
    {"id": "sp:alsancak", "verdict": "valid_word_or_proper_skip", "canonical": "alsancak", "note": "İzmir district proper noun"},
    {"id": "fc:oyüzden", "verdict": "safe_open_compound_rep", "canonical": "o yüzden", "note": "TDK 2026 open phrase"},
    {"id": "fc:hiçbirşey", "verdict": "safe_open_compound_rep", "canonical": "hiçbir şey", "note": "şey is always written separately"},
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
def run_qwen4(items: list[dict], batch_size: int = 25) -> dict:
    from vllm import LLM, SamplingParams

    t0 = time.time()
    print(f"[*] Loading {QWEN_MODEL} on H100 for {len(items):,} items...")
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

    def build_prompts(batch_items: list[dict], bs: int) -> list[str]:
        prompts = []
        for i in range(0, len(batch_items), bs):
            chunk = batch_items[i : i + bs]
            msgs = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": FEW_SHOT_USER},
                {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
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
    outputs = llm.generate(build_prompts(items, batch_size), sp)
    results_by_id: dict[str, dict] = {}
    for out in outputs:
        for rec in _extract_json_array(out.outputs[0].text):
            if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                results_by_id[rec["id"]] = rec

    missing = [it for it in items if it["id"] not in results_by_id]
    init_partial = len(missing)
    retry_fail = 0
    if missing:
        print(f"[*] Retrying {len(missing)} missing items in batches of 10...")
        for out in llm.generate(build_prompts(missing, 10), sp):
            for rec in _extract_json_array(out.outputs[0].text):
                if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                    results_by_id[rec["id"]] = rec
        retry_fail = sum(1 for it in items if it["id"] not in results_by_id)

    gen_s = time.time() - t_gen
    wall_s = time.time() - t0
    est_cost = wall_s * (3.95 / 3600.0)
    print(f"[+] Qwen4 Done: {len(results_by_id)}/{len(items)} (init_partial={init_partial}, retry_fail={retry_fail}) wall={wall_s:.1f}s est_cost=${est_cost:.4f}")
    return {
        "meta": {
            "model": QWEN_MODEL,
            "gpu": "H100",
            "total_items": len(items),
            "returned": len(results_by_id),
            "init_partial": init_partial,
            "retry_fail": retry_fail,
            "load_s": round(load_s, 1),
            "gen_s": round(gen_s, 1),
            "wall_s": round(wall_s, 1),
            "est_cost_usd": round(est_cost, 4),
        },
        "results": list(results_by_id.values()),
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
    q = json.loads((root / "raw_data" / "step24_queue.json").read_text(encoding="utf-8"))
    items = q["colloquial_and_compound_reps"]
    print(f"[*] Stage 1: Submitting {len(items):,} Track 2 items to Qwen4-35B on H100...")
    qwen_res = run_qwen4.remote(items)
    (root / "raw_data" / "step24_qwen4_audit.json").write_text(
        json.dumps(qwen_res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"[+] Saved step24_qwen4_audit.json | meta={qwen_res['meta']}")

    # Stage 2: Build Bilge sentences for Qwen4-approved Track 2 pairs + top 1,000 dead-stem ED<=1 spoilers
    qmap = {it["id"]: it for it in items}
    rep_pairs = []
    words: set[str] = set()
    for rec in qwen_res["results"]:
        v = rec.get("verdict", "")
        canon = (rec.get("canonical") or "").strip()
        it = qmap.get(rec.get("id", ""))
        if not it or not canon:
            continue
        if v in ("safe_spoken_rep", "safe_open_compound_rep") and canon != it["token"]:
            rep_pairs.append({"id": it["id"], "typo": it["token"], "canonical": canon, "verdict": v})
            words.add(it["token"])
            words.add(canon)

    spoiler_sample = sorted(
        [
            c for c in q["nosuggest_candidates"]
            if c["family_freq"] == 0 and c["len"] <= 8 and c["ed1_neighbor_count"] > 0
        ],
        key=lambda c: -c["ed1_best_neighbor_freq"],
    )[:1000]
    for s in spoiler_sample:
        words.add(s["lemma"])
        words.add(s["ed1_best_neighbor"])

    sentences = sorted({_carrier(w) for w in words if w})
    print(f"[*] Stage 2: Submitting {len(sentences):,} sentences ({len(rep_pairs)} Track 2 pairs + {len(spoiler_sample)} spoiler pairs) to Bilge-9B-base on L4...")
    bilge_res = run_bilge.remote(sentences)
    sc = bilge_res["scores"]

    rep_deltas = {}
    for p in rep_pairs:
        lc = sc.get(_carrier(p["canonical"]), -999.0)
        lt = sc.get(_carrier(p["typo"]), -999.0)
        rep_deltas[p["id"]] = round(lc - lt, 4)

    spoiler_deltas = []
    for s in spoiler_sample:
        ls = sc.get(_carrier(s["lemma"]), -999.0)
        ln = sc.get(_carrier(s["ed1_best_neighbor"]), -999.0)
        spoiler_deltas.append({
            "lemma": s["lemma"],
            "neighbor": s["ed1_best_neighbor"],
            "neighbor_freq": s["ed1_best_neighbor_freq"],
            "delta_neighbor_minus_dead": round(ln - ls, 4),
            "lp_dead": ls,
            "lp_neighbor": ln,
        })

    out_b = root / "raw_data" / "step24_bilge_audit.json"
    out_b.write_text(
        json.dumps(
            {
                "meta": bilge_res["meta"],
                "rep_deltas": rep_deltas,
                "spoiler_deltas": spoiler_deltas,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[+] Saved {out_b} | meta={bilge_res['meta']}")
