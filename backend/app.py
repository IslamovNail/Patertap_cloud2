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
from i18n import DEFAULT_LANG, localize, pick_lang, translate, with_reminder

VERSION = "1.1.2"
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
GENDERS = ("male", "female")
LANGUAGES = ("kk", "ru", "en")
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
    """code is a key of i18n.MESSAGES; the text is chosen by the language of the request."""

    def __init__(self, status, code, **params):
        super().__init__(code)
        self.status = status
        self.code = code
        self.params = params


class Request:
    def __init__(self, event):
        http = event.get("requestContext", {}).get("http", {})
        self.method = http.get("method", "GET").upper()
        self.path = event.get("rawPath", "/")
        self.query = event.get("queryStringParameters") or {}
        self.headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        self.lang = pick_lang(self.headers.get("accept-language"))
        self.ip = self._client_ip(http.get("sourceIp", "unknown"))
        # Claims of the Cognito ID token, filled by the API Gateway JWT authorizer
        self.user = ((event.get("requestContext", {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
        raw = event.get("body") or ""
        if raw and event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8", "replace")
        if len(raw) > MAX_BODY:
            raise ApiError(413, "body_too_big")
        self.body = {}
        if raw and self.method == "POST":
            try:
                self.body = json.loads(raw)
            except ValueError:
                raise ApiError(400, "body_not_json")
            if not isinstance(self.body, dict):
                raise ApiError(400, "body_not_object")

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


def text(value, max_len, *, required=False, min_len=1, field):
    value = "" if value is None else str(value).strip()
    if not value:
        if required:
            raise ApiError(400, "required", field=field)
        return ""
    if len(value) < min_len or len(value) > max_len:
        raise ApiError(400, "length", field=field, lo=min_len, hi=max_len)
    return value


def integer(value, lo, hi, *, field, default=None):
    if value is None or value == "":
        if default is None:
            raise ApiError(400, "required", field=field)
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError(400, "not_integer", field=field)
    if number < lo or number > hi:
        raise ApiError(400, "out_of_range", field=field, lo=lo, hi=hi)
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


SEARCH_FIELDS = ("title", "title_kk", "title_en", "description", "description_kk", "description_en",
                 "district", "city", "university")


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
        raise ApiError(400, "price_order")
    rooms_min = q_int(query, "rooms_min", 1, 10)
    rooms_max = q_int(query, "rooms_max", 1, 10)
    area_min = q_int(query, "area_min", 1, 1000)
    max_walk = q_int(query, "max_walk", 1, 180)
    districts = q_list(query, "district")
    types = q_list(query, "type")
    universities = q_list(query, "university")
    bad_types = [t for t in types if t not in LISTING_TYPES]
    if bad_types:
        raise ApiError(400, "bad_type", value=bad_types[0])
    available_by = query.get("available_by") or ""
    if available_by and not DATE_RE.match(available_by):
        raise ApiError(400, "bad_date")
    search = (query.get("q") or "").strip().lower()[:80]
    sort = query.get("sort") or "price_asc"
    if sort not in SORTS:
        raise ApiError(400, "bad_sort", values=", ".join(SORTS))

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
            hay = " ".join(str(r.get(k, "")) for k in SEARCH_FIELDS).lower()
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
        "items": [localize(r, req.lang) for r in rows[offset:offset + limit]],
    })


def get_listing(req, id):
    item = tbl("listings").get_item(Key={"id": id}).get("Item")
    if not item:
        raise ApiError(404, "listing_not_found")
    return respond(200, localize(plain(item), req.lang))


def create_listing(req):
    b = req.body
    listing_type = text(b.get("type"), 20, required=True, field="type")
    if listing_type not in LISTING_TYPES:
        raise ApiError(400, "bad_type", value=listing_type)
    available_from = text(b.get("available_from"), 10, field="available_from") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not DATE_RE.match(available_from):
        raise ApiError(400, "bad_date")
    item = {
        "id": "L" + uuid.uuid4().hex[:8].upper(),
        "title": text(b.get("title"), 120, required=True, min_len=5, field="title"),
        "city": text(b.get("city"), 60, required=True, min_len=2, field="city"),
        "district": text(b.get("district"), 60, required=True, min_len=2, field="district"),
        "type": listing_type,
        "price": integer(b.get("price"), 1000, 10_000_000, field="price"),
        "rooms": integer(b.get("rooms"), 1, 10, field="rooms", default=1),
        "area_m2": integer(b.get("area_m2"), 5, 1000, field="area_m2"),
        "walk_min": integer(b.get("walk_min"), 0, 180, field="walk_min", default=30),
        "university": text(b.get("university"), 60, field="university") or "—",
        "furnished": boolean(b.get("furnished", False)),
        "pets": boolean(b.get("pets", False)),
        "internet": boolean(b.get("internet", False)),
        "utilities_included": boolean(b.get("utilities_included", False)),
        "available_from": available_from,
        "description": text(b.get("description"), 1000, field="description"),
        "created_at": now_iso(),
    }
    if req.user.get("sub"):
        item["owner_sub"] = req.user["sub"]
    if hit_limit(f"write-{client_key(req)}", WRITE_IP_HOURLY_LIMIT, 3600):
        raise ApiError(429, "too_many_posts")
    tbl("listings").put_item(Item=item)
    return respond(201, item)


# ---------------------------------------------------------------- roommates


def list_roommates(req):
    rows = read_all(tbl("roommates").scan)
    city = req.query.get("city")
    if city:
        rows = [r for r in rows if r.get("city") == city]
    rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return respond(200, [localize(r, req.lang) for r in rows])


def spoken_languages(value):
    """['kk', 'ru'] or 'kk,ru' -> known codes without duplicates, always in the same order."""
    parts = value.split(",") if isinstance(value, str) else value if isinstance(value, list) else []
    return [code for code in LANGUAGES if code in parts]


def create_roommate(req):
    b = req.body
    if b.get("gender") not in GENDERS:
        raise ApiError(400, "bad_gender")
    languages = spoken_languages(b.get("languages"))
    if not languages:
        raise ApiError(400, "bad_languages")
    sleep, cleanliness, social = b.get("sleep"), b.get("cleanliness"), b.get("social")
    if sleep not in SLEEP or cleanliness not in CLEAN or social not in SOCIAL:
        raise ApiError(400, "bad_profile")
    item = {
        "id": "R" + uuid.uuid4().hex[:8].upper(),
        "name": text(b.get("name"), 60, required=True, min_len=2, field="name"),
        "gender": b["gender"],
        "languages": languages,
        "city": text(b.get("city"), 60, required=True, min_len=2, field="city"),
        "budget": integer(b.get("budget"), 1000, 10_000_000, field="budget"),
        "sleep": sleep,
        "cleanliness": cleanliness,
        "social": social,
        "smoking": boolean(b.get("smoking", False)),
        "pets": boolean(b.get("pets", False)),
        "bio": text(b.get("bio"), 300, field="bio"),
        "created_at": now_iso(),
    }
    if req.user.get("sub"):
        item["owner_sub"] = req.user["sub"]
    if hit_limit(f"write-{client_key(req)}", WRITE_IP_HOURLY_LIMIT, 3600):
        raise ApiError(429, "too_many_posts")
    tbl("roommates").put_item(Item=item)
    return respond(201, item)


def compatibility(me, other):
    """Score 0-100 and reasons as (i18n code, params)."""
    score, reasons = 100.0, []
    diff = abs(other["budget"] - me["budget"]) / me["budget"]
    penalty = min(30.0, diff * 60)
    score -= penalty
    reasons.append(("r_budget_same", {}) if penalty < 6 else ("r_budget_diff", {"percent": round(diff * 100)}))
    if other["sleep"] != me["sleep"]:
        score -= 15
        reasons.append(("r_sleep", {}))
    gap = abs(CLEAN.index(other["cleanliness"]) - CLEAN.index(me["cleanliness"]))
    score -= gap * 12
    if gap:
        reasons.append(("r_clean", {}))
    gap = abs(SOCIAL.index(other["social"]) - SOCIAL.index(me["social"]))
    score -= gap * 8
    if gap:
        reasons.append(("r_social", {}))
    if other.get("smoking") != me["smoking"]:
        score -= 15
        reasons.append(("r_smoking", {}))
    if other.get("pets") != me["pets"]:
        score -= 10
        reasons.append(("r_pets", {}))
    if me["city"] and other.get("city") != me["city"]:
        score -= 20
        reasons.append(("r_city", {}))
    if me["languages"] and other.get("languages"):  # old profiles have no languages: no penalty
        if set(me["languages"]) & set(other["languages"]):
            reasons.append(("r_language_same", {}))
        else:
            score -= 15
            reasons.append(("r_language_none", {}))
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
        "languages": spoken_languages(q.get("languages", "")),
    }
    wanted_gender = q.get("gender", "")  # "" = any
    if wanted_gender and wanted_gender not in GENDERS:
        raise ApiError(400, "bad_gender")
    if me["sleep"] not in SLEEP or me["cleanliness"] not in CLEAN or me["social"] not in SOCIAL:
        raise ApiError(400, "bad_profile")
    result = []
    for person in read_all(tbl("roommates").scan):
        if wanted_gender and person.get("gender") != wanted_gender:
            continue
        score, reasons = compatibility(me, person)
        result.append({**localize(person, req.lang), "compatibility": score,
                       "reasons": [translate(req.lang, code, **params) for code, params in reasons]})
    result.sort(key=lambda r: r["compatibility"], reverse=True)
    return respond(200, result)


# ---------------------------------------------------------------- inquiries


def create_inquiry(req):
    b = req.body
    listing_id = text(b.get("listing_id"), 40, required=True, field="listing_id")
    name = text(b.get("name"), 80, required=True, min_len=2, field="name")
    contact = text(b.get("contact"), 120, required=True, min_len=5, field="contact")
    message = text(b.get("message"), 500, field="message")
    if not tbl("listings").get_item(Key={"id": listing_id}).get("Item"):
        raise ApiError(404, "listing_not_found")
    if hit_limit(f"write-{client_key(req)}", WRITE_IP_HOURLY_LIMIT, 3600):
        raise ApiError(429, "too_many_inquiries")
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
    prompt = text(req.body.get("prompt"), MAX_PROMPT, required=True, min_len=3, field="prompt")
    if not ai.api_key():
        raise ApiError(503, "ai_not_configured")
    if hit_limit(f"ai-{client_key(req)}", AI_IP_HOURLY_LIMIT, 3600):
        metric("AiRateLimited", 1)
        raise ApiError(429, "ai_user_limit")
    if hit_limit("ai-global", AI_DAILY_LIMIT, 86400):
        metric("AiRateLimited", 1)
        raise ApiError(429, "ai_daily_limit")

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
        raise ApiError(exc.status, exc.code, **exc.params)
    latency = round((time.time() - started) * 1000)
    metric("AiLatencyMs", latency, "Milliseconds")

    ids, seen = [], set()
    for raw_id in result.get("listing_ids") or []:
        lid = str(raw_id).strip().upper()
        if lid in by_id and lid not in seen:  # drop hallucinated ids
            ids.append(lid)
            seen.add(lid)
    answer = str(result.get("answer", "")).strip()[:2000]
    return respond(200, {
        "answer": with_reminder(answer) if ids else answer,
        "listings": [localize(by_id[i], req.lang) for i in ids[:6]],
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
    lang = DEFAULT_LANG
    try:
        lang = pick_lang({k.lower(): v for k, v in (event.get("headers") or {}).items()}.get("accept-language"))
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
                        raise ApiError(401, "login_required")
                    result = fn(req, **found.groupdict())
                    break
            if result is None:
                raise ApiError(405, "method_not_allowed") if path_known else ApiError(404, "not_found")
    except ApiError as exc:
        result = respond(exc.status, {"error": translate(lang, exc.code, **exc.params)})
    except Exception:
        traceback.print_exc()
        result = respond(500, {"error": translate(lang, "internal")})
    status = result["statusCode"]
    print(json.dumps({"type": "access", "method": method, "path": path, "status": status,
                      "ms": round((time.time() - started) * 1000)}))
    return result
