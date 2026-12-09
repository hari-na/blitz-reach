"""Check which column of each statement is the current year, by reading its heading.

    python -I gate/audit_years.py --dir ../corpus/gate

The constructed set assumed that the first number after "Revenue from
operations" is the current year, because that is what the extractor assumes. A
statement that prints the older year first breaks that, and then the case
labelled "true" is in fact the prior year.

This reads the year heading above the row and says which way the columns run.
It looks only at the page. It never sees a model's answer, which is the point:
labels corrected by a rule that has not seen the answers are still labels.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

REV = re.compile(r"revenue\s+from\s+operations", re.I)
SPAN = re.compile(r"(?<!\d)(20\d\d)\s?[-–—/]\s?(20\d\d|\d\d)(?!\d)")          # 2024-25, 2024–2025
SHORT = re.compile(r"\bF\.?\s?Y\.?\s?'?\s?(\d\d)(?!\d)", re.I)                 # FY26, F.Y. 26
DATED = re.compile(r"(?:3[01]|2[89])\s?(?:st|th)?[\s.\-/,]*(?:0?3|march|mar)[\s.\-/,]*(20\d\d|\d\d)(?!\d)"
                   r"|(?:march|mar)\.?\s+(?:3[01]|2[89])\s?(?:st|th)?,?\s+(20\d\d)", re.I)
BARE = re.compile(r"(?<![\d.,])(20[12]\d)(?![\d.,-])")


def years_in(line: str) -> list[int]:
    """Financial-year-end years named in a heading line, in printed order."""
    found: list[tuple[int, int]] = []
    taken: list[tuple[int, int]] = []

    def free(m: re.Match) -> bool:
        return all(m.end() <= s or m.start() >= e for s, e in taken)

    for m in SPAN.finditer(line):
        tail = m.group(2)
        end = int(tail) if len(tail) == 4 else (int(m.group(1)) // 100) * 100 + int(tail)
        found.append((m.start(), end))
        taken.append(m.span())
    for m in DATED.finditer(line):
        if free(m):
            y = m.group(1) or m.group(2)
            found.append((m.start(), int(y) if len(y) == 4 else 2000 + int(y)))
            taken.append(m.span())
    for m in SHORT.finditer(line):
        if free(m):
            found.append((m.start(), 2000 + int(m.group(1))))
            taken.append(m.span())
    for m in BARE.finditer(line):
        if free(m):
            found.append((m.start(), int(m.group(1))))
            taken.append(m.span())
    return [y for _, y in sorted(found)]


def column_order(rows: list[str], current: str) -> tuple[str, list[int]]:
    """'newest_first', 'oldest_first' or 'unknown', with the years it was decided on."""
    at = next((i for i, x in enumerate(rows) if REV.search(x) and current in x), None)
    if at is None:
        return "unknown", []
    for line in reversed(rows[max(0, at - 8) : at]):
        ys = years_in(line)
        # Standalone and consolidated side by side repeat the pair; keep the first run.
        distinct = []
        for y in ys:
            if y in distinct:
                break
            distinct.append(y)
        if len(distinct) >= 2 and all(2015 <= y <= 2030 for y in distinct):
            if distinct == sorted(distinct, reverse=True):
                return "newest_first", distinct
            if distinct == sorted(distinct):
                return "oldest_first", distinct
            return "unknown", distinct
    return "unknown", []


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, required=True)
    a = ap.parse_args()

    stock = {}
    for line in (a.dir / "raw-revenue.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        stock[r["slug"]] = r
    orders = {}
    for slug, r in stock.items():
        order, ys = column_order(r["rows"], r["current"])
        orders[slug] = {"order": order, "years": ys}
    tally = Counter(v["order"] for v in orders.values())

    # Relabel by the heading alone. Where the older year is printed first, the
    # extractor's "current" figure is not the current year, so the case built
    # on it must be corrected by a reviewer. Its comparative is the true figure
    # only when the heading names exactly two years.
    out, flipped = [], Counter()
    for line in (a.dir / "cases-A.jsonl").open(encoding="utf-8"):
        c = json.loads(line)
        o = orders[c["slug"]]
        change, fault = c["change"], c["fault"]
        if o["order"] == "oldest_first":
            if c["kind"] == "true":
                change, fault = True, "our_reading"
            elif c["kind"] == "prior_year" and len(o["years"]) == 2:
                change, fault = False, "neither"
        if change != c["change"]:
            flipped[c["kind"]] += 1
        out.append({"id": c["id"], "change": change, "fault": fault, "column_order": o["order"], "years": o["years"]})
    with (a.dir / "labels-A-audited.jsonl").open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    print(json.dumps({"reports": len(stock), "column_order": dict(tally), "labels_flipped": dict(flipped)}, indent=1))
    for slug, o in sorted(orders.items()):
        if o["order"] == "oldest_first":
            print("  oldest first:", slug, o["years"])


if __name__ == "__main__":
    main()
