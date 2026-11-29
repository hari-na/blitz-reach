"""Run the extractor over a fixed list of reports and record what happened, per report.

    python -I tools/sample_eval.py ../corpus/sample-80.txt --pdf-dir ../corpus/pdfs

The point of this script is that it is the same instrument on every machine. The
one measurement error that has already been made on this project was comparing
two different sets of reports and reporting the difference as a gain, so this
takes an explicit file list, writes one JSONL record per report, and never
touches the corpus-wide stats.json.

Alongside what the extractor captured, it records whether the revenue figure was
legible at all: how many pages state the phrase, and how many of those declare a
scale. Those two numbers are the ceiling. A reader cannot beat them without a
different way of finding the table, and knowing the gap between "present",
"legible" and "read" is the difference between a reading failure and a judgment.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fitz  # noqa: E402

from grounds.extract import extract, page_unit  # noqa: E402

REVENUE_PHRASE = re.compile(r"revenue\s+from\s+operations", re.I)


def legibility(path: Path) -> dict[str, int]:
    """How many pages name revenue, and how many of those declare a scale."""
    pages = declared = 0
    try:
        doc = fitz.open(path)
    except Exception:
        return {"revenue_pages": -1, "revenue_pages_with_unit": -1}
    try:
        for i in range(doc.page_count):
            text = doc[i].get_text()
            if REVENUE_PHRASE.search(text):
                pages += 1
                if page_unit(text):
                    declared += 1
    finally:
        doc.close()
    return {"revenue_pages": pages, "revenue_pages_with_unit": declared}


def one_report(task: tuple[str, str, str]) -> dict:
    """Everything recorded about a single report. Must stay pure: it runs in a worker."""
    stem, pdf_dir, label = task
    path = Path(pdf_dir) / (stem + ".pdf")
    row: dict = {"slug": stem, "label": label}
    if not path.exists():
        row["error"] = "file absent"
        return row

    row["bytes"] = path.stat().st_size
    try:
        d = extract(path)
    except Exception as exc:
        row["error"] = "extract raised: {t}".format(t=type(exc).__name__)
        return row

    row["pages"] = d.pages
    row["fiscal_year"] = d.fiscal_year
    row["found"] = {e.key: e.value for e in d.found}
    row["found_unit"] = {e.key: e.filed_unit for e in d.found}
    row["found_page"] = {e.key: e.page for e in d.found}
    row["refused"] = {r.key: r.reason for r in d.refused}
    row.update(legibility(path))
    return row


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("list_file", help="one report filename or slug per line")
    ap.add_argument("--pdf-dir", default="../corpus/pdfs")
    ap.add_argument("--out", default="")
    ap.add_argument("--label", default="", help="recorded in each row, e.g. 'local'")
    ap.add_argument(
        "--workers",
        type=int,
        default=0,
        help="parallel processes; 0 means one per CPU, 1 means in-process",
    )
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    pdf_dir = Path(args.pdf_dir)
    names = [
        ln.strip() for ln in Path(args.list_file).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    out_path = Path(args.out) if args.out else Path(args.list_file).with_suffix(".eval.jsonl")

    stems = [n[:-4] if n.endswith(".pdf") else n for n in names]
    # Largest first, so one enormous report cannot leave every worker but one
    # idle at the end of the run.
    sizes = {s: (pdf_dir / (s + ".pdf")).stat().st_size
             if (pdf_dir / (s + ".pdf")).exists() else 0 for s in stems}
    stems.sort(key=lambda s: -sizes[s])
    tasks = [(s, str(pdf_dir), args.label) for s in stems]

    workers = args.workers or (os.cpu_count() or 1)
    t0 = time.monotonic()
    if workers == 1:
        rows = [one_report(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(one_report, tasks, chunksize=1))
    rows.sort(key=lambda r: r["slug"])

    present = collections.Counter()
    missing_file = sum(1 for r in rows if r.get("error") == "file absent")
    for row in rows:
        for k in row.get("found", {}):
            present[k] += 1

    with out_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")

    n = len(rows)
    read = [r for r in rows if r.get("found", {}).get("revenue") is not None]
    legible = [r for r in rows if r.get("revenue_pages_with_unit", 0) > 0]
    phrase = [r for r in rows if r.get("revenue_pages", 0) > 0]

    print("reports listed     {n}".format(n=n))
    print("files absent       {m}".format(m=missing_file))
    print("errored            {e}".format(e=sum(1 for r in rows if "error" in r)))
    print("elapsed            {s:.1f}s".format(s=time.monotonic() - t0))
    print()
    print("revenue funnel")
    print("  phrase present   {a}".format(a=len(phrase)))
    print("  page declares a scale   {b}".format(b=len(legible)))
    print("  actually read    {c}".format(c=len(read)))
    print()
    print("fields captured")
    for k, c in present.most_common():
        print("  {k:36}{c:5}".format(k=k, c=c))
    print()
    print("written to {p}".format(p=out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
