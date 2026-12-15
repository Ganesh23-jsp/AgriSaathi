
import gc
import json
import re
from io import BytesIO
from pathlib import Path

import timm
import torch
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError
from safetensors.torch import load_file
from torchvision import transforms


app = FastAPI(
    title="AgriSaathi API",
    description="Backend API for plant disease detection",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

MAX_FILE_SIZE = 10 * 1024 * 1024

DEVICE = torch.device("cpu")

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

# These crops use the original detector when applying
# the repository's detector-selection rule.
ORIGINAL_DETECTOR_PRIORITY = {
    "apple",
    "mango",
    "cashew",
    "cherry",
    "strawberry",
    "rose",
}

# Different detector names and model-folder names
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

    # Case-insensitive fallback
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

    # Use the new detector for a crop outside the
    # original-detector priority list when confidence
    # is at least 80%.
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
    }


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
