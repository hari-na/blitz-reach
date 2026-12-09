"""Build the submission page: real decisions for the live dial, real numbers for the text.
Everything on the page that is a number comes from the score files, and the dial's data is
checked here against the judged results before the page is written."""
import json, sys, glob, shutil
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate import nli

ROOT = Path(__file__).resolve().parents[2]
NL, G, OUT = ROOT / "corpus" / "contract-nli", ROOT / "corpus" / "gate", ROOT / "site" / "submission"

PLAIN = {
    "nda-1": "Confidential information must be marked as such",
    "nda-2": "Only technical information is covered",
    "nda-3": "Information given verbally is covered",
    "nda-4": "Information may be used only for the stated purpose",
    "nda-5": "It may be shared with employees",
    "nda-7": "It may be shared with advisors and other third parties",
    "nda-8": "Notice must be given if the law forces disclosure",
    "nda-10": "The agreement itself must be kept secret",
    "nda-11": "Reverse engineering is banned",
    "nda-12": "Similar information may be developed independently",
    "nda-13": "Similar information may be received from others",
    "nda-15": "No rights to the information are granted",
    "nda-16": "Information must be returned or destroyed when the agreement ends",
    "nda-17": "Copies may be made",
    "nda-18": "Poaching staff is banned",
    "nda-19": "Some duties outlast the agreement",
    "nda-20": "Some information may be kept afterward",
}

doc, key, P, y = nli.sample(NL / "answers-kev4b.jsonl", ["train"])
conf, right = P.max(1), P.argmax(1) == y
pct = (np.round(conf * 10000).astype(int)) // 100            # whole percent, floor, without float drift
order = sorted(PLAIN, key=lambda s: right[key == s].mean())  # weakest question first
LO = 33
hist = []
for s in order:
    m = key == s
    n = np.bincount(pct[m] - LO, minlength=101 - LO); w = np.bincount(pct[m & ~right] - LO, minlength=101 - LO)
    hist.append({"id": s, "name": PLAIN[s], "n": n.tolist(), "w": w.tolist(), "acc": float(right[m].mean())})

rules = json.load((NL / "dial-rules.json").open())["rules"]
judged = json.load((NL / "judge-kev4b-train.json").open())["rules"]
frozen = {}
for kind in ("global", "per-question"):
    for b in ("0.02", "0.05", "0.1"):
        name = f"{kind}-large-{b}"; thr = rules[name]["thresholds"]
        t = [round(thr[s] * 100) if s in thr else None for s in order]
        # the page's arithmetic must reproduce the judged numbers exactly
        alone = sum(sum(h["n"][max(0, tq - LO):]) for h, tq in zip(hist, t) if tq is not None)
        wrong = sum(sum(h["w"][max(0, tq - LO):]) for h, tq in zip(hist, t) if tq is not None)
        assert (alone, wrong) == (judged[name]["n"], judged[name]["errors"]), (name, alone, wrong, judged[name]["n"], judged[name]["errors"])
        frozen[f"{kind}-{b}"] = {"t": t, "promise": float(b)}
data = {"lo": LO, "total": int(len(y)), "contracts": int(len(np.unique(doc))), "questions": hist, "frozen": frozen}

# numbers for the text
old_test = json.load((NL / "score-kev4b-test.json").open())["dial"]
old_train = json.load((NL / "score-kev4b-train.json").open())["dial"]
answers = 0
for f in glob.glob(str(G / "answers-*.jsonl")):
    answers += sum(len(json.loads(l)["answers"]) for l in open(f, encoding="utf-8"))
for l in (NL / "answers-kev4b.jsonl").open(encoding="utf-8"):
    answers += len(json.loads(l).get("answers", {}))
A = json.load((G / "score-A-kev4b-test-audited.json").open())
pq2, pq5, g5, g10 = (judged[k] for k in ("per-question-large-0.02", "per-question-large-0.05", "global-large-0.05", "global-large-0.1"))
kept = [r for n_, r in judged.items() if n_ != "Q" and r["n"]]
f1 = lambda v: f"{v*100:.1f}%"; f0 = lambda v: f"{v*100:.0f}%"
fill = {
    "DATA": json.dumps(data, separators=(",", ":")),
    "TOTAL": f'{data["total"]:,}', "CONTRACTS": data["contracts"], "ANSWERS": f"{round(answers, -2):,}",
    "ACC": f0(float(right.mean())),
    "OLD_TEST_1": f1(old_test["0.01"]["error_among_automated"]), "OLD_TRAIN_1": f1(old_train["0.01"]["error_among_automated"]),
    "OLD_TRAIN_2": f1(old_train["0.02"]["error_among_automated"]), "OLD_TRAIN_1_AUTO": f0(old_train["0.01"]["automated"]), "OLD_TRAIN_2_AUTO": f0(old_train["0.02"]["automated"]),
    "PQ2_AUTO": f0(pq2["automated"]), "PQ2_ERR": f1(pq2["error"]), "PQ5_AUTO": f0(pq5["automated"]), "PQ5_ERR": f1(pq5["error"]),
    "G5_AUTO": f0(g5["automated"]), "G5_ERR": f1(g5["error"]), "G10_AUTO": f0(g10["automated"]), "G10_ERR": f1(g10["error"]),
    "KEPT": sum(r["kept"] for r in kept), "KEPT_OF": len(kept),
    "AUROC": f'{A["review_would_change_outcome"]["auroc"]:.2f}',
    "ECE_S": f'{A["review_would_change_outcome"]["ece"]:.2f}', "ECE_F": f'{A["review_would_change_outcome_corrected"]["ece"]:.2f}',
}
page = Path(__file__).with_name("site.template.html").read_text(encoding="utf-8")
for k, v in fill.items():
    page = page.replace("{{" + k + "}}", str(v))
assert "{{" not in page, page[page.index("{{"):][:60]
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "index.html").write_text(page, encoding="utf-8")
shutil.copyfile(ROOT / "site" / "calibration.html", OUT / "results.html")
print(json.dumps({k: v for k, v in fill.items() if k != "DATA"}), "| data bytes", len(fill["DATA"]))
