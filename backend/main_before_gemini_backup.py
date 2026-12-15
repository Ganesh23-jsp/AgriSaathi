
import gc
import json
import re
import urllib.request
import urllib.error
from io import BytesIO
from pathlib import Path

import timm
import torch
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field
from safetensors.torch import load_file
from torchvision import transforms

from crop_doctor_retrieval import retrieve_top_match


app = FastAPI(
    title="AgriSaathi API",
    description="Backend API for plant disease detection and farmer assistance",
    version="2.1.0",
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
    crop: str = Field(min_length=1, max_length=50)
    disease: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

MAX_FILE_SIZE = 10 * 1024 * 1024

DEVICE = torch.device("cpu")

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "qwen3:4b"

# Existing backend models
BASE_DIR = Path(__file__).parent / "models" / "agris_aathi_models"

# Newly downloaded multicrop models
MULTICROP_DIR = (
    Path(__file__).parent.parent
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

def normalize_name(name: str) -> str:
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
# OLLAMA CHAT GENERATION
# --------------------------------------------------

def generate_farmer_response(crop, disease, question, knowledge):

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
4. Use the supplied knowledge record only when relevant
   to the farmer's question and detected crop and disease.
5. The retrieved record is a candidate, not automatically
   a verified source.
6. Check verification_status before using treatment advice.
7. If verification_status is not "verified", do not present
   pesticide names, chemical treatments or dosages as
   confirmed recommendations.
8. Never invent pesticide names, chemical dosages,
   application frequencies or safety instructions.
9. If reliable information is unavailable, clearly say so.
10. For uncertain or serious cases, recommend contacting
    a qualified local agricultural officer.
11. Do not claim that you have examined the plant image.
12. Give concise, practical answers.

RETRIEVED KNOWLEDGE:

{knowledge_context}
"""

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": question,
            },
        ],
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "options": {
            "temperature": 0.3,
            "num_ctx": 4096,
            "num_predict": 512,
        },
    }

    request_data = json.dumps(
        payload,
        ensure_ascii=False,
    ).encode("utf-8")

    ollama_request = urllib.request.Request(
        OLLAMA_URL,
        data=request_data,
        headers={
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            ollama_request,
            timeout=180,
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        answer = result.get("message", {}).get("content", "").strip()

        if not answer:
            raise HTTPException(
                status_code=502,
                detail="The AI assistant returned an empty response.",
            )

        return answer

    except urllib.error.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail="Ollama could not process the farmer's question.",
        )

    except urllib.error.URLError:
        raise HTTPException(
            status_code=503,
            detail="Ollama is unavailable. Please check that Ollama is running.",
        )

    except TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="The AI response took too long. Please try again.",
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
    return {
        "status": "healthy",
        "service": "AgriSaathi Backend",
        "models_available": MULTICROP_DIR.exists(),
        "detectors_available": DETECTORS_DIR.exists(),
        "model_loading": "lazy",
        "chat_model": OLLAMA_MODEL,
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

    crop = request.crop.strip()
    disease = request.disease.strip()
    question = request.message.strip()

    if not crop or not disease or not question:
        raise HTTPException(
            status_code=400,
            detail="Crop, disease and message are required.",
        )

    # STEP 1: Retrieve relevant agricultural knowledge
    try:
        knowledge = retrieve_top_match(
            query=question,
            crop=crop,
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve agricultural knowledge.",
        )

    # STEP 2: Generate answer using Qwen3
    answer = generate_farmer_response(
        crop=crop,
        disease=disease,
        question=question,
        knowledge=knowledge,
    )

    # STEP 3: Return answer and retrieval information
    return {
        "status": "success",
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
