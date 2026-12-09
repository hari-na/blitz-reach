"""ContractNLI through the gate: real NDAs, expert labels, 17 fixed statements per contract.

  ask    one request per contract, all 17 statements as choice questions
  fit    a correction on the development split (scale on log-probabilities, plus class offsets)
  score  accuracy, calibration, and what a threshold chosen on development delivers on test

Data: Koreeda and Manning, ContractNLI (Findings of EMNLP 2021), CC BY 4.0.
"""
import argparse, json, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "corpus" / "contract-nli" / "raw"
OUT = ROOT / "corpus" / "contract-nli"

# Frozen wording. The statement itself is the dataset's own hypothesis, unchanged.
OPTIONS = {"entailed": "Entailment", "contradicted": "Contradiction", "not_mentioned": "NotMentioned"}
ORDER = ["Entailment", "Contradiction", "NotMentioned"]
def question(hypothesis: str) -> dict:
    return {"type": "choice",
            "instructions": ("The document is a non-disclosure agreement. Decide how the agreement stands toward this "
                             f"statement: \"{hypothesis}\" Answer entailed if the terms of the agreement make the statement "
                             "true. Answer contradicted if the terms of the agreement make the statement false. Answer "
                             "not_mentioned if the agreement does not address the matter either way."),
            "criteria": {"entailed": "The agreement's terms make the statement true.",
                         "contradicted": "The agreement's terms make the statement false.",
                         "not_mentioned": "The agreement does not address the matter."}}

# Admission rule, fixed before any read: the main result is contracts that fit Kev's validated
# context of 8,192 tokens, taken here as 30,000 characters. Longer contracts are asked and reported apart.
MAIN_MAX_CHARS = 30000

def load(split):
    d = json.load((RAW / f"{split}.json").open(encoding="utf-8"))
    return d["documents"], d["labels"]

def post(base_url, state, questions, timeout=300):
    body = json.dumps({"state": state, "model": "kev-latest", "questions": questions}).encode("utf-8")
    last = ""
    for attempt in range(4):
        try:
            req = urllib.request.Request(f"{base_url}/v1/systemone", data=body, headers={"content-type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read()), None
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}"
            if e.code < 500:
                break
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(1.5 * (attempt + 1))
    return None, last

def cmd_ask(a):
    docs, labels = load(a.split)
    done = set()
    if a.out.exists():
        done = {json.loads(x)["id"] for x in a.out.open(encoding="utf-8") if '"answers"' in x}
    todo = [d for d in docs if f"{a.split}-{d['id']}" not in done][: a.limit]
    qs = {k: question(v["hypothesis"]) for k, v in labels.items()}
    def one(d):
        got, err = post(a.base_url, d["text"], qs)
        row = {"id": f"{a.split}-{d['id']}", "split": a.split, "chars": len(d["text"]), "document_type": d["document_type"],
               "gold": {k: v["choice"] for k, v in d["annotation_sets"][0]["annotations"].items()}}
        if got:
            row.update(answers={k: v["probabilities"] for k, v in got["answers"].items()}, usage=got.get("usage"), latency_ms=got.get("latency_ms"))
        else:
            row.update(error=err)
        return row
    ok = 0; t0 = time.time()
    with ThreadPoolExecutor(a.threads) as pool, a.out.open("a", encoding="utf-8") as f:
        for row in pool.map(one, todo):
            f.write(json.dumps(row) + "\n"); f.flush(); ok += "answers" in row
    print(json.dumps({"asked": len(todo), "ok": ok, "failed": len(todo) - ok, "seconds": round(time.time() - t0, 1)}))

# ---------- scoring ----------
def table(path, split):
    """One row per decision: document, statement, probabilities in ORDER, gold index, contract length."""
    doc, key, P, y, chars = [], [], [], [], []
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r["split"] != split or "answers" not in r:
            continue
        for k, probs in r["answers"].items():
            p = np.array([probs[o] for o in OPTIONS], float)
            doc.append(r["id"]); key.append(k); P.append(p / p.sum()); y.append(ORDER.index(r["gold"][k])); chars.append(r["chars"])
    return np.array(doc), np.array(key), np.array(P), np.array(y), np.array(chars)

def correct(P, c):
    z = c["a"] * np.log(np.clip(P, 1e-6, 1)) + np.array(c["b"])
    z -= z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)

