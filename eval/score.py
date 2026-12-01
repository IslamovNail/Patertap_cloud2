"""Compute answer quality from eval/results.csv after two reviewers filled their scores (0/1/2).

    python eval/score.py
Prints: share of correct answers, mean score, agreement between reviewers (percent and Cohen's kappa).
"""
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent


def kappa(a, b, labels=(0, 1, 2)):
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[l] * cb[l] for l in labels) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def main():
    rows = list(csv.DictReader((HERE / "results.csv").open(encoding="utf-8-sig")))
    r1, r2 = [], []
    for row in rows:
        s1, s2 = row["score_reviewer1"].strip(), row["score_reviewer2"].strip()
        if s1 not in ("0", "1", "2") or s2 not in ("0", "1", "2"):
            raise SystemExit(f"{row['id']}: both scores must be 0, 1 or 2")
        r1.append(int(s1))
        r2.append(int(s2))
    n = len(rows)
    avg = [(a + b) / 2 for a, b in zip(r1, r2)]
    by_cat = {}
    for row, s in zip(rows, avg):
        by_cat.setdefault(row["category"], []).append(s)
    lat = sorted(int(r["latency_ms"]) for r in rows if r["http_status"] == "200")
    result = {
        "queries": n,
        "quality_percent": round(sum(avg) / (2 * n) * 100, 1),
        "fully_correct_percent": round(sum(1 for s in avg if s == 2) / n * 100, 1),
        "wrong_percent": round(sum(1 for s in avg if s == 0) / n * 100, 1),
        "mean_score_0_2": round(sum(avg) / n, 2),
        "reviewer1_mean": round(sum(r1) / n, 2),
        "reviewer2_mean": round(sum(r2) / n, 2),
        "agreement_percent": round(sum(a == b for a, b in zip(r1, r2)) / n * 100, 1),
        "cohen_kappa": round(kappa(r1, r2), 2),
        "by_category_mean": {k: round(sum(v) / len(v), 2) for k, v in sorted(by_cat.items())},
        "latency_median_ms": lat[len(lat) // 2] if lat else None,
    }
    (HERE / "score_summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
