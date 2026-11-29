import requests

GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


def transcribe_audio(audio_file, api_key):
    if not api_key:
        raise RuntimeError("Groq API key is missing.")

    filename = getattr(audio_file, "name", None) or "recording.wav"
    content_type = getattr(audio_file, "type", None) or "audio/wav"

    response = requests.post(
        GROQ_TRANSCRIPTION_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        files={
            "file": (
                filename,
                audio_file.getvalue(),
                content_type
            )
        },
        data={
            "model": "whisper-large-v3-turbo",
            "response_format": "json"
        },
        timeout=120
    )

    response.raise_for_status()

    transcript = response.json().get("text", "").strip()

    if not transcript:
        raise RuntimeError("No speech was detected. Please try again.")

    return transcript
