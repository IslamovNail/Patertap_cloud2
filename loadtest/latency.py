"""Latency test: p50 / p95 / p99 for the deployed app (Python stdlib only).

Catalog API, 200 requests, 10 parallel clients:
    python loadtest/latency.py --url https://xxxx.cloudfront.net --scenario catalog -n 200 -c 10
AI assistant, 50 sequential requests (Gemini free tier is ~10 req/min, so keep a delay):
    python loadtest/latency.py --url https://xxxx.cloudfront.net --scenario ai -n 50 -c 1 --delay 7

Every request is saved to loadtest/results/<scenario>_<time>.csv and the summary to *_summary.json.
Put these files in the repo: they are the evidence for chapter 8.
"""
import argparse
import concurrent.futures as cf
import csv
import getpass
import json
import math
import os
import random
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

CATALOG_PATHS = [
    "/api/listings",
    "/api/listings?city=Almaty&max_price=100000",
    "/api/listings?city=Almaty&type=room,studio&furnished=1&sort=price_asc",
    "/api/listings?district=Bostandyk,Almaly&max_walk=20",
    "/api/listings?city=Astana&min_price=100000&rooms_min=2&sort=area_desc",
    "/api/listings?q=балкон&internet=1",
    "/api/listings/L001",
    "/api/meta",
    "/api/matches?budget=80000&sleep=late&cleanliness=tidy&social=quiet&city=Almaty",
    "/api/health",
]
AI_PROMPTS = [
    "Комната до 70000 в Алматы с интернетом",
    "Студия рядом с KBTU с мебелью",
    "Квартира на двоих в Астане до 250000",
    "Самое дешёвое жильё, где можно с котом",
    "Room near IITU under 90000 tenge",
]


TOKEN = ""  # Cognito ID token, only for the ai scenario


def get_token():
    """Cognito ID token (valid for 60 minutes). It is never saved to disk."""
    token = os.environ.get("PATERTAP_TOKEN") or getpass.getpass("Вставьте id_token (ввод не виден): ")
    token = token.strip().strip("'\"")
    if token.count(".") != 2:
        raise SystemExit("Это не id_token. Как его получить, написано в eval/README.md.")
    return token


def percentile(values, p):
    """Nearest-rank percentile."""
    ordered = sorted(values)
    k = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[k - 1]


def one_request(base, scenario, i):
    if scenario == "ai":
        path, body, method = "/api/ai", json.dumps({"prompt": AI_PROMPTS[i % len(AI_PROMPTS)]}).encode(), "POST"
    else:
        path, body, method = random.choice(CATALOG_PATHS), None, "GET"
    path = urllib.parse.quote(path, safe="/?=&,")
    headers = {"Content-Type": "application/json", "User-Agent": "patertap-latency-test"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers)
    started = time.perf_counter()
    status, error = 0, ""
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp.read()
            status = resp.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except Exception as exc:  # noqa: BLE001
        error = type(exc).__name__
    ms = (time.perf_counter() - started) * 1000
    return {"i": i, "time": datetime.now().isoformat(timespec="seconds"), "method": method, "path": path,
            "status": status, "ms": round(ms, 1), "error": error}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="App URL, e.g. https://dxxxx.cloudfront.net")
    ap.add_argument("--scenario", choices=["catalog", "ai"], default="catalog")
    ap.add_argument("-n", type=int, default=200, help="number of requests (>= 50 for the report)")
    ap.add_argument("-c", type=int, default=10, help="parallel clients")
    ap.add_argument("--delay", type=float, default=0, help="pause between requests of one client, s")
    ap.add_argument("--warmup", type=int, default=3, help="requests before measuring (cold start excluded)")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    if args.scenario == "ai":  # /api/ai needs a signed-in user, see eval/README.md
        global TOKEN
        TOKEN = get_token()

    for w in range(args.warmup):
        one_request(base, "catalog", w)

    def worker(indexes):
        out = []
        for i in indexes:
            out.append(one_request(base, args.scenario, i))
            if args.delay:
                time.sleep(args.delay)
        return out

    chunks = [list(range(k, args.n, args.c)) for k in range(args.c)]
    started = time.perf_counter()
    rows = []
    with cf.ThreadPoolExecutor(max_workers=args.c) as pool:
        for part in pool.map(worker, chunks):
            rows.extend(part)
    wall = time.perf_counter() - started
    rows.sort(key=lambda r: r["i"])

    ok = [r["ms"] for r in rows if 200 <= r["status"] < 300]
    summary = {
        "tool": "loadtest/latency.py (Python urllib, nearest-rank percentiles)",
        "url": base, "scenario": args.scenario, "requests": len(rows), "concurrency": args.c,
        "delay_s": args.delay, "started": rows[0]["time"] if rows else None, "wall_time_s": round(wall, 1),
        "throughput_rps": round(len(rows) / wall, 2) if wall else None,
        "success": len(ok), "errors": len(rows) - len(ok),
        "status_codes": {str(s): sum(1 for r in rows if r["status"] == s) for s in sorted({r["status"] for r in rows})},
    }
    if ok:
        summary.update({
            "p50_ms": round(percentile(ok, 50), 1), "p95_ms": round(percentile(ok, 95), 1),
            "p99_ms": round(percentile(ok, 99), 1), "mean_ms": round(statistics.mean(ok), 1),
            "min_ms": round(min(ok), 1), "max_ms": round(max(ok), 1),
        })

    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = out_dir / f"{args.scenario}_{stamp}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    (out_dir / f"{args.scenario}_{stamp}_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nSaved: {csv_path}")


if __name__ == "__main__":
    main()
