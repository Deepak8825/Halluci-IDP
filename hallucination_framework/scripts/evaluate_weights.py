#!/usr/bin/env python3
"""scripts/evaluate_weights.py — Offline weight evaluation for the Hallucination Framework.

Runs WITHOUT Ollama — uses fixture data directly to measure how well each
detection method separates clean from hallucinated values.

Usage:
    python scripts/evaluate_weights.py
"""
from __future__ import annotations

import math
import os
import re
import sys
from typing import Any

# ── Bootstrap sys.path so package imports work ────────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.models import LLMExtractionResult, OCRResult
from hallucination.cross_model import CrossModelVerifier, levenshtein_similarity
from hallucination.ocr_llm_agreement import OCRLLMAgreementScorer
from hallucination.score_fusion import ScoreFusionEngine
from router.confidence_router import ConfidenceRouter
from tests.fixtures.generator import get_fixture

# ── Current weights (read from config defaults) ───────────────────────────────
_CURRENT_WEIGHTS: dict[str, float] = {
    "cross_model":      0.35,
    "ocr_agreement":    0.40,
    "token_confidence": 0.25,
}
_THRESHOLD_AUTO_APPROVE = 0.85
_THRESHOLD_HUMAN_REVIEW = 0.60

# ── Three hallucinated variants per field per doc type ────────────────────────
# Each variant goes to a different "model" in the cross-model comparison,
# simulating models disagreeing when the value is fabricated.
_HALLU: dict[str, dict[str, list[str]]] = {
    "invoice": {
        "invoice_number": ["INV-FAKE-99999",       "BILL-XXXXX-001",      "REC-2020-77777"],
        "vendor_name":    ["Generic Supplies Co.", "Random Corp Ltd",     "XYZ Trading Inc"],
        "date":           ["2023-05-30",           "2021-11-08",          "2019-04-17"],
        "due_date":       ["2023-07-15",           "2021-12-31",          "2020-01-01"],
        "total_due":      ["$9,999.99",            "$12,345.00",          "$5,678.90"],
        "tax_amount":     ["$900.00",              "$1,111.11",           "$222.22"],
    },
    "medical": {
        "patient_name":        ["John Smith",        "Robert Johnson",       "William Brown"],
        "patient_id":          ["PT-11111",          "PT-55555",             "PT-88888"],
        "date_of_birth":       ["1990-07-14",        "1975-12-25",           "2000-01-01"],
        "primary_diagnosis":   ["Hypertension",      "Acute Bronchitis",     "Chronic Fatigue"],
        "discharge_condition": ["Critical",          "Unstable",             "Unknown"],
        "physician_name":      ["Dr. Bob Jones",     "Dr. Carl White",       "Dr. Sam Davis"],
    },
    "legal": {
        "agreement_number": ["AGR-FAKE-00000",        "CONTRACT-9999",          "DEAL-2020-0001"],
        "contract_value":   ["$999,000.00",           "$1,234,567.89",          "$11,111.11"],
        "service_provider": ["Unknown Services LLC",  "Shadow Corp Inc.",       "Void Solutions Ltd"],
        "client_name":      ["Offshore Holdings Inc.","Anonymous Trust Corp",   "Shell Co LLC"],
        "jurisdiction":     ["Province of Ontario",   "County of Yorkshire",    "Territory of Guam"],
    },
}

# ── Scorer singletons (no Ollama dependency) ──────────────────────────────────
_cross_model   = CrossModelVerifier()
_ocr_agreement = OCRLLMAgreementScorer()
_fusion        = ScoreFusionEngine()
_router        = ConfidenceRouter()


# ── Token confidence simulation ───────────────────────────────────────────────
def _simulate_tc(field_value: str, ground_truth: str) -> float:
    """Deterministic token confidence proxy.

    Represents how consistently the LLM would produce this value across
    temperature-varied re-sampling runs.  Clean values (matching GT)
    get high scores; hallucinated values get low scores scaled by how
    dissimilar they are from the ground truth.
    """
    sim = levenshtein_similarity(field_value.strip().lower(), ground_truth.strip().lower())
    if sim > 0.85:
        return 0.87          # Stable, correct value → high confidence
    # Hallucinated: more divergent → less confident
    return max(0.05, 0.25 - (1.0 - sim) * 0.12)