def fit(P, y, iters=4000, lr=0.05):
    """Minimise log loss over one scale and two class offsets (the third is fixed at zero)."""
    L = np.log(np.clip(P, 1e-6, 1)); a, b = 1.0, np.zeros(3); Y = np.eye(3)[y]
    for _ in range(iters):
        Q = correct(P, {"a": a, "b": b}); G = Q - Y
        a -= lr * float((G * L).sum(1).mean()); gb = G.mean(0); gb[2] = 0; b -= lr * gb
    return {"a": float(a), "b": [float(x) for x in b]}

def ece(conf, right, bins=10):
    e = 0.0
    for i in range(bins):
        m = (conf > i / bins) & (conf <= (i + 1) / bins) if i else (conf <= 1 / bins)
        if m.any():
            e += m.mean() * abs(conf[m].mean() - right[m].mean())
    return float(e)

def macro_f1(pred, y):
    f = []
    for k in range(3):
        tp = ((pred == k) & (y == k)).sum(); fp = ((pred == k) & (y != k)).sum(); fn = ((pred != k) & (y == k)).sum()
        f.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return float(np.mean(f))

def metrics(P, y):
    pred, conf = P.argmax(1), P.max(1); right = pred == y
    return {"n": int(len(y)), "accuracy": float(right.mean()), "macro_f1": macro_f1(pred, y),
            "brier": float(((P - np.eye(3)[y]) ** 2).sum(1).mean()), "ece": ece(conf, right),
            "sure_and_wrong": float(((conf >= 0.9) & ~right).mean())}

def boot(doc, P, y, reps=1000, seed=3):
    ids = np.unique(doc); where = {i: np.flatnonzero(doc == i) for i in ids}; rng = np.random.default_rng(seed); out = {}
    for _ in range(reps):
        ix = np.concatenate([where[i] for i in rng.choice(ids, len(ids))])
        for k, v in metrics(P[ix], y[ix]).items():
            out.setdefault(k, []).append(v)
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in out.items() if k != "n"}

def reliability(P, y, bins=10):
    conf, right = P.max(1), P.argmax(1) == y; rows = []
    for i in range(bins):
        m = (conf > i / bins) & (conf <= (i + 1) / bins)
        if m.any():
            rows.append({"lo": i / bins, "hi": (i + 1) / bins, "n": int(m.sum()), "said": float(conf[m].mean()), "was": float(right[m].mean())})
    return rows

def threshold_for(P, y, budget):
    """Lowest confidence threshold on this sample whose accepted decisions stay within the error budget."""
    conf, right = P.max(1), P.argmax(1) == y
    order = np.argsort(-conf); wrong = np.cumsum(~right[order]); n = np.arange(1, len(order) + 1)
    ok = np.flatnonzero(wrong / n <= budget)
    return float(conf[order][ok[-1]]) if len(ok) else 1.01

def dial(P, y, t):
    conf, right = P.max(1), P.argmax(1) == y; m = conf >= t
    return {"automated": float(m.mean()), "error_among_automated": float((~right[m]).mean()) if m.any() else 0.0, "n_automated": int(m.sum())}

def cmd_fit(a):
    doc, key, P, y, chars = table(a.answers, "dev")
    m = chars <= MAIN_MAX_CHARS
    c = fit(P[m], y[m]); Q = correct(P[m], c)
    c.update(fitted_on={"split": "dev", "decisions": int(m.sum()), "contracts": int(len(np.unique(doc[m])))},
             thresholds={str(b): threshold_for(Q, y[m], b) for b in (0.01, 0.02, 0.05)})
    a.out.write_text(json.dumps(c, indent=1), encoding="utf-8")
    print(json.dumps(c)); print("dev as served", metrics(P[m], y[m])); print("dev corrected", metrics(Q, y[m]))

