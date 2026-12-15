
from pathlib import Path
from shutil import copy2
from openpyxl import load_workbook
from copy import copy

# --------------------------------------------------
# FILE LOCATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
WORKBOOK_PATH = (
    BASE_DIR
    / "data"
    / "AgriSaathi_Knowledge_Base_Populated.xlsx"
)

BACKUP_PATH = (
    BASE_DIR
    / "data"
    / "AgriSaathi_Knowledge_Base_before_Telugu_backup.xlsx"
)

# --------------------------------------------------
# TELUGU SYMPTOMS AND SEARCH KEYWORDS
# These are draft translations requiring review.
# --------------------------------------------------

TELUGU_KNOWLEDGE = {
    "AGRI-001": {
        "symptoms_te": (
            "సాధారణంగా పాత ఆకులపై చిన్న గోధుమ లేదా నల్లటి మచ్చలు "
            "కనిపించవచ్చు. మచ్చలలో వలయాల్లాంటి గీతలు ఉండవచ్చు. "
            "మచ్చల చుట్టూ పసుపు రంగు కనిపించి, ఆకులు క్రమంగా ఎండిపోవచ్చు."
        ),
        "search_keywords_en": (
            "tomato brown leaf spots; dark spots; concentric rings; "
            "target-like spots; yellow halo; older leaves drying"
        ),
        "search_keywords_te": (
            "టమాటా ఆకులపై గోధుమ మచ్చలు; నల్లటి మచ్చలు; "
            "వలయాల్లాంటి మచ్చలు; పసుపు వలయం; పాత ఆకులు ఎండిపోవడం"
        ),
    },

    "AGRI-002": {
        "symptoms_te": (
            "ఆకులపై నీటితో తడిసినట్టుగా కనిపించే లేత ఆకుపచ్చ లేదా "
            "బూడిదరంగు మచ్చలు ఏర్పడవచ్చు. అవి వేగంగా గోధుమ లేదా "
            "నల్లటి మచ్చలుగా విస్తరించవచ్చు. తేమ ఎక్కువగా ఉన్నప్పుడు "
            "ఆకుల కింది వైపు తెల్లటి బూజు వంటి పెరుగుదల కనిపించవచ్చు. "
            "కాండం, కాయలపై కూడా మచ్చలు రావచ్చు."
        ),
        "search_keywords_en": (
            "tomato water-soaked leaf spots; rapidly spreading brown spots; "
            "dark lesions; white growth under leaves; stem lesions; fruit lesions"
        ),
        "search_keywords_te": (
            "టమాటా ఆకులపై నీటితో తడిసిన మచ్చలు; వేగంగా వ్యాపించే మచ్చలు; "
            "గోధుమ మచ్చలు; నల్లటి మచ్చలు; ఆకుల కింద తెల్లటి బూజు; "
            "కాండంపై మచ్చలు; కాయలపై మచ్చలు"
        ),
    },

    "AGRI-003": {
        "symptoms_te": (
            "సాధారణంగా పాత బంగాళాదుంప ఆకులపై గోధుమరంగు మచ్చలు "
            "కనిపించవచ్చు. వాటిలో వలయాల్లాంటి గీతలు ఉండవచ్చు. "
            "మచ్చల చుట్టూ పసుపు రంగు ఏర్పడి, ఆకులు పసుపెక్కి "
            "ఎండిపోవచ్చు."
        ),
        "search_keywords_en": (
            "potato brown leaf spots; concentric rings; target-like lesions; "
            "yellowing leaves; older leaves drying"
        ),
        "search_keywords_te": (
            "బంగాళాదుంప ఆకులపై గోధుమ మచ్చలు; నల్లటి మచ్చలు; "
            "వలయాల్లాంటి మచ్చలు; పసుపు ఆకులు; పాత ఆకులు ఎండిపోవడం"
        ),
    },

    "AGRI-004": {
        "symptoms_te": (
            "బంగాళాదుంప ఆకులపై నీటితో తడిసినట్టుగా కనిపించే మచ్చలు "
            "ఏర్పడవచ్చు. అవి త్వరగా గోధుమ లేదా నల్లటి మచ్చలుగా మారి "
            "విస్తరించవచ్చు. తేమ ఎక్కువగా ఉన్నప్పుడు ఆకుల కింది వైపు "
            "తెల్లటి బూజు వంటి పెరుగుదల కనిపించవచ్చు. కాండం, "
            "దుంపలపై కూడా కుళ్ళు లక్షణాలు ఉండవచ్చు."
        ),
        "search_keywords_en": (
            "potato water-soaked leaf spots; rapidly spreading lesions; "
            "brown leaves; black lesions; white growth under leaves; "
            "stem lesions; tuber rot"
        ),
        "search_keywords_te": (
            "బంగాళాదుంప ఆకులపై నీటితో తడిసిన మచ్చలు; వేగంగా వ్యాపించే మచ్చలు; "
            "గోధుమ మచ్చలు; నల్లటి మచ్చలు; ఆకుల కింద తెల్లటి బూజు; "
            "కాండంపై మచ్చలు; దుంపలు కుళ్ళిపోవడం"
        ),
    },
}

