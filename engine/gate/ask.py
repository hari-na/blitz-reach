"""Put each case's questions to a System One endpoint and keep what comes back.

    python -I gate/ask.py ../corpus/gate/cases-A.jsonl --out ../corpus/gate/answers-A.jsonl

Speaks the public /v1/systemone contract and nothing else, so the same file
measures a local Kev, a hosted Jev, or whatever comes next. It uses only the
standard library for the same reason. Answers are appended as they arrive and a
rerun skips what is already there, so an interrupted run loses nothing and a
finished one is never silently re-asked.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gate.questions import ASKED, QUESTIONS  # noqa: E402


def ask(base_url: str, case: dict, model: str, timeout: float, key: str | None) -> dict:
    body = json.dumps({
        "state": case["state"], "model": model,
        "questions": {q: QUESTIONS[q] for q in ASKED[case["family"]]},
    }).encode("utf-8")
    headers = {"content-type": "application/json"}
    if key:
        headers["authorization"] = f"Bearer {key}"
    last = ""
    for attempt in range(4):
        try:
            req = urllib.request.Request(f"{base_url}/v1/systemone", data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                got = json.loads(resp.read())
            return {"id": case["id"], "answers": got["answers"], "usage": got.get("usage"),
                    "latency_ms": got.get("latency_ms"), "model": got.get("model")}
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}"
            if e.code < 500:
                break  # a refusal is an answer; asking again will not change it
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(1.5 * (attempt + 1))
    return {"id": case["id"], "error": last}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cases", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:8008")
    ap.add_argument("--model", default="kev-latest")
    ap.add_argument("--split", default=None, help="only ask cases in this split")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--key", default=None)
    a = ap.parse_args()

    cases = [json.loads(x) for x in a.cases.open(encoding="utf-8")]
    if a.split:
        cases = [c for c in cases if c.get("split") == a.split]
    done = set()
    if a.out.exists():
        # A case that errored is asked again; one that was answered is not.
        for line in a.out.open(encoding="utf-8"):
            rec = json.loads(line)
            if "error" not in rec:
                done.add(rec["id"])
    todo = [c for c in cases if c["id"] not in done]
    print(f"{len(cases)} cases, {len(done)} already answered, asking {len(todo)}", flush=True)

    t0, ok, bad = time.time(), 0, 0
    with a.out.open("a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=a.threads) as pool:
        for n, res in enumerate(pool.map(lambda c: ask(a.base_url, c, a.model, a.timeout, a.key), todo), start=1):
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
            f.flush()
            ok += "error" not in res
            bad += "error" in res
            if n % 50 == 0 or n == len(todo):
                print(f"  {n}/{len(todo)}  ok {ok}  failed {bad}  {time.time() - t0:.0f}s", flush=True)
    print(json.dumps({"asked": len(todo), "ok": ok, "failed": bad, "seconds": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
