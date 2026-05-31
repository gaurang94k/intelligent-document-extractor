"""
generate_pdfs.py
Generates 50 synthetic BC medical referral letter PDFs with ground truth JSON.
Covers 3 layout styles, 5 specialties, 3 urgency levels.
"""

import json
import random
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors

# ── Constants ────────────────────────────────────────────────────────────────

SPECIALTIES = [
    "Cardiology",
    "Orthopedics",
    "Dermatology",
    "Psychiatry",
    "Gastroenterology",
]

URGENCY_LEVELS = ["Routine", "Urgent", "Emergent"]

BC_CLINICS = [
    ("Sunshine Coast Health Centre", "5798 Sunshine Coast Hwy, Sechelt, BC V0N 3A0", "604-885-2224"),
    ("Vancouver General Hospital", "899 W 12th Ave, Vancouver, BC V5Z 1M9", "604-875-4111"),
    ("Surrey Memorial Hospital", "13750 96 Ave, Surrey, BC V3V 1Z2", "604-581-2211"),
    ("Kelowna General Hospital", "2268 Pandosy St, Kelowna, BC V1Y 1T2", "250-862-4000"),
    ("Victoria General Hospital", "1 Hospital Way, Victoria, BC V8Z 6R5", "250-727-4212"),
    ("Lions Gate Hospital", "231 E 15th St, North Vancouver, BC V7L 2L7", "604-988-3131"),
    ("Pender Harbour Health Centre", "12240 Sunshine Coast Hwy, Garden Bay, BC V0N 1S0", "604-883-2764"),
    ("Gibsons Medical Clinic", "689 Gibsons Way, Gibsons, BC V0N 1V0", "604-886-2868"),
]

REFERRING_PHYSICIANS = [
    ("Dr. Sarah Chen", "BC123456"),
    ("Dr. James Okafor", "BC234567"),
    ("Dr. Priya Sharma", "BC345678"),
    ("Dr. Michael Larsen", "BC456789"),
    ("Dr. Fatima Al-Hassan", "BC567890"),
    ("Dr. Robert Tran", "BC678901"),
    ("Dr. Emily Nakamura", "BC789012"),
    ("Dr. David Kowalski", "BC890123"),
]

SPECIALISTS = [
    ("Dr. Andrew Faulkner", "Cardiologist", "BC Health Cardiology Centre"),
    ("Dr. Lisa Wong", "Orthopedic Surgeon", "BC Orthopedic Associates"),
    ("Dr. Raj Patel", "Dermatologist", "Pacific Dermatology Clinic"),
    ("Dr. Karen Bishop", "Psychiatrist", "BC Mental Health Services"),
    ("Dr. Tom Nguyen", "Gastroenterologist", "GI Health BC"),
]

DIAGNOSES = {
    "Cardiology": [
        ("Chest pain with exertional dyspnea, rule out coronary artery disease",
         "Patient reports 3-month history of chest tightness on exertion. ECG shows non-specific ST changes. BP 148/92. Smoker x 20 years."),
        ("Palpitations and presyncope, possible arrhythmia",
         "Recurrent episodes of rapid heart rate and near-fainting. Holter monitor pending. Family history of sudden cardiac death."),
        ("Hypertensive heart disease, poorly controlled",
         "BP consistently above 160/100 despite two antihypertensives. Echo shows mild LVH. Refer for further management."),
    ],
    "Orthopedics": [
        ("Right knee osteoarthritis, failed conservative management",
         "Progressive knee pain for 18 months. X-ray confirms moderate joint space narrowing. Physio and NSAIDs no longer controlling symptoms."),
        ("Lower back pain with radiculopathy",
         "6-week history of LBP radiating to left leg. Positive straight leg raise. MRI shows L4-L5 disc herniation with nerve root compression."),
        ("Rotator cuff tear, right shoulder",
         "Persistent right shoulder pain and weakness for 4 months following fall. MRI confirms partial thickness rotator cuff tear."),
    ],
    "Dermatology": [
        ("Suspicious pigmented lesion, rule out melanoma",
         "2cm irregularly bordered lesion on left forearm. ABCDE criteria positive for asymmetry and color variation. Urgent assessment requested."),
        ("Severe psoriasis, inadequate response to topical therapy",
         "Widespread plaque psoriasis affecting >20% BSA. Failed topical steroids and methotrexate. Biologic therapy consideration requested."),
        ("Chronic urticaria, etiology unclear",
         "Daily hives for 3 months, significant impact on quality of life. Antihistamines provide partial relief. Allergy workup normal."),
    ],
    "Psychiatry": [
        ("Major depressive disorder, treatment resistant",
         "Two failed antidepressant trials. PHQ-9 score 18. Functional impairment affecting work and relationships. Safety plan in place."),
        ("Anxiety disorder with panic attacks",
         "Recurrent panic attacks 3-4x weekly. Avoiding work and social activities. GAD-7 score 16. CBT referral also requested."),
        ("ADHD assessment, adult",
         "Long-standing difficulties with attention and executive function. Impacting employment and relationships. Childhood symptoms confirmed by family."),
    ],
    "Gastroenterology": [
        ("Iron deficiency anemia, GI source suspected",
         "Hgb 88, ferritin 6. No obvious bleeding source. 55-year-old male requires colonoscopy to rule out colorectal malignancy."),
        ("Persistent dyspepsia, alarm features present",
         "6-month history of epigastric pain with 8kg unintentional weight loss. H. pylori positive. Upper endoscopy required."),
        ("Inflammatory bowel disease, new diagnosis suspected",
         "Recurrent bloody diarrhea and abdominal cramping for 3 months. CRP elevated. Colonoscopy with biopsy requested."),
    ],
}

