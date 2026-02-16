import os
import time
import re
import requests
from urllib.parse import quote_plus

from dotenv import load_dotenv


load_dotenv()

TRANSLATE_API_URL = os.getenv("TRANSLATE_API_URL")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
RAPIDAPI_HOST = os.getenv("RAPIDAPI_HOST")


def _translate_with_rapidapi(text: str, source_lang: str, target_lang: str, retries: int = 1) -> str:
    if not TRANSLATE_API_URL or not RAPIDAPI_KEY or not RAPIDAPI_HOST:
        raise RuntimeError("RapidAPI is not configured properly")

    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": RAPIDAPI_HOST,
        "Content-Type": "application/x-www-form-urlencoded",
    }

    payload = {
        "from": source_lang,
        "to": target_lang,
        "q": text,
    }

    try:
        response = requests.post(
            TRANSLATE_API_URL,
            headers=headers,
            data=payload,
            timeout=15,
        )
    except Exception as exc:
        raise RuntimeError(f"RapidAPI network error: {exc}")

    if response.status_code == 429:
        if retries > 0:
            time.sleep(3)
            return _translate_with_rapidapi(text, source_lang, target_lang, retries - 1)
        raise RuntimeError("RapidAPI rate limited (429)")

    if response.status_code != 200:
        raise RuntimeError(f"RapidAPI error {response.status_code}: {response.text[:200]}")

    try:
        data = response.json()
    except Exception:
        raise RuntimeError("RapidAPI returned non-JSON response")

    if isinstance(data, dict):
        for key in ("translated_text", "translatedText", "translation", "translated"):
            value = data.get(key)
            if isinstance(value, str):
                return value

    if isinstance(data, list) and data:
        first_item = data[0]
        if isinstance(first_item, str):
            return first_item

        if isinstance(first_item, dict):
            for value in first_item.values():
                if isinstance(value, str):
                    return value

    raise RuntimeError("Unexpected RapidAPI response format")


def _translate_with_google_public(text: str, source_lang: str, target_lang: str) -> str:
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl={source_lang}&tl={target_lang}&dt=t&q={quote_plus(text)}"
        )

        response = requests.get(url, timeout=12)
        response.raise_for_status()

        data = response.json()

        if isinstance(data, list) and data:
            translated_chunks = []

            for chunk in data[0]:
                if isinstance(chunk, list) and chunk:
                    translated_chunks.append(chunk[0])

            return "".join(translated_chunks)

    except Exception as exc:
        raise RuntimeError(f"Google public translate failed: {exc}")

    raise RuntimeError("Google public translate returned unexpected payload")


def translate_text(text: str, source: str = "es", target: str = "en") -> str:
    """
    Primary: RapidAPI (if configured)
    Fallback: Google public translate endpoint (no API key)
    Always returns a string (original text if everything fails)
    """
    if not text:
        return ""

    if source == target:
        return text

    if TRANSLATE_API_URL and RAPIDAPI_KEY and RAPIDAPI_HOST:
        try:
            return _translate_with_rapidapi(text, source, target, retries=1)
        except Exception as exc:
            print("[warn] RapidAPI translation failed:", exc)

    try:
        return _translate_with_google_public(text, source, target)
    except Exception as exc:
        print("[warn] Fallback translation failed:", exc)
        return text


def clean_and_tokenize(text: str):
    if not text:
        return []

    normalized_text = text.lower()
    normalized_text = re.sub(r"[^a-z\s]", " ", normalized_text)

    tokens = [token for token in normalized_text.split() if len(token) > 2]

    stop_words = {
        "the", "and", "for", "with", "from",
        "that", "this", "are", "was", "were",
    }

    return [token for token in tokens if token not in stop_words]
