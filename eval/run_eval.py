"""Send every query from eval/queries.csv to the deployed /api/ai and save answers for manual scoring.

    python eval/run_eval.py --url https://xxxx.cloudfront.net

Output: eval/results.csv with empty columns score_reviewer1 / score_reviewer2.
Two team members score each answer independently (0 = wrong, 1 = partly, 2 = correct, see eval/README.md),
then run: python eval/score.py
"""
import argparse
import csv
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent


def ask(base, prompt):
    req = urllib.request.Request(base + "/api/ai", data=json.dumps({"prompt": prompt}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "patertap-eval"})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body, status = json.loads(resp.read()), resp.status
    except urllib.error.HTTPError as exc:
        body, status = json.loads(exc.read() or b"{}"), exc.code
    return status, body, round((time.perf_counter() - started) * 1000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--delay", type=float, default=7, help="pause between requests (Gemini free tier ~10/min)")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    queries = list(csv.DictReader((HERE / "queries.csv").open(encoding="utf-8")))
    rows = []
    for q in queries:
        status, body, ms = ask(base, q["query"])
        rows.append({
            **q,
            "http_status": status,
            "latency_ms": ms,
            "answer": body.get("answer") or body.get("error", ""),
            "listing_ids": " ".join(l["id"] for l in body.get("listings", [])),
            "filters": json.dumps(body.get("filters", {}), ensure_ascii=False),
            "off_topic": body.get("off_topic", ""),
            "score_reviewer1": "",
            "score_reviewer2": "",
            "comment": "",
        })
        print(f"{q['id']} {status} {ms} ms  {rows[-1]['listing_ids']}")
        time.sleep(args.delay)
    out = HERE / "results.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as fh:  # utf-8-sig opens correctly in Excel
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {out}. Now two reviewers fill score_reviewer1 and score_reviewer2 (0/1/2).")


if __name__ == "__main__":
    main()