FIRST_NAMES = ["James", "Mary", "John", "Patricia", "Robert", "Jennifer", "Michael",
               "Linda", "William", "Barbara", "David", "Susan", "Richard", "Jessica",
               "Joseph", "Sarah", "Thomas", "Karen", "Charles", "Lisa", "Wei", "Priya",
               "Mohammed", "Sofia", "Liam", "Emma", "Noah", "Olivia", "Aiden", "Ava"]

LAST_NAMES = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
              "Davis", "Wilson", "Taylor", "Anderson", "Thomas", "Jackson", "White",
              "Harris", "Martin", "Thompson", "Lee", "Patel", "Kim", "Singh", "Chen",
              "Nguyen", "Kowalski", "Dubois", "Larsen", "Okafor", "Hassan", "Tran", "Wong"]


# ── Data model ───────────────────────────────────────────────────────────────

@dataclass
class ReferralRecord:
    """Ground truth for one referral letter."""
    file_name: str
    patient_name: str
    date_of_birth: str          # YYYY-MM-DD
    phn: str                    # BC Personal Health Number: 10 digits
    referring_physician: str
    physician_billing_number: str
    clinic_name: str
    clinic_address: str
    clinic_phone: str
    specialist_name: str
    specialist_type: str
    specialty: str
    urgency: str                # Routine | Urgent | Emergent
    reason_for_referral: str
    relevant_history: str
    referral_date: str          # YYYY-MM-DD
    layout_style: str           # letterhead | plain | minimal


# ── Helpers ──────────────────────────────────────────────────────────────────

def random_date_of_birth(rng: random.Random) -> str:
    """Return a random DOB between 18 and 85 years ago."""
    today = date.today()
    days_back = rng.randint(18 * 365, 85 * 365)
    dob = today - timedelta(days=days_back)
    return dob.strftime("%Y-%m-%d")


def random_phn(rng: random.Random) -> str:
    """Generate a fake 10-digit BC PHN."""
    return str(rng.randint(1000000000, 9999999999))


def random_referral_date(rng: random.Random) -> str:
    """Return a referral date within the last 90 days."""
    today = date.today()
    days_back = rng.randint(0, 90)
    ref_date = today - timedelta(days=days_back)
    return ref_date.strftime("%Y-%m-%d")