def _make_ocr(fixture) -> OCRResult:
    return OCRResult(raw_text=fixture.ocr_text, word_level=fixture.word_level, engine="tesseract")


def _make_extraction(doc_id: str, fields: list[str], values: dict[str, str],
                     variant: int = 0) -> LLMExtractionResult:
    model_ids = ["llama3.1:primary", "llama3.1:secondary", "llama3.1:tertiary"]
    return LLMExtractionResult(
        doc_id=doc_id,
        model_id=model_ids[variant % 3],
        extracted_fields={f: values.get(f, "") for f in fields},
        raw_response="[simulated]",
    )


# ── Per-field scoring ─────────────────────────────────────────────────────────
def _score_field(
    field_name: str,
    ground_truth: str,
    clean_exts: list[LLMExtractionResult],
    hallu_exts: list[LLMExtractionResult],
    ocr_result: OCRResult,
    weights: tuple[float, float, float],
) -> dict[str, Any]:
    clean_val = clean_exts[0].extracted_fields.get(field_name, "")
    hallu_val = hallu_exts[0].extracted_fields.get(field_name, "")

    cm_clean,  _ = _cross_model.score(clean_exts, field_name)
    cm_hallu,  _ = _cross_model.score(hallu_exts, field_name)

    ocr_clean, _ = _ocr_agreement.score(clean_val, ocr_result, field_name)
    ocr_hallu, _ = _ocr_agreement.score(hallu_val, ocr_result, field_name)

    tc_clean  = _simulate_tc(clean_val, ground_truth)
    tc_hallu  = _simulate_tc(hallu_val, ground_truth)

    comp_clean = _fusion.fuse(cm_clean, ocr_clean, tc_clean, weights)
    comp_hallu = _fusion.fuse(cm_hallu, ocr_hallu, tc_hallu, weights)

    return {
        "field_name":   field_name,
        "ground_truth": ground_truth,
        "clean_val":    clean_val,
        "hallu_val":    hallu_val,
        "cm_clean":     cm_clean,   "cm_hallu":   cm_hallu,
        "ocr_clean":    ocr_clean,  "ocr_hallu":  ocr_hallu,
        "tc_clean":     tc_clean,   "tc_hallu":   tc_hallu,
        "comp_clean":   comp_clean, "comp_hallu": comp_hallu,
        "route_clean":  _router.route_field(comp_clean),
        "route_hallu":  _router.route_field(comp_hallu),
    }


