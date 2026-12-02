"""PaterTap API — AWS Lambda handler for API Gateway HTTP API (payload v2.0).

Routes (all under /api):
  GET  /api/health                 health check
  GET  /api/meta                   values for filter UI (cities, districts, ...)
  GET  /api/stats                  aggregated statistics
  GET  /api/listings               listings with advanced filters + pagination
  GET  /api/listings/{id}          one listing
  POST /api/listings               create listing
  GET  /api/roommates              roommate profiles
  POST /api/roommates              create roommate profile
  GET  /api/matches                roommate compatibility ranking
  POST /api/inquiries              send a request to a listing owner
  POST /api/ai                     AI housing assistant (Gemini)
"""
import base64
import json
import os
import re
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

import ai

VERSION = "1.0.0"
ENVIRONMENT = os.environ.get("ENVIRONMENT", "local")
REGION = os.environ.get("AWS_REGION", "eu-central-1")

AI_IP_HOURLY_LIMIT = int(os.environ.get("AI_IP_HOURLY_LIMIT", "60"))
AI_DAILY_LIMIT = int(os.environ.get("AI_DAILY_LIMIT", "300"))
WRITE_IP_HOURLY_LIMIT = int(os.environ.get("WRITE_IP_HOURLY_LIMIT", "30"))
REQUIRE_AUTH = os.environ.get("REQUIRE_AUTH", "false").lower() == "true"
MAX_PROMPT = 500
MAX_BODY = 10_000
AI_CATALOG_SIZE = 80

LISTING_TYPES = ("room", "apartment", "studio", "bed")
SLEEP = ("early", "late")
CLEAN = ("tidy", "moderate", "messy")
SOCIAL = ("quiet", "moderate", "social")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# ---------------------------------------------------------------- DynamoDB

_ddb = None
_tables = {}


def tbl(kind):
    """Lazy table handle: kind in listings|roommates|inquiries|usage."""
    global _ddb
    if kind not in _tables:
        if _ddb is None:
            _ddb = boto3.resource("dynamodb", region_name=REGION)
        _tables[kind] = _ddb.Table(os.environ[f"{kind.upper()}_TABLE"])
    return _tables[kind]


