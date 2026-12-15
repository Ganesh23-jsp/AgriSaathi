import json
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer


BASE_DIR = Path(__file__).parent

JSON_PATH = BASE_DIR / "data" / "knowledge_documents.json"

VECTOR_DB_PATH = BASE_DIR / "vector_db"

COLLECTION_NAME = "agris_aathi_knowledge"

MODEL_NAME = "intfloat/multilingual-e5-small"


def build_database():

    print("Loading knowledge documents...")

    with open(JSON_PATH, "r", encoding="utf-8") as file:
        documents = json.load(file)

    if not documents:
        raise ValueError("No knowledge documents found.")

    print("Total documents:", len(documents))

    print("\nLoading embedding model...")

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu"
    )

    client = chromadb.PersistentClient(
        path=str(VECTOR_DB_PATH)
    )

    # Rebuild this collection to avoid duplicate or stale records.
    existing = client.get_collection(COLLECTION_NAME) if any(
        item.name == COLLECTION_NAME
        for item in client.list_collections()
    ) else None

    if existing is not None:
        client.delete_collection(COLLECTION_NAME)

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"description": "AgriSaathi crop disease knowledge"}
    )

    ids = []
    texts = []
    metadatas = []

    for document in documents:

        ids.append(document["id"])

        texts.append(
            "passage: " + document["text"]
        )

        metadatas.append(document["metadata"])

    print("\nGenerating embeddings...")

    embeddings = model.encode(
        texts,
        batch_size=2,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True
    )

    print("\nStoring documents in ChromaDB...")

    collection.add(
        ids=ids,
        documents=texts,
        embeddings=embeddings.tolist(),
        metadatas=metadatas
    )

    print("\nVector database created successfully!")
    print("Collection:", COLLECTION_NAME)
    print("Stored records:", collection.count())
    print("Database location:", VECTOR_DB_PATH)


if __name__ == "__main__":
    build_database()