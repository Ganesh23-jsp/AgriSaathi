
from crop_doctor_retrieval import (
    load_resources,
    tokenize,
    extract_fields
)

QUESTIONS = [
    "పాత ఆకులపై వలయాల్లాంటి మచ్చలు ఉన్నాయి",
    "మచ్చల చుట్టూ పసుపు రంగు కనిపిస్తోంది",
    "ఆకులపై నీటితో తడిసినట్టుగా మచ్చలు ఉన్నాయి",
    "ఆకుల కింది వైపు తెల్లటి బూజు కనిపిస్తోంది",
    "టమాటా ఆకులపై గోధుమ మచ్చలు ఉన్నాయి"
]


def main():
    _, collection = load_resources()

    stored = collection.get(
        where={"crop": "Tomato"},
        include=["documents", "metadatas"]
    )

    disease_tokens = {}

    for document, metadata in zip(
        stored["documents"],
        stored["metadatas"]
    ):
        fields = extract_fields(document)

        relevant_text = (
            fields.get("symptoms_te", "")
            + " "
            + fields.get("search_keywords_te", "")
        )

        disease_tokens[metadata["disease"]] = tokenize(
            relevant_text
        )

    early = disease_tokens["Early Blight"]
    late = disease_tokens["Late Blight"]

    early_unique = early - late
    late_unique = late - early
    shared = early & late

    print("\nEARLY BLIGHT DISTINCTIVE TOKENS:")
    print(sorted(early_unique))

    print("\nLATE BLIGHT DISTINCTIVE TOKENS:")
    print(sorted(late_unique))

    print("\nSHARED TOKENS:")
    print(sorted(shared))

    for question in QUESTIONS:
        query_tokens = tokenize(question)

        print("\n" + "=" * 65)
        print("QUESTION:", question)

        print(
            "Early-specific matches:",
            sorted(query_tokens & early_unique)
        )

        print(
            "Late-specific matches:",
            sorted(query_tokens & late_unique)
        )

        print(
            "Shared matches:",
            sorted(query_tokens & shared)
        )


if __name__ == "__main__":
    main()
