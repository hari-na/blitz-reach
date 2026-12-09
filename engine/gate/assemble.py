"""Turn the gathered stock into cases, and into sheets for a person to label.

    python -I gate/assemble.py --dir ../corpus/gate

Set A is constructed. Every case is a real statement page beside a reading of
its revenue row. Half the readings are the true one. The other half are wrong in
one of four ways, each a way this project's own reader has actually failed:

    prior_year   the comparative column was read instead of the current one
    unit         the right digits were filed under the wrong scale
    wrong_row    a neighbouring row of the same statement was read
    near_miss    two adjacent digits are transposed

The wrong numbers for the first three are printed on the same page. Only the
pairing is constructed, so the label is known without anyone's judgment in it.
What this set cannot tell us is how often such errors occur, and it says so:
half the cases are wrong by design.

Reports are split into a small development slice and a test slice before
anything is asked. Wording may be looked at against development. Test is read
once.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

OTHER_UNIT = {"lakh": "crore", "crore": "lakh", "million": "crore", "thousand": "lakh"}
KINDS = ("prior_year", "unit", "wrong_row", "near_miss")


def reading_state(value: str, unit: str, page: int, rows: list[str]) -> str:
    return (
        "AUTOMATED READING\n"
        "Field: Revenue from operations, current financial year\n"
        f"Value: {value}\n"
        f"Unit: Rs {unit}\n"
        f"Read from: page {page}\n"
        "\n"
        f"SOURCE PAGE {page}, one printed row per line\n" + "\n".join(rows)
    )


def disclosure_state(page: int, passage: str) -> str:
    return f"AUDITOR'S REPORT, STATUTORY DUES, as printed on page {page}\n{passage}"


def transpose(printed: str, rng: random.Random) -> str | None:
    """Swap two adjacent, different digits of the whole-number part. Never the first."""
    whole_end = printed.find(".") if "." in printed else len(printed)
    pos = [i for i, c in enumerate(printed[:whole_end]) if c.isdigit()]
    pairs = [(pos[k], pos[k + 1]) for k in range(1, len(pos) - 1) if printed[pos[k]] != printed[pos[k + 1]]]
    if not pairs:
        return None
    i, j = rng.choice(pairs)
    chars = list(printed)
    chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261210)
    ap.add_argument("--dev-share", type=float, default=0.15)
    ap.add_argument("--natural", type=int, default=52)
    ap.add_argument("--disclosures", type=int, default=110)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    def load(name: str) -> list[dict]:
        p = a.dir / name
        return [json.loads(x) for x in p.open(encoding="utf-8")] if p.exists() else []

    # ---- set A ---------------------------------------------------------
    stock = sorted(load("raw-revenue.jsonl"), key=lambda r: r["slug"])
    rng.shuffle(stock)
    n_dev = round(len(stock) * a.dev_share)
    cases, tally = [], {k: 0 for k in ("true", *KINDS)}
    for n, r in enumerate(stock):
        split = "dev" if n < n_dev else "test"
        base = {"set": "A", "split": split, "slug": r["slug"], "page": r["page"], "family": "reading"}
        cases.append({**base, "id": f"A-{r['slug']}-true", "kind": "true", "change": False, "fault": "neither",
                      "state": reading_state(r["current"], r["unit"], r["page"], r["rows"])})
        tally["true"] += 1

        # Rotate through the kinds so each is equally represented, falling
        # through to the next when a report cannot supply one.
        for step in range(len(KINDS)):
            kind = KINDS[(n + step) % len(KINDS)]
            value, unit = r["current"], r["unit"]
            if kind == "prior_year":
                value = r["prior"]
            elif kind == "unit":
                unit = OTHER_UNIT[r["unit"]]
            elif kind == "wrong_row":
                if not r["neighbours"]:
                    continue
                name = rng.choice(sorted(r["neighbours"]))
                value = r["neighbours"][name]
            else:
                swapped = transpose(r["current"], rng)
                if swapped is None:
                    continue
                value = swapped
            cases.append({**base, "id": f"A-{r['slug']}-{kind}", "kind": kind, "change": True, "fault": "our_reading",
                          "state": reading_state(value, unit, r["page"], r["rows"])})
            tally[kind] += 1
            break
    with (a.dir / "cases-A.jsonl").open("w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # ---- set B: the engine's own readings, for a person to label -------
    nat = sorted(load("raw-natural.jsonl"), key=lambda r: r["slug"])
    rng.shuffle(nat)
    strata = {
        "value_not_on_page": [r for r in nat if not r["printed_on_page"]],
        "scale_differs": [r for r in nat if r["printed_on_page"] and r["page_unit"] not in (None, r["unit"])],
        "prose_page": [r for r in nat if r["printed_on_page"] and not r["statement_page"] and r["page_unit"] in (None, r["unit"])],
        "statement_page": [r for r in nat if r["printed_on_page"] and r["statement_page"] and r["page_unit"] == r["unit"]],
    }
    per = a.natural // len(strata)
    sheet = []
    for name, pool in strata.items():
        for r in pool[:per]:
            sheet.append({"id": f"B-{r['slug']}", "set": "B", "split": "test", "slug": r["slug"], "page": r["page"],
                          "family": "reading", "stratum": name, "focus": r["focus"], "value": r["value"], "unit": r["unit"],
                          "state": reading_state(r["value"], r["unit"], r["page"], r["rows"])})
    with (a.dir / "sheet-B.jsonl").open("w", encoding="utf-8") as f:
        for c in sheet:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # ---- disclosure passages, for a person to label --------------------
    dis = sorted(load("raw-disclosure.jsonl"), key=lambda r: r["slug"])
    rng.shuffle(dis)
    dsheet = [{"id": f"D-{r['slug']}", "set": "D", "split": "test", "slug": r["slug"], "page": r["page"],
               "family": "disclosure", "state": disclosure_state(r["page"], r["passage"])} for r in dis[: a.disclosures]]
    with (a.dir / "sheet-D.jsonl").open("w", encoding="utf-8") as f:
        for c in dsheet:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    print(json.dumps({
        "A_reports": len(stock), "A_cases": len(cases), "A_dev_reports": n_dev, "A_kinds": tally,
        "B_strata_available": {k: len(v) for k, v in strata.items()}, "B_sheet": len(sheet),
        "D_available": len(dis), "D_sheet": len(dsheet),
    }, indent=1))


if __name__ == "__main__":
    main()