def plain(value):
    """DynamoDB Decimal -> int/float, recursively."""
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def read_all(op, **kwargs):
    items = []
    while True:
        page = op(**kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            return [plain(i) for i in items]
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def count_items(kind):
    total, kwargs = 0, {"Select": "COUNT"}
    while True:
        page = tbl(kind).scan(**kwargs)
        total += page.get("Count", 0)
        if "LastEvaluatedKey" not in page:
            return total
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def hit_limit(key, limit, window_seconds):
    """Fixed-window counter in DynamoDB. Returns True when the limit is exceeded."""
    now = int(time.time())
    try:
        tbl("usage").update_item(
            Key={"pk": f"{key}#{now // window_seconds}"},
            UpdateExpression="ADD hits :one SET expires_at = :exp",
            ConditionExpression="attribute_not_exists(hits) OR hits < :limit",
            ExpressionAttributeValues={":one": 1, ":limit": limit, ":exp": now + 2 * window_seconds},
        )
        return False
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return True
        raise


# ---------------------------------------------------------------- HTTP helpers


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


class Request:
    def __init__(self, event):
        http = event.get("requestContext", {}).get("http", {})
        self.method = http.get("method", "GET").upper()
        self.path = event.get("rawPath", "/")
        self.query = event.get("queryStringParameters") or {}
        self.headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        self.ip = self._client_ip(http.get("sourceIp", "unknown"))
        # Claims of the Cognito ID token, filled by the API Gateway JWT authorizer
        self.user = ((event.get("requestContext", {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
        raw = event.get("body") or ""
        if raw and event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8", "replace")
        if len(raw) > MAX_BODY:
            raise ApiError(413, "Слишком большой запрос.")
        self.body = {}
        if raw and self.method == "POST":
            try:
                self.body = json.loads(raw)
            except ValueError:
                raise ApiError(400, "Тело запроса должно быть JSON.")
            if not isinstance(self.body, dict):
                raise ApiError(400, "Тело запроса должно быть JSON-объектом.")

    def _client_ip(self, source_ip):
        # Behind CloudFront the real viewer address is in CloudFront-Viewer-Address ("ip:port").
        viewer = self.headers.get("cloudfront-viewer-address")
        if viewer:
            return viewer.rsplit(":", 1)[0]
        forwarded = self.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return source_ip


def client_key(req):
    """Rate-limit key: the signed-in user if known, otherwise the IP address."""
    return f"user#{req.user['sub']}" if req.user.get("sub") else f"ip#{req.ip}"


def _json_default(value):
    if isinstance(value, Decimal):
        return plain(value)
    raise TypeError(f"not serializable: {type(value)}")


def respond(status, body=None):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": "" if body is None else json.dumps(body, ensure_ascii=False, default=_json_default),
    }


def text(value, max_len, *, required=False, min_len=1, field="поле"):
    value = "" if value is None else str(value).strip()
    if not value:
        if required:
            raise ApiError(400, f"Заполни {field}.")
        return ""
    if len(value) < min_len or len(value) > max_len:
        raise ApiError(400, f"{field}: от {min_len} до {max_len} символов.")
    return value


def integer(value, lo, hi, *, field, default=None):
    if value is None or value == "":
        if default is None:
            raise ApiError(400, f"Заполни {field}.")
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError(400, f"{field} должно быть целым числом.")
    if number < lo or number > hi:
        raise ApiError(400, f"{field}: от {lo} до {hi}.")
    return number


def boolean(value):
    if isinstance(value, bool):
        return value
    return str(value).lower() in ("1", "true", "yes", "on")


def q_int(query, name, lo, hi):
    raw = query.get(name)
    if raw is None or raw == "":
        return None
    return integer(raw, lo, hi, field=name)


def q_list(query, name):
    raw = query.get(name) or ""
    return [p.strip().lower() for p in raw.split(",") if p.strip()]


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def metric(name, value, unit="Count"):
    """CloudWatch Embedded Metric Format: a log line that becomes a metric."""
    print(json.dumps({
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": "PaterTap",
                "Dimensions": [["Environment"]],
                "Metrics": [{"Name": name, "Unit": unit}],
            }],
        },
        "Environment": ENVIRONMENT,
        name: value,
    }))


# ---------------------------------------------------------------- listings

SORTS = {
    "price_asc": (lambda x: x["price"], False),
    "price_desc": (lambda x: x["price"], True),
    "new": (lambda x: x.get("created_at", ""), True),
    "area_desc": (lambda x: x.get("area_m2", 0), True),
    "walk_asc": (lambda x: x.get("walk_min", 999), False),
}


def load_listings(city=None, min_price=None, max_price=None):
    """City given -> Query on GSI city-price-index (price range in key condition). Otherwise Scan."""
    if not city:
        return read_all(tbl("listings").scan)
    cond = Key("city").eq(city)
    if min_price is not None and max_price is not None:
        cond = cond & Key("price").between(min_price, max_price)
    elif min_price is not None:
        cond = cond & Key("price").gte(min_price)
    elif max_price is not None:
        cond = cond & Key("price").lte(max_price)
    return read_all(tbl("listings").query, IndexName="city-price-index", KeyConditionExpression=cond)


def filter_listings(query):
    city = text(query.get("city"), 60, field="city")
    min_price = q_int(query, "min_price", 0, 10_000_000)
    max_price = q_int(query, "max_price", 0, 10_000_000)
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ApiError(400, "min_price больше max_price.")
    rooms_min = q_int(query, "rooms_min", 1, 10)
    rooms_max = q_int(query, "rooms_max", 1, 10)
    area_min = q_int(query, "area_min", 1, 1000)
    max_walk = q_int(query, "max_walk", 1, 180)
    districts = q_list(query, "district")
    types = q_list(query, "type")
    universities = q_list(query, "university")
    bad_types = [t for t in types if t not in LISTING_TYPES]
    if bad_types:
        raise ApiError(400, f"Неизвестный тип: {bad_types[0]}.")
    available_by = query.get("available_by") or ""
    if available_by and not DATE_RE.match(available_by):
        raise ApiError(400, "available_by: формат YYYY-MM-DD.")
    search = (query.get("q") or "").strip().lower()[:80]
    sort = query.get("sort") or "price_asc"
    if sort not in SORTS:
        raise ApiError(400, f"sort: одно из {', '.join(SORTS)}.")

    rows = load_listings(city, min_price, max_price)
    flags = [f for f in ("furnished", "pets", "internet", "utilities_included") if boolean(query.get(f, ""))]

    def keep(r):
        if city and r["city"] != city:
            return False
        if min_price is not None and r["price"] < min_price:
            return False
        if max_price is not None and r["price"] > max_price:
            return False
        if districts and r["district"].lower() not in districts:
            return False
        if types and r["type"] not in types:
            return False
        if universities and r.get("university", "").lower() not in universities:
            return False
        if rooms_min is not None and r["rooms"] < rooms_min:
            return False
        if rooms_max is not None and r["rooms"] > rooms_max:
            return False
        if area_min is not None and r.get("area_m2", 0) < area_min:
            return False
        if max_walk is not None and r.get("walk_min", 999) > max_walk:
            return False
        if available_by and r.get("available_from", "") > available_by:
            return False
        if any(not r.get(f) for f in flags):
            return False
        if search:
            hay = " ".join([r["title"], r.get("description", ""), r["district"], r["city"], r.get("university", "")]).lower()
            if search not in hay:
                return False
        return True

    rows = [r for r in rows if keep(r)]
    key, reverse = SORTS[sort]
    rows.sort(key=key, reverse=reverse)
    return rows


def list_listings(req):
    rows = filter_listings(req.query)
    limit = q_int(req.query, "limit", 1, 50) or 12
    offset = q_int(req.query, "offset", 0, 100_000) or 0
    prices = [r["price"] for r in rows]
    return respond(200, {
        "total": len(rows),
        "offset": offset,
        "limit": limit,
        "price_range": [min(prices), max(prices)] if prices else None,
        "items": rows[offset:offset + limit],
    })


def get_listing(req, id):
    item = tbl("listings").get_item(Key={"id": id}).get("Item")
    if not item:
        raise ApiError(404, "Объявление не найдено.")
    return respond(200, plain(item))


def create_listing(req):
    b = req.body
    listing_type = text(b.get("type"), 20, required=True, field="тип")
    if listing_type not in LISTING_TYPES:
        raise ApiError(400, "Тип: room, apartment, studio или bed.")
    available_from = text(b.get("available_from"), 10) or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not DATE_RE.match(available_from):
        raise ApiError(400, "Дата заезда: формат YYYY-MM-DD.")
    item = {
        "id": "L" + uuid.uuid4().hex[:8].upper(),
        "title": text(b.get("title"), 120, required=True, min_len=5, field="название"),
        "city": text(b.get("city"), 60, required=True, min_len=2, field="город"),
        "district": text(b.get("district"), 60, required=True, min_len=2, field="район"),
        "type": listing_type,
        "price": integer(b.get("price"), 1000, 10_000_000, field="цена"),
        "rooms": integer(b.get("rooms"), 1, 10, field="комнаты", default=1),
        "area_m2": integer(b.get("area_m2"), 5, 1000, field="площадь"),
        "walk_min": integer(b.get("walk_min"), 0, 180, field="минут до университета", default=30),
        "university": text(b.get("university"), 60, field="университет") or "—",
        "furnished": boolean(b.get("furnished", False)),
        "pets": boolean(b.get("pets", False)),
        "internet": boolean(b.get("internet", False)),
        "utilities_included": boolean(b.get("utilities_included", False)),
        "available_from": available_from,
        "description": text(b.get("description"), 1000, field="описание"),
        "created_at": now_iso(),
    }
    if req.user.get("sub"):
        item["owner_sub"] = req.user["sub"]
    if hit_limit(f"write-{client_key(req)}", WRITE_IP_HOURLY_LIMIT, 3600):
        raise ApiError(429, "Слишком много публикаций с вашего адреса, попробуйте через час.")
    tbl("listings").put_item(Item=item)
    return respond(201, item)


# ---------------------------------------------------------------- roommates


def list_roommates(req):
    rows = read_all(tbl("roommates").scan)
    city = req.query.get("city")
    if city:
        rows = [r for r in rows if r.get("city") == city]
    rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return respond(200, rows)


def create_roommate(req):
    b = req.body
    sleep, cleanliness, social = b.get("sleep"), b.get("cleanliness"), b.get("social")
    if sleep not in SLEEP or cleanliness not in CLEAN or social not in SOCIAL:
        raise ApiError(400, "Проверь режим сна, чистоплотность и общительность.")
    item = {
        "id": "R" + uuid.uuid4().hex[:8].upper(),
        "name": text(b.get("name"), 60, required=True, min_len=2, field="имя"),
        "city": text(b.get("city"), 60, required=True, min_len=2, field="город"),
        "budget": integer(b.get("budget"), 1000, 10_000_000, field="бюджет"),
        "sleep": sleep,
        "cleanliness": cleanliness,
        "social": social,
        "smoking": boolean(b.get("smoking", False)),
        "pets": boolean(b.get("pets", False)),
        "bio": text(b.get("bio"), 300, field="о себе"),
        "created_at": now_iso(),
    }
    if req.user.get("sub"):
        item["owner_sub"] = req.user["sub"]
    if hit_limit(f"write-{client_key(req)}", WRITE_IP_HOURLY_LIMIT, 3600):
        raise ApiError(429, "Слишком много публикаций с вашего адреса, попробуйте через час.")
    tbl("roommates").put_item(Item=item)
    return respond(201, item)


def compatibility(me, other):
    score, reasons = 100.0, []
    diff = abs(other["budget"] - me["budget"]) / me["budget"]
    penalty = min(30.0, diff * 60)
    score -= penalty
    reasons.append("бюджет совпадает" if penalty < 6 else f"бюджет отличается на {round(diff * 100)}%")
    if other["sleep"] != me["sleep"]:
        score -= 15
        reasons.append("разный режим сна")
    gap = abs(CLEAN.index(other["cleanliness"]) - CLEAN.index(me["cleanliness"]))
    score -= gap * 12
    if gap:
        reasons.append("разные привычки к чистоте")
    gap = abs(SOCIAL.index(other["social"]) - SOCIAL.index(me["social"]))
    score -= gap * 8
    if gap:
        reasons.append("разная общительность")
    if other.get("smoking") != me["smoking"]:
        score -= 15
        reasons.append("отношение к курению")
    if other.get("pets") != me["pets"]:
        score -= 10
        reasons.append("отношение к животным")
    if me["city"] and other.get("city") != me["city"]:
        score -= 20
        reasons.append("другой город")
    return max(0, round(score)), reasons


def matches(req):
    q = req.query
    me = {
        "budget": integer(q.get("budget"), 1000, 10_000_000, field="budget", default=80000),
        "sleep": q.get("sleep", "early"),
        "cleanliness": q.get("cleanliness", "tidy"),
        "social": q.get("social", "quiet"),
        "smoking": boolean(q.get("smoking", False)),
        "pets": boolean(q.get("pets", False)),
        "city": q.get("city", ""),
    }
    if me["sleep"] not in SLEEP or me["cleanliness"] not in CLEAN or me["social"] not in SOCIAL:
        raise ApiError(400, "Неверные параметры анкеты.")
    result = []
    for person in read_all(tbl("roommates").scan):
        score, reasons = compatibility(me, person)
        result.append({**person, "compatibility": score, "reasons": reasons})
    result.sort(key=lambda r: r["compatibility"], reverse=True)
    return respond(200, result)


# ---------------------------------------------------------------- inquiries


def create_inquiry(req):
    b = req.body
    listing_id = text(b.get("listing_id"), 40, required=True, field="listing_id")
    name = text(b.get("name"), 80, required=True, min_len=2, field="имя")
    contact = text(b.get("contact"), 120, required=True, min_len=5, field="контакт")
    message = text(b.get("message"), 500, field="сообщение")
    if not tbl("listings").get_item(Key={"id": listing_id}).get("Item"):
        raise ApiError(404, "Объявление не найдено.")
    if hit_limit(f"write-{client_key(req)}", WRITE_IP_HOURLY_LIMIT, 3600):
        raise ApiError(429, "Слишком много заявок с вашего адреса, попробуйте через час.")
    created = now_iso()
    tbl("inquiries").put_item(Item={
        "listing_id": listing_id,
        "created_at": f"{created}#{uuid.uuid4().hex[:6]}",
        "name": name,
        "contact": contact,
        "message": message,
        "user_sub": req.user.get("sub", ""),
        "user_email": req.user.get("email", ""),
        # personal data is removed automatically after 90 days (DynamoDB TTL)
        "expires_at": int((datetime.now(timezone.utc) + timedelta(days=90)).timestamp()),
    })
    return respond(201, {"ok": True, "listing_id": listing_id, "created_at": created})


# ---------------------------------------------------------------- meta & stats


def meta(req):
    rows = read_all(tbl("listings").scan)
    cities, universities = {}, {}
    for r in rows:
        cities.setdefault(r["city"], set()).add(r["district"])
        if r.get("university") and r["university"] != "—":
            universities.setdefault(r["city"], set()).add(r["university"])
    prices = [r["price"] for r in rows]
    return respond(200, {
        "cities": sorted(cities),
        "districts": {c: sorted(d) for c, d in cities.items()},
        "universities": {c: sorted(u) for c, u in universities.items()},
        "types": list(LISTING_TYPES),
        "sorts": list(SORTS),
        "price_range": [min(prices), max(prices)] if prices else [0, 0],
    })


def stats(req):
    rows = read_all(tbl("listings").scan)
    groups = {}
    by_type = {}
    for r in rows:
        groups.setdefault((r["city"], r["district"]), []).append(r["price"])
        by_type.setdefault(r["type"], []).append(r["price"])
    avg = lambda xs: round(sum(xs) / len(xs)) if xs else 0
    prices = [r["price"] for r in rows]
    return respond(200, {
        "listings": len(rows),
        "avg_price": avg(prices),
        "min_price": min(prices) if prices else 0,
        "max_price": max(prices) if prices else 0,
        "roommates": count_items("roommates"),
        "inquiries": count_items("inquiries"),
        "districts": sorted(
            [{"city": c, "district": d, "count": len(p), "avg_price": avg(p)} for (c, d), p in groups.items()],
            key=lambda x: x["avg_price"],
        ),
        "types": [{"type": t, "count": len(p), "avg_price": avg(p)} for t, p in sorted(by_type.items())],
    })


def health(req):
    return respond(200, {"status": "ok", "service": "patertap-api", "version": VERSION,
                         "environment": ENVIRONMENT, "region": REGION, "time": now_iso()})


# ---------------------------------------------------------------- AI

FILTER_KEYS = {
    "city": str, "districts": list, "types": list, "min_price": int, "max_price": int,
    "rooms_min": int, "max_walk": int, "pets": bool, "furnished": bool, "internet": bool,
}


def sanitize_filters(raw, known_cities):
    """Keep only whitelisted filter keys with the right type (the model output is untrusted)."""
    clean = {}
    if not isinstance(raw, dict):
        return clean
    for key, kind in FILTER_KEYS.items():
        value = raw.get(key)
        if value is None or value == "" or value == []:
            continue
        if kind is int and isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 10_000_000:
            clean[key] = int(value)
        elif kind is bool and value is True:
            clean[key] = True
        elif kind is str and isinstance(value, str) and value in known_cities:
            clean[key] = value
        elif kind is list and isinstance(value, list):
            items = [str(v).strip()[:60] for v in value if str(v).strip()][:10]
            if key == "types":
                items = [t for t in items if t in LISTING_TYPES]
            if items:
                clean[key] = items
    return clean


def ai_assistant(req):
    prompt = text(req.body.get("prompt"), MAX_PROMPT, required=True, min_len=3, field="вопрос")
    if not ai.api_key():
        raise ApiError(503, "ИИ не настроен: ключ Gemini не задан в SSM Parameter Store.")
    if hit_limit(f"ai-{client_key(req)}", AI_IP_HOURLY_LIMIT, 3600):
        metric("AiRateLimited", 1)
        raise ApiError(429, "Лимит вопросов к ИИ с вашего адреса исчерпан, попробуйте через час.")
    if hit_limit("ai-global", AI_DAILY_LIMIT, 86400):
        metric("AiRateLimited", 1)
        raise ApiError(429, "Дневной лимит ИИ для сервиса исчерпан, попробуйте завтра.")

    rows = load_listings()
    rows.sort(key=lambda r: r["price"])
    catalog = rows[:AI_CATALOG_SIZE]
    by_id = {r["id"]: r for r in catalog}

    started = time.time()
    metric("AiRequests", 1)
    try:
        result = ai.ask(prompt, catalog)
    except ai.AiError as exc:
        metric("AiErrors", 1)
        raise ApiError(exc.status, exc.message)
    latency = round((time.time() - started) * 1000)
    metric("AiLatencyMs", latency, "Milliseconds")

    ids, seen = [], set()
    for raw_id in result.get("listing_ids") or []:
        lid = str(raw_id).strip().upper()
        if lid in by_id and lid not in seen:  # drop hallucinated ids
            ids.append(lid)
            seen.add(lid)
    return respond(200, {
        "answer": str(result.get("answer", "")).strip()[:2000],
        "listings": [by_id[i] for i in ids[:6]],
        "filters": sanitize_filters(result.get("filters"), {r["city"] for r in rows}),
        "off_topic": bool(result.get("off_topic", False)),
        "model": ai.MODEL,
        "latency_ms": latency,
        "tokens": result.get("_tokens"),
    })


# ---------------------------------------------------------------- router

# POST routes need a signed-in user. API Gateway checks the JWT on these exact paths;
# the Lambda checks again so a trailing slash ("/api/ai/") cannot bypass the authorizer.
PROTECTED = {create_listing, create_roommate, create_inquiry, ai_assistant}

ROUTES = [
    ("GET", re.compile(r"^/api/health/?$"), health),
    ("GET", re.compile(r"^/api/meta/?$"), meta),
    ("GET", re.compile(r"^/api/stats/?$"), stats),
    ("GET", re.compile(r"^/api/listings/?$"), list_listings),
    ("POST", re.compile(r"^/api/listings/?$"), create_listing),
    ("GET", re.compile(r"^/api/listings/(?P<id>[A-Za-z0-9_-]{1,40})/?$"), get_listing),
    ("GET", re.compile(r"^/api/roommates/?$"), list_roommates),
    ("POST", re.compile(r"^/api/roommates/?$"), create_roommate),
    ("GET", re.compile(r"^/api/matches/?$"), matches),
    ("POST", re.compile(r"^/api/inquiries/?$"), create_inquiry),
    ("POST", re.compile(r"^/api/ai/?$"), ai_assistant),
]


def handler(event, context=None):
    started = time.time()
    method, path, status = "?", event.get("rawPath", "?"), 500
    try:
        req = Request(event)
        method = req.method
        if method == "OPTIONS":
            result = respond(204)
        else:
            result = None
            path_known = False
            for route_method, pattern, fn in ROUTES:
                found = pattern.match(req.path)
                if not found:
                    continue
                path_known = True
                if route_method == method:
                    if REQUIRE_AUTH and fn in PROTECTED and not req.user.get("sub"):
                        raise ApiError(401, "Войдите в аккаунт, чтобы выполнить это действие.")
                    result = fn(req, **found.groupdict())
                    break
            if result is None:
                raise ApiError(405 if path_known else 404, "Метод не поддерживается." if path_known else "Не найдено.")
    except ApiError as exc:
        result = respond(exc.status, {"error": exc.message})
    except Exception:
        traceback.print_exc()
        result = respond(500, {"error": "Внутренняя ошибка сервера."})
    status = result["statusCode"]
    print(json.dumps({"type": "access", "method": method, "path": path, "status": status,
                      "ms": round((time.time() - started) * 1000)}))
    return result
