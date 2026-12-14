
import gc
import json
import os
import re
from io import BytesIO
from pathlib import Path

import timm
import torch

import base64
import time
from fastapi import Form
from voice_service import transcribe_telugu, speak_telugu

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field
from safetensors.torch import load_file
from torchvision import transforms

from crop_doctor_retrieval import retrieve_top_match
from database import client, db

from conversation_service import (
    create_conversation,
    get_conversation,
    get_session_conversations,
    add_message,
)
# --------------------------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Can be changed later through the .env file.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

gemini_client = (
    genai.Client(api_key=GEMINI_API_KEY)
    if GEMINI_API_KEY
    else None
)


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="AgriSaathi API",
    description="Backend API for plant disease detection and farmer assistance",
    version="2.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# --------------------------------------------------
# CHAT REQUEST MODEL
# --------------------------------------------------

class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    conversation_id: str = Field(min_length=1, max_length=100)
    crop: str = Field(min_length=1, max_length=50)
    disease: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)

class ConversationCreateRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    crop: str = Field(min_length=1, max_length=50)
    disease: str = Field(min_length=1, max_length=100)
# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

MAX_FILE_SIZE = 10 * 1024 * 1024

DEVICE = torch.device("cpu")

# Existing backend models
BASE_DIR = Path(__file__).resolve().parent / "models" / "agris_aathi_models"

# Newly downloaded multicrop models
MULTICROP_DIR = (
    Path(__file__).resolve().parent.parent
    / "models"
    / "multicrop-disease-models"
)

DETECTORS_DIR = MULTICROP_DIR / "detectors"

DETECTOR_SWITCH_THRESHOLD = 80.0
MIN_CROP_CONFIDENCE = 60.0
MIN_DISEASE_CONFIDENCE = 45.0

ORIGINAL_DETECTOR_PRIORITY = {
    "apple",
    "mango",
    "cashew",
    "cherry",
    "strawberry",
    "rose",
}

FOLDER_ALIASES = {
    "castardapple": "Custard_apple",
    "pomegranate": "pomrgranet",
    "pepper": "Black_Pepper",
}


# --------------------------------------------------
# MODEL DIRECTORY MAPPING
# --------------------------------------------------

def normalize_name(name: str):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def get_crop_model_dir(crop_name: str):

    normalized = normalize_name(crop_name)

    folder_name = FOLDER_ALIASES.get(
        normalized,
        crop_name,
    )

    candidate = MULTICROP_DIR / folder_name

    if candidate.is_dir():
        return candidate

    if not MULTICROP_DIR.exists():
        return None

    for folder in MULTICROP_DIR.iterdir():

        if not folder.is_dir():
            continue

        if folder.name.startswith(".") or folder.name == "detectors":
            continue

        if normalize_name(folder.name) == normalize_name(folder_name):
            return folder

    return None


# --------------------------------------------------
# MODEL LOADING
# --------------------------------------------------

def load_classifier(model_dir: Path):

    config_path = model_dir / "config.json"
    weights_path = model_dir / "model.safetensors"

    if not config_path.exists() or not weights_path.exists():
        raise FileNotFoundError(
            f"Model files missing in {model_dir}"
        )

    with open(config_path, "r", encoding="utf-8") as file:
        config = json.load(file)

    classes = config["classes"]
    labels = config.get("labels", classes)

    model = timm.create_model(
        config["arch"],
        pretrained=False,
        num_classes=len(classes),
    )

    weights = load_file(
        str(weights_path),
        device="cpu",
    )

    model.load_state_dict(weights, strict=True)

    model = model.to(DEVICE)
    model.eval()

    preprocess = transforms.Compose([
        transforms.Resize(
            (config["image_size"], config["image_size"])
        ),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=config["mean"],
            std=config["std"],
        ),
    ])

    del weights
    gc.collect()

    return {
        "model": model,
        "classes": classes,
        "labels": labels,
        "preprocess": preprocess,
    }


# --------------------------------------------------
# PREDICTION
# --------------------------------------------------

def predict(image: Image.Image, classifier: dict):

    tensor = classifier["preprocess"](image).unsqueeze(0)

    with torch.inference_mode():
        logits = classifier["model"](tensor)
        probabilities = torch.softmax(logits, dim=1)[0]

    confidence, index = torch.max(probabilities, dim=0)

    predicted_index = index.item()

    return {
        "class": classifier["classes"][predicted_index],
        "label": classifier["labels"][predicted_index],
        "confidence": round(confidence.item() * 100, 2),
        "scores": {
            classifier["labels"][i]: round(
                probability.item() * 100, 2
            )
            for i, probability in enumerate(probabilities)
        },
    }


def predict_from_directory(image: Image.Image, model_dir: Path):

    classifier = load_classifier(model_dir)

    try:
        result = predict(image, classifier)

    finally:
        del classifier
        gc.collect()

    return result


