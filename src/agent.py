"""
agent.py
Extracts structured fields from referral letter text using Ollama + Qwen2.5:14b.
Returns a validated Pydantic model. Null for missing/ambiguous fields — no hallucination.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

import ollama
from pydantic import BaseModel, field_validator


# ── Output schema ─────────────────────────────────────────────────────────────

class ReferralExtraction(BaseModel):
    """Structured fields extracted from a referral letter."""

    patient_name: Optional[str] = None
    date_of_birth: Optional[str] = None        # YYYY-MM-DD preferred
    phn: Optional[str] = None                  # BC Personal Health Number
    referring_physician: Optional[str] = None
    physician_billing_number: Optional[str] = None
    clinic_name: Optional[str] = None
    clinic_phone: Optional[str] = None
    specialist_name: Optional[str] = None
    specialist_type: Optional[str] = None      # e.g. Cardiologist
    specialty: Optional[str] = None            # e.g. Cardiology
    urgency: Optional[str] = None              # Routine | Urgent | Emergent
    reason_for_referral: Optional[str] = None
    relevant_history: Optional[str] = None
    referral_date: Optional[str] = None        # YYYY-MM-DD preferred

    @field_validator("urgency", mode="before")
    @classmethod
    def normalize_urgency(cls, v: Optional[str]) -> Optional[str]:
        """Normalize urgency variants to standard values."""
        if v is None:
            return None
        mapping = {
            "routine": "Routine",
            "urgent": "Urgent",
            "emergent": "Emergent",
            "emergency": "Emergent",
            "high": "Urgent",
            "low": "Routine",
            "priority": "Urgent",
        }
        return mapping.get(v.lower().strip(), v.strip())


# ── Prompt ────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a medical document extraction specialist.
Extract structured fields from BC medical referral letters.
Return ONLY a valid JSON object — no explanation, no markdown, no code fences.
Use null for any field that is missing, unclear, or not present in the document.
Do not guess or infer values that are not explicitly stated.
Dates should be in YYYY-MM-DD format where possible."""

EXTRACTION_PROMPT = """Extract the following fields from this BC medical referral letter:

- patient_name: Full name of the patient
- date_of_birth: Patient date of birth (YYYY-MM-DD)
- phn: BC Personal Health Number (10-digit number)
- referring_physician: Name of the referring doctor
- physician_billing_number: Physician billing or registration number
- clinic_name: Name of the referring clinic or hospital
- clinic_phone: Phone number of the referring clinic
- specialist_name: Name of the specialist being referred to
- specialist_type: Type/title of specialist (e.g. Cardiologist, Orthopedic Surgeon)
- specialty: Medical specialty (e.g. Cardiology, Orthopedics, Dermatology)
- urgency: Urgency level — must be one of: Routine, Urgent, Emergent
- reason_for_referral: Primary reason or diagnosis for the referral
- relevant_history: Relevant clinical history or background
- referral_date: Date of the referral letter (YYYY-MM-DD)

REFERRAL LETTER TEXT:
{text}

Return ONLY the JSON object with these exact field names."""


# ── Agent ─────────────────────────────────────────────────────────────────────

def extract_fields(
    text: str,
    model: str = "qwen2.5:14b",
    timeout: int = 120,
) -> ReferralExtraction:
    """Extract structured fields from referral text using Qwen via Ollama.

    Args:
        text: Raw text extracted from a referral PDF.
        model: Ollama model name.
        timeout: Request timeout in seconds.

    Returns:
        ReferralExtraction with populated fields. Missing fields are None.
    """
    prompt = EXTRACTION_PROMPT.format(text=text)

    response = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        format="json",                  # Ollama constrained JSON output
        options={"temperature": 0},     # deterministic — extraction, not generation
    )

    raw_json = response.message.content.strip()

    # Parse and validate via Pydantic
    data = json.loads(raw_json)
    return ReferralExtraction(**data)


def extract_batch(
    texts: dict[str, str],
    model: str = "qwen2.5:14b",
) -> dict[str, ReferralExtraction]:
    """Run extraction over a batch of {filename: text} pairs.

    Args:
        texts: Dict mapping filename -> extracted PDF text.
        model: Ollama model name.

    Returns:
        Dict mapping filename -> ReferralExtraction.
    """
    results: dict[str, ReferralExtraction] = {}
    total = len(texts)

    for i, (filename, text) in enumerate(texts.items(), 1):
        print(f"  [{i:02d}/{total}] {filename} ...", end=" ", flush=True)
        start = time.time()

        try:
            extraction = extract_fields(text, model=model)
            elapsed = time.time() - start
            # Count non-null fields
            filled = sum(1 for v in extraction.model_dump().values() if v is not None)
            print(f"{filled}/14 fields | {elapsed:.1f}s")
            results[filename] = extraction
        except json.JSONDecodeError as e:
            print(f"JSON parse error — {e}")
            results[filename] = ReferralExtraction()
        except Exception as e:
            print(f"ERROR — {e}")
            results[filename] = ReferralExtraction()

    return results


# ── Smoke test ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from src.extract import extract_text

    # Test on first 3 PDFs only
    data_dir = Path(__file__).parent.parent / "data" / "synthetic"
    test_files = sorted(data_dir.glob("referral_00[123].pdf"))

    print("Running extraction smoke test on 3 PDFs...\n")

    for pdf_path in test_files:
        print(f"=== {pdf_path.name} ===")
        text = extract_text(pdf_path)
        result = extract_fields(text)

        for field, value in result.model_dump().items():
            status = "✓" if value is not None else "✗"
            print(f"  {status} {field}: {value}")
        print()
