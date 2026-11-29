"""Run the whole engine over the corpus and count what comes out the far end.

    python -I tools/screen_corpus.py ../corpus/all-pdfs.txt --pdf-dir ../corpus/pdfs

Everything up to now has measured extraction: how many reports yielded a figure.
This measures the product: how many companies the engine would actually put in
front of a person, and how many it refuses.

It goes through the real path rather than a shortcut, extract to YAML draft to
loader to assess, so the provenance check runs and a draft that does not
reconcile is refused here exactly as it would be in a brief. The drafts are kept
because they are the audit trail: every figure in a verdict can be walked back
to a page in a filing.

Fiscal year is reported but not filtered. Roughly a quarter of what the engine
can read comes from reports that are not the current year, which is a defect,
and a count that quietly dropped them would hide its size.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grounds.extract import extract, to_yaml  # noqa: E402
from grounds.loader import load_company  # noqa: E402
from grounds.verdict import assess  # noqa: E402


def screen_one(task: tuple[str, str, str, str]) -> dict:
    """Extract, write a draft, load it back, assess. Runs in a worker."""
    stem, pdf_dir, draft_dir, company = task
    pdf = Path(pdf_dir) / (stem + ".pdf")
    out: dict = {"slug": stem, "company": company or stem}

    try:
        draft = extract(pdf, company=company or stem)
    except Exception as exc:
        out["stage"] = "extract"
        out["error"] = type(exc).__name__
        return out

    out["fiscal_year"] = draft.fiscal_year
    out["pages"] = draft.pages
    out["signals"] = len(draft.found)

    draft_path = Path(draft_dir) / (stem + ".yaml")
    try:
        draft_path.write_text(to_yaml(draft), encoding="utf-8")
        cf = load_company(draft_path)
    except Exception as exc:
        # A draft the loader will not accept is the provenance guard firing. It
        # is a refusal, not a crash, and it has to be counted as one.
        out["stage"] = "load"
        out["error"] = "{t}: {e}".format(t=type(exc).__name__, e=str(exc)[:120])
        return out

    try:
        a = assess(
            cf.signals,
            company=cf.company,
            fiscal_year=cf.fiscal_year,
            capture=cf.capture,
            slug=stem,
        )
    except Exception as exc:
        out["stage"] = "assess"
        out["error"] = "{t}: {e}".format(t=type(exc).__name__, e=str(exc)[:120])
        return out

    out["verdict"] = a.verdict
    out["reason"] = a.reason[:200]
    out["revenue"] = a.revenue
    out["vetoed"] = bool(getattr(a, "vetoes", ()))
    if a.lead is not None:
        out["lead"] = a.lead.hypothesis_id
        out["lead_title"] = a.lead.title
        out["magnitude"] = a.lead.magnitude
        out["share"] = a.lead.magnitude / a.revenue if a.revenue else None
        out["confidence"] = getattr(a.lead, "confidence", "")
    out["supporting"] = [f.hypothesis_id for f in a.supporting]
    out["discarded"] = [d.finding.hypothesis_id for d in a.discarded]
    out["contexts"] = [c.context_id for c in getattr(a, "contexts", ())]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("list_file")
    ap.add_argument("--pdf-dir", default="../corpus/pdfs")
    ap.add_argument("--draft-dir", default="../corpus/drafts")
    ap.add_argument("--manifest", default="../corpus/manifest.csv")
    ap.add_argument("--out", default="../corpus/screen.jsonl")
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    names: dict[str, str] = {}
    mf = Path(args.manifest)
    if mf.exists():
        with mf.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                names[row["slug"]] = row.get("company", "")

    draft_dir = Path(args.draft_dir)
    draft_dir.mkdir(parents=True, exist_ok=True)

    stems = [
        (ln[:-4] if ln.strip().endswith(".pdf") else ln.strip())
        for ln in Path(args.list_file).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    stems = [s.strip() for s in stems if s.strip()]
    sizes = {}
    for s in stems:
        p = Path(args.pdf_dir) / (s + ".pdf")
        sizes[s] = p.stat().st_size if p.exists() else 0
    stems.sort(key=lambda s: -sizes[s])
    tasks = [(s, args.pdf_dir, str(draft_dir), names.get(s, "")) for s in stems]

    workers = args.workers or (os.cpu_count() or 1)
    t0 = time.monotonic()
    if workers == 1:
        rows = [screen_one(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(screen_one, tasks, chunksize=1))
    rows.sort(key=lambda r: r["slug"])
    elapsed = time.monotonic() - t0

    with Path(args.out).open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")

    n = len(rows)
    verdicts = collections.Counter(r.get("verdict", "*" + r.get("stage", "error")) for r in rows)
    print("{n} reports screened in {s:.0f}s".format(n=n, s=elapsed))
    print()
    for v, c in verdicts.most_common():
        print("  {v:24}{c:6}  {p:5.1f}%".format(v=v, c=c, p=100 * c / n))

    act = [r for r in rows if r.get("verdict") == "actionable"]
    if act:
        print()
        print("actionable by lead hypothesis")
        for k, c in collections.Counter(r.get("lead", "?") for r in act).most_common():
            print("  {k:8}{c:6}".format(k=k, c=c))
        print()
        print("actionable by fiscal year of the report it rests on")
        for k, c in collections.Counter(r.get("fiscal_year") or "?" for r in act).most_common(8):
            print("  {k:8}{c:6}".format(k=k, c=c))
        print()
        print("largest ten by share of revenue")
        ranked = sorted(
            (r for r in act if r.get("share")), key=lambda r: -r["share"]
        )[:10]
        for r in ranked:
            print(
                "  {c:34}{s:7.2f}%  {l}  {fy}".format(
                    c=(r["company"] or r["slug"])[:33],
                    s=r["share"] * 100,
                    l=r.get("lead", ""),
                    fy=r.get("fiscal_year") or "?",
                )
            )

    print()
    print("written to {p}, drafts in {d}".format(p=args.out, d=draft_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
