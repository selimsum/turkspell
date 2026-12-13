"""
tools/modal_step3_qwen4_typos.py
================================
Phase 3B of Turkspell Step 3:
Runs Qwen/Qwen4-35B-A3B-FP8 via vLLM on Modal H100 (64 GiB host RAM for PLE offload)
over the 10,000-word priority queue (raw_data/step3_qwen4_queue.json) in checkpointed
chunks, saving structured adjudications to raw_data/step3_qwen4_adjudicated.json.

Usage:
  modal run tools/modal_step3_qwen4_typos.py
  modal run tools/modal_step3_qwen4_typos.py --chunk-size 5000 --max-items 10000
"""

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

app = modal.App("turkspell-step3-qwen4-typos")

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

MODEL_ID = "Qwen/Qwen4-35B-A3B-FP8"

SYSTEM_PROMPT = """You are an expert Turkish lexicographer and spell-check adjudicator following strict TDK (Türk Dil Kurumu) orthography.
For each input item (word, current Hunspell Top-3 suggestions, and optional sentence snippets), return a JSON array of objects with exact fields:
- "word": exact input word
- "category": one of:
  * "typo": spelling/keyboard/letter-drop/transposition error (e.g., "orjinal" -> "orijinal", "yanlız" -> "yalnız")
  * "ascii_diacritic": valid Turkish word written with ASCII/missing diacritics (ç/ğ/ı/ö/ş/ü) (e.g., "klonlanmis" -> "klonlanmış", "varmis" -> "varmış", "korumayacagini" -> "korumayacağını")
  * "circumflex": TDK-strict missing circumflex (â/î/û) (e.g., "mahkum" -> "mahkûm", "kağıt" -> "kâğıt", "hikaye" -> "hikâye")
  * "merged_clitic": missing space before clitic de/da, ki, mı/mi/mu/mü (e.g., "varmı" -> "var mı", "bencede" -> "bence de", "demekki" -> "demek ki")
  * "merged_compound": compounds or auxiliary verbs written together against TDK rules (e.g., "terketti" -> "terk etti", "herşey" -> "her şey")
  * "colloquial": spoken contraction (e.g., "yazcam" -> "yazacağım", "yapıcam" -> "yapacağım", "gelcem" -> "geleceğim")
  * "valid_missing_turkish": genuinely valid standard TDK/Turkish word that the spellchecker simply lacks ("correction": null)
  * "proper_or_brand": proper noun, person/place name, acronym, or brand ("correction": null)
  * "foreign_or_noise": English/foreign word, URL/HTML/code fragment, spam, or gibberish ("correction": null)
- "correction": exact TDK corrected Turkish string (use spaces for split clitics/compounds), or null for valid_missing_turkish / proper_or_brand / foreign_or_noise.
- "confidence": "high", "medium", or "low".

CRITICAL RULES:
- NEVER translate foreign/English words into Turkish ("email", "online", "system", "login" -> "foreign_or_noise", correction: null).
- Distinguish "varmis" -> "varmış" (ascii_diacritic) vs "varmı" -> "var mı" (merged_clitic).
- If Hunspell Top-3 already contains the right correction, you may select/refine it; if all Top-3 are wrong, provide the exact TDK correction.
- Respond ONLY with a valid JSON array. No markdown fences, no commentary."""

FEW_SHOT_USER = json.dumps([
    {"word": "orjinal", "hunspell_top3": ["orijinal"], "snippets": []},
    {"word": "klonlanmis", "hunspell_top3": ["klonlanmak", "klonlan"], "snippets": ["Koyun Dolly ilk klonlanmis memelidir."]},
    {"word": "mahkum", "hunspell_top3": ["mahkûm"], "snippets": ["Sanık ömür boyu mahkum edildi."]},
    {"word": "varmis", "hunspell_top3": [], "snippets": ["Orada kimse varmis gibi duruyordu."]},
    {"word": "varmı", "hunspell_top3": ["var mı", "varmı"], "snippets": ["Bugün ders varmı?"]},
    {"word": "terketti", "hunspell_top3": [], "snippets": ["Maçı yarıda terketti."]},
    {"word": "yazcam", "hunspell_top3": ["yazca", "azcam"], "snippets": ["Yarın sana mesaj yazcam."]},
    {"word": "email", "hunspell_top3": ["emai", "emil"], "snippets": ["Lütfen email adresinizi girin."]},
    {"word": "instagram", "hunspell_top3": [], "snippets": ["Bizi instagram üzerinden takip edin."]},
], ensure_ascii=False)

FEW_SHOT_ASSISTANT = json.dumps([
    {"word": "orjinal", "category": "typo", "correction": "orijinal", "confidence": "high"},
    {"word": "klonlanmis", "category": "ascii_diacritic", "correction": "klonlanmış", "confidence": "high"},
    {"word": "mahkum", "category": "circumflex", "correction": "mahkûm", "confidence": "high"},
    {"word": "varmis", "category": "ascii_diacritic", "correction": "varmış", "confidence": "high"},
    {"word": "varmı", "category": "merged_clitic", "correction": "var mı", "confidence": "high"},
    {"word": "terketti", "category": "merged_compound", "correction": "terk etti", "confidence": "high"},
    {"word": "yazcam", "category": "colloquial", "correction": "yazacağım", "confidence": "high"},
    {"word": "email", "category": "foreign_or_noise", "correction": None, "confidence": "high"},
    {"word": "instagram", "category": "proper_or_brand", "correction": None, "confidence": "high"},
], ensure_ascii=False)


