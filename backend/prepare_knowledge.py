
import json
from pathlib import Path
from openpyxl import load_workbook

BASE_DIR = Path(__file__).resolve().parent
WORKBOOK_PATH = BASE_DIR / "data" / "AgriSaathi_Knowledge_Base_Populated.xlsx"
OUTPUT_PATH = BASE_DIR / "data" / "knowledge_documents.json"


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def main():
    if not WORKBOOK_PATH.exists():
        raise FileNotFoundError(f"Workbook not found: {WORKBOOK_PATH}")

    workbook = load_workbook(WORKBOOK_PATH, data_only=True)
    sheet = workbook["Disease_Knowledge"]

    headers = {
        clean(sheet.cell(1, col).value): col
        for col in range(1, sheet.max_column + 1)
        if sheet.cell(1, col).value is not None
    }

    required_columns = ["record_id", "crop", "disease"]

    for column in required_columns:
        if column not in headers:
            raise ValueError(f"Missing required column: {column}")

    documents = []

    # Fields useful for retrieval and farmer questions.
    knowledge_fields = [
        "scientific_cause",
        "pathogen_type",
        "symptoms",
        "symptoms_te",
        "favorable_conditions",
        "spread_mechanism",
        "survival_sources",
        "severity_indicators",
        "immediate_actions",
        "non_chemical_management",
        "chemical_management",
        "prevention",
        "when_to_contact_expert",
        "search_keywords_en",
        "search_keywords_te",
    ]

    for row in range(2, sheet.max_row + 1):
        record_id = clean(sheet.cell(row, headers["record_id"]).value)
        crop = clean(sheet.cell(row, headers["crop"]).value)
        disease = clean(sheet.cell(row, headers["disease"]).value)

        if not record_id or not crop or not disease:
            continue

        text_parts = [
            f"Crop: {crop}",
            f"Disease: {disease}",
        ]

        for field in knowledge_fields:
            if field in headers:
                value = clean(
                    sheet.cell(row, headers[field]).value
                )

                if value:
                    text_parts.append(f"{field}: {value}")

        document_text = "\n".join(text_parts)

        metadata = {
            "record_id": record_id,
            "crop": crop,
            "disease": disease,
            "verification_status": clean(
                sheet.cell(
                    row,
                    headers["verification_status"]
                ).value
            ) if "verification_status" in headers else "unknown",
            "telugu_translation_status": clean(
                sheet.cell(
                    row,
                    headers["telugu_translation_status"]
                ).value
            ) if "telugu_translation_status" in headers else "unknown",
            "supported_language": clean(
                sheet.cell(
                    row,
                    headers["supported_language"]
                ).value
            ) if "supported_language" in headers else "",
            "source_ids": clean(
                sheet.cell(
                    row,
                    headers["source_ids"]
                ).value
            ) if "source_ids" in headers else "",
        }

        documents.append({
            "id": record_id,
            "text": document_text,
            "metadata": metadata
        })

    workbook.close()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as file:
        json.dump(
            documents,
            file,
            ensure_ascii=False,
            indent=4
        )

    print("\nKnowledge preparation completed!")
    print(f"Total documents: {len(documents)}")
    print(f"Output file: {OUTPUT_PATH}")

    for document in documents:
        print(
            f'{document["id"]} | '
            f'{document["metadata"]["crop"]} | '
            f'{document["metadata"]["disease"]} | '
            f'Telugu: {document["metadata"]["telugu_translation_status"]}'
        )


if __name__ == "__main__":
    main()
