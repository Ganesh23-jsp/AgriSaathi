import base64
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from google import genai

# Read the key from the existing backend .env (read only)
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Separate Gemini client for voice; v1beta is needed for the voice models
voice_client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options={"api_version": "v1beta"},
)

STT_MODEL = "gemini-3.5-transcribe"
TTS_MODEL = "gemini-3.8-flash-tts"
TTS_VOICE = "Kore"
# Correct audio labels for each file extension (do not let Windows guess)
AUDIO_MIME_TYPES = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".m4a": "audio/m4a",
    ".wav": "audio/wav",
    ".mp3": "audio/mp3",
}


def transcribe_telugu(audio_bytes: bytes, file_suffix: str = ".webm") -> str:
    """Telugu speech (audio bytes) -> Telugu text."""
    

                                               

    # Save the audio to a temporary file, because the upload works with a file path
    with tempfile.NamedTemporaryFile(delete=False, suffix=file_suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        mime_type = AUDIO_MIME_TYPES.get(file_suffix.lower(), "audio/webm")
        audio_file = voice_client.files.upload(
            file=tmp_path,
            config={"mime_type": mime_type},
        )
        

        interaction = voice_client.interactions.create(
            model=STT_MODEL,
            input=[
                {
                    "type": "audio",
                    "uri": audio_file.uri,
                    "mime_type": audio_file.mime_type,
                }
            ],
            generation_config={
                "transcription_config": {"language_codes": ["te-IN"]}
            },
        )
        
        return (interaction.output_text or "").strip()

    finally:
        os.remove(tmp_path)          # always delete the temporary file

def speak_telugu(text: str) -> bytes:
    """Telugu text -> WAV audio bytes."""
    interaction = voice_client.interactions.create(
        model=TTS_MODEL,
        input=[{"type": "user_input", "content": [{"type": "text", "text": text}]}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": TTS_VOICE}]},
    )
    return base64.b64decode(interaction.output_audio.data)


# Quick self-test: runs only when this file is run directly
if __name__ == "__main__":
    with open(r"E:\voice_test\Recording.m4a", "rb") as f:
        heard = transcribe_telugu(f.read(), ".m4a")
    print("Heard:", heard)

    audio = speak_telugu(heard)
    with open(r"E:\voice_test\echo_test.wav", "wb") as f:
        f.write(audio)
    print("Saved echo_test.wav")