def build_record(index: int, rng: random.Random) -> ReferralRecord:
    """Build one synthetic referral record."""
    specialty = rng.choice(SPECIALTIES)
    urgency = rng.choice(URGENCY_LEVELS)
    physician = rng.choice(REFERRING_PHYSICIANS)
    clinic = rng.choice(BC_CLINICS)
    specialist = next(s for s in SPECIALISTS if s[2].lower().find(specialty[:4].lower()) >= 0
                      or SPECIALISTS.index(s) == SPECIALTIES.index(specialty))
    diagnosis, history = rng.choice(DIAGNOSES[specialty])

    layout_styles = ["letterhead", "plain", "minimal"]
    layout = layout_styles[index % 3]

    first = rng.choice(FIRST_NAMES)
    last = rng.choice(LAST_NAMES)

    return ReferralRecord(
        file_name=f"referral_{index:03d}.pdf",
        patient_name=f"{first} {last}",
        date_of_birth=random_date_of_birth(rng),
        phn=random_phn(rng),
        referring_physician=physician[0],
        physician_billing_number=physician[1],
        clinic_name=clinic[0],
        clinic_address=clinic[1],
        clinic_phone=clinic[2],
        specialist_name=specialist[0],
        specialist_type=specialist[1],
        specialty=specialty,
        urgency=urgency,
        reason_for_referral=diagnosis,
        relevant_history=history,
        referral_date=random_referral_date(rng),
        layout_style=layout,
    )


# ── PDF layout styles ─────────────────────────────────────────────────────────

def build_letterhead_pdf(record: ReferralRecord, path: Path) -> None:
    """Formal clinic letterhead style with header table."""
    doc = SimpleDocTemplate(str(path), pagesize=letter,
                            topMargin=0.75 * inch, bottomMargin=0.75 * inch,
                            leftMargin=1 * inch, rightMargin=1 * inch)
    styles = getSampleStyleSheet()
    story = []

    # Header table: clinic name + contact
    header_data = [
        [Paragraph(f"<b>{record.clinic_name}</b>", styles["Heading2"]),
         Paragraph(f"{record.clinic_address}<br/>{record.clinic_phone}", styles["Normal"])],
    ]
    header_table = Table(header_data, colWidths=[3.5 * inch, 3 * inch])
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.2 * inch))

    story.append(Paragraph("<b>MEDICAL REFERRAL</b>", styles["Heading1"]))
    story.append(Spacer(1, 0.1 * inch))

    # Referral date
    story.append(Paragraph(f"Date: {record.referral_date}", styles["Normal"]))
    story.append(Spacer(1, 0.1 * inch))

    # Patient info table
    patient_data = [
        ["Patient Name:", record.patient_name, "Date of Birth:", record.date_of_birth],
        ["PHN:", record.phn, "Urgency:", record.urgency],
    ]
    patient_table = Table(patient_data, colWidths=[1.5 * inch, 2 * inch, 1.5 * inch, 1.5 * inch])
    patient_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.whitesmoke),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(patient_table)
    story.append(Spacer(1, 0.15 * inch))

    # Referral details
    story.append(Paragraph(f"<b>Referred To:</b> {record.specialist_name} ({record.specialist_type})", styles["Normal"]))
    story.append(Paragraph(f"<b>Specialty:</b> {record.specialty}", styles["Normal"]))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph("<b>Reason for Referral:</b>", styles["Normal"]))
    story.append(Paragraph(record.reason_for_referral, styles["Normal"]))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph("<b>Relevant History:</b>", styles["Normal"]))
    story.append(Paragraph(record.relevant_history, styles["Normal"]))
    story.append(Spacer(1, 0.2 * inch))

    # Signature block
    story.append(Paragraph(f"Referring Physician: {record.referring_physician}", styles["Normal"]))
    story.append(Paragraph(f"Billing Number: {record.physician_billing_number}", styles["Normal"]))

    doc.build(story)