# ── Core evaluation logic (shared between CLI and API endpoint) ───────────────
def run_evaluation(
    weights: tuple[float, float, float] | None = None,
) -> dict[str, Any]:
    """Run the full offline evaluation and return a serialisable results dict."""
    if weights is None:
        weights = (
            _CURRENT_WEIGHTS["cross_model"],
            _CURRENT_WEIGHTS["ocr_agreement"],
            _CURRENT_WEIGHTS["token_confidence"],
        )

    doc_types   = ["invoice", "medical", "legal"]
    all_results: list[dict] = []
    per_dt:     dict[str, list[dict]] = {}

    for dt in doc_types:
        fixture  = get_fixture(dt)
        ocr      = _make_ocr(fixture)
        fields   = list(fixture.ground_truth.keys())
        hallu_v  = _HALLU[dt]

        # 3 clean extractions — all return ground truth
        clean_exts = [
            _make_extraction(f"eval-clean-{dt}", fields, fixture.ground_truth, i)
            for i in range(3)
        ]
        # 3 hallucinated extractions — each returns a DIFFERENT wrong value
        hallu_exts = [
            _make_extraction(
                f"eval-hallu-{dt}", fields,
                {f: hallu_v.get(f, ["", "", ""])[vi] for f in fields},
                vi,
            )
            for vi in range(3)
        ]

        dt_results = []
        for field in fields:
            r = _score_field(field, fixture.ground_truth[field],
                             clean_exts, hallu_exts, ocr, weights)
            r["doc_type"] = dt
            dt_results.append(r)
            all_results.append(r)
        per_dt[dt] = dt_results

    n = len(all_results)

    def mean(xs: list[float]) -> float:
        return sum(xs) / len(xs) if xs else 0.0

    # ── Per-method aggregates ──────────────────────────────────────────────────
    methods: dict[str, Any] = {}
    for key, ca, ha in [
        ("cross_model",      "cm_clean",  "cm_hallu"),
        ("ocr_agreement",    "ocr_clean", "ocr_hallu"),
        ("token_confidence", "tc_clean",  "tc_hallu"),
    ]:
        cleans = [r[ca] for r in all_results]
        hallus = [r[ha] for r in all_results]
        sep    = mean(cleans) - mean(hallus)
        methods[key] = {
            "separation":          round(sep, 4),
            "catch_rate":          round(sum(1 for s in hallus if s < _THRESHOLD_HUMAN_REVIEW) / n, 4),
            "false_positive_rate": round(sum(1 for s in cleans if s < _THRESHOLD_HUMAN_REVIEW) / n, 4),
            "current_weight":      _CURRENT_WEIGHTS[key],
            "clean_mean":          round(mean(cleans), 4),
            "hallucinated_mean":   round(mean(hallus), 4),
        }

    total_sep = sum(m["separation"] for m in methods.values())
    for key, m in methods.items():
        m["suggested_weight"] = round(
            m["separation"] / total_sep if total_sep > 0 else 1 / 3, 4
        )

    # ── Composite & routing ────────────────────────────────────────────────────
    clean_comps = [r["comp_clean"] for r in all_results]
    hallu_comps = [r["comp_hallu"] for r in all_results]

    routing = {
        "correctly_approved_clean":        sum(1 for r in all_results if r["route_clean"] == "AUTO_APPROVE"),
        "total_clean":                     n,
        "correctly_rejected_hallucinated": sum(1 for r in all_results if r["route_hallu"] != "AUTO_APPROVE"),
        "total_hallucinated":              n,
        "false_approvals":                 sum(1 for r in all_results if r["route_hallu"] == "AUTO_APPROVE"),
        "false_rejections":                sum(1 for r in all_results if r["route_clean"] != "AUTO_APPROVE"),
    }

    # ── Per-doc-type breakdown ─────────────────────────────────────────────────
    per_doc: dict[str, Any] = {}
    for dt, dt_results in per_dt.items():
        dt_seps: dict[str, float] = {}
        for key, ca, ha in [
            ("cross_model",      "cm_clean",  "cm_hallu"),
            ("ocr_agreement",    "ocr_clean", "ocr_hallu"),
            ("token_confidence", "tc_clean",  "tc_hallu"),
        ]:
            clns = [r[ca] for r in dt_results]
            hlls = [r[ha] for r in dt_results]
            dt_seps[key] = round(mean(clns) - mean(hlls), 4)

        dt_total = sum(dt_seps.values())
        best     = max(dt_seps, key=lambda k: dt_seps[k])
        per_doc[dt] = {
            "best_method":      best,
            "separations":      dt_seps,
            "suggested_weights": {
                k: round(v / dt_total if dt_total > 0 else 1 / 3, 4)
                for k, v in dt_seps.items()
            },
        }

    # ── Threshold suggestions ──────────────────────────────────────────────────
    auto_suggest   = round(max(0.70, min(0.95, mean(clean_comps) - 0.10)), 2)
    review_suggest = round(max(0.40, min(0.65, mean(hallu_comps) + 0.30)), 2)

    return {
        "dataset": {
            "doc_types":                doc_types,
            "total_clean_fields":       n,
            "total_hallucinated_fields": n,
        },
        "methods":  methods,
        "composite": {
            "clean_avg":        round(mean(clean_comps), 4),
            "hallucinated_avg": round(mean(hallu_comps), 4),
            "separation":       round(mean(clean_comps) - mean(hallu_comps), 4),
        },
        "routing": routing,
        "per_doc_type": per_doc,
        "global_suggested_weights": {k: v["suggested_weight"] for k, v in methods.items()},
        "thresholds": {
            "current_auto_approve":   _THRESHOLD_AUTO_APPROVE,
            "suggested_auto_approve": auto_suggest,
            "current_human_review":   _THRESHOLD_HUMAN_REVIEW,
            "suggested_human_review": review_suggest,
        },
    }


