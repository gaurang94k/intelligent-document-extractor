"""
extract.py
Extracts raw text from a referral PDF using pdfplumber.
Returns clean string ready for LLM processing.
"""

from pathlib import Path

import pdfplumber


def extract_text(pdf_path: Path) -> str:
    """Extract and clean text from a PDF file.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        Cleaned text string. Empty string if extraction fails.
    """
    text_pages: list[str] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text(x_tolerance=2, y_tolerance=2)
            if page_text:
                text_pages.append(page_text.strip())

    raw = "\n\n".join(text_pages)
    return _clean(raw)


def _clean(text: str) -> str:
    """Normalize whitespace and remove junk characters."""
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def extract_batch(pdf_dir: Path) -> dict[str, str]:
    """Extract text from all PDFs in a directory.

    Args:
        pdf_dir: Directory containing PDF files.

    Returns:
        Dict mapping filename -> extracted text.
    """
    results: dict[str, str] = {}
    pdf_files = sorted(pdf_dir.glob("*.pdf"))

    if not pdf_files:
        print(f"No PDFs found in {pdf_dir}")
        return results

    for pdf_path in pdf_files:
        try:
            text = extract_text(pdf_path)
            results[pdf_path.name] = text
            status = "ok" if text else "EMPTY"
            print(f"  {pdf_path.name}: {status} ({len(text)} chars)")
        except Exception as e:
            print(f"  {pdf_path.name}: ERROR — {e}")
            results[pdf_path.name] = ""

    return results


if __name__ == "__main__":
    data_dir = Path(__file__).parent.parent / "data" / "synthetic"
    print(f"Extracting text from PDFs in {data_dir}\n")
    results = extract_batch(data_dir)

    # Spot check — print first PDF text
    first = next(iter(results))
    print(f"\n--- Spot check: {first} ---")
    print(results[first])
