
from crop_doctor_retrieval import (
    load_resources,
    tokenize,
    extract_fields,
    calculate_keyword_score,
    calculate_weighted_rrf
)

QUERY = "టమాటా ఆకులపై గోధుమ మచ్చలు ఉన్నాయి"
CROP = "Tomato"

FIELD_WEIGHTS = {
    "search_keywords_te": 4,
    "symptoms_te": 3,
    "search_keywords_en": 2,
    "symptoms": 1
}


def main():
    model, collection = load_resources()

    print("\nQUERY:", QUERY)
    print("CROP:", CROP)

    query_words = tokenize(QUERY)

    print("\nQUERY TOKENS:")
    print(sorted(query_words))

    stored = collection.get(
        where={"crop": CROP},
        include=["documents", "metadatas"]
    )

    query_embedding = model.encode(
        "query: " + QUERY,
        normalize_embeddings=True,
        convert_to_numpy=True
    ).tolist()

    vector_results = collection.query(
        query_embeddings=[query_embedding],
        n_results=len(stored["ids"]),
        where={"crop": CROP},
        include=["distances"]
    )

    vector_rank = {
        record_id: rank
        for rank, record_id in enumerate(
            vector_results["ids"][0], start=1
        )
    }

    vector_distance = dict(zip(
        vector_results["ids"][0],
        vector_results["distances"][0]
    ))

    results = []

    for record_id, document, metadata in zip(
        stored["ids"],
        stored["documents"],
        stored["metadatas"]
    ):
        fields = extract_fields(document)

        print("\n" + "=" * 65)
        print("RECORD:", record_id)
        print("DISEASE:", metadata.get("disease"))

        total_score = 0

        for field, weight in FIELD_WEIGHTS.items():
            field_words = tokenize(fields.get(field, ""))
            matches = query_words.intersection(field_words)

            field_score = len(matches) * weight
            total_score += field_score

            print(f"\nFIELD: {field}")
            print("Matching words:", sorted(matches))
            print("Weight:", weight)
            print("Field score:", field_score)

        print("\nTOTAL KEYWORD SCORE:", total_score)
        print("VECTOR RANK:", vector_rank[record_id])
        print("VECTOR DISTANCE:", vector_distance[record_id])

        results.append({
            "id": record_id,
            "disease": metadata.get("disease"),
            "keyword_score": total_score,
            "vector_rank": vector_rank[record_id]
        })

    keyword_sorted = sorted(
        results,
        key=lambda item: (
            item["keyword_score"],
            -item["vector_rank"]
        ),
        reverse=True
    )

    keyword_rank = {
        item["id"]: rank
        for rank, item in enumerate(keyword_sorted, start=1)
    }

    print("\n" + "=" * 65)
    print("FINAL RANKING COMPARISON")

    for item in results:
        item["hybrid_score"] = calculate_weighted_rrf(
            item["vector_rank"],
            keyword_rank[item["id"]]
        )

        print(
            item["id"],
            "|", item["disease"],
            "| Keyword:", item["keyword_score"],
            "| Vector rank:", item["vector_rank"],
            "| Keyword rank:", keyword_rank[item["id"]],
            "| Hybrid:", round(item["hybrid_score"], 8)
        )


if __name__ == "__main__":
    main()