def cmd_score(a):
    doc, key, P, y, chars = table(a.answers, a.split)
    m = chars <= MAIN_MAX_CHARS
    rep = {"split": a.split, "contracts": int(len(np.unique(doc[m]))), "longer_contracts": int(len(np.unique(doc[~m]))),
           "majority_baseline": float(np.bincount(y[m]).max() / m.sum()),
           "class_share": {ORDER[k]: float((y[m] == k).mean()) for k in range(3)}}
    def block(P_):
        d = metrics(P_, y[m]); d["ci"] = boot(doc[m], P_, y[m]); d["reliability"] = reliability(P_, y[m])
        d["by_class"] = {ORDER[k]: {"n": int((y[m] == k).sum()), "recall": float((P_.argmax(1)[y[m] == k] == k).mean())} for k in range(3)}
        d["by_statement"] = {s: float((P_.argmax(1)[key[m] == s] == y[m][key[m] == s]).mean()) for s in sorted(set(key[m]))}
        return d
    rep["as_served"] = block(P[m])
    if a.recal:
        c = json.load(a.recal.open()); Q = correct(P, c); rep["corrected"] = block(Q[m])
        rep["dial"] = {b: dict(threshold=t, **dial(Q[m], y[m], t)) for b, t in c["thresholds"].items()}
        rep["dial_as_served_same_thresholds"] = {b: dial(P[m], y[m], t) for b, t in c["thresholds"].items()}
        if (~m).any():
            rep["longer"] = metrics(Q[~m], y[~m])
    if a.json:
        a.json.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    show = lambda d: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items() if k in ("n", "accuracy", "macro_f1", "brier", "ece", "sure_and_wrong")}
    print(a.split, "contracts", rep["contracts"], "longer set aside", rep["longer_contracts"], "majority", round(rep["majority_baseline"], 3))
    for name in ("as_served", "corrected"):
        if name in rep:
            d = rep[name]; print(f"\n{name}", show(d)); print("  ci", {k: [round(x, 3) for x in v] for k, v in d["ci"].items()})
            print("  recall", {k: round(v["recall"], 2) for k, v in d["by_class"].items()})
            for r in d["reliability"]:
                print(f'  {r["lo"]:.1f}-{r["hi"]:.1f}  n {r["n"]:4d}  said {r["said"]:.2f}  right {r["was"]:.2f}')
    for b, d in rep.get("dial", {}).items():
        print(f'budget {float(b):.0%}: threshold {d["threshold"]:.3f}  automated {d["automated"]:.1%}  error among automated {d["error_among_automated"]:.2%}  (n {d["n_automated"]})')
    if "longer" in rep:
        print("longer contracts, corrected", show(rep["longer"]))

# ---------- the dial, as rules fixed before the train split is read ----------
import math
BUDGETS = (0.02, 0.05, 0.10)
GRID = [round(0.99 - 0.01 * i, 2) for i in range(60)]          # 0.99 down to 0.40
MIN_ACCEPTED = 15

def upper_bound(errors, n, level=0.95):
    """One-sided Clopper-Pearson upper bound on an error rate: the largest rate still consistent with the sample."""
    if n == 0:
        return 1.0
    def cdf(p):
        return sum(math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(p) + (n - k) * math.log1p(-p)) for k in range(errors + 1))
    lo, hi = errors / n, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if cdf(mid) > 1 - level: lo = mid
        else: hi = mid
    return hi

def scan(conf, right, budget):
    """Walk the threshold down from 0.99. Skip thresholds that accept too few answers for the bound to
    be able to meet the budget even with no errors (that depends on counts only, never on outcomes).
    From the first one that can be tested, keep going while the bound holds and stop at the first break."""
    need = max(MIN_ACCEPTED, math.ceil(math.log(0.05) / math.log(1 - budget)))
    held = None
    for t in GRID:
        m = conf >= t
        if m.sum() < need:
            continue
        if upper_bound(int((~right[m]).sum()), int(m.sum())) > budget:
            break
        held = t
    return held

def sample(path, splits):
    parts = [table(path, sp) for sp in splits]
    doc, key, P, y, chars = (np.concatenate([p[i] for p in parts]) for i in range(5))
    m = chars <= MAIN_MAX_CHARS
    return doc[m], key[m], P[m], y[m]

