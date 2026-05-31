"""
eval_extraction.py
Scores extraction accuracy against ground_truth.json across all 50 referral PDFs.
Reports field-level accuracy, overall accuracy, and breakdown by layout style.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from src.extract import extract_text
from src.agent import extract_fields
from src.validate import validate


# ── Fields to evaluate ────────────────────────────────────────────────────────

EVAL_FIELDS = [
    "patient_name",
    "date_of_birth",
    "phn",
    "referring_physician",
    "physician_billing_number",
    "clinic_name",
    "clinic_phone",
    "specialist_name",
    "specialist_type",
    "specialty",
    "urgency",
    "reason_for_referral",
    "referral_date",
]

# Fields where we do fuzzy/normalized comparison
DATE_FIELDS = {"date_of_birth", "referral_date"}
DIGIT_FIELDS = {"phn", "clinic_phone", "physician_billing_number"}


# ── Comparison helpers ────────────────────────────────────────────────────────

def _normalize(value: str | None) -> str:
    """Lowercase, strip whitespace for comparison."""
    if value is None:
        return ""
    return value.strip().lower()


def _digits_only(value: str | None) -> str:
    """Strip non-digits for numeric field comparison."""
    if value is None:
        return ""
    return "".join(c for c in value if c.isdigit())


def _fields_match(field: str, extracted: str | None, truth: str | None) -> bool:
    """Compare extracted value against ground truth for a given field."""
    if truth is None and extracted is None:
        return True
    if truth is None or extracted is None:
        return False

    if field in DIGIT_FIELDS:
        return _digits_only(extracted) == _digits_only(truth)

    return _normalize(extracted) == _normalize(truth)


# ── Eval runner ───────────────────────────────────────────────────────────────

def run_eval(data_dir: Path, model: str = "qwen2.5:14b") -> dict:
    """Run extraction on all PDFs and score against ground truth.

    Args:
        data_dir: Directory containing PDFs and ground_truth.json.
        model: Ollama model name.

    Returns:
        Dict with accuracy metrics and per-file results.
    """
    gt_path = data_dir / "ground_truth.json"
    if not gt_path.exists():
        raise FileNotFoundError(f"ground_truth.json not found in {data_dir}")

    with open(gt_path, encoding="utf-8") as f:
        ground_truth: list[dict] = json.load(f)

    # Index ground truth by filename
    gt_by_file = {record["file_name"]: record for record in ground_truth}

    total_files = len(ground_truth)
    field_correct: dict[str, int] = {f: 0 for f in EVAL_FIELDS}
    field_total: dict[str, int] = {f: 0 for f in EVAL_FIELDS}

    # Layout breakdown
    layout_results: dict[str, list[bool]] = {
        "letterhead": [],
        "plain": [],
        "minimal": [],
    }

    per_file_results: list[dict] = []
    start_total = time.time()

    print(f"Running eval on {total_files} PDFs with {model}...\n")

    for i, gt_record in enumerate(ground_truth, 1):
        filename = gt_record["file_name"]
        pdf_path = data_dir / filename
        layout = gt_record.get("layout_style", "unknown")

        print(f"  [{i:02d}/{total_files}] {filename} ({layout}) ...", end=" ", flush=True)
        start = time.time()

        try:
            text = extract_text(pdf_path)
            extraction = extract_fields(text, model=model)
            extracted = extraction.model_dump()
        except Exception as e:
            print(f"ERROR — {e}")
            per_file_results.append({
                "file": filename,
                "layout": layout,
                "error": str(e),
                "field_scores": {},
                "all_correct": False,
            })
            continue

        # Score each field
        file_scores: dict[str, bool] = {}
        for field in EVAL_FIELDS:
            match = _fields_match(field, extracted.get(field), gt_record.get(field))
            file_scores[field] = match
            field_total[field] += 1
            if match:
                field_correct[field] += 1

        all_correct = all(file_scores.values())
        layout_results[layout].append(all_correct)

        elapsed = time.time() - start
        correct_count = sum(file_scores.values())
        status = "✓" if all_correct else "✗"
        print(f"{status} {correct_count}/{len(EVAL_FIELDS)} fields | {elapsed:.1f}s")

        per_file_results.append({
            "file": filename,
            "layout": layout,
            "field_scores": file_scores,
            "all_correct": all_correct,
            "wrong_fields": [f for f, ok in file_scores.items() if not ok],
        })

    total_elapsed = time.time() - start_total

    # ── Summary metrics ───────────────────────────────────────────────────────

    overall_correct = sum(1 for r in per_file_results if r.get("all_correct", False))
    overall_accuracy = overall_correct / total_files * 100

    field_accuracy = {
        f: (field_correct[f] / field_total[f] * 100 if field_total[f] > 0 else 0.0)
        for f in EVAL_FIELDS
    }

    layout_accuracy = {
        layout: (sum(results) / len(results) * 100 if results else 0.0)
        for layout, results in layout_results.items()
    }

    # Total field-level accuracy across all fields and files
    total_field_correct = sum(field_correct.values())
    total_field_attempts = sum(field_total.values())
    field_level_accuracy = total_field_correct / total_field_attempts * 100

    return {
        "model": model,
        "total_files": total_files,
        "overall_accuracy": overall_accuracy,        # % files with ALL fields correct
        "field_level_accuracy": field_level_accuracy, # % individual fields correct
        "field_accuracy": field_accuracy,
        "layout_accuracy": layout_accuracy,
        "total_elapsed_seconds": total_elapsed,
        "per_file_results": per_file_results,
    }


def print_report(metrics: dict) -> None:
    """Print a formatted eval report."""
    print("\n" + "=" * 60)
    print("EXTRACTION EVAL REPORT")
    print("=" * 60)
    print(f"Model:               {metrics['model']}")
    print(f"Total PDFs:          {metrics['total_files']}")
    print(f"Overall accuracy:    {metrics['overall_accuracy']:.1f}%  (files with ALL fields correct)")
    print(f"Field-level accuracy:{metrics['field_level_accuracy']:.1f}%  (individual fields correct)")
    print(f"Total time:          {metrics['total_elapsed_seconds']:.0f}s")

    print("\nField-level accuracy:")
    for field, acc in sorted(metrics["field_accuracy"].items(), key=lambda x: x[1]):
        bar = "█" * int(acc / 5)
        print(f"  {field:<35} {acc:5.1f}%  {bar}")

    print("\nAccuracy by layout style:")
    for layout, acc in metrics["layout_accuracy"].items():
        print(f"  {layout:<15} {acc:.1f}%")

    # Show any wrong fields across files
    wrong = [r for r in metrics["per_file_results"] if not r.get("all_correct") and "error" not in r]
    if wrong:
        print(f"\nFiles with extraction errors ({len(wrong)}):")
        for r in wrong:
            print(f"  {r['file']} ({r['layout']}): wrong fields = {r['wrong_fields']}")
    else:
        print("\nAll files extracted perfectly.")
    print("=" * 60)


def save_report(metrics: dict, output_path: Path) -> None:
    """Save full metrics to JSON for later analysis."""
    # Remove non-serializable items if any
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)
    print(f"\nFull report saved to {output_path}")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    data_dir = Path(__file__).parent.parent / "data" / "synthetic"
    output_dir = Path(__file__).parent.parent / "outputs"

    metrics = run_eval(data_dir)
    print_report(metrics)
    save_report(metrics, output_dir / "eval_report.json")
