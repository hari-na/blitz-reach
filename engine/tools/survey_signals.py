"""What else is in these reports that the engine never looks at.

    python -I tools/survey_signals.py ../corpus/sample-80.txt --pdf-dir ../corpus/pdfs

The engine's detectors all look for the same kind of thing: a company admitting
a failure in a disclosure the law forces on it. Companies rarely admit failure,
so those disclosures come back nil and the engine says nothing about almost
everybody. This counts the alternatives, to find out which are actually present
often enough to build on.

It is a presence survey and nothing more. A phrase being on the page does not
mean the signal is extractable, and it certainly does not mean it is true. The
output is a shortlist to go and test, not evidence about any company.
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

# Each probe is a name and a pattern. Where a pattern needs two things near each
# other the regex does it with a bounded gap, because "adverse" three hundred
# pages from "internal financial controls" means nothing.
PROBES: tuple[tuple[str, re.Pattern[str]], ...] = (
    # The auditor's opinion on internal financial controls. Required of every
    # listed company. An adverse or qualified one is an auditor stating in
    # writing that the company's financial controls do not work, which is the
    # most on-point sentence in the document for a finance automation company.
    ("ifc_opinion_present", re.compile(r"internal financial controls?\s+(?:with reference to|over)", re.I)),
    ("ifc_adverse_or_qualified", re.compile(
        r"(?:adverse|qualified)\s+opinion[^.]{0,300}?internal financial control"
        r"|internal financial control[^.]{0,300}?(?:adverse|qualified)\s+opinion", re.I | re.S)),
    ("material_weakness", re.compile(r"material weakness(?:es)?", re.I)),

    # The main audit opinion itself.
    ("opinion_modified", re.compile(r"\b(?:qualified|adverse)\s+opinion\b|disclaimer of opinion", re.I)),
    ("emphasis_of_matter", re.compile(r"emphasis of matter", re.I)),
    ("going_concern_doubt", re.compile(r"material uncertainty (?:related to|about|on) going concern", re.I)),

    # CARO 2020 beyond clause vii(a), which is the only one implemented.
    ("caro_internal_audit", re.compile(r"internal audit system", re.I)),
    ("caro_fraud", re.compile(r"fraud\s+(?:by the company|on the company|has been noticed|reported)", re.I)),
    ("caro_loan_default", re.compile(r"default in (?:the )?repayment", re.I)),
    ("caro_inventory_discrepancy", re.compile(r"discrepanc(?:y|ies)[^.]{0,120}(?:physical verification|inventor)", re.I)),

    # Balance sheet lines that exist for every company and need no admission.
    # These are what a working capital cycle is computed from.
    ("trade_payables", re.compile(r"trade payables?", re.I)),
    ("trade_receivables", re.compile(r"trade receivables?", re.I)),
    ("cost_of_materials", re.compile(r"cost of materials? consumed", re.I)),
    ("inventories", re.compile(r"\binventories\b", re.I)),
    ("finance_cost", re.compile(r"finance costs?", re.I)),

    # Signals of change rather than failure. A company that just doubled, or
    # just replaced its auditor or its CFO, is under finance strain whether or
    # not anything has gone wrong yet.
    ("auditor_resigned_or_changed", re.compile(
        r"resignation of (?:the )?(?:statutory )?auditor|casual vacancy[^.]{0,80}auditor", re.I)),
    ("cfo_appointed", re.compile(
        r"(?:appointed|appointment)[^.]{0,120}chief financial officer"
        r"|chief financial officer[^.]{0,80}(?:appointed|w\.e\.f)", re.I)),
    ("erp_or_sap_mentioned", re.compile(r"\b(?:SAP|Oracle|Tally|ERP system|Microsoft Dynamics)\b")),
    ("restatement", re.compile(r"restat(?:ed|ement)[^.]{0,80}(?:financial statements|prior period)", re.I)),
    ("gstin", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]\d[Z][A-Z\d]\b")),

    # Contingent liabilities across every tax head, not only GST.
    ("contingent_liabilities", re.compile(r"contingent liabilit(?:y|ies)", re.I)),
)


def probe_one(task: tuple[str, str]) -> dict:
    import fitz

    stem, pdf_dir = task
    out: dict = {"slug": stem}
    path = Path(pdf_dir) / (stem + ".pdf")
    try:
        doc = fitz.open(path)
    except Exception:
        out["error"] = "unreadable"
        return out
    try:
        text = "\n".join(doc[i].get_text() for i in range(doc.page_count))
    except Exception:
        out["error"] = "unreadable"
        return out
    finally:
        doc.close()

    flat = " ".join(text.split())
    for name, rx in PROBES:
        out[name] = bool(rx.search(flat))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("list_file")
    ap.add_argument("--pdf-dir", default="../corpus/pdfs")
    ap.add_argument("--out", default="../corpus/survey.jsonl")
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    stems = [
        (ln.strip()[:-4] if ln.strip().endswith(".pdf") else ln.strip())
        for ln in Path(args.list_file).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    tasks = [(s, args.pdf_dir) for s in stems]
    workers = args.workers or (os.cpu_count() or 1)

    t0 = time.monotonic()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(probe_one, tasks, chunksize=1))
    el = time.monotonic() - t0

    with Path(args.out).open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")

    ok = [r for r in rows if "error" not in r]
    n = len(ok)
    print("{t} reports, {u} unreadable, {s:.0f}s".format(t=len(rows), u=len(rows) - n, s=el))
    print()
    counts = collections.Counter()
    for r in ok:
        for name, _ in PROBES:
            if r.get(name):
                counts[name] += 1
    print("{f:34}{c:>7}{p:>8}".format(f="phrase present in", c="count", p="share"))
    for name, _ in PROBES:
        c = counts[name]
        print("  {f:32}{c:>7}{p:>7.0f}%".format(f=name, c=c, p=100 * c / n if n else 0))
    print()
    print("written to {p}".format(p=args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