# --------------------------------------------------
# CROP DETECTION
# --------------------------------------------------

def detect_crop(image: Image.Image):

    original_result = predict_from_directory(
        image,
        DETECTORS_DIR / "original",
    )

    new_result = predict_from_directory(
        image,
        DETECTORS_DIR / "new",
    )

    new_crop = normalize_name(new_result["class"])

    if (
        new_crop not in ORIGINAL_DETECTOR_PRIORITY
        and new_result["confidence"] >= DETECTOR_SWITCH_THRESHOLD
    ):
        selected = new_result
        detector_used = "new"

    else:
        selected = original_result
        detector_used = "original"

    return {
        **selected,
        "detector_used": detector_used,
        "original_detector": original_result,
        "new_detector": new_result,
    }


# --------------------------------------------------
# GEMINI AI CHAT GENERATION
# --------------------------------------------------


def generate_farmer_response(
    crop,
    disease,
    question,
    knowledge,
    conversation_history=None,
):

    if gemini_client is None:
        raise HTTPException(
            status_code=503,
            detail="Gemini API key is not configured.",
        )

    if knowledge:
        knowledge_context = json.dumps(
            knowledge,
            ensure_ascii=False,
            indent=2,
        )
    else:
        knowledge_context = (
            "No relevant knowledge record was retrieved. "
            "Do not invent disease-specific treatment information."
        )

    system_prompt = f"""
You are AgriSaathi, a helpful agricultural assistant
for Indian farmers.

The farmer's detected crop is: {crop}
The detected disease is: {disease}

IMPORTANT RULES:

1. Answer in the same language used by the farmer.
2. Support Telugu, English and simple Roman Telugu.
3. Use simple language that farmers can understand.
4. Remember and use the previous conversation when relevant.
5. Understand follow-up questions using the conversation history.
6. Do not ask the farmer to repeat information already provided.
7. Use the supplied knowledge record only when relevant
   to the farmer's question and detected crop and disease.
8. The retrieved record is a candidate, not automatically
   a verified source.
9. Check verification_status before using treatment advice.
10. If verification_status is not "verified", do not present
    pesticide names, chemical treatments or dosages as
    confirmed recommendations.
11. Never invent pesticide names, chemical dosages,
    application frequencies or safety instructions.
12. If reliable information is unavailable, clearly say so.
13. For uncertain or serious cases, recommend contacting
    a qualified local agricultural officer.
14. Do not claim that you have examined the plant image.
15. Give concise, practical answers.
16. If the farmer's question is unclear, ask one simple
    follow-up question.
17. Do not make up information that is not supported
    by reliable agricultural knowledge.
18. Write in plain text only. Do not use markdown symbols
    like ** or *. Use simple numbered lines if needed.

RETRIEVED KNOWLEDGE:

{knowledge_context}
"""

    # Convert saved messages into Gemini conversation format.
    contents = []

    for item in (conversation_history or []):
        role = item.get("role")
        content = item.get("content", "")

        if role == "user":
            gemini_role = "user"
        elif role == "assistant":
            gemini_role = "model"
        else:
            continue

        contents.append({
            "role": gemini_role,
            "parts": [{"text": content}],
        })

    # Add the current question.
    contents.append({
        "role": "user",
        "parts": [{"text": question}],
    })

    try:

        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config={
                "system_instruction": system_prompt,
                "max_output_tokens": 2048,
                "thinking_config": {
                    "thinking_level": "LOW"
                },
            },
        )

        answer = (response.text or "").strip()

        if not answer:
            raise HTTPException(
                status_code=502,
                detail="Gemini returned an empty response.",
            )

        return answer

    except HTTPException:
        raise

    except Exception as error:

        print("Gemini API error type:", type(error).__name__)
        print("Gemini API error details:", str(error))

        raise HTTPException(
            status_code=502,
            detail="Gemini could not process the farmer's question. Please try again.",
        )


# --------------------------------------------------
# API ROUTES
# --------------------------------------------------

@app.get("/")
def home():

    return {
        "message": "Welcome to AgriSaathi API",
        "status": "running",
    }



@app.get("/health")
def health_check():

    try:
        client.admin.command("ping")
        database_status = "connected"

    except Exception as error:
        print("MongoDB health check error:", str(error))
        database_status = "disconnected"

    return {
        "status": "healthy",
        "service": "AgriSaathi Backend",
        "models_available": MULTICROP_DIR.exists(),
        "detectors_available": DETECTORS_DIR.exists(),
        "model_loading": "lazy",
        "chat_model": GEMINI_MODEL,
        "gemini_configured": gemini_client is not None,
        "database": database_status,
        "database_name": db.name,
    }


# --------------------------------------------------
# CONVERSATION MANAGEMENT APIs
# --------------------------------------------------

