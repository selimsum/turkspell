"""
tools/modal_step1_bilge_score.py
================================
Phase 1B of Turkspell Step 1:
Scores high-value ambiguous/disputed active tr.dic stems and abbreviations with
BILGEM-AI/Bilge-9B-base on Modal L4, combines:
  1. Current Hunspell acceptance
  2. Full 30-shard FineWeb-2 empirical inflection evidence
  3. Bilge-9B-base minimal-pair log-probability margins
and writes:
  - raw_data/step1_bilge_scores.json
  - raw_data/step1_audit_report.json
  - reports/step1_corpus_and_bilge_audit.md

Usage:
  modal run tools/modal_step1_bilge_score.py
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

app = modal.App("turkspell-step1-bilge-score")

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


@app.function(
    image=bilge_image,
    gpu="L4",
    cpu=2.0,
    memory=32768,
    timeout=2400,
    volumes={"/cache": cache_volume},
    secrets=[modal.Secret.from_name("huggingface")],
)
def score_sentences_l4(sentences: list[str], batch_size: int = 64) -> dict:
    """Computes exact sequence log-prob sums under Bilge-9B-base on Modal L4."""
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu_name = torch.cuda.get_device_name(0)
    vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[*] Loading {MODEL_ID} on {gpu_name} ({vram:.0f} GB VRAM) for {len(sentences):,} sentences...")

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

    sum_scores = []
    t_score = time.time()
    total_batches = (len(sentences) + batch_size - 1) // batch_size

    with torch.no_grad():
        for b_idx, i in enumerate(range(0, len(sentences), batch_size), 1):
            batch_texts = sentences[i : i + batch_size]
            enc = tokenizer(
                batch_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=48,
            ).to(model.device)

            logits = model(**enc).logits
            shift_logits = logits[:, :-1, :]
            shift_labels = enc["input_ids"][:, 1:]
            shift_mask = enc["attention_mask"][:, 1:].to(dtype=torch.float32)

            log_probs = F.log_softmax(shift_logits.float(), dim=-1)
            tok_lp = log_probs.gather(-1, shift_labels.unsqueeze(-1)).squeeze(-1)
            seq_sums = (tok_lp * shift_mask).sum(dim=-1)
            sum_scores.extend(seq_sums.cpu().tolist())

            if b_idx % 50 == 0 or b_idx == total_batches:
                elapsed = time.time() - t_score
                rate = len(sum_scores) / elapsed if elapsed > 0 else 0
                print(f"  [Batch {b_idx}/{total_batches}] {len(sum_scores):,}/{len(sentences):,} ({rate:.1f} sent/s)")

    score_time = time.time() - t_score
    return {
        "model_id": MODEL_ID,
        "gpu": gpu_name,
        "load_time_s": round(load_time, 1),
        "score_time_s": round(score_time, 1),
        "scores": [round(s, 4) for s in sum_scores],
    }


def _corpus_disagrees_with_hunspell(rec: dict) -> tuple[bool, str]:
    """Checks if FineWeb-2 corpus majority (total >= 5, ratio >= 0.70) disagrees with Hunspell."""
    ca, cb = rec["count_A"], rec["count_B"]
    tot = ca + cb
    ha0, hb0 = rec["hunspell_A"][0], rec["hunspell_B"][0]
    if tot < 5:
        return False, "low_freq"
    ratio_a = ca / tot
    if ratio_a >= 0.70 and (not ha0 or (hb0 and not ha0)):
        return True, "corpus_prefers_A"
    if (1.0 - ratio_a) >= 0.70 and (not hb0 or (ha0 and not hb0)):
        return True, "corpus_prefers_B"
    if tot >= 10 and ratio_a >= 0.85 and ha0 and hb0:
        return True, "hunspell_overaccepts_B"
    if tot >= 10 and (1.0 - ratio_a) >= 0.85 and ha0 and hb0:
        return True, "hunspell_overaccepts_A"
    if not ha0 and not hb0 and tot >= 5:
        return True, "hunspell_rejects_both"
    return False, "aligned"


def _select_candidates(evidence: dict) -> dict:
    """Selects up to 6,000 voicing, 2,500 inverse_harmony, 2,500 compound_p3sg, and 2,500 abbrevs."""
    # 1. Voicing (cap 6,000)
    v_disagree = []
    v_colab = []
    v_rest = []
    for rec in evidence["voicing"]:
        dis, reason = _corpus_disagrees_with_hunspell(rec)
        tot = rec["count_A"] + rec["count_B"]
        rec_copy = {**rec, "disagree_reason": reason}
        if dis:
            v_disagree.append(rec_copy)
        elif rec.get("in_colab"):
            v_colab.append(rec_copy)
        elif tot < 20 and rec["stem_freq"] > 0:
            v_rest.append(rec_copy)

    v_disagree.sort(key=lambda r: -(r["count_A"] + r["count_B"] + r["stem_freq"]))
    v_colab.sort(key=lambda r: -(r["count_A"] + r["count_B"] + r["stem_freq"]))
    v_rest.sort(key=lambda r: -r["stem_freq"])
    voicing_sel = (v_disagree + v_colab + v_rest)[:6000]

    # 2. InverseHarmony (cap 2,500)
    ih_disagree = []
    ih_back_l = []
    ih_colab_or_active = []
    for rec in evidence["inverse_harmony"]:
        dis, reason = _corpus_disagrees_with_hunspell(rec)
        rec_copy = {**rec, "disagree_reason": reason}
        if dis:
            ih_disagree.append(rec_copy)
        elif rec.get("is_back_l"):
            ih_back_l.append(rec_copy)
        elif rec.get("in_colab") or rec["count_A"] >= 2:
            ih_colab_or_active.append(rec_copy)

    ih_disagree.sort(key=lambda r: -(r["count_A"] + r["count_B"] + r["stem_freq"]))
    ih_back_l.sort(key=lambda r: -(r["count_A"] + r["count_B"] + r["stem_freq"]))
    ih_colab_or_active.sort(key=lambda r: -(r["count_A"] + r["stem_freq"]))
    inverse_sel = (ih_disagree + ih_back_l + ih_colab_or_active)[:2500]

    # 3. CompoundP3sg (cap 2,500)
    p3_disagree = []
    p3_other = []
    for rec in evidence["compound_p3sg"]:
        dis, reason = _corpus_disagrees_with_hunspell(rec)
        rec_copy = {**rec, "disagree_reason": reason}
        if dis:
            p3_disagree.append(rec_copy)
        elif rec.get("in_colab") or rec["count_A"] >= 2:
            p3_other.append(rec_copy)

    p3_disagree.sort(key=lambda r: -(r["count_A"] + r["count_B"] + r["stem_freq"]))
    p3_other.sort(key=lambda r: -(r["count_A"] + r["stem_freq"]))
    p3sg_sel = (p3_disagree + p3_other)[:2500]

    # 4. Abbreviations (cap 2,500, non-dotted len >= 2)
    ab_tdk = []
    ab_other = []
    for rec in evidence["abbreviations"]:
        a = rec["abbrev"]
        if "." in a or "'" in a or len(a) < 2:
            continue
        if rec.get("in_tdk"):
            ab_tdk.append(rec)
        else:
            ab_other.append(rec)

    ab_tdk.sort(key=lambda r: -(r["total_inflected_freq"] + r["bare_freq"]))
    ab_other.sort(key=lambda r: -(r["total_inflected_freq"] + r["bare_freq"]))
    abbrev_sel = (ab_tdk + ab_other)[:2500]

    return {
        "voicing": voicing_sel,
        "inverse_harmony": inverse_sel,
        "compound_p3sg": p3sg_sel,
        "abbreviations": abbrev_sel,
    }


def _synthesize_and_report(evidence: dict, selected: dict, scores: list[float], meta: dict):
    """Aligns Bilge-9B-base scores with corpus evidence and Hunspell, writes JSON + Markdown report."""
    idx = 0
    scored_pairs = {"voicing": [], "inverse_harmony": [], "compound_p3sg": [], "abbreviations": []}

    for cat, template in [
        ("voicing", "Buradaki {w} inceledik."),
        ("inverse_harmony", "Buradaki {w} inceledik."),
        ("compound_p3sg", "Durum {w} incelendi."),
    ]:
        for rec in selected[cat]:
            s_a = scores[idx]
            s_b = scores[idx + 1]
            idx += 2
            delta = round(s_a - s_b, 4)  # >0 means Bilge prefers A; <0 means Bilge prefers B
            ca, cb = rec["count_A"], rec["count_B"]
            tot = ca + cb
            ha0, hb0 = rec["hunspell_A"][0], rec["hunspell_B"][0]

            corpus_pref = None
            corpus_ratio = 0.0
            if tot >= 10:
                if ca / tot >= 0.80:
                    corpus_pref = "A"
                    corpus_ratio = ca / tot
                elif cb / tot >= 0.80:
                    corpus_pref = "B"
                    corpus_ratio = cb / tot

            bilge_pref = "A" if delta > 0 else "B"
            abs_delta = abs(delta)

            # Determine if Hunspell disagrees with consensus
            hunspell_matches_A = ha0 and not hb0
            hunspell_matches_B = hb0 and not ha0
            hunspell_both = ha0 and hb0
            hunspell_neither = not ha0 and not hb0

            tier = None
            recommended = None
            if corpus_pref and abs_delta >= 2.0 and corpus_pref == bilge_pref:
                if (corpus_pref == "A" and not ha0) or (corpus_pref == "B" and not hb0) or hunspell_both:
                    tier = "Tier1_Consensus_Fix"
                    recommended = corpus_pref
            elif tot < 10 and abs_delta >= 4.0:
                if (bilge_pref == "A" and not ha0) or (bilge_pref == "B" and not hb0):
                    tier = "Tier2_Bilge_HighConf"
                    recommended = bilge_pref

            scored_pairs[cat].append({
                "stem": rec["stem"],
                "stem_freq": rec["stem_freq"],
                "form_A": rec["forms_A"][0],
                "form_B": rec["forms_B"][0],
                "count_A": ca,
                "count_B": cb,
                "hunspell_A": ha0,
                "hunspell_B": hb0,
                "bilge_score_A": s_a,
                "bilge_score_B": s_b,
                "delta_A_minus_B": delta,
                "corpus_pref": corpus_pref,
                "corpus_ratio": round(corpus_ratio, 3),
                "bilge_pref": bilge_pref,
                "tier": tier,
                "recommended": recommended,
                "hunspell_state": "both" if hunspell_both else ("neither" if hunspell_neither else ("A" if hunspell_matches_A else "B")),
            })

    # Score abbreviations (4 forms: da, de, ta, te)
    loc_sufs = ("da", "de", "ta", "te")
    for rec in selected["abbreviations"]:
        a = rec["abbrev"]
        loc_scores = {suf: scores[idx + k] for k, suf in enumerate(loc_sufs)}
        idx += 4
        ranked = sorted(loc_scores.items(), key=lambda x: -x[1])
        best_suf, best_sc = ranked[0]
        second_suf, second_sc = ranked[1]
        margin = round(best_sc - second_sc, 4)

        # Check corpus majority across locatives (or front vs back across all suffixes)
        sc = rec["suffix_counts"]
        loc_counts = {s: sc.get(s, 0) for s in loc_sufs}
        loc_tot = sum(loc_counts.values())
        corpus_loc_best = max(loc_counts.items(), key=lambda x: x[1])[0] if loc_tot >= 5 else None

        # Check front vs back harmony across all observed suffixes
        front_c = sum(v for k, v in sc.items() if any(ch in k for ch in "eiöü"))
        back_c = sum(v for k, v in sc.items() if any(ch in k for ch in "aıou") and not any(ch in k for ch in "eiöü"))
        hun_loc = rec["hunspell_locative"]
        hun_accepts_best = hun_loc.get(best_suf, False)
        hun_accepted_list = [s for s in loc_sufs if hun_loc.get(s)]

        disagrees = (not hun_accepts_best) or (len(hun_accepted_list) > 1 and margin >= 1.5)
        scored_pairs["abbreviations"].append({
            "abbrev": a,
            "in_tdk": rec["in_tdk"],
            "bare_freq": rec["bare_freq"],
            "total_inflected_freq": rec["total_inflected_freq"],
            "bilge_best_loc": best_suf,
            "bilge_margin": margin,
            "bilge_scores": loc_scores,
            "corpus_loc_counts": loc_counts,
            "corpus_loc_best": corpus_loc_best,
            "corpus_front_vs_back": [front_c, back_c],
            "hunspell_locative": hun_loc,
            "hunspell_accepts_best": hun_accepts_best,
            "needs_review": disagrees and (rec["in_tdk"] or rec["total_inflected_freq"] >= 10),
        })

    # Save raw Bilge scores
    raw_out = Path("raw_data/step1_bilge_scores.json")
    with open(raw_out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "scored": scored_pairs}, f, ensure_ascii=False, indent=2)

    # Build audit summary
    audit = {"stats": evidence["stats"], "meta": meta, "categories": {}}
    for cat in ("voicing", "inverse_harmony", "compound_p3sg"):
        items = scored_pairs[cat]
        t1 = [x for x in items if x["tier"] == "Tier1_Consensus_Fix"]
        t2 = [x for x in items if x["tier"] == "Tier2_Bilge_HighConf"]
        t1.sort(key=lambda x: -(x["count_A"] + x["count_B"]))
        t2.sort(key=lambda x: -abs(x["delta_A_minus_B"]))
        audit["categories"][cat] = {
            "total_scored": len(items),
            "tier1_count": len(t1),
            "tier2_count": len(t2),
            "tier1_items": t1,
            "tier2_items": t2,
        }

    ab_items = scored_pairs["abbreviations"]
    ab_review = [x for x in ab_items if x["needs_review"]]
    ab_review.sort(key=lambda x: -(x["total_inflected_freq"] + x["bare_freq"]))
    audit["categories"]["abbreviations"] = {
        "total_scored": len(ab_items),
        "needs_review_count": len(ab_review),
        "rejected_best_count": sum(1 for x in ab_review if not x["hunspell_accepts_best"]),
        "items": ab_review,
    }

    audit_path = Path("raw_data/step1_audit_report.json")
    with open(audit_path, "w", encoding="utf-8") as f:
        json.dump(audit, f, ensure_ascii=False, indent=2)

    # Write Markdown report
    Path("reports").mkdir(parents=True, exist_ok=True)
    md_path = Path("reports/step1_corpus_and_bilge_audit.md")
    st = evidence["stats"]
    buckets = st["stem_freq_buckets"]
    lines = [
        "# Turkspell Step 1 Audit: Full FineWeb-2 + Bilge-9B-base",
        "",
        "## 1. Corpus Sweep Summary",
        f"- **Shards Scanned**: {st['shards_scanned']} / 30 (`HuggingFaceFW/fineweb-2`, `tur_Latn/train`, `language_score >= 0.99`)",
        f"- **Documents Kept / Scanned**: {st['docs_kept']:,} / {st['docs_scanned']:,}",
        f"- **Total Tokens**: {st['total_tokens']:,}",
        f"- **Unique Lowercase Tokens (freq >= 5)**: {st['unique_lower_ge5']:,}",
        f"- **Bilge-9B-base L4 Scoring**: {len(scores):,} sentences in {meta['score_time_s']}s (load {meta['load_time_s']}s)",
        "",
        "## 2. Active `tr.dic` Lowercase Stem Frequency Buckets (for Step 2 `NOSUGGEST`)",
        f"- **Total Active Lowercase Stems**: {st['active_lower_stems']:,}",
        f"- **0 occurrences**: {buckets['zero']:,}",
        f"- **1–2 occurrences**: {buckets['freq_1_2']:,}",
        f"- **3–9 occurrences**: {buckets['freq_3_9']:,}",
        f"- **10+ occurrences**: {buckets['freq_10_plus']:,}",
        "",
        "## 3. Phonological & Morphotactic Audit Summary",
        "| Category | Scored | Tier 1 (Corpus + Bilge Agree vs Hunspell) | Tier 2 (Low-Freq Bilge \\|Δ\\|>=4 vs Hunspell) |",
        "|---|---:|---:|---:|",
    ]
    for cat in ("voicing", "inverse_harmony", "compound_p3sg"):
        cinfo = audit["categories"][cat]
        lines.append(f"| `{cat}` | {cinfo['total_scored']:,} | {cinfo['tier1_count']:,} | {cinfo['tier2_count']:,} |")
    ab_c = audit["categories"]["abbreviations"]
    lines.append(f"| `abbreviations` | {ab_c['total_scored']:,} | {ab_c['rejected_best_count']:,} (best rejected) | {ab_c['needs_review_count']:,} (total review) |")
    lines.append("")

    for cat, label in [
        ("voicing", "Voicing / NoVoicing"),
        ("inverse_harmony", "InverseHarmony (Palatal-'l' & Loanwords)"),
        ("compound_p3sg", "CompoundP3sg (Pronominal 'n')"),
    ]:
        cinfo = audit["categories"][cat]
        lines.append(f"### {label} — Top Tier 1 Findings (showing up to 25 of {cinfo['tier1_count']})")
        lines.append("| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |")
        lines.append("|---|---|---:|---:|:---:|:---:|")
        for x in cinfo["tier1_items"][:25]:
            lines.append(
                f"| `{x['stem']}` | `{x['form_A']}` / `{x['form_B']}` | "
                f"{x['count_A']:,} / {x['count_B']:,} | {x['delta_A_minus_B']:+.2f} | "
                f"`{x['hunspell_state']}` | **`{x['recommended']}`** |"
            )
        lines.append("")

        lines.append(f"### {label} — Top Tier 2 Findings (Low Corpus, Bilge |Δ|>=4, up to 15 of {cinfo['tier2_count']})")
        lines.append("| Stem | Form A vs B | Corpus (A / B) | Bilge Δ(A-B) | Hunspell Now | Recommended |")
        lines.append("|---|---|---:|---:|:---:|:---:|")
        for x in cinfo["tier2_items"][:15]:
            lines.append(
                f"| `{x['stem']}` | `{x['form_A']}` / `{x['form_B']}` | "
                f"{x['count_A']} / {x['count_B']} | {x['delta_A_minus_B']:+.2f} | "
                f"`{x['hunspell_state']}` | **`{x['recommended']}`** |"
            )
        lines.append("")

    lines.append(f"### Abbreviations Locative Harmony Audit (Top 30 of {ab_c['needs_review_count']})")
    lines.append("| Abbrev | TDK | Corpus Inf Freq | Bilge Best (Margin) | Corpus Loc Best | Hunspell Accepted |")
    lines.append("|---|:---:|---:|---|:---:|---|")
    for x in ab_c["items"][:30]:
        acc = [s for s, ok in x["hunspell_locative"].items() if ok]
        lines.append(
            f"| `{x['abbrev']}` | {'✅' if x['in_tdk'] else '—'} | {x['total_inflected_freq']:,} | "
            f"`'{x['bilge_best_loc']}` ({x['bilge_margin']:+.2f}) | "
            f"`{x['corpus_loc_best'] or '—'}` | `{', '.join(acc) or 'none'}` |"
        )
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return audit, raw_out, audit_path, md_path


@app.local_entrypoint()
def main():
    ev_path = Path("raw_data/step1_corpus_inflection_evidence.json")
    if not ev_path.exists():
        print(f"[ERROR] Missing {ev_path}. Run modal_step1_corpus_sweep.py first.")
        return

    with open(ev_path, encoding="utf-8") as f:
        evidence = json.load(f)

    selected = _select_candidates(evidence)
    sentences = []
    for rec in selected["voicing"]:
        sentences.append(f"Buradaki {rec['forms_A'][0]} inceledik.")
        sentences.append(f"Buradaki {rec['forms_B'][0]} inceledik.")
    for rec in selected["inverse_harmony"]:
        sentences.append(f"Buradaki {rec['forms_A'][0]} inceledik.")
        sentences.append(f"Buradaki {rec['forms_B'][0]} inceledik.")
    for rec in selected["compound_p3sg"]:
        sentences.append(f"Durum {rec['forms_A'][0]} incelendi.")
        sentences.append(f"Durum {rec['forms_B'][0]} incelendi.")
    for rec in selected["abbreviations"]:
        a = rec["abbrev"]
        for suf in ("da", "de", "ta", "te"):
            sentences.append(f"Toplantı {a}'{suf} yapıldı.")

    print("=" * 88)
    print("TURKSPELL STEP 1B: BILGE-9B-BASE SCORING ON MODAL L4")
    print("=" * 88)
    print(
        f"Selected: voicing={len(selected['voicing']):,}, "
        f"inverse_harmony={len(selected['inverse_harmony']):,}, "
        f"compound_p3sg={len(selected['compound_p3sg']):,}, "
        f"abbreviations={len(selected['abbreviations']):,}"
    )
    print(f"Total sentences to score: {len(sentences):,}")

    t0 = time.time()
    res = score_sentences_l4.remote(sentences, batch_size=64)
    audit, raw_out, audit_path, md_path = _synthesize_and_report(evidence, selected, res["scores"], res)

    print("\n" + "=" * 88)
    print(f"STEP 1B COMPLETE in {time.time() - t0:.1f}s (GPU score_time={res['score_time_s']}s)")
    for cat in ("voicing", "inverse_harmony", "compound_p3sg"):
        c = audit["categories"][cat]
        print(f"  {cat:<16} -> scored={c['total_scored']:,} | Tier1={c['tier1_count']:,} | Tier2={c['tier2_count']:,}")
    ab = audit["categories"]["abbreviations"]
    print(f"  {'abbreviations':<16} -> scored={ab['total_scored']:,} | rejected_best={ab['rejected_best_count']:,} | needs_review={ab['needs_review_count']:,}")
    print(f"Outputs:\n  - {raw_out}\n  - {audit_path}\n  - {md_path}")
    print("=" * 88)
