"""Build the cases the gate is measured on, from real filings.

    python -I gate/cases.py --pdf-dir ../corpus/pdfs --records ../corpus/eval-corpus.jsonl \
        --reports 1100 --out ../corpus/gate

Calibration cannot be measured without ground truth, and nobody has labelled
this corpus. So this builds three kinds of material, and is explicit about where
the truth in each one comes from.

  raw-revenue.jsonl     Statement pages whose revenue row the engine accepted
                        and a second, independent row read confirms. These are
                        the stock for the constructed set, where each case is
                        the real page plus either the true reading or a wrong
                        one, and the label is known by construction.

  raw-natural.jsonl     The engine's own accepted readings, exactly as it made
                        them, with the page it says it read. Nothing here is
                        labelled. A person reads the page and writes the label,
                        before any model output exists.

  raw-disclosure.jsonl  The auditor's passage on disputed statutory dues, as
                        printed. Also unlabelled.

Nothing in this file decides whether a reading is right. It only gathers what is
printed, and remembers the page.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fitz  # noqa: E402

from grounds.extract import (  # noqa: E402
    LEAD_OK,
    NIL,
    NUMERIC,
    PNL_TAX,
    REV_LABEL,
    REV_POISON,
    UNIT_MULT,
    _clean,
    _row_text,
    _rows_from_words,
    is_statement_page,
    page_unit,
)

# Rows a reader could land on by mistake, on the same statement.
NEIGHBOURS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("other income", re.compile(r"other\s+income", re.I)),
    ("total income", re.compile(r"total\s+(?:income|revenue)", re.I)),
    ("total expenses", re.compile(r"total\s+expenses", re.I)),
    ("profit before tax", PNL_TAX),
)

# The auditor's clause on dues withheld because they are in dispute. It is
# printed in every report and says something in only some of them.
DISPUTED = re.compile(
    r"not\s+been\s+deposited[\s\S]{0,160}?disput"
    r"|disput[\s\S]{0,160}?not\s+been\s+deposited"
    r"|dues[\s\S]{0,80}?on\s+account\s+of\s+(?:any\s+)?disput",
    re.I,
)

MAX_STATE_CHARS = 16000  # well inside the 8,192 tokens the model is validated to
HEAD_ROWS = 14           # the column headings and the declared scale live here
WINDOW = 50


def raw_row(
    rows: list[list[tuple]], label: re.Pattern[str], reject: re.Pattern[str] | None = None
) -> tuple[int, list[str]] | None:
    """The row carrying `label`, and the numbers to its right exactly as printed.

    Mirrors grounds.extract.row_values, but keeps the printed form (commas and
    all) and reports which row it was, because a case shows the reader's value
    beside the page and the two should be comparable character for character.
    """
    for idx, ws in enumerate(rows):
        text, offsets = _row_text(ws)
        m = label.search(text)
        if m is None:
            continue
        if reject is not None and reject.search(text):
            continue
        if not LEAD_OK.match(text[: m.start()]):
            continue
        last = 0
        for i, off in enumerate(offsets):
            if off < m.end():
                last = i
        printed: list[str] = []
        for w in ws[last + 1 :]:
            tok = w[4].strip()
            if NIL.match(tok):
                printed.append("0")
                continue
            hit = NUMERIC.match(tok)
            if hit:
                printed.append(hit.group(1))
        if len(printed) > 1 and _clean(printed[0]).isdigit() and len(_clean(printed[0])) <= 2:
            printed = printed[1:]  # note reference column
        if printed:
            return idx, printed[:2]
    return None


def as_number(printed: str) -> float | None:
    try:
        return float(_clean(printed))
    except ValueError:
        return None


def render_rows(rows: list[list[tuple]], focus: int | None) -> list[str]:
    """The page as printed rows, trimmed around `focus` if it is very long."""
    lines = [" ".join(w[4] for w in ws) for ws in rows]
    if sum(len(x) + 1 for x in lines) <= MAX_STATE_CHARS or focus is None:
        out, used = [], 0
        for x in lines:
            if used + len(x) + 1 > MAX_STATE_CHARS:
                out.append("[page continues]")
                break
            out.append(x)
            used += len(x) + 1
        return out
    lo, hi = max(HEAD_ROWS, focus - WINDOW), min(len(lines), focus + WINDOW)
    return lines[:HEAD_ROWS] + ["[rows omitted]"] + lines[lo:hi] + (["[page continues]"] if hi < len(lines) else [])


def one_report(task: tuple[str, str, float | None, int | None, str | None]) -> dict:
    slug, pdf, found, found_page, found_unit = task
    out: dict = {"slug": slug, "revenue": None, "natural": None, "disclosure": None}
    try:
        doc = fitz.open(pdf)
    except Exception as e:  # a damaged file is a fact about the file, not a crash
        out["error"] = f"{type(e).__name__}: {e}"
        return out
    with doc:
        texts = [p.get_text() for p in doc]

        # --- the constructed set's stock: a confirmed statement row ---------
        if found:
            for page_no, text in enumerate(texts, start=1):
                unit = page_unit(text)
                if not (REV_LABEL.search(text) and unit in UNIT_MULT and is_statement_page(text)):
                    continue
                rows = _rows_from_words(doc[page_no - 1].get_text("words"))
                hit = raw_row(rows, REV_LABEL, REV_POISON)
                if hit is None or len(hit[1]) < 2:
                    continue
                idx, (cur_p, prior_p) = hit
                cur, prior = as_number(cur_p), as_number(prior_p)
                if not cur or not prior or cur <= 0 or prior <= 0:
                    continue
                if abs(cur * UNIT_MULT[unit] - found) / found > 0.005:
                    continue  # the row and the accepted figure must agree
                if not (0.2 <= prior / cur <= 5) or abs(prior - cur) / cur < 0.01:
                    continue  # a usable wrong answer has to be visibly a different number
                others = {}
                for name, rx in NEIGHBOURS:
                    o = raw_row(rows, rx)
                    if o is None:
                        continue
                    val = as_number(o[1][0])
                    if val and abs(val - cur) / cur > 0.005:
                        others[name] = o[1][0]
                out["revenue"] = {
                    "page": page_no, "unit": unit, "current": cur_p, "prior": prior_p,
                    "neighbours": others, "rows": render_rows(rows, idx),
                }
                break

        # --- the natural set's stock: what the engine actually did ----------
        if found and found_page and found_unit in UNIT_MULT and 1 <= found_page <= len(texts):
            rows = _rows_from_words(doc[found_page - 1].get_text("words"))
            lines = [" ".join(w[4] for w in ws) for ws in rows]
            target = found / UNIT_MULT[found_unit]
            shown, focus = None, None
            for i, ws in enumerate(rows):
                for w in ws:
                    hit = NUMERIC.match(w[4].strip())
                    val = as_number(hit.group(1)) if hit else None
                    if val and abs(val - target) / max(target, 1e-9) < 1e-6:
                        shown, focus = hit.group(1), i
                        break
                if shown:
                    break
            if focus is None:
                for i, x in enumerate(lines):
                    if REV_LABEL.search(x):
                        focus = i
                        break
            out["natural"] = {
                "page": found_page, "unit": found_unit,
                "value": shown or f"{target:,.2f}", "printed_on_page": shown is not None,
                "statement_page": is_statement_page(texts[found_page - 1]),
                "page_unit": page_unit(texts[found_page - 1]),
                "focus": focus, "rows": render_rows(rows, focus),
            }

        # --- disclosure: the disputed-dues clause, as printed ---------------
        for page_no, text in enumerate(texts, start=1):
            flat = " ".join(text.split())
            m = DISPUTED.search(flat)
            if m is None:
                continue
            # The clause sits in the auditor's annexure. A hit elsewhere is
            # usually a contingent-liability note, which is a different thing.
            if not re.search(r"statutory\s+dues|\(vii\)|clause\s+3\s*\(vii\)", flat, re.I):
                continue
            passage = flat[max(0, m.start() - 300) : m.end() + 1100]
            out["disclosure"] = {"page": page_no, "passage": passage}
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pdf-dir", type=Path, required=True)
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--reports", type=int, default=1100)
    ap.add_argument("--seed", type=int, default=20261210)
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()

    recs = [json.loads(line) for line in a.records.open(encoding="utf-8")]
    rng = random.Random(a.seed)
    rng.shuffle(recs)
    tasks = []
    for r in recs[: a.reports]:
        pdf = a.pdf_dir / f"{r['slug']}.pdf"
        if not pdf.exists():
            continue
        tasks.append((
            r["slug"], str(pdf),
            r.get("found", {}).get("revenue"),
            r.get("found_page", {}).get("revenue"),
            r.get("found_unit", {}).get("revenue"),
        ))

    a.out.mkdir(parents=True, exist_ok=True)
    counts = {"reports": 0, "revenue": 0, "natural": 0, "disclosure": 0, "error": 0}
    files = {k: (a.out / f"raw-{k}.jsonl").open("w", encoding="utf-8") for k in ("revenue", "natural", "disclosure")}
    try:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            for res in pool.map(one_report, tasks, chunksize=1):
                counts["reports"] += 1
                if "error" in res:
                    counts["error"] += 1
                for k, f in files.items():
                    if res[k] is not None:
                        counts[k] += 1
                        f.write(json.dumps({"slug": res["slug"], **res[k]}, ensure_ascii=False) + "\n")
    finally:
        for f in files.values():
            f.close()
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