@app.post("/api/conversations")
def create_new_conversation(request: ConversationCreateRequest):

    session_id = request.session_id.strip()
    crop = request.crop.strip()
    disease = request.disease.strip()

    if not session_id or not crop or not disease:
        raise HTTPException(
            status_code=400,
            detail="Session ID, crop and disease are required.",
        )

    conversation = create_conversation(
        session_id=session_id,
        crop=crop,
        disease=disease,
    )

    return {
        "status": "success",
        "message": "New conversation created.",
        "conversation": conversation,
    }


@app.get("/api/conversations/{session_id}")
def list_conversations(session_id: str):

    if not session_id.strip():
        raise HTTPException(
            status_code=400,
            detail="Session ID is required.",
        )

    conversations = get_session_conversations(session_id)

    return {
        "status": "success",
        "conversations": conversations,
    }


@app.get("/api/conversations/{session_id}/{conversation_id}")
def retrieve_conversation(
    session_id: str,
    conversation_id: str,
):

    conversation = get_conversation(
        conversation_id=conversation_id,
        session_id=session_id,
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    return {
        "status": "success",
        "conversation": conversation,
    }

# --------------------------------------------------
# CROP DISEASE IMAGE UPLOAD
# --------------------------------------------------

@app.post("/api/upload")
async def upload_plant_image(file: UploadFile = File(...)):

    if (
        not file.content_type
        or not file.content_type.startswith("image/")
    ):
        raise HTTPException(
            status_code=400,
            detail="Please upload an image file.",
        )

    image_bytes = await file.read(MAX_FILE_SIZE + 1)

    if len(image_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image size must not exceed 10 MB.",
        )

    try:

        with Image.open(BytesIO(image_bytes)) as image:

            image_format = image.format
            width, height = image.size
            image.verify()

        if image_format not in {"JPEG", "PNG", "WEBP"}:
            raise HTTPException(
                status_code=400,
                detail="Supported image formats: JPEG, PNG, and WEBP.",
            )

        with Image.open(BytesIO(image_bytes)) as image:
            image = image.convert("RGB")

    except UnidentifiedImageError:

        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a readable image.",
        )

    except OSError:

        raise HTTPException(
            status_code=400,
            detail="The image file is damaged or invalid.",
        )

    if not MULTICROP_DIR.exists():

        raise HTTPException(
            status_code=500,
            detail="Multicrop model directory not found.",
        )

    # STEP 1: Detect crop
    crop_result = detect_crop(image)

    crop_name = crop_result["class"]

    # STEP 2: Check crop confidence
    if crop_result["confidence"] < MIN_CROP_CONFIDENCE:

        return {
            "message": "Crop could not be identified confidently.",
            "prediction_status": "uncertain_crop",
            "crop_prediction": crop_result,
            "disease_prediction": None,
        }

    # STEP 3: Find corresponding disease model
    disease_model_dir = get_crop_model_dir(crop_name)

    if disease_model_dir is None:

        return {
            "message": (
                f"No disease classifier is available for {crop_name}."
            ),
            "prediction_status": "unsupported_crop",
            "crop_prediction": crop_result,
            "disease_prediction": None,
        }

    # STEP 4: Load only the selected crop classifier
    disease_result = predict_from_directory(
        image,
        disease_model_dir,
    )

    # STEP 5: Check disease confidence
    if disease_result["confidence"] < MIN_DISEASE_CONFIDENCE:

        prediction_status = "low_disease_confidence"
        message = "Disease prediction confidence is low."

    else:

        prediction_status = "completed"
        message = "Image processed successfully."

    return {
        "message": message,
        "filename": file.filename,
        "format": image_format,
        "width": width,
        "height": height,
        "prediction_status": prediction_status,
        "crop_prediction": crop_result,
        "disease_prediction": disease_result,
        "model_used": disease_model_dir.name,
        "notice": (
            "Predictions are model estimates, not confirmed diagnoses."
        ),
    }


# --------------------------------------------------
# AGRISAATHI FARMER CHAT API
# --------------------------------------------------


