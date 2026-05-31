"""
export.py
Exports validated referral extractions to Excel and JSON.
Excel: one row per referral, columns per field, validation status highlighted.
JSON: full structured output including validation results.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from src.agent import ReferralExtraction
from src.validate import ValidationResult


# ── Colours for Excel ─────────────────────────────────────────────────────────

GREEN = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
RED = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
YELLOW = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="2E75B6", end_color="2E75B6", fill_type="solid")

# Field display order in Excel
FIELD_ORDER = [
    "patient_name",
    "date_of_birth",
    "phn",
    "urgency",
    "referring_physician",
    "physician_billing_number",
    "clinic_name",
    "clinic_phone",
    "specialist_name",
    "specialist_type",
    "specialty",
    "reason_for_referral",
    "relevant_history",
    "referral_date",
]


# ── Excel export ──────────────────────────────────────────────────────────────

def export_excel(
    extractions: dict[str, ReferralExtraction],
    validations: dict[str, ValidationResult],
    output_path: Path,
) -> None:
    """Export extractions to a formatted Excel workbook.

    Args:
        extractions: Dict mapping filename -> ReferralExtraction.
        validations: Dict mapping filename -> ValidationResult.
        output_path: Path for the output .xlsx file.
    """
    rows = []
    for filename in sorted(extractions.keys()):
        extraction = extractions[filename]
        validation = validations.get(filename)

        row: dict = {"file": filename}
        data = extraction.model_dump()
        for field in FIELD_ORDER:
            row[field] = data.get(field)

        row["validation_status"] = "PASS" if (validation and validation.passed) else "FAIL"
        row["fields_passed"] = (
            sum(1 for r in validation.field_results if r.passed)
            if validation else 0
        )
        row["issues"] = (
            "; ".join(f"{r.field_name}: {r.issue}" for r in validation.failed_fields)
            if validation else ""
        )
        rows.append(row)

    df = pd.DataFrame(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(str(output_path), engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Referrals")
        ws = writer.sheets["Referrals"]

        # Style header row
        for col_idx, col_name in enumerate(df.columns, 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL

        # Style data rows based on validation status
        status_col = df.columns.get_loc("validation_status") + 1
        for row_idx, row_data in enumerate(rows, 2):
            fill = GREEN if row_data["validation_status"] == "PASS" else RED
            ws.cell(row=row_idx, column=status_col).fill = fill

            # Highlight individual missing required fields
            if validations.get(row_data["file"]):
                vr = validations[row_data["file"]]
                failed_fields = {r.field_name for r in vr.failed_fields}
                for col_idx, col_name in enumerate(df.columns, 1):
                    if col_name in failed_fields:
                        ws.cell(row=row_idx, column=col_idx).fill = YELLOW

        # Auto-size columns
        for col_idx, col_name in enumerate(df.columns, 1):
            max_len = max(
                len(str(col_name)),
                *(len(str(row.get(col_name, "") or "")) for row in rows)
            )
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 50)

    print(f"  Excel exported: {output_path} ({len(rows)} rows)")


# ── JSON export ───────────────────────────────────────────────────────────────

def export_json(
    extractions: dict[str, ReferralExtraction],
    validations: dict[str, ValidationResult],
    output_path: Path,
) -> None:
    """Export extractions and validation results to JSON.

    Args:
        extractions: Dict mapping filename -> ReferralExtraction.
        validations: Dict mapping filename -> ValidationResult.
        output_path: Path for the output .json file.
    """
    output: list[dict] = []

    for filename in sorted(extractions.keys()):
        extraction = extractions[filename]
        validation = validations.get(filename)

        record = {
            "file": filename,
            "extracted_fields": extraction.model_dump(),
            "validation": {
                "passed": validation.passed if validation else False,
                "summary": validation.summary if validation else "no validation run",
                "field_results": [
                    {
                        "field": r.field_name,
                        "value": r.value,
                        "passed": r.passed,
                        "issue": r.issue,
                    }
                    for r in (validation.field_results if validation else [])
                ],
            },
        }
        output.append(record)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"  JSON exported: {output_path} ({len(output)} records)")


# ── Combined export ───────────────────────────────────────────────────────────

def export_all(
    extractions: dict[str, ReferralExtraction],
    validations: dict[str, ValidationResult],
    output_dir: Path,
    run_label: str | None = None,
) -> None:
    """Export both Excel and JSON to output_dir.

    Args:
        extractions: Dict mapping filename -> ReferralExtraction.
        validations: Dict mapping filename -> ValidationResult.
        output_dir: Directory for output files.
        run_label: Optional label appended to filenames (e.g. timestamp).
    """
    label = run_label or datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_path = output_dir / f"referral_extractions_{label}.xlsx"
    json_path = output_dir / f"referral_extractions_{label}.json"

    export_excel(extractions, validations, excel_path)
    export_json(extractions, validations, json_path)

    # Summary stats
    total = len(extractions)
    passed = sum(1 for vr in validations.values() if vr.passed)
    print(f"\n  Summary: {passed}/{total} referrals passed validation ({passed/total*100:.1f}%)")


# ── Smoke test ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from pathlib import Path
    from src.extract import extract_text
    from src.agent import extract_fields
    from src.validate import validate

    data_dir = Path(__file__).parent.parent / "data" / "synthetic"
    output_dir = Path(__file__).parent.parent / "outputs"
    test_files = sorted(data_dir.glob("referral_00[123].pdf"))

    print("Running export smoke test on 3 PDFs...\n")

    extractions: dict = {}
    validations: dict = {}

    for pdf_path in test_files:
        text = extract_text(pdf_path)
        extraction = extract_fields(text)
        validation = validate(pdf_path.name, extraction)
        extractions[pdf_path.name] = extraction
        validations[pdf_path.name] = validation

    print("\nExporting results...")
    export_all(extractions, validations, output_dir, run_label="smoke_test")
    print("\nDone. Check the outputs/ folder.")
