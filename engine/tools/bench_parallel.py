"""How fast can this machine read the corpus, and at how many workers.

    python -I tools/bench_parallel.py ../corpus/sample-80.txt --pdf-dir ../corpus/pdfs

Extraction is independent per report, so it parallelises almost perfectly until
memory or disk binds. The question this answers is not which CPU is faster in a
spec sheet, it is how long a full corpus pass actually takes here, which is the
number that decides where the work should live.

Reports are handed out largest first so one 600MB file at the end cannot leave
five workers idle while the sixth finishes.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _read_one(path_str: str) -> tuple[str, int, bool]:
    from grounds.extract import extract

    path = Path(path_str)
    try:
        d = extract(path)
    except Exception:
        return (path.stem, 0, False)
    return (path.stem, len(d.found), True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("list_file")
    ap.add_argument("--pdf-dir", default="../corpus/pdfs")
    ap.add_argument("--workers", default="", help="comma separated, e.g. 1,4,8,12")
    args = ap.parse_args(argv)

    names = [
        ln.strip() for ln in Path(args.list_file).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    pdf_dir = Path(args.pdf_dir)
    paths = []
    for name in names:
        stem = name[:-4] if name.endswith(".pdf") else name
        p = pdf_dir / (stem + ".pdf")
        if p.exists():
            paths.append(p)
    # Largest first, so the long tail starts early.
    paths.sort(key=lambda p: -p.stat().st_size)
    strs = [str(p) for p in paths]

    cpus = os.cpu_count() or 1
    if args.workers:
        counts = [int(x) for x in args.workers.split(",")]
    else:
        counts = sorted({1, max(2, cpus // 4), max(2, cpus // 2), cpus})

    total_mb = sum(p.stat().st_size for p in paths) / 1048576
    print("reports {n}   {mb:.0f} MB   cpu_count {c}".format(n=len(strs), mb=total_mb, c=cpus))
    print()
    print("{w:>8}{s:>10}{r:>12}{t:>14}".format(w="workers", s="seconds", r="reports/s", t="MB/s"))

    best = (None, 1e9)
    for w in counts:
        t0 = time.monotonic()
        if w == 1:
            ok = sum(1 for s in strs if _read_one(s)[2])
        else:
            with ProcessPoolExecutor(max_workers=w) as ex:
                ok = sum(1 for r in ex.map(_read_one, strs, chunksize=1) if r[2])
        el = time.monotonic() - t0
        print(
            "{w:>8}{s:>10.1f}{r:>12.2f}{t:>14.1f}".format(
                w=w, s=el, r=len(strs) / el, t=total_mb / el
            )
        )
        if el < best[1]:
            best = (w, el)
        assert ok, "nothing read at {w} workers".format(w=w)

    per_report = best[1] / len(strs)
    print()
    print(
        "best {w} workers, {s:.2f}s per report, so 3825 reports in about {m:.0f} min".format(
            w=best[0], s=per_report, m=per_report * 3825 / 60
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
