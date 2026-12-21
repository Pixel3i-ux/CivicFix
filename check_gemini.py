"""Checks your Gemini setup and prints the real reason if something is wrong.
Run:  python check_gemini.py        (it never prints your key)"""
import json
import urllib.error
import urllib.request

from config import Config

BASE = "https://generativelanguage.googleapis.com/v1beta"
key, model = Config.GEMINI_API_KEY, Config.GEMINI_MODEL

if not key:
    raise SystemExit("PROBLEM: no GEMINI_API_KEY found in your .env file. Check the line is saved as GEMINI_API_KEY=yourkey")
print(f"Key found ({len(key)} characters). Model in use: {model}\n")


def call(url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        raw = err.read().decode(errors="ignore")
        try:
            return err.code, json.loads(raw)
        except ValueError:
            return err.code, {"error": {"message": raw[:300]}}
    except Exception as err:  # no internet, firewall, DNS...
        return None, {"error": {"message": f"{type(err).__name__}: {err}"}}


print("TEST 1: ask the configured model a simple question")
status, reply = call(f"{BASE}/models/{model}:generateContent",
                     {"contents": [{"parts": [{"text": "Reply with the single word OK"}]}]})
if status == 200:
    print("  SUCCESS: your key and model work.\n")
else:
    print(f"  FAILED (HTTP {status}): {reply.get('error', {}).get('message', reply)}\n")

print("TEST 2: models your key can use (names containing 'flash')")
status, reply = call(f"{BASE}/models?pageSize=100")
if status == 200:
    names = [m["name"].replace("models/", "") for m in reply.get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]]
    print("  " + "\n  ".join(names[:12]) if names else "  none found")
    print("\nIf TEST 1 failed with 'not found', copy one of these names into .env as GEMINI_MODEL=name")
else:
    print(f"  FAILED (HTTP {status}): {reply.get('error', {}).get('message', reply)}")