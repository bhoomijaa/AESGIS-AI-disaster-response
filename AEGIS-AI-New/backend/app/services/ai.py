import os, json, base64, mimetypes, re
from app.core.config import GEMINI_API_KEY, GROQ_API_KEY
from app.schemas import Assessment

PRIMARY_GEMINI_MODEL = "gemini-3.1-flash-lite"
FALLBACK_GEMINI_MODEL = "gemini-3.6-flash"

def generate_gemini_content(client, contents):
    try:
        return client.models.generate_content(model=PRIMARY_GEMINI_MODEL, contents=contents)
    except Exception as exc:
        message = str(exc).upper()
        if "503" not in message and "UNAVAILABLE" not in message:
            raise
        return client.models.generate_content(model=FALLBACK_GEMINI_MODEL, contents=contents)

def normalize_explicit_resource_requests(value):
    if value is None:
        return {}
    if not isinstance(value, dict):
        return value
    normalized = {}
    for resource, amount in value.items():
        if isinstance(amount, dict):
            amount = amount.get("quantity")
        if isinstance(amount, bool):
            raise ValueError(f"Invalid quantity for {resource}")
        if isinstance(amount, int):
            quantity = amount
        elif isinstance(amount, float):
            if not amount.is_integer():
                raise ValueError(f"Quantity for {resource} must be a whole number")
            quantity = int(amount)
        elif isinstance(amount, str):
            match = re.search(r"(?<!\w)(\d[\d,]*(?:\.\d+)?)(?!\w)", amount)
            if not match:
                raise ValueError(f"Could not read a numeric quantity for {resource}")
            number = float(match.group(1).replace(",", ""))
            if not number.is_integer():
                raise ValueError(f"Quantity for {resource} must be a whole number")
            quantity = int(number)
        else:
            raise ValueError(f"Invalid quantity for {resource}")
        if quantity < 0:
            raise ValueError(f"Quantity for {resource} cannot be negative")
        normalized[resource] = quantity
    return normalized

async def transcribe_audio(path: str):
    if not GROQ_API_KEY:
        return None, "Groq API key not configured"
    try:
        from groq import Groq
        client = Groq(api_key=GROQ_API_KEY)
        with open(path, "rb") as audio:
            result = client.audio.transcriptions.create(file=(os.path.basename(path), audio.read()), model="whisper-large-v3")
        return result.text, None
    except Exception as exc:
        return None, f"Transcription unavailable: {exc}"

async def analyze_image(path: str):
    if not GEMINI_API_KEY:
        return None, "Gemini API key not configured"
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=GEMINI_API_KEY)
        data = open(path, "rb").read()
        mime_type = mimetypes.guess_type(path)[0] or "image/jpeg"
        response = generate_gemini_content(
            client,
            [types.Part.from_bytes(data=data, mime_type=mime_type),
             "Describe only visible damage and evidence. Separate observations from assumptions."]
        )
        return response.text, None
    except Exception as exc:
        return None, f"Image analysis unavailable: {exc}"

async def assess_incident(text: str, image_analysis: str | None):
    if not GEMINI_API_KEY:
        return None, "Gemini API key not configured"
    try:
        from google import genai
        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt = f'''Assess this disaster report. Do not invent precise people counts or dispatch quantities. Return JSON only with keys severity (1-10), summary, estimated_affected, people_needing_water, meal_recipients, estimated_injured, estimated_displaced, estimated_missing, explicit_resource_requests, reasoning, uncertainties. Write summary as one concise sentence of no more than 20 words, based only on the report. uncertainties must always be an array of plain-language strings; never return an object or map for uncertainties. explicit_resource_requests must be an object whose values are nonnegative whole numbers only, without units or other text.
For each people-count field, return an integer only when the report or image gives a count or a defensible countable basis; otherwise return null and explain the gap in uncertainties. Do not assume that all affected people need water, food, shelter, or medical care. explicit_resource_requests must contain only quantities explicitly stated in the report, using canonical resource names (water in litres, food in meal rations, medical kits in kits, rescue equipment in equipment units, shelter supplies in person packs); return an empty object when none are stated. Do not calculate final dispatch quantities; the application applies visible planning rules and a manager reviews the result.
Report: {text}
Image observations: {image_analysis or "Not available"}'''
        response = generate_gemini_content(client, prompt)
        raw = response.text.strip().replace("```json", "").replace("```", "")
        payload = json.loads(raw)
        uncertainties = payload.get("uncertainties")
        if isinstance(uncertainties, dict):
            payload["uncertainties"] = [f"{key}: {value}" for key, value in uncertainties.items()]
        elif isinstance(uncertainties, str):
            payload["uncertainties"] = [uncertainties]
        elif uncertainties is None:
            payload["uncertainties"] = []
        payload["explicit_resource_requests"] = normalize_explicit_resource_requests(payload.get("explicit_resource_requests"))
        parsed = Assessment.model_validate(payload)
        return parsed.model_dump(), None
    except Exception as exc:
        return None, f"Incident assessment unavailable: {exc}"
