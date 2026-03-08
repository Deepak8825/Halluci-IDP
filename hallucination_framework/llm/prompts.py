from __future__ import annotations

_DOC_TYPE_EXAMPLES: dict[str, str] = {
    "invoice": (
        '{\n'
        '  "invoice_number": "INV-2024-00123",\n'
        '  "vendor_name": "Acme Corporation",\n'
        '  "total_amount": "1,250.00",\n'
        '  "date": "2024-01-15",\n'
        '  "due_date": "2024-02-14"\n'
        '}'
    ),
    "medical": (
        '{\n'
        '  "patient_name": "Jane Doe",\n'
        '  "date_of_birth": "1985-03-22",\n'
        '  "diagnosis": "Type 2 Diabetes",\n'
        '  "medication": "Metformin 500mg",\n'
        '  "physician_name": "Dr. Smith"\n'
        '}'
    ),
    "legal": (
        '{\n'
        '  "party_name": "John Doe",\n'
        '  "contract_date": "2024-06-01",\n'
        '  "effective_date": "2024-07-01",\n'
        '  "jurisdiction": "State of California",\n'
        '  "agreement_type": "Non-Disclosure Agreement"\n'
        '}'
    ),
    "generic": (
        '{\n'
        '  "field_1": "value from text",\n'
        '  "field_2": "another verbatim value"\n'
        '}'
    ),
}


def build_extraction_prompt(
    ocr_text: str,
    fields: list[str],
    doc_type: str,
) -> str:
    """Build a structured extraction prompt for the given document.

    Args:
        ocr_text: The raw OCR transcript of the document.
        fields: List of field names to extract.
        doc_type: One of "invoice", "medical", "legal", "generic".

    Returns:
        A complete, structured prompt string ready for the LLM.
    """
    example = _DOC_TYPE_EXAMPLES.get(doc_type, _DOC_TYPE_EXAMPLES["generic"])
    fields_str = "\n".join(f"  - {f}" for f in fields)

    prompt = f"""You are a document extraction specialist. Your task is to extract specific fields from the document text provided below.

## CRITICAL RULES
1. Extract ONLY values that appear VERBATIM in the provided OCR text.
2. Do NOT infer, guess, or hallucinate any values.
3. If a field value cannot be found verbatim in the text, return an empty string "" for that field.
4. Return ONLY valid JSON — no prose, no explanations, no markdown fences.
5. All keys must exactly match the requested field names (case-sensitive).

## DOCUMENT TYPE
{doc_type.upper()}

## FIELDS TO EXTRACT
{fields_str}

## EXAMPLE RESPONSE FORMAT (for {doc_type} documents)
{example}

## OCR TEXT
---
{ocr_text}
---

## YOUR RESPONSE (JSON only, no extra text)
"""
    return prompt