@app.post("/api/chat")
def farmer_chat(request: ChatRequest):

    session_id = request.session_id.strip()
    conversation_id = request.conversation_id.strip()
    crop = request.crop.strip()
    disease = request.disease.strip()
    question = request.message.strip()

    if not all([
        session_id,
        conversation_id,
        crop,
        disease,
        question,
    ]):
        raise HTTPException(
            status_code=400,
            detail="All chat fields are required.",
        )

    # STEP 1: Verify conversation ownership.
    conversation = get_conversation(
        conversation_id=conversation_id,
        session_id=session_id,
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    # STEP 2: Verify crop and disease.
    if (
        conversation["crop"].lower() != crop.lower()
        or conversation["disease"].lower() != disease.lower()
    ):
        raise HTTPException(
            status_code=400,
            detail="Crop or disease does not match this conversation.",
        )

    # STEP 3: Retrieve relevant agricultural knowledge.
    try:

        knowledge = retrieve_top_match(
            query=f"{crop} {disease} {question}",
            crop=crop,
            disease=disease,
        )

    except Exception as error:

        print(
            f"Knowledge retrieval error: {type(error).__name__}"
        )

        raise HTTPException(
            status_code=500,
            detail="Could not retrieve agricultural knowledge.",
        )

    # STEP 4: Load previous conversation messages.
    conversation_history = conversation.get("messages", [])

    # STEP 5: Generate answer using Gemini and conversation history.
    answer = generate_farmer_response(
        crop=crop,
        disease=disease,
        question=question,
        knowledge=knowledge,
        conversation_history=conversation_history,
    )

    # STEP 6: Save the new question and answer.
    user_saved = add_message(
        conversation_id=conversation_id,
        session_id=session_id,
        role="user",
        content=question,
    )

    assistant_saved = add_message(
        conversation_id=conversation_id,
        session_id=session_id,
        role="assistant",
        content=answer,
    )

    if not user_saved or not assistant_saved:
        raise HTTPException(
            status_code=500,
            detail="Could not save the conversation messages.",
        )

    # STEP 7: Return the response.
    return {
        "status": "success",
        "conversation_id": conversation_id,
        "crop": crop,
        "disease": disease,
        "question": question,
        "answer": answer,
        "knowledge_retrieved": knowledge is not None,
        "retrieved_record": (
            {
                "record_id": knowledge["record_id"],
                "disease": knowledge["disease"],
                "verification_status": knowledge["verification_status"],
                "telugu_translation_status": knowledge[
                    "telugu_translation_status"
                ],
            }
            if knowledge
            else None
        ),
        "notice": (
            "AI-generated agricultural guidance. "
            "Verify treatment decisions with a qualified agricultural expert."
        ),
    }
# --------------------------------------------------
# AGRISAATHI VOICE CHAT API (Telugu speech in, Telugu speech out)
# --------------------------------------------------

import base64
from fastapi import Form
from voice_service import transcribe_telugu, speak_telugu

MAX_AUDIO_SIZE = 10 * 1024 * 1024


@app.post("/api/voice-chat")
def farmer_voice_chat(
    session_id: str = Form(...),
    conversation_id: str = Form(...),
    crop: str = Form(...),
    disease: str = Form(...),
    audio: UploadFile = File(...),
):

    # STEP 1: Read the audio file.
    audio_bytes = audio.file.read(MAX_AUDIO_SIZE + 1)

    if not audio_bytes:
        raise HTTPException(status_code=400, detail="The audio file is empty.")

    if len(audio_bytes) > MAX_AUDIO_SIZE:
        raise HTTPException(status_code=413, detail="Audio size must not exceed 10 MB.")

    suffix = Path(audio.filename or "").suffix or ".webm"

    # STEP 2: Telugu speech -> Telugu text.
    try:
        question = transcribe_telugu(audio_bytes, suffix)
    except Exception as error:
        print("Voice transcription error:", type(error).__name__, str(error))
        raise HTTPException(
            status_code=502,
            detail="Could not understand the voice recording. Please try again.",
        )

    if not question:
        raise HTTPException(status_code=400, detail="No speech was detected in the recording.")

    if len(question) > 1000:
        raise HTTPException(status_code=400, detail="The spoken question is too long.")

    # STEP 3: Reuse the existing text chat (RAG + Gemini + saving messages).
        # STEP 3: Reuse the existing text chat, retrying if Gemini is busy.
    chat_request = ChatRequest(
        session_id=session_id,
        conversation_id=conversation_id,
        crop=crop,
        disease=disease,
        message=question,
    )

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            chat_result = farmer_chat(chat_request)
            break                                   # success: stop retrying

        except HTTPException as error:
            # Retry only "Gemini failed" errors (502), and only if attempts remain
            if error.status_code != 502 or attempt == max_attempts:
                raise

            wait_seconds = 2 * attempt              # backoff: 2 s, then 4 s
            print(f"Gemini busy, retrying in {wait_seconds} s (attempt {attempt}/{max_attempts})")
            time.sleep(wait_seconds)
    
    # STEP 4: Telugu answer text -> Telugu speech.
    try:
        answer_audio = speak_telugu(chat_result["answer"])
        answer_audio_base64 = base64.b64encode(answer_audio).decode("ascii")
    except Exception as error:
        print("Voice synthesis error:", type(error).__name__, str(error))
        answer_audio_base64 = None      # the text answer still reaches the farmer

    # STEP 5: Return everything the text chat returns, plus voice fields.
    return {
        **chat_result,
        "transcribed_question": question,
        "answer_audio_base64": answer_audio_base64,
        "answer_audio_format": "wav",
    }