NEW_COLUMNS = [
    "symptoms_te",
    "search_keywords_en",
    "search_keywords_te",
    "telugu_translation_status",
]


def main():
    if not WORKBOOK_PATH.exists():
        raise FileNotFoundError(
            f"Knowledge workbook not found: {WORKBOOK_PATH}"
        )

    # Keep a backup before modifying the workbook.
    copy2(WORKBOOK_PATH, BACKUP_PATH)
    print(f"Backup created: {BACKUP_PATH}")

    workbook = load_workbook(WORKBOOK_PATH)

    if "Disease_Knowledge" not in workbook.sheetnames:
        raise ValueError("Disease_Knowledge sheet not found.")

    sheet = workbook["Disease_Knowledge"]

    # Read existing headers.
    headers = {
        str(sheet.cell(row=1, column=col).value).strip(): col
        for col in range(1, sheet.max_column + 1)
        if sheet.cell(row=1, column=col).value is not None
    }

    # Add missing columns without removing existing columns.
    for column_name in NEW_COLUMNS:
        if column_name not in headers:
            new_col = sheet.max_column + 1

            # Copy the previous header style.
            previous_header = sheet.cell(row=1, column=new_col - 1)
            new_header = sheet.cell(row=1, column=new_col)

            if previous_header.has_style:
                new_header._style = copy(previous_header._style)

            new_header.value = column_name
            new_header.font = copy(previous_header.font)
            new_header.fill = copy(previous_header.fill)
            new_header.alignment = copy(previous_header.alignment)

            headers[column_name] = new_col

    if "record_id" not in headers:
        raise ValueError("record_id column not found.")

    # Fill Telugu content using record IDs.
    updated_records = 0

    for row in range(2, sheet.max_row + 1):
        record_id = sheet.cell(
            row=row,
            column=headers["record_id"]
        ).value

        if record_id not in TELUGU_KNOWLEDGE:
            continue

        record = TELUGU_KNOWLEDGE[record_id]

        for field, value in record.items():
            cell = sheet.cell(row=row, column=headers[field])

            # Do not overwrite existing content.
            if cell.value is None or str(cell.value).strip() == "":
                cell.value = value

        status_cell = sheet.cell(
            row=row,
            column=headers["telugu_translation_status"]
        )

        if status_cell.value is None or str(status_cell.value).strip() == "":
            status_cell.value = "draft_needs_review"

        updated_records += 1

    # Set readable column widths.
    sheet.column_dimensions[
        sheet.cell(1, headers["symptoms_te"]).column_letter
    ].width = 55

    sheet.column_dimensions[
        sheet.cell(1, headers["search_keywords_en"]).column_letter
    ].width = 45

    sheet.column_dimensions[
        sheet.cell(1, headers["search_keywords_te"]).column_letter
    ].width = 55

    sheet.column_dimensions[
        sheet.cell(1, headers["telugu_translation_status"]).column_letter
    ].width = 25

    # Wrap the new text cells.
    from openpyxl.styles import Alignment

    for row in range(2, sheet.max_row + 1):
        for field in NEW_COLUMNS:
            cell = sheet.cell(row=row, column=headers[field])
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True
            )

    workbook.save(WORKBOOK_PATH)

    # Reopen to verify that the workbook was saved.
    check_workbook = load_workbook(WORKBOOK_PATH, read_only=True)
    check_sheet = check_workbook["Disease_Knowledge"]

    print("\nKnowledge base updated successfully!")
    print(f"Records processed: {updated_records}")
    print(f"Total columns: {check_sheet.max_column}")
    print(f"Workbook: {WORKBOOK_PATH}")
    print(f"Backup: {BACKUP_PATH}")

    print("\nNew columns:")
    for column_name in NEW_COLUMNS:
        print(f"- {column_name}")

    check_workbook.close()


if __name__ == "__main__":
    main()
