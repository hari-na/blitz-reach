"""Fit a two-number correction that maps what the model says to what turns out true.

    python -I gate/calibrate.py ../corpus/gate/cases-A.jsonl ../corpus/gate/answers-A-kev4b.jsonl \
        --split dev --out ../corpus/gate/recal-kev4b.json

This is Platt scaling: p' = sigmoid(a * logit(p) + b). It is the whole of what
"tuning the model to a customer" means here. No weights change. The correction
is monotone, so it cannot alter which case the model thinks is riskier than
which; it only moves where the numbers sit. Two numbers, fitted on a labelled
slice that is then never scored, and readable by anyone who audits the gate.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gate.score import load_joined  # noqa: E402

EPS = 1e-4


def logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))


def apply(p: float, a: float, b: float) -> float:
    return sigmoid(a * logit(p) + b)


def fit(ps: list[float], ys: list[int], steps: int = 200) -> tuple[float, float]:
    """Newton's method on the logistic loss. Two parameters, so it converges in a handful of steps."""
    xs = [logit(p) for p in ps]
    a, b = 1.0, 0.0
    for _ in range(steps):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(xs, ys):
            q = sigmoid(a * x + b)
            ga += (q - y) * x
            gb += q - y
            w = q * (1 - q)
            haa += w * x * x
            hab += w * x
            hbb += w
        haa += 1e-6
        hbb += 1e-6
        det = haa * hbb - hab * hab
        if abs(det) < 1e-12:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a, b = a - da, b - db
        if abs(da) + abs(db) < 1e-9:
            break
    return a, b


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cases", type=Path)
    ap.add_argument("answers", type=Path)
    ap.add_argument("--split", default="dev")
    ap.add_argument("--question", default="review_would_change_outcome")
    ap.add_argument("--field", default="change")
    ap.add_argument("--labels", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    rows = load_joined(a.cases, a.answers, a.labels, a.split)
    ps = [r["answers"][a.question]["noul"] for r in rows]
    ys = [int(bool(r[a.field])) for r in rows]
    slope, shift = fit(ps, ys)
    out = {"question": a.question, "a": slope, "b": shift, "fitted_on": {
        "split": a.split, "cases": len(rows), "reports": len({r["slug"] for r in rows})}}
    a.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
