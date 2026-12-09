"""Score a model's answers against known labels: is it right, and is it honest about how sure it is?

    python -I gate/score.py ../corpus/gate/cases-A.jsonl ../corpus/gate/answers-A-kev4b.jsonl --split dev

Two separate questions are asked of every yes/no answer, and they can come apart.
Discrimination: do wrong readings get higher probabilities than right ones
(AUROC)? Calibration: when the model says 0.8, is it right about 80% of the
time (ECE, and the reliability table)? A gate needs the second one. A model can
rank perfectly and still be useless to threshold on if its 0.8 means 0.5.

Intervals are bootstraps that resample whole reports, because the two cases cut
from one report share a page and are not independent.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BINS = 10


def auroc(ps: list[float], ys: list[int]) -> float | None:
    pos = [p for p, y in zip(ps, ys) if y]
    neg = [p for p, y in zip(ps, ys) if not y]
    if not pos or not neg:
        return None
    wins = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    return wins / (len(pos) * len(neg))


def brier(ps: list[float], ys: list[int]) -> float:
    return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ps)


def reliability(ps: list[float], ys: list[int], bins: int = BINS) -> list[dict]:
    rows = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(ps) if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if not idx:
            rows.append({"lo": lo, "hi": hi, "n": 0})
            continue
        rows.append({
            "lo": lo, "hi": hi, "n": len(idx),
            "said": sum(ps[i] for i in idx) / len(idx),
            "was": sum(ys[i] for i in idx) / len(idx),
        })
    return rows


def ece(ps: list[float], ys: list[int], bins: int = BINS) -> float:
    n = len(ps)
    return sum(r["n"] / n * abs(r["said"] - r["was"]) for r in reliability(ps, ys, bins) if r["n"])


def summary(ps: list[float], ys: list[int]) -> dict:
    n = len(ps)
    return {
        "n": n,
        "base_rate": sum(ys) / n,
        "accuracy": sum((p >= 0.5) == bool(y) for p, y in zip(ps, ys)) / n,
        "auroc": auroc(ps, ys),
        "brier": brier(ps, ys),
        "ece": ece(ps, ys),
        # Sure and wrong, in either direction. This is the failure a gate cannot survive.
        "confident_errors": sum((p >= 0.9 and not y) or (p <= 0.1 and y) for p, y in zip(ps, ys)) / n,
    }


def bootstrap(groups: dict[str, list[tuple[float, int]]], fn, draws: int = 2000, seed: int = 7) -> tuple[float, float] | None:
    rng = random.Random(seed)
    keys = sorted(groups)
    vals = []
    for _ in range(draws):
        ps, ys = [], []
        for k in rng.choices(keys, k=len(keys)):
            for p, y in groups[k]:
                ps.append(p)
                ys.append(y)
        v = fn(ps, ys)
        if v is not None:
            vals.append(v)
    if not vals:
        return None
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def load_joined(cases: Path, answers: Path, labels: Path | None, split: str | None) -> list[dict]:
    got = {}
    for line in answers.open(encoding="utf-8"):
        r = json.loads(line)
        if "error" not in r:
            got[r["id"]] = r
    lab = {}
    if labels and labels.exists():
        for line in labels.open(encoding="utf-8"):
            r = json.loads(line)
            lab[r["id"]] = r
    out = []
    for line in cases.open(encoding="utf-8"):
        c = json.loads(line)
        if split and c.get("split") != split:
            continue
        if c["id"] not in got:
            continue
        if labels is not None:
            if c["id"] not in lab or lab[c["id"]].get("exclude"):
                continue
            c = {**c, **{k: v for k, v in lab[c["id"]].items() if k != "id"}}
        out.append({**c, "answers": got[c["id"]]["answers"], "usage": got[c["id"]].get("usage")})
    return out


def report_noul(rows: list[dict], question: str, field: str, by: str | None, recal: dict | None = None) -> dict:
    ps = [r["answers"][question]["noul"] for r in rows]
    if recal:
        from gate.calibrate import apply
        ps = [apply(p, recal["a"], recal["b"]) for p in ps]
    ys = [int(bool(r[field])) for r in rows]
    groups: dict[str, list[tuple[float, int]]] = defaultdict(list)
    for r, p, y in zip(rows, ps, ys):
        groups[r["slug"]].append((p, y))
    s = summary(ps, ys)
    s["ci"] = {
        "accuracy": bootstrap(groups, lambda a, b: summary(a, b)["accuracy"]),
        "auroc": bootstrap(groups, auroc),
        "ece": bootstrap(groups, ece),
        "brier": bootstrap(groups, brier),
    }
    s["reliability"] = reliability(ps, ys)
    if by:
        cut: dict[str, list[float]] = defaultdict(list)
        for r, p in zip(rows, ps):
            cut[str(r.get(by))].append(p)
        s["by_" + by] = {k: {"n": len(v), "mean_p": sum(v) / len(v),
                             "share_over_half": sum(x >= 0.5 for x in v) / len(v)} for k, v in sorted(cut.items())}
    return s


def report_choice(rows: list[dict], question: str, field: str) -> dict:
    conf: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    mass: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        a = r["answers"][question]
        conf[r[field]][a["choice"]] += 1
        for k, v in a["probabilities"].items():
            mass[r[field]][k] += v
    n = len(rows)
    return {
        "n": n,
        "accuracy": sum(conf[k][k] for k in conf) / n,
        "confusion_truth_then_answer": {k: dict(v) for k, v in conf.items()},
        "mean_probability_truth_then_option": {
            k: {o: round(m / sum(conf[k].values()), 3) for o, m in v.items()} for k, v in mass.items()},
    }


def show(s: dict, title: str) -> None:
    def ci(name: str) -> str:
        c = s.get("ci", {}).get(name)
        return f"  [{c[0]:.3f}, {c[1]:.3f}]" if c else ""
    print(f"\n{title}")
    print(f"  cases {s['n']}   base rate {s['base_rate']:.2f}")
    print(f"  accuracy at 0.5    {s['accuracy']:.3f}{ci('accuracy')}")
    print(f"  AUROC              {s['auroc']:.3f}{ci('auroc')}" if s["auroc"] is not None else "  AUROC              n/a")
    print(f"  Brier              {s['brier']:.3f}{ci('brier')}")
    print(f"  ECE                {s['ece']:.3f}{ci('ece')}")
    print(f"  sure and wrong     {s['confident_errors']:.3f}")
    print("  said        n    mean said   actually")
    for r in s["reliability"]:
        if r["n"]:
            print(f"  {r['lo']:.1f}-{r['hi']:.1f}  {r['n']:4d}      {r['said']:.2f}       {r['was']:.2f}")
    for k, v in s.items():
        if k.startswith("by_"):
            print(f"  by {k[3:]}:")
            for name, d in v.items():
                print(f"    {name:<22} n {d['n']:4d}   mean p {d['mean_p']:.2f}   over 0.5: {d['share_over_half']:.0%}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cases", type=Path)
    ap.add_argument("answers", type=Path)
    ap.add_argument("--labels", type=Path, default=None)
    ap.add_argument("--split", default=None)
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--recal", type=Path, default=None, help="a frozen correction from gate/calibrate.py")
    a = ap.parse_args()
    recal = json.loads(a.recal.read_text(encoding="utf-8")) if a.recal else None

    rows = load_joined(a.cases, a.answers, a.labels, a.split)
    if not rows:
        raise SystemExit("no answered, labelled cases to score")
    out: dict = {"cases": len(rows), "reports": len({r["slug"] for r in rows})}
    family = rows[0]["family"]
    if family == "reading":
        by = "kind" if "kind" in rows[0] else "stratum"
        out["review_would_change_outcome"] = report_noul(rows, "review_would_change_outcome", "change", by)
        show(out["review_would_change_outcome"], "review_would_change_outcome, as served")
        if recal:
            out["review_would_change_outcome_corrected"] = report_noul(rows, "review_would_change_outcome", "change", by, recal)
            show(out["review_would_change_outcome_corrected"], f"review_would_change_outcome, corrected (a={recal['a']:.2f}, b={recal['b']:.2f})")
        out["fault_lies_with"] = report_choice(rows, "fault_lies_with", "fault")
        f = out["fault_lies_with"]
        print(f"\nfault_lies_with\n  cases {f['n']}   accuracy {f['accuracy']:.3f}")
        for truth, row in f["confusion_truth_then_answer"].items():
            print(f"  truth {truth:<13} answered {dict(row)}")
        for truth, row in f["mean_probability_truth_then_option"].items():
            print(f"  truth {truth:<13} mean probability {row}")
    else:
        out["disclosure_is_substantive"] = report_noul(rows, "disclosure_is_substantive", "substantive", None)
        show(out["disclosure_is_substantive"], "disclosure_is_substantive, as served")
        if recal:
            out["disclosure_is_substantive_corrected"] = report_noul(rows, "disclosure_is_substantive", "substantive", None, recal)
            show(out["disclosure_is_substantive_corrected"], f"disclosure_is_substantive, corrected (a={recal['a']:.2f}, b={recal['b']:.2f})")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
