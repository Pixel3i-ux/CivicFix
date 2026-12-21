"""Photo analysis with the Gemini API (free tier). Optional: without a key the app
still works and simply skips this step. Never raises; always returns a dict."""
import base64
import io
import json
import urllib.request

from PIL import Image

PROMPT = ("You inspect photos of civic problems for a city complaint system. "
          "Reply ONLY with JSON: {\"is_civic_issue\": bool, \"category\": one of "
          "[\"Roads\",\"Garbage\",\"Lighting\",\"Drainage\",\"Water\",\"Other\"], "
          "\"severity\": integer 1-5, \"summary\": one short sentence of what you see, "
          "\"matches_description\": bool}. The citizen wrote: ")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def analyze(image_path, description, api_key, model):
    if not api_key:
        return {"status": "disabled"}
    try:
        img = Image.open(image_path).convert("RGB")
        img.thumbnail((1024, 1024))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
        body = {"contents": [{"parts": [
            {"text": PROMPT + description[:500]},
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
        req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
        with urllib.request.urlopen(req, timeout=25) as resp:
            reply = json.loads(resp.read())
        return parse_reply(reply["candidates"][0]["content"]["parts"][0]["text"])
    except Exception as exc:  # network, quota, bad key, bad JSON... never crash a complaint
        return {"status": "error", "detail": type(exc).__name__}


def parse_reply(text):
    data = json.loads(text)
    severity = max(1, min(5, int(data.get("severity", 1))))
    category = data.get("category")
    if category not in ["Roads", "Garbage", "Lighting", "Drainage", "Water", "Other"]:
        category = "Other"
    return {"status": "ok", "is_civic_issue": bool(data.get("is_civic_issue", True)),
            "category": category, "severity": severity,
            "summary": str(data.get("summary", ""))[:200],
            "matches_description": bool(data.get("matches_description", True))}