# ── Report printer ────────────────────────────────────────────────────────────
def print_report(r: dict[str, Any]) -> None:
    W = 55

    def sep(ch="═"): print(ch * W)
    def row(label, *cols, widths=(20, 11, 11, 11, 12, 13)):
        parts = [label.ljust(widths[0])]
        for i, c in enumerate(cols):
            parts.append(str(c).ljust(widths[i + 1]))
        print("".join(parts))

    sep()
    print("       HALLUCINATION FRAMEWORK — WEIGHT EVALUATION")
    sep()

    ds = r["dataset"]
    print(f"\nDATASET: {len(ds['doc_types'])} doc types × clean + hallucinated = "
          f"{len(ds['doc_types']) * 2} test runs\n")

    row("METHOD", "SEP.POWER", "CATCH RATE", "FALSE POS", "CURRENT WT", "SUGGESTED WT")
    print("─" * W)
    method_labels = {
        "cross_model":      "Cross-Model",
        "ocr_agreement":    "OCR Agreement",
        "token_confidence": "Token Confidence",
    }
    for key, label in method_labels.items():
        m = r["methods"][key]
        row(
            label,
            f"{m['separation']:.2f}",
            f"{m['catch_rate']*100:.0f}%",
            f"{m['false_positive_rate']*100:.0f}%",
            f"{m['current_weight']*100:.0f}%",
            f"{m['suggested_weight']*100:.0f}%",
        )

    c = r["composite"]
    rt = r["routing"]

    print(f"\nCOMPOSITE SCORE ANALYSIS:")
    print(f"  Clean fields avg score:        {c['clean_avg']:.2f}")
    print(f"  Hallucinated fields avg score: {c['hallucinated_avg']:.2f}")
    print(f"  Overall separation:            {c['separation']:.2f}")

    n_clean = rt["total_clean"]
    n_hallu = rt["total_hallucinated"]
    ca_c    = rt["correctly_approved_clean"]
    cr_h    = rt["correctly_rejected_hallucinated"]
    fa      = rt["false_approvals"]
    fr      = rt["false_rejections"]

    def pct(a, b): return f"{a * 100 / b:.0f}%" if b else "N/A"

    print(f"\nROUTING ACCURACY (with current weights):")
    print(f"  Correctly approved clean fields:        {ca_c} / {n_clean}  ({pct(ca_c, n_clean)})")
    print(f"  Correctly rejected hallucinated fields: {cr_h} / {n_hallu}  ({pct(cr_h, n_hallu)})")
    print(f"  False approvals (missed hallucinations): {fa} / {n_hallu} ({pct(fa, n_hallu)})")
    print(f"  False rejections (over-cautious):        {fr} / {n_clean} ({pct(fr, n_clean)})")

    print(f"\nPER DOCUMENT TYPE BREAKDOWN:")
    for dt, pd in r["per_doc_type"].items():
        best_sep = pd["separations"][pd["best_method"]]
        print(f"  {dt.upper():<9} best method = {pd['best_method']} (sep: {best_sep:.2f})")

    gsw = r["global_suggested_weights"]
    print(f"\nWEIGHT RECOMMENDATIONS:")
    print(f"  ┌─────────────────────────────────┐")
    print(f"  │ Global (all doc types):         │")
    print(f"  │   Cross-Model:      {gsw['cross_model']*100:>4.0f}%         │")
    print(f"  │   OCR Agreement:    {gsw['ocr_agreement']*100:>4.0f}%         │")
    print(f"  │   Token Confidence: {gsw['token_confidence']*100:>4.0f}%         │")

    for dt, pd in r["per_doc_type"].items():
        sw = pd["suggested_weights"]
        label = dt.capitalize() + "-specific:"
        print(f"  ├─────────────────────────────────┤")
        print(f"  │ {label:<32}│")
        print(f"  │   Cross-Model:      {sw['cross_model']*100:>4.0f}%         │")
        print(f"  │   OCR Agreement:    {sw['ocr_agreement']*100:>4.0f}%         │")
        print(f"  │   Token Confidence: {sw['token_confidence']*100:>4.0f}%         │")

    print(f"  └─────────────────────────────────┘")

    th = r["thresholds"]
    print(f"\nTHRESHOLD RECOMMENDATIONS:")
    print(f"  Current AUTO_APPROVE threshold: {th['current_auto_approve']:.2f}")
    print(f"  Suggested (based on clean score distribution): {th['suggested_auto_approve']:.2f}")
    print(f"  ")
    print(f"  Current HUMAN_REVIEW threshold: {th['current_human_review']:.2f}")
    print(f"  Suggested (based on hallucinated score distribution): {th['suggested_human_review']:.2f}")
    print()
    sep()


