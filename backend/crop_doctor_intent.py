
import re

DOSAGE_KEYWORDS = [
    "how much pesticide",
    "pesticide dosage",
    "spray quantity",
    "spray dosage",
    "correct spray dosage",
    "dosage",
    "dose",
    "how many ml",
    "how much should i use",
    "ఎంత మోతాదు",
    "ఎంత మందు",
    "ఎన్ని ml",
    "ఎంత పిచికారీ చేయాలి"
]

TREATMENT_HISTORY_KEYWORDS = [
    # English
    "i sprayed",
    "already sprayed",
    "sprayed yesterday",
    "sprayed today",
    "after spraying",
    "medicine is not working",
    "the medicine is not working",
    "not working",
    "i applied pesticide",

    # Telugu script
    "నిన్న పిచికారీ",
    "పిచికారీ చేశాను",
    "మందు కొట్టాను",
    "మందు పనిచేయడం లేదు",

    # Roman Telugu
    "ninna spray chesanu",
    "spray chesanu",
    "mandhu kottanu",
    "mandu kottanu"
]

SYMPTOM_KEYWORDS = [
    # English
    "brown spots",
    "black spots",
    "yellow leaves",
    "yellow spots",
    "leaves are turning yellow",
    "leaves turning yellow",
    "turning yellow",
    "concentric rings",
    "circular spots",
    "leaf drying",
    "leaves drying",
    "leaves are drying",
    "my leaves are drying",
    "leaf lesions",
    "white powder",
    "powder on the leaves",

    # Telugu script
    "టమాటా ఆకులపై మచ్చలు",
    "గోధుమ మచ్చలు",
    "నల్లటి మచ్చలు",
    "పసుపు ఆకులు",
    "వలయాల్లాంటి మచ్చలు",
    "ఆకులు ఎండిపోతున్నాయి",
    "ఆకులు ఇంకా ఎండిపోతున్నాయి",
    "ఆకులపై మచ్చలు",
    "ఆకులపై తెల్లటి పొడి",
    "తెల్లటి పొడి కనిపిస్తోంది",

    # Roman Telugu
    "tomato leaves yellow avutunnayi",
    "aakulu pasupu ga marutunnayi",
    "aakulu endipotunnayi"
]


def normalize_text(text):
    if not isinstance(text, str):
        raise ValueError("Question must be a string.")

    return re.sub(r"\s+", " ", text.lower()).strip()


def contains_keyword(question, keywords):
    return any(keyword in question for keyword in keywords)


def detect_intent(question):
    question = normalize_text(question)

    if not question:
        return "general_question"

    if contains_keyword(question, DOSAGE_KEYWORDS):
        return "dosage_request"

    if contains_keyword(question, TREATMENT_HISTORY_KEYWORDS):
        return "treatment_history"

    if contains_keyword(question, SYMPTOM_KEYWORDS):
        return "disease_symptoms"

    return "general_question"


if __name__ == "__main__":
    print(detect_intent("My leaves are turning yellow."))
