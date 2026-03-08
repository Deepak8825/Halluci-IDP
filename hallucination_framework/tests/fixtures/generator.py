"""tests/fixtures/generator.py — sample fixtures for live and unit tests."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DocumentFixture:
    doc_type: str
    ocr_text: str
    ground_truth: dict[str, str]
    word_level: list[dict]  # [{word, bbox, confidence}]


_FIXTURES: dict[str, DocumentFixture] = {
    "invoice": DocumentFixture(
        doc_type="invoice",
        ocr_text=(
            "INVOICE\n"
            "Invoice Number: INV-2024-00123\n"
            "Vendor Name: Acme Corporation\n"
            "Date: 2024-01-15\n"
            "Due Date: 2024-02-14\n"
            "Total Due: $1,250.00\n"
            "Tax Amount: $112.50\n"
        ),
        ground_truth={
            "invoice_number": "INV-2024-00123",
            "vendor_name": "Acme Corporation",
            "date": "2024-01-15",
            "due_date": "2024-02-14",
            "total_due": "$1,250.00",
            "tax_amount": "$112.50",
        },
        word_level=[
            {"word": w, "bbox": {"left": 0, "top": 0, "width": 50, "height": 12}, "confidence": 0.93}
            for w in [
                "INVOICE", "Invoice", "Number:", "INV-2024-00123",
                "Vendor", "Name:", "Acme", "Corporation",
                "Date:", "2024-01-15", "Due", "Date:", "2024-02-14",
                "Total", "Due:", "$1,250.00", "Tax", "Amount:", "$112.50",
            ]
        ],
    ),
    "medical": DocumentFixture(
        doc_type="medical",
        ocr_text=(
            "PATIENT DISCHARGE SUMMARY\n"
            "Patient Name: Jane Doe\n"
            "Patient ID: PT-98765\n"
            "Date of Birth: 1985-03-22\n"
            "Primary Diagnosis: Type 2 Diabetes Mellitus\n"
            "Discharge Condition: Stable\n"
            "Attending Physician: Dr. Alice Smith\n"
        ),
        ground_truth={
            "patient_name": "Jane Doe",
            "patient_id": "PT-98765",
            "date_of_birth": "1985-03-22",
            "primary_diagnosis": "Type 2 Diabetes Mellitus",
            "discharge_condition": "Stable",
            "physician_name": "Dr. Alice Smith",
        },
        word_level=[
            {"word": w, "bbox": {"left": 0, "top": 0, "width": 50, "height": 12}, "confidence": 0.91}
            for w in [
                "PATIENT", "DISCHARGE", "SUMMARY",
                "Patient", "Name:", "Jane", "Doe",
                "Patient", "ID:", "PT-98765",
                "Date", "of", "Birth:", "1985-03-22",
                "Primary", "Diagnosis:", "Type", "2", "Diabetes", "Mellitus",
                "Discharge", "Condition:", "Stable",
                "Attending", "Physician:", "Dr.", "Alice", "Smith",
            ]
        ],
    ),
    "generic": DocumentFixture(
        doc_type="generic",
        ocr_text=(
            "Reference: REF-0042\n"
            "Description: Annual Service Agreement\n"
            "Status: Active\n"
        ),
        ground_truth={
            "reference": "REF-0042",
            "description": "Annual Service Agreement",
            "status": "Active",
        },
        word_level=[
            {"word": w, "bbox": {"left": 0, "top": 0, "width": 50, "height": 12}, "confidence": 0.88}
            for w in [
                "Reference:", "REF-0042",
                "Description:", "Annual", "Service", "Agreement",
                "Status:", "Active",
            ]
        ],
    ),
    "legal": DocumentFixture(
        doc_type="legal",
        ocr_text=(
            "SERVICE AGREEMENT\n"
            "Agreement Number: AGR-2024-00789\n"
            "Contract Value: $50,000.00\n"
            "Service Provider: TechCorp Solutions Inc.\n"
            "Client Name: GlobalBank Ltd.\n"
            "Jurisdiction: State of California\n"
            "Effective Date: 2024-03-01\n"
        ),
        ground_truth={
            "agreement_number": "AGR-2024-00789",
            "contract_value": "$50,000.00",
            "service_provider": "TechCorp Solutions Inc.",
            "client_name": "GlobalBank Ltd.",
            "jurisdiction": "State of California",
        },
        word_level=[
            {"word": w, "bbox": {"left": 0, "top": 0, "width": 50, "height": 12}, "confidence": 0.90}
            for w in [
                "SERVICE", "AGREEMENT",
                "Agreement", "Number:", "AGR-2024-00789",
                "Contract", "Value:", "$50,000.00",
                "Service", "Provider:", "TechCorp", "Solutions", "Inc.",
                "Client", "Name:", "GlobalBank", "Ltd.",
                "Jurisdiction:", "State", "of", "California",
                "Effective", "Date:", "2024-03-01",
            ]
        ],
    ),
}


def get_fixture(doc_type: str) -> DocumentFixture:
    """Return a DocumentFixture for the given doc_type.

    Args:
        doc_type: One of "invoice", "medical", "generic".

    Returns:
        DocumentFixture with ocr_text, ground_truth, and word_level.

    Raises:
        KeyError: If doc_type is not one of the registered fixtures.
    """
    if doc_type not in _FIXTURES:
        available = ", ".join(_FIXTURES.keys())
        raise KeyError(f"No fixture for doc_type '{doc_type}'. Available: {available}")
    return _FIXTURES[doc_type]
