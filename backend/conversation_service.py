
from datetime import datetime, timezone

from bson import ObjectId

from database import conversations_collection


# --------------------------------------------------
# CONVERSATION CREATION
# --------------------------------------------------

def create_conversation(session_id: str, crop: str, disease: str):
    now = datetime.now(timezone.utc)

    conversation = {
        "session_id": session_id,
        "crop": crop,
        "disease": disease,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }

    result = conversations_collection.insert_one(conversation)

    conversation["_id"] = str(result.inserted_id)

    return conversation


# --------------------------------------------------
# ADD MESSAGE TO CONVERSATION
# --------------------------------------------------

def add_message(
    conversation_id: str,
    session_id: str,
    role: str,
    content: str,
):
    if role not in {"user", "assistant"}:
        raise ValueError("Invalid message role.")

    if not ObjectId.is_valid(conversation_id):
        return False

    result = conversations_collection.update_one(
        {
            "_id": ObjectId(conversation_id),
            "session_id": session_id,
        },
        {
            "$push": {
                "messages": {
                    "role": role,
                    "content": content,
                    "timestamp": datetime.now(timezone.utc),
                }
            },
            "$set": {
                "updated_at": datetime.now(timezone.utc)
            },
        },
    )

    return result.modified_count == 1


# --------------------------------------------------
# GET ONE CONVERSATION
# --------------------------------------------------

def get_conversation(conversation_id: str, session_id: str):

    if not ObjectId.is_valid(conversation_id):
        return None

    conversation = conversations_collection.find_one({
        "_id": ObjectId(conversation_id),
        "session_id": session_id,
    })

    if conversation is None:
        return None

    conversation["_id"] = str(conversation["_id"])

    return conversation


# --------------------------------------------------
# GET ALL CONVERSATIONS FOR A SESSION
# --------------------------------------------------

def get_session_conversations(session_id: str):

    conversations = conversations_collection.find(
        {"session_id": session_id}
    ).sort("updated_at", -1)

    results = []

    for conversation in conversations:
        results.append({
            "conversation_id": str(conversation["_id"]),
            "crop": conversation["crop"],
            "disease": conversation["disease"],
            "created_at": conversation["created_at"],
            "updated_at": conversation["updated_at"],
            "message_count": len(conversation.get("messages", [])),
        })

    return results