def cmd_rules(a):
    out = {"probabilities": "as served", "grid": [GRID[0], GRID[-1]], "min_accepted": MIN_ACCEPTED, "bound": "one-sided 95% Clopper-Pearson", "rules": {}}
    # Q: the rule I guessed at after the test read, written down exactly as guessed.
    d, k, P, y = sample(a.answers, ["dev"]); conf, right = P.max(1), P.argmax(1) == y
    q = sorted(s for s in set(k) if ((k == s) & (conf >= 0.9)).sum() >= 15 and not ((k == s) & (conf >= 0.9) & ~right).any())
    out["rules"]["Q"] = {"what": "statements with 15 or more confident dev answers and none wrong, automated at confidence 0.9", "promise": 0.02,
                          "thresholds": {s: 0.9 for s in q}}
    # the same two rules on a small sample and a larger one: one global threshold, or one per statement, each with its error bar
    for name, splits in (("small", ["dev"]), ("large", ["dev", "test"])):
        d, k, P, y = sample(a.answers, splits); conf, right = P.max(1), P.argmax(1) == y
        for b in BUDGETS:
            g = scan(conf, right, b)
            out["rules"][f"global-{name}-{b}"] = {"promise": b, "sample": splits, "contracts": int(len(np.unique(d))), "thresholds": {} if g is None else {s: g for s in sorted(set(k))}}
            per = {s: scan(conf[k == s], right[k == s], b) for s in sorted(set(k))}
            out["rules"][f"per-question-{name}-{b}"] = {"promise": b, "sample": splits, "contracts": int(len(np.unique(d))), "thresholds": {s: t for s, t in per.items() if t is not None}}
    a.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for n, r in out["rules"].items():
        t = r["thresholds"]; print(f'{n:26s} promise {r["promise"]:.0%}  statements {len(t):2d}  thresholds {sorted(set(t.values()))[:6]}')

def cmd_judge(a):
    rules = json.load(a.rules.open())["rules"]
    doc, key, P, y = sample(a.answers, [a.split]); conf, right = P.max(1), P.argmax(1) == y
    ids = np.unique(doc); where = {i: np.flatnonzero(doc == i) for i in ids}; rng = np.random.default_rng(7)
    draws = [np.concatenate([where[i] for i in rng.choice(ids, len(ids))]) for _ in range(1000)]
    rep = {"split": a.split, "contracts": int(len(ids)), "decisions": int(len(y)), "accuracy": float(right.mean()), "ece": ece(conf, right), "rules": {}}
    for name, r in rules.items():
        thr = np.array([r["thresholds"].get(s, 2.0) for s in key]); m = conf >= thr
        n, e = int(m.sum()), int((m & ~right).sum())
        errs = [float((m[ix] & ~right[ix]).sum() / max(1, m[ix].sum())) for ix in draws]
        per = {s: (int((m & (key == s)).sum()), int((m & ~right & (key == s)).sum())) for s in r["thresholds"]}
        rep["rules"][name] = {"promise": r["promise"], "statements": len(r["thresholds"]), "automated": n / len(y), "n": n, "errors": e,
                              "error": e / n if n else None, "error_ci": [float(np.percentile(errs, 2.5)), float(np.percentile(errs, 97.5))] if n else None,
                              "kept": bool(n and e / n <= r["promise"]),
                              "statements_over_promise": sorted(s for s, (ns_, es_) in per.items() if ns_ and es_ / ns_ > r["promise"]), "per_statement": per}
        d = rep["rules"][name]
        print(f'{name:26s} promise {d["promise"]:.0%}  statements {d["statements"]:2d}  automated {d["automated"]:6.1%}  error ' +
              (f'{d["error"]:.2%} [{d["error_ci"][0]:.2%}, {d["error_ci"][1]:.2%}]  {"kept" if d["kept"] else "BROKEN"}  over: {d["statements_over_promise"]}' if n else "nothing automated"))
    if a.json:
        a.json.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print("split", a.split, "contracts", rep["contracts"], "decisions", rep["decisions"], "accuracy", round(rep["accuracy"], 3), "ece", round(rep["ece"], 3))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(required=True)
    p = sub.add_parser("ask"); p.add_argument("--split", required=True); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--base-url", default="http://127.0.0.1:8008"); p.add_argument("--threads", type=int, default=3); p.add_argument("--limit", type=int, default=10**6); p.set_defaults(f=cmd_ask)
    p = sub.add_parser("fit"); p.add_argument("answers", type=Path); p.add_argument("--out", type=Path, required=True); p.set_defaults(f=cmd_fit)
    p = sub.add_parser("score"); p.add_argument("answers", type=Path); p.add_argument("--split", required=True); p.add_argument("--recal", type=Path); p.add_argument("--json", type=Path); p.set_defaults(f=cmd_score)
    p = sub.add_parser("rules"); p.add_argument("answers", type=Path); p.add_argument("--out", type=Path, required=True); p.set_defaults(f=cmd_rules)
    p = sub.add_parser("judge"); p.add_argument("answers", type=Path); p.add_argument("--rules", type=Path, required=True); p.add_argument("--split", required=True); p.add_argument("--json", type=Path); p.set_defaults(f=cmd_judge)
    a = ap.parse_args(); a.f(a)