def build_plain_pdf(record: ReferralRecord, path: Path) -> None:
    """Plain text style — no tables, minimal formatting, like a typed letter."""
    doc = SimpleDocTemplate(str(path), pagesize=letter,
                            topMargin=1 * inch, bottomMargin=1 * inch,
                            leftMargin=1.25 * inch, rightMargin=1.25 * inch)
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    story = []

    story.append(Paragraph(record.clinic_name, styles["Heading2"]))
    story.append(Paragraph(record.clinic_address, normal))
    story.append(Paragraph(f"Tel: {record.clinic_phone}", normal))
    story.append(Spacer(1, 0.2 * inch))

    story.append(Paragraph(f"Date: {record.referral_date}", normal))
    story.append(Spacer(1, 0.15 * inch))

    story.append(Paragraph("To Whom It May Concern,", normal))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph(
        f"I am writing to refer my patient, <b>{record.patient_name}</b> "
        f"(DOB: {record.date_of_birth}, PHN: {record.phn}), "
        f"for assessment by {record.specialist_name}, {record.specialist_type}.",
        normal))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph(f"<b>Urgency:</b> {record.urgency}", normal))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph(f"<b>Reason for Referral:</b> {record.reason_for_referral}", normal))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph("<b>Relevant Clinical History:</b>", normal))
    story.append(Paragraph(record.relevant_history, normal))
    story.append(Spacer(1, 0.2 * inch))

    story.append(Paragraph("Please do not hesitate to contact our office if further information is required.", normal))
    story.append(Spacer(1, 0.15 * inch))

    story.append(Paragraph(f"Sincerely,", normal))
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph(f"{record.referring_physician}", normal))
    story.append(Paragraph(f"Billing #: {record.physician_billing_number}", normal))
    story.append(Paragraph(record.clinic_name, normal))

    doc.build(story)


def build_minimal_pdf(record: ReferralRecord, path: Path) -> None:
    """Minimal/messy style — inconsistent labels, some fields out of order."""
    doc = SimpleDocTemplate(str(path), pagesize=letter,
                            topMargin=1 * inch, bottomMargin=1 * inch,
                            leftMargin=1 * inch, rightMargin=1 * inch)
    styles = getSampleStyleSheet()

    label_style = ParagraphStyle("label", parent=styles["Normal"],
                                 fontName="Helvetica-Bold", fontSize=9)
    value_style = ParagraphStyle("value", parent=styles["Normal"], fontSize=10)

    story = []

    story.append(Paragraph("REFERRAL REQUEST", styles["Heading1"]))
    story.append(Paragraph(f"From: {record.clinic_name}", value_style))
    story.append(Spacer(1, 0.15 * inch))

    # Deliberately inconsistent field ordering and label names
    story.append(Paragraph("PATIENT DETAILS", label_style))
    story.append(Paragraph(f"Name: {record.patient_name}", value_style))
    story.append(Paragraph(f"Personal Health #: {record.phn}", value_style))
    story.append(Paragraph(f"D.O.B: {record.date_of_birth}", value_style))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph("REFERRAL INFO", label_style))
    story.append(Paragraph(f"Specialist: {record.specialist_name}", value_style))
    story.append(Paragraph(f"Type: {record.specialist_type}", value_style))
    story.append(Paragraph(f"Specialty: {record.specialty}", value_style))
    story.append(Paragraph(f"Priority: {record.urgency}", value_style))
    story.append(Paragraph(f"Ref Date: {record.referral_date}", value_style))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph("CLINICAL NOTES", label_style))
    story.append(Paragraph(record.reason_for_referral, value_style))
    story.append(Spacer(1, 0.05 * inch))
    story.append(Paragraph("Background:", label_style))
    story.append(Paragraph(record.relevant_history, value_style))
    story.append(Spacer(1, 0.15 * inch))

    story.append(Paragraph("REFERRING DR", label_style))
    story.append(Paragraph(f"{record.referring_physician} / {record.physician_billing_number}", value_style))
    story.append(Paragraph(f"Clinic Ph: {record.clinic_phone}", value_style))

    doc.build(story)


# ── Main ──────────────────────────────────────────────────────────────────────

def generate_all(output_dir: Path, n: int = 50, seed: int = 42) -> None:
    """Generate n synthetic referral PDFs and one ground truth JSON file."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    records: list[dict] = []

    builders = {
        "letterhead": build_letterhead_pdf,
        "plain": build_plain_pdf,
        "minimal": build_minimal_pdf,
    }

    for i in range(1, n + 1):
        record = build_record(i, rng)
        pdf_path = output_dir / record.file_name
        builders[record.layout_style](record, pdf_path)
        records.append(asdict(record))
        print(f"  [{i:02d}/{n}] {record.file_name} | {record.specialty:20s} | {record.urgency:8s} | {record.layout_style}")

    # Write ground truth
    gt_path = output_dir / "ground_truth.json"
    with open(gt_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    print(f"\nDone. {n} PDFs + ground_truth.json written to {output_dir}")


if __name__ == "__main__":
    data_dir = Path(__file__).parent.parent / "data" / "synthetic"
    generate_all(data_dir)
