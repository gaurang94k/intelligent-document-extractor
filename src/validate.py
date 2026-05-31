"""
validate.py
Validates extracted referral fields against business rules.
Returns a ValidationResult with pass/fail per field and a summary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from src.agent import ReferralExtraction


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class FieldResult:
    """Validation outcome for a single field."""
    field_name: str
    value: Optional[str]
    passed: bool
    issue: Optional[str] = None  # human-readable reason if failed


@dataclass
class ValidationResult:
    """Full validation outcome for one referral extraction."""
    filename: str
    field_results: list[FieldResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True only if all required fields passed."""
        return all(r.passed for r in self.field_results)

    @property
    def failed_fields(self) -> list[FieldResult]:
        return [r for r in self.field_results if not r.passed]

    @property
    def summary(self) -> str:
        total = len(self.field_results)
        passed = sum(1 for r in self.field_results if r.passed)
        issues = "; ".join(
            f"{r.field_name}: {r.issue}" for r in self.failed_fields
        )
        status = "PASS" if self.passed else "FAIL"
        base = f"{status} {passed}/{total} fields"
        return f"{base} — {issues}" if issues else base


# ── Rules ─────────────────────────────────────────────────────────────────────

VALID_URGENCY = {"Routine", "Urgent", "Emergent"}
REQUIRED_FIELDS = {
    "patient_name",
    "date_of_birth",
    "phn",
    "referring_physician",
    "urgency",
    "reason_for_referral",
    "referral_date",
}


def _check_required(field_name: str, value: Optional[str]) -> FieldResult:
    """Fail if a required field is None or empty."""
    if not value or not value.strip():
        return FieldResult(field_name, value, False, "required field is missing")
    return FieldResult(field_name, value, True)


def _check_phn(value: Optional[str]) -> FieldResult:
    """BC PHN must be exactly 10 digits."""
    if not value:
        return FieldResult("phn", value, False, "required field is missing")
    digits = re.sub(r"\D", "", value)
    if len(digits) != 10:
        return FieldResult("phn", value, False,
                           f"PHN must be 10 digits, got {len(digits)}")
    return FieldResult("phn", value, True)


def _check_date(field_name: str, value: Optional[str],
                required: bool = True) -> FieldResult:
    """Date must be parseable and not in the future (for DOB/referral date)."""
    if not value:
        if required:
            return FieldResult(field_name, value, False, "required field is missing")
        return FieldResult(field_name, value, True)

    # Try common formats
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%d-%m-%Y"):
        try:
            parsed = datetime.strptime(value.strip(), fmt).date()
            if parsed > date.today():
                return FieldResult(field_name, value, False,
                                   f"date {value} is in the future")
            return FieldResult(field_name, value, True)
        except ValueError:
            continue

    return FieldResult(field_name, value, False,
                       f"unrecognized date format: {value!r}")


def _check_urgency(value: Optional[str]) -> FieldResult:
    """Urgency must be one of the three valid values."""
    if not value:
        return FieldResult("urgency", value, False, "required field is missing")
    if value not in VALID_URGENCY:
        return FieldResult("urgency", value, False,
                           f"must be one of {VALID_URGENCY}, got {value!r}")
    return FieldResult("urgency", value, True)


def _check_phone(field_name: str, value: Optional[str]) -> FieldResult:
    """Phone should contain at least 10 digits (optional field)."""
    if not value:
        return FieldResult(field_name, value, True)  # optional
    digits = re.sub(r"\D", "", value)
    if len(digits) < 10:
        return FieldResult(field_name, value, False,
                           f"phone number too short ({len(digits)} digits)")
    return FieldResult(field_name, value, True)


def _check_optional_present(field_name: str, value: Optional[str]) -> FieldResult:
    """Warn (soft pass) if an optional field is missing — doesn't fail validation."""
    return FieldResult(field_name, value, True)


# ── Main validator ────────────────────────────────────────────────────────────

def validate(filename: str, extraction: ReferralExtraction) -> ValidationResult:
    """Run all validation rules against an extraction.

    Args:
        filename: Source PDF filename (for reporting).
        extraction: Populated ReferralExtraction from agent.py.

    Returns:
        ValidationResult with per-field outcomes.
    """
    result = ValidationResult(filename=filename)
    e = extraction

    result.field_results = [
        _check_required("patient_name", e.patient_name),
        _check_date("date_of_birth", e.date_of_birth, required=True),
        _check_phn(e.phn),
        _check_required("referring_physician", e.referring_physician),
        _check_optional_present("physician_billing_number", e.physician_billing_number),
        _check_optional_present("clinic_name", e.clinic_name),
        _check_phone("clinic_phone", e.clinic_phone),
        _check_optional_present("specialist_name", e.specialist_name),
        _check_optional_present("specialist_type", e.specialist_type),
        _check_optional_present("specialty", e.specialty),
        _check_urgency(e.urgency),
        _check_required("reason_for_referral", e.reason_for_referral),
        _check_optional_present("relevant_history", e.relevant_history),
        _check_date("referral_date", e.referral_date, required=True),
    ]

    return result


def validate_batch(
    extractions: dict[str, ReferralExtraction],
) -> dict[str, ValidationResult]:
    """Validate a batch of extractions.

    Args:
        extractions: Dict mapping filename -> ReferralExtraction.

    Returns:
        Dict mapping filename -> ValidationResult.
    """
    results: dict[str, ValidationResult] = {}
    for filename, extraction in extractions.items():
        vr = validate(filename, extraction)
        status = "✓ PASS" if vr.passed else "✗ FAIL"
        print(f"  {status} {filename}: {vr.summary}")
        results[filename] = vr
    return results


# ── Smoke test ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from pathlib import Path
    from src.extract import extract_text
    from src.agent import extract_fields

    data_dir = Path(__file__).parent.parent / "data" / "synthetic"
    test_files = sorted(data_dir.glob("referral_00[123].pdf"))

    print("Running validation smoke test on 3 PDFs...\n")

    for pdf_path in test_files:
        text = extract_text(pdf_path)
        extraction = extract_fields(text)
        vr = validate(pdf_path.name, extraction)

        print(f"=== {pdf_path.name} — {vr.summary} ===")
        for fr in vr.field_results:
            icon = "✓" if fr.passed else "✗"
            issue = f" ({fr.issue})" if fr.issue else ""
            print(f"  {icon} {fr.field_name}: {fr.value}{issue}")
        print()
