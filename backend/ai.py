"""Gemini client for the PaterTap assistant (stdlib only, no extra packages in the Lambda zip)."""
import json
import os
import time
import urllib.error
import urllib.request

import boto3

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT_S = float(os.environ.get("GEMINI_TIMEOUT_S", "20"))
THINKING_BUDGET = os.environ.get("GEMINI_THINKING_BUDGET", "")  # "" = model default

with open(os.path.join(os.path.dirname(__file__), "prompts", "system_prompt.txt"), encoding="utf-8") as fh:
    SYSTEM_PROMPT = fh.read().strip()

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "answer": {"type": "STRING"},
        "listing_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
        "off_topic": {"type": "BOOLEAN"},
        "filters": {
            "type": "OBJECT",
            "properties": {
                "city": {"type": "STRING"},
                "districts": {"type": "ARRAY", "items": {"type": "STRING"}},
                "types": {"type": "ARRAY", "items": {"type": "STRING"}},
                "min_price": {"type": "INTEGER"},
                "max_price": {"type": "INTEGER"},
                "rooms_min": {"type": "INTEGER"},
                "max_walk": {"type": "INTEGER"},
                "pets": {"type": "BOOLEAN"},
                "furnished": {"type": "BOOLEAN"},
                "internet": {"type": "BOOLEAN"},
            },
        },
    },
    "required": ["answer", "listing_ids", "off_topic"],
}

GENERATION_CONFIG = {
    "temperature": 0.2,
    "topP": 0.9,
    "maxOutputTokens": 1024,
    "responseMimeType": "application/json",
    "responseSchema": RESPONSE_SCHEMA,
}
if THINKING_BUDGET != "":
    GENERATION_CONFIG["thinkingConfig"] = {"thinkingBudget": int(THINKING_BUDGET)}


class AiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


_key = {"value": None, "loaded_at": 0.0}


def api_key():
    """Key from SSM Parameter Store (SecureString). Re-read every 5 minutes so a rotated key is picked up."""
    if os.environ.get("GEMINI_API_KEY"):  # local runs only
        return os.environ["GEMINI_API_KEY"]
    if _key["value"] is not None and time.time() - _key["loaded_at"] < 300:
        return _key["value"]
    name = os.environ.get("GEMINI_KEY_PARAM")
    value = ""
    if name:
        try:
            value = boto3.client("ssm").get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"type": "error", "where": "ssm", "error": type(exc).__name__}))
    if value.strip() in ("", "not-set"):
        value = ""
    _key.update(value=value.strip(), loaded_at=time.time())
    return _key["value"]


def catalog_line(r):
    yes = lambda v: "yes" if v else "no"
    return (
        f"{r['id']} | {r['city']}, {r['district']} | {r['type']} | rooms {r['rooms']} | {r.get('area_m2', '?')} m2 | "
        f"{r['price']} KZT/month | furnished {yes(r.get('furnished'))} | pets {yes(r.get('pets'))} | "
        f"internet {yes(r.get('internet'))} | utilities incl. {yes(r.get('utilities_included'))} | "
        f"{r.get('walk_min', '?')} min walk to {r.get('university', '?')} | from {r.get('available_from', '?')} | {r['title']}"
    )


def build_user_message(question, catalog):
    # Angle brackets are removed so the user cannot close the <user_query> block.
    safe = question.replace("<", "(").replace(">", ")")
    lines = "\n".join(catalog_line(r) for r in catalog)
    return f"<catalog>\n{lines}\n</catalog>\n\n<user_query>\n{safe}\n</user_query>"


def _post(url, payload, key):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ask(question, catalog):
    key = api_key()
    if not key:
        raise AiError(503, "ИИ не настроен.")
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": build_user_message(question, catalog)}]}],
        "generationConfig": GENERATION_CONFIG,
    }
    try:
        data = _post(ENDPOINT.format(model=MODEL), payload, key)
    except urllib.error.HTTPError as exc:
        print(json.dumps({"type": "error", "where": "gemini", "status": exc.code}))
        if exc.code == 429:
            raise AiError(429, "Квота Gemini исчерпана, попробуйте через минуту.")
        raise AiError(502, f"Ошибка Gemini ({exc.code}).")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(json.dumps({"type": "error", "where": "gemini", "error": type(exc).__name__}))
        raise AiError(504, "ИИ не ответил вовремя, попробуйте ещё раз.")
    try:
        candidate = data["candidates"][0]
        text = "".join(p.get("text", "") for p in candidate["content"]["parts"])
        result = json.loads(text)
    except (KeyError, IndexError, ValueError, TypeError):
        reason = (data.get("candidates") or [{}])[0].get("finishReason") or data.get("promptFeedback", {}).get("blockReason")
        print(json.dumps({"type": "error", "where": "gemini-parse", "reason": reason}))
        raise AiError(502, "ИИ вернул некорректный ответ, переформулируйте вопрос.")
    if not isinstance(result, dict):
        raise AiError(502, "ИИ вернул некорректный ответ.")
    usage = data.get("usageMetadata", {})
    result["_tokens"] = {"prompt": usage.get("promptTokenCount"), "output": usage.get("candidatesTokenCount")}
    return result