# ── Apply weights to core/config.py ──────────────────────────────────────────
def _apply_weights(global_w: dict[str, float], per_type_w: dict[str, dict[str, float]]) -> None:
    """Persistently update core/config.py with new weights."""
    config_path = os.path.join(_ROOT, "core", "config.py")

    with open(config_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    # ── Global fallback weights (Settings class getenv defaults) ──────────────
    replacements = [
        (
            r'(WEIGHT_CROSS_MODEL:\s*float\s*=\s*float\(os\.getenv\("WEIGHT_CROSS_MODEL",\s*)"[^"]*"(\))',
            rf'\g<1>"{global_w["cross_model"]:.4f}"\2',
        ),
        (
            r'(WEIGHT_OCR_AGREEMENT:\s*float\s*=\s*float\(os\.getenv\("WEIGHT_OCR_AGREEMENT",\s*)"[^"]*"(\))',
            rf'\g<1>"{global_w["ocr_agreement"]:.4f}"\2',
        ),
        (
            r'(WEIGHT_TOKEN_CONFIDENCE:\s*float\s*=\s*float\(os\.getenv\("WEIGHT_TOKEN_CONFIDENCE",\s*)"[^"]*"(\))',
            rf'\g<1>"{global_w["token_confidence"]:.4f}"\2',
        ),
    ]
    for pattern, repl in replacements:
        content = re.sub(pattern, repl, content)

    # ── Per-doc-type DOCUMENT_TYPE_PROFILES weights ────────────────────────────
    for doc_type, w in per_type_w.items():
        wstr = f"({w['cross_model']:.2f}, {w['ocr_agreement']:.2f}, {w['token_confidence']:.2f})"
        # Replace "weights": (<old>) inside the doc_type block.
        # [^{}]*? is non-greedy and won't cross sub-dicts.
        pattern = rf'("{re.escape(doc_type)}":\s*\{{[^{{}}]*?"weights":\s*)\([^)]+\)'
        content = re.sub(pattern, rf'\g<1>{wstr}', content, flags=re.DOTALL)

    with open(config_path, "w", encoding="utf-8") as fh:
        fh.write(content)


# ── CLI entry point ───────────────────────────────────────────────────────────
def main() -> None:
    results = run_evaluation()
    print_report(results)

    gsw     = results["global_suggested_weights"]
    per_doc = results["per_doc_type"]

    answer = input("Apply suggested weights to config? (y/n): ").strip().lower()
    if answer == "y":
        per_type_weights = {
            dt: pd["suggested_weights"]
            for dt, pd in per_doc.items()
        }
        _apply_weights(gsw, per_type_weights)

        print(f"\n✓ Weights updated in core/config.py")
        print(f"  Restart the server to apply: uvicorn main:app --reload --port 8000")

        # Also update the in-memory module aliases so they're accurate if
        # imported in the same process
        import core.config as _cfg
        _cfg.settings.WEIGHT_CROSS_MODEL      = gsw["cross_model"]
        _cfg.settings.WEIGHT_OCR_AGREEMENT    = gsw["ocr_agreement"]
        _cfg.settings.WEIGHT_TOKEN_CONFIDENCE = gsw["token_confidence"]
        _cfg.WEIGHT_CROSS_MODEL               = gsw["cross_model"]
        _cfg.WEIGHT_OCR_AGREEMENT             = gsw["ocr_agreement"]
        _cfg.WEIGHT_TOKEN_CONFIDENCE          = gsw["token_confidence"]
    else:
        print("No changes made.")


if __name__ == "__main__":
    main()