def extract_json_array(text: str):
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"```(?:json)?\s*", "", text).strip()
    start = text.find("[")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "[":
            depth += 1
        elif text[i] == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    return None
    return None


@app.function(
    image=qwen4_image,
    gpu="H100",
    cpu=4.0,
    memory=65536,
    timeout=3600,
    volumes={"/cache": cache_volume},
)
def adjudicate_chunk(items: list[dict], batch_size: int = 20) -> dict:
    """Runs Qwen4-35B-A3B-FP8 continuous-batched adjudication on Modal H100."""
    import torch
    from vllm import LLM, SamplingParams

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(items):,} words...")

    t0 = time.time()
    llm_kwargs = {
        "model": MODEL_ID,
        "max_model_len": 8192,
        "gpu_memory_utilization": 0.90,
        "trust_remote_code": True,
        "language_model_only": True,
        "enable_prefix_caching": True,
        "enforce_eager": False,
    }
    try:
        llm = LLM(**llm_kwargs)
    except Exception as exc:
        print(f"  [WARN] CUDA graph / init failed ({exc}); retrying with enforce_eager=True...")
        llm_kwargs["enforce_eager"] = True
        llm = LLM(**llm_kwargs)

    load_time = time.time() - t0
    print(f"  [{MODEL_ID}] Loaded in {load_time:.1f}s")

    all_conversations = []
    for i in range(0, len(items), batch_size):
        batch_payload = [
            {
                "word": it["word"],
                "hunspell_top3": it.get("hunspell_top3", [])[:3],
                "snippets": [s[:120] for s in it.get("snippets", [])[:2]],
            }
            for it in items[i : i + batch_size]
        ]
        all_conversations.append([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": FEW_SHOT_USER},
            {"role": "assistant", "content": FEW_SHOT_ASSISTANT},
            {"role": "user", "content": json.dumps(batch_payload, ensure_ascii=False)},
        ])

    sampling_params = SamplingParams(temperature=0.0, max_tokens=2560)
    t_gen = time.time()
    try:
        outputs = llm.chat(
            messages=all_conversations,
            sampling_params=sampling_params,
            chat_template_kwargs={"enable_thinking": False},
        )
    except TypeError:
        outputs = llm.chat(
            messages=all_conversations,
            sampling_params=sampling_params,
        )
    gen_time = time.time() - t_gen

    results = []
    parse_failures = 0
    for b_idx, out in enumerate(outputs, 1):
        resp = out.outputs[0].text
        parsed = extract_json_array(resp)
        if parsed and isinstance(parsed, list):
            for obj in parsed:
                if isinstance(obj, dict) and obj.get("word"):
                    results.append(obj)
        else:
            parse_failures += 1
            print(f"  [WARN] Batch {b_idx}/{len(outputs)} JSON parse failed.")

    wps = round(len(items) / gen_time, 2) if gen_time > 0 else 0.0
    print(
        f"[OK] Chunk complete: {len(results):,}/{len(items):,} items in {gen_time:.1f}s "
        f"({wps} words/s, parse_failures={parse_failures}/{len(outputs)})"
    )
    return {
        "model_id": MODEL_ID,
        "load_time_s": round(load_time, 1),
        "gen_time_s": round(gen_time, 1),
        "words_per_sec": wps,
        "parse_failures": parse_failures,
        "total_batches": len(outputs),
        "results": results,
    }


@app.local_entrypoint()
def main(chunk_size: int = 5000, batch_size: int = 20, max_items: int = 10000):
    queue_path = Path("raw_data/step3_qwen4_queue.json")
    out_path = Path("raw_data/step3_qwen4_adjudicated.json")

    with open(queue_path, encoding="utf-8") as f:
        queue_items = json.load(f)["items"][:max_items]

    # Resume from checkpoint if already partially completed
    existing_by_word = {}
    chunk_stats = []
    if out_path.exists():
        try:
            prev = json.loads(out_path.read_text(encoding="utf-8"))
            for r in prev.get("results", []):
                if isinstance(r, dict) and r.get("word"):
                    existing_by_word[r["word"]] = r
            chunk_stats = prev.get("chunk_stats", [])
            print(f"[*] Resuming from {len(existing_by_word):,} already adjudicated items.")
        except Exception:
            pass

    remaining = [it for it in queue_items if it["word"] not in existing_by_word]
    print("=" * 88)
    print(f"TURKSPELL STEP 3B: QWEN4-35B-A3B-FP8 ADJUDICATION ({len(remaining):,} remaining / {len(queue_items):,} total)")
    print("=" * 88)

    for start in range(0, len(remaining), chunk_size):
        chunk = remaining[start : start + chunk_size]
        chunk_num = start // chunk_size + 1
        print(f"\n>>> Submitting Chunk {chunk_num} ({len(chunk):,} words)...")
        res = adjudicate_chunk.remote(chunk, batch_size=batch_size)
        for obj in res["results"]:
            existing_by_word[obj["word"]] = obj
        chunk_stats.append({k: v for k, v in res.items() if k != "results"})

        ordered_results = [existing_by_word[it["word"]] for it in queue_items if it["word"] in existing_by_word]
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "model_id": MODEL_ID,
                    "total_adjudicated": len(ordered_results),
                    "chunk_stats": chunk_stats,
                    "results": ordered_results,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
        print(f"  [CHECKPOINT] Saved {len(ordered_results):,} items to {out_path}")

    print("\n[DONE] Step 3B adjudication complete.")
