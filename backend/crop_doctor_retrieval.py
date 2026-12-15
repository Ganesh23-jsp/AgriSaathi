
import re
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "vector_db"
COLLECTION_NAME = "agris_aathi_knowledge"

MODEL_NAME = "intfloat/multilingual-e5-small"

RRF_K = 60
KEYWORD_WEIGHT = 2.0
VECTOR_WEIGHT = 1.0


# --------------------------------------------------
# 2. LOAD DATABASE AND EMBEDDING MODEL
# --------------------------------------------------

client = chromadb.PersistentClient(path=str(DB_PATH))

collection = client.get_collection(
    name=COLLECTION_NAME
)

embedding_model = SentenceTransformer(MODEL_NAME)


# --------------------------------------------------
# 3. TEXT NORMALIZATION
# --------------------------------------------------

def normalize_text(text):
    text = str(text or "").lower()
    text = re.sub(r"[^a-z0-9\s\u0c00-\u0c7f]", " ", text)
    return " ".join(text.split())

# --------------------------------------------------
# 4. KEYWORD EXTRACTION
# --------------------------------------------------

def extract_keywords(text):
    normalized = normalize_text(text)

    stopwords = {
        "the", "is", "are", "was", "were",
        "what", "which", "how", "why",
        "for", "in", "on", "of", "to",
        "a", "an", "and", "or", "this",
        "that", "with", "my", "me", "do",
        "does", "can", "could", "should",
        "tell", "please", "about", "common",
        "symptoms", "disease"
    }

    return {
        word for word in normalized.split()
        if word not in stopwords and len(word) > 1
    }


# --------------------------------------------------
# 5. CROP AND DISEASE MATCHING
# --------------------------------------------------

def matches_crop(metadata, crop):
    stored_crop = normalize_text(metadata.get("crop", ""))
    requested_crop = normalize_text(crop)

    return stored_crop == requested_crop


def matches_disease(metadata, disease):
    stored_disease = normalize_text(metadata.get("disease", ""))
    requested_disease = normalize_text(disease)

    return stored_disease == requested_disease


# --------------------------------------------------
# 6. HYBRID RETRIEVAL
# --------------------------------------------------

def retrieve_top_match(query, crop=None, disease=None):

    # Retrieve all records so exact disease matching
    # can be performed before selecting a result.

    result = collection.get(
        include=["documents", "metadatas"]
    )

    documents = result.get("documents") or []
    metadatas = result.get("metadatas") or []
    ids = result.get("ids") or []

    if not documents:
        return None

    records = []

    for record_id, document, metadata in zip(
        ids, documents, metadatas
    ):
        metadata = metadata or {}

        if crop and not matches_crop(metadata, crop):
            continue

        records.append({
            "id": record_id,
            "document": document,
            "metadata": metadata
        })

    if not records:
        return None

    # Exact crop + disease match has priority.

    if disease:
        exact_matches = [
            record 
            for record in records
            if matches_disease(record["metadata"], disease)
        ]
        if not exact_matches:
            return None
        records = exact_matches

    # Multilingual semantic similarity.

    query_embedding = embedding_model.encode(
        "query: " + query,
        normalize_embeddings=True
    ).tolist()

    query_result = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(20, len(documents)),
        include=["distances", "metadatas", "documents"]
    )

    vector_ranks = {}

    if query_result["ids"]:
        for rank, record_id in enumerate(
            query_result["ids"][0], start=1
        ):
            vector_ranks[record_id] = rank

    # Keyword scoring.

    query_keywords = extract_keywords(query)

    scored_records = []

    for record in records:

        record_id = record["id"]
        metadata = record["metadata"]
        document = record["document"]

        searchable_text = normalize_text(
            document + " " + " ".join(
                str(value)
                for value in metadata.values()
            )
        )

        document_keywords = extract_keywords(searchable_text)

        overlap = len(query_keywords & document_keywords)

        keyword_score = (
            overlap / len(query_keywords)
            if query_keywords else 0
        )

        vector_rank = vector_ranks.get(record_id)

        vector_score = (
            VECTOR_WEIGHT / (RRF_K + vector_rank)
            if vector_rank else 0
        )

        keyword_rank = (
            1 if keyword_score > 0 else None
        )

        keyword_rrf = (
            KEYWORD_WEIGHT / (RRF_K + keyword_rank)
            if keyword_rank else 0
        )

        final_score = vector_score + keyword_rrf + keyword_score

        scored_records.append({
            "record": record,
            "score": final_score,
            "keyword_score": keyword_score
        })

    scored_records.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    best = scored_records[0]["record"]

    metadata = best["metadata"]

    return {
        **metadata,
        "record_id": metadata.get("record_id", best["id"]),
        "document": best["document"],
        "retrieval_score": round(
            scored_records[0]["score"], 4
        )
    }
