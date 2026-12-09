"""Draw the calibration page from the score files. No numbers are typed in by hand
except the stratum sizes of the natural sample, which come from raw-natural.jsonl."""
import json, sys, html
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate.calibrate import apply

ROOT = Path(__file__).resolve().parents[2]
G = ROOT / "corpus" / "gate"
jl = lambda p: [json.loads(x) for x in (G / p).open(encoding="utf-8")]

A = json.load((G / "score-A-kev4b-test-audited.json").open())
D = json.load((G / "score-D-kev4b.json").open())
served, fixed = A["review_would_change_outcome"], A["review_would_change_outcome_corrected"]
dq = D["disclosure_is_substantive"]
rc = json.load((G / "recal-kev4b.json").open())

# ---------- figure 1: reliability ----------
X0, Y0, S = 58, 24, 380
px = lambda v: X0 + v * S
py = lambda v: Y0 + (1 - v) * S

def series(rel, cls, name):
    pts = [(px(b["said"]), py(b["was"]), b) for b in rel if b["n"]]
    out = [f'<polyline class="ln {cls}" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)}"/>']
    for x, y, b in pts:
        tip = f'{name}|said {b["said"]:.2f}|actually {b["was"]:.2f}|{b["n"]} cases'
        out.append(f'<circle class="pt {cls}" cx="{x:.1f}" cy="{y:.1f}" r="5" data-tip="{tip}" tabindex="0"/>')
    return "\n".join(out)

ticks = [0, 0.25, 0.5, 0.75, 1]
grid = "".join(
    f'<line class="grid" x1="{px(t):.1f}" y1="{Y0}" x2="{px(t):.1f}" y2="{Y0+S}"/>'
    f'<line class="grid" x1="{X0}" y1="{py(t):.1f}" x2="{X0+S}" y2="{py(t):.1f}"/>'
    f'<text class="tick" x="{px(t):.1f}" y="{Y0+S+18}" text-anchor="middle">{t:g}</text>'
    f'<text class="tick" x="{X0-9}" y="{py(t)+4:.1f}" text-anchor="end">{t:g}</text>' for t in ticks)
fig1 = f'''<svg viewBox="0 0 470 452" role="img" aria-label="Reliability diagram. As served, the curve sits far above the diagonal. After correction it follows the diagonal.">
{grid}
<line class="diag" x1="{px(0)}" y1="{py(0)}" x2="{px(1)}" y2="{py(1)}"/>
<text class="note" x="{px(0.64):.0f}" y="{py(0.50):.0f}" transform="rotate(-45 {px(0.64):.0f} {py(0.50):.0f})" text-anchor="middle">said = actually</text>
{series(served["reliability"], "s2", "As served")}
{series(fixed["reliability"], "s1", "After correction")}
<text class="lab" x="{px(0.30):.0f}" y="{py(0.955):.0f}" text-anchor="end">as served</text>
<text class="lab" x="{px(0.83):.0f}" y="{py(0.70):.0f}" text-anchor="start">after correction</text>
<text class="axis" x="{X0+S/2}" y="{Y0+S+40}" text-anchor="middle">What the model said: probability the reading is wrong</text>
<text class="axis" transform="rotate(-90 14 {Y0+S/2})" x="14" y="{Y0+S/2}" text-anchor="middle">How often it actually was wrong</text>
</svg>'''
rel_rows = "".join(
    f'<tr><td>{a["lo"]:.1f} to {a["hi"]:.1f}</td><td>{a["n"]}</td><td>{a["said"]:.2f}</td><td>{a["was"]:.2f}</td>'
    f'<td>{b["n"]}</td><td>{b["said"]:.2f}</td><td>{b["was"]:.2f}</td></tr>' if a["n"] or b["n"] else ""
    for a, b in zip(served["reliability"], fixed["reliability"]))

# ---------- figure 2: disclosure strip ----------
lab = {r["id"]: r for r in jl("labels-D.jsonl")}
ans = {r["id"]: r for r in jl("answers-D-kev4b.jsonl")}
slug = {r["id"]: r["slug"] for r in jl("sheet-D.jsonl")}
groups = [("listed", "Lists the disputes"), ("asserted", "Says disputes exist, list not in the passage"), ("nil", "Says there are none")]
W, L, R, BIN, DOT = 640, 22, 18, 0.0125, 3.2
sx = lambda v: L + v * (W - L - R)
y, strip, counts = 30, [], {}
for key, title in groups:
    ps = sorted((ans[i]["answers"]["disclosure_is_substantive"]["noul"], slug[i]) for i, l in lab.items() if l.get("detail") == key)
    counts[key] = ps
    stacks = {}
    for p, s in ps:
        stacks.setdefault(int(p / BIN), []).append((p, s))
    tall = max(len(v) for v in stacks.values())
    base = y + 18 + tall * (2 * DOT + 1.4)
    strip.append(f'<text class="rowlab" x="{L}" y="{y+4}">{title}</text><text class="tick" x="{W-R}" y="{y+4}" text-anchor="end">{len(ps)} passages</text>')
    strip.append(f'<line class="base" x1="{L}" y1="{base+DOT+3:.1f}" x2="{W-R}" y2="{base+DOT+3:.1f}"/>')
    for b, items in stacks.items():
        for k, (p, s) in enumerate(items):
            strip.append(f'<circle class="pt s1" cx="{sx((b+0.5)*BIN):.1f}" cy="{base-k*(2*DOT+1.4):.1f}" r="{DOT}" data-tip="{html.escape(s)}|said {p:.2f}|{title.lower()}" tabindex="0"/>')
    y = base + 34
H = y + 14
fig2 = f'''<svg viewBox="0 0 {W} {H:.0f}" role="img" aria-label="Dot plot of the model's probability for each passage, in three rows by what the passage contains.">
<line class="diag" x1="{sx(0.5):.1f}" y1="14" x2="{sx(0.5):.1f}" y2="{y-30:.0f}"/>
{"".join(strip)}
{"".join(f'<text class="tick" x="{sx(t):.1f}" y="{y-12:.0f}" text-anchor="middle">{t:g}</text>' for t in ticks)}
<text class="axis" x="{W/2}" y="{H-2:.0f}" text-anchor="middle">What the model said: probability the passage discloses a disputed due</text>
</svg>'''
rng = lambda k: f'{min(p for p, _ in counts[k]):.2f} to {max(p for p, _ in counts[k]):.2f}'
missed = sum(p < 0.5 for p, _ in counts["asserted"])

# ---------- natural sample ----------
nat = jl("raw-natural.jsonl")
pop = {"statement_page": sum(1 for r in nat if r["printed_on_page"] and r["statement_page"] and r["page_unit"] == r["unit"]),
       "prose_page": sum(1 for r in nat if r["printed_on_page"] and not r["statement_page"] and r["page_unit"] in (None, r["unit"])),
       "value_not_on_page": sum(1 for r in nat if not r["printed_on_page"]),
       "scale_differs": sum(1 for r in nat if r["printed_on_page"] and r["page_unit"] not in (None, r["unit"]))}
names = {"statement_page": "Read from a financial statement", "prose_page": "Read from a sentence, same unit as the page",
         "value_not_on_page": "Read from a sentence, figure attached to a currency sign", "scale_differs": "Sentence in crore, table on the same page in lakh"}
bl = {r["id"]: r for r in jl("labels-B.jsonl")}
ba = {r["id"]: r for r in jl("answers-B-kev4b.jsonl")}
agg = {k: dict(n=0, wrong=0, caught=0, false=0) for k in pop}
for r in jl("sheet-B.jsonl"):
    l = bl[r["id"]]
    if l.get("exclude"):
        continue
    q = apply(ba[r["id"]]["answers"]["review_would_change_outcome"]["noul"], rc["a"], rc["b"])
    a = agg[r["stratum"]]
    a["n"] += 1; a["wrong"] += l["change"]; a["caught"] += l["change"] and q >= 0.5; a["false"] += (not l["change"]) and q >= 0.5
tot = sum(pop.values())
nat_rows = "".join(f'<tr><td>{names[k]}</td><td>{pop[k]}</td><td>{a["n"]}</td><td>{a["wrong"]}</td><td>{a["caught"]}</td><td>{a["false"]}</td></tr>' for k, a in agg.items())
T = {k: sum(a[k] for a in agg.values()) for k in ("n", "wrong", "caught", "false")}
w_false = sum(pop[k] / tot * a["false"] / a["n"] for k, a in agg.items())

bk_s, bk_f = served["by_kind"], fixed["by_kind"]
kinds = [("true", "Left as the engine read it"), ("wrong_row", "Swapped for a different row"), ("near_miss", "Swapped for a neighboring figure"),
         ("prior_year", "Swapped for last year's figure"), ("unit", "Unit changed, lakh for crore")]
kind_rows = "".join(f'<tr><td>{t}</td><td>{bk_f[k]["n"]}</td><td>{bk_s[k]["share_over_half"]*100:.0f}%</td><td>{bk_f[k]["share_over_half"]*100:.0f}%</td></tr>' for k, t in kinds)
fl = A["fault_lies_with"]["confusion_truth_then_answer"]["our_reading"]
ci = lambda d, k: f'{d["ci"][k][0]:.2f} to {d["ci"][k][1]:.2f}'

# ---------- the 9B, same cases ----------
A9 = json.load((G / "score-A-kev9b-test-audited.json").open())
D9 = json.load((G / "score-D-kev9b.json").open())["disclosure_is_substantive"]
s9, f9 = A9["review_would_change_outcome"], A9["review_would_change_outcome_corrected"]
pct = lambda v: f"{v*100:.0f}%"
def med_latency(tag):
    l = sorted(r["latency_ms"] for r in jl(f"answers-A-{tag}.jsonl") if r.get("latency_ms"))
    return f"{l[len(l)//2]/1000:.2f} s"
cmp_rows = "".join(f"<tr><td>{t}</td><td>{a}</td><td>{b}</td></tr>" for t, a, b in [
    ("Reading: ranking (AUROC)", f'{served["auroc"]:.2f}', f'{s9["auroc"]:.2f}'),
    ("Reading: calibration error, as served", f'{served["ece"]:.2f}', f'{s9["ece"]:.2f}'),
    ("Reading: calibration error, corrected", f'{fixed["ece"]:.2f}', f'{f9["ece"]:.2f}'),
    ("Reading: right at 0.5, corrected", pct(fixed["accuracy"]), pct(f9["accuracy"])),
    ("Unit swaps flagged, corrected", pct(bk_f["unit"]["share_over_half"]), pct(f9["by_kind"]["unit"]["share_over_half"])),
    ("Last year's figure flagged, corrected", pct(bk_f["prior_year"]["share_over_half"]), pct(f9["by_kind"]["prior_year"]["share_over_half"])),
    ("Audit passages: ranking (AUROC)", f'{dq["auroc"]:.3f}', f'{D9["auroc"]:.3f}'),
    ("Audit passages: calibration error, as served", f'{dq["ece"]:.2f}', f'{D9["ece"]:.2f}'),
    ("Median answer time, four requests at once", med_latency("kev4b"), med_latency("kev9b"))])
# paired gap in ranking, resampling whole reports
import random
from gate.score import load_joined, auroc
def q1(tag):
    return {r["id"]: (r["slug"], r["answers"]["review_would_change_outcome"]["noul"], int(r["change"]))
            for r in load_joined(G / "cases-A.jsonl", G / f"answers-A-{tag}.jsonl", G / "labels-A-audited.jsonl", "test")}
m4, m9 = q1("kev4b"), q1("kev9b")
by = {}
for i in sorted(m4):
    by.setdefault(m4[i][0], []).append(i)
slugs, rng9, gaps = sorted(by), random.Random(5), []
for _ in range(2000):
    s = [i for sl in (rng9.choice(slugs) for _ in slugs) for i in by[sl]]
    yy = [m4[i][2] for i in s]
    gaps.append(auroc([m4[i][1] for i in s], yy) - auroc([m9[i][1] for i in s], yy))
gaps.sort()

# ---------- ContractNLI ----------
import numpy as np
from gate import nli
NL = ROOT / "corpus" / "contract-nli"
N = json.load((NL / "score-kev4b-test.json").open()); ns, nf = N["as_served"], N["corrected"]
nrc = json.load((NL / "recal-kev4b.json").open())
_, nlabels = nli.load("dev")
parts = {}
for sp in ("dev", "test"):
    d_, k_, P_, y_, c_ = nli.table(NL / "answers-kev4b.jsonl", sp); m_ = c_ <= nli.MAIN_MAX_CHARS
    parts[sp] = (d_[m_], k_[m_], P_[m_], y_[m_])
dd_, dk_, dP_, dy_ = parts["dev"]; td_, tk_, tP_, ty_ = parts["test"]
dev1 = nli.dial(nli.correct(dP_, nrc), dy_, nrc["thresholds"]["0.01"])
dial_rows = "".join(f'<tr><td>{float(b):.0%}</td><td>{d["automated"]*100:.0f}%</td><td>{d["error_among_automated"]*100:.1f}%</td></tr>' for b, d in N["dial"].items())
def per(k_, P_, y_, s):
    q = k_ == s; hi = q & (P_.max(1) >= 0.9); right = P_.argmax(1) == y_
    return float(right[q].mean()), int(hi.sum()), int((hi & ~right).sum())
stm = {s: (per(dk_, dP_, dy_, s), per(tk_, tP_, ty_, s)) for s in sorted(set(tk_))}
picked = sorted(stm, key=lambda s: (-stm[s][1][2], -stm[s][1][1]))
picked = picked[:3] + [s for s in sorted(stm, key=lambda s: -stm[s][1][1]) if s not in picked[:3]][:3]
stmt_rows = "".join(f'<tr><td>{nlabels[s]["hypothesis"]}</td><td>{stm[s][0][0]*100:.0f}%</td><td>{stm[s][1][0]*100:.0f}%</td><td>{stm[s][1][1]}</td><td>{stm[s][1][2]}</td></tr>' for s in picked)
safe = [s for s in stm if stm[s][0][1] >= 15 and stm[s][0][2] == 0]
t_hi = tP_.max(1) >= 0.9; t_right = tP_.argmax(1) == ty_
lat = sorted(json.loads(l)["latency_ms"] for l in (NL / "answers-kev4b.jsonl").open() if '"latency_ms"' in l)

# ---------- the dial rules on the fresh contracts ----------
J = json.load((NL / "judge-kev4b-train.json").open()); JR = J["rules"]
OLD = json.load((NL / "score-kev4b-train.json").open())["dial"]
def jrow(label, promise, automated, delivered, over=None):
    if automated is None:
        return f"<tr><td>{label}</td><td>{promise:.0%}</td><td>nothing</td><td></td><td>promises nothing</td><td></td></tr>"
    return (f"<tr><td>{label}</td><td>{promise:.0%}</td><td>{automated*100:.0f}%</td><td>{delivered*100:.1f}%</td>"
            f"<td>{'yes' if delivered <= promise else 'no'}</td><td>{'' if over is None else over}</td></tr>")
j_rows = "".join(jrow("No error bar, set on 59 contracts", float(b), d["automated"], d["error_among_automated"]) for b, d in OLD.items())
for kind, label in (("global", "One threshold for all, with error bar, 179 contracts"), ("per-question", "One threshold per question, with error bar, 179 contracts")):
    for b in ("0.02", "0.05", "0.1"):
        r = JR[f"{kind}-large-{b}"]
        j_rows += jrow(label, float(b), r["automated"] if r["n"] else None, r["error"], len(r["statements_over_promise"]) if r["n"] else None)
rq = JR["Q"]; j_rows += jrow("My guess after the last test, as written", rq["promise"], rq["automated"], rq["error"], len(rq["statements_over_promise"]))
barred = [r for n_, r in JR.items() if n_ != "Q" and r["n"]]

page = (Path(__file__).with_name("calibration.template.html")).read_text(encoding="utf-8")
fill = dict(FIG1=fig1, FIG2=fig2, REL_ROWS=rel_rows, KIND_ROWS=kind_rows, NAT_ROWS=nat_rows,
            N=served["n"], REPORTS=A["reports"], AUROC=f'{served["auroc"]:.2f}', AUROC_CI=ci(served, "auroc"),
            ECE_S=f'{served["ece"]:.2f}', ECE_F=f'{fixed["ece"]:.2f}', ECE_F_CI=ci(fixed, "ece"),
            ACC_S=f'{served["accuracy"]*100:.0f}%', ACC_F=f'{fixed["accuracy"]*100:.0f}%',
            RC_A=f'{rc["a"]:.2f}', RC_B=f'{rc["b"]:.2f}', FL_MISS=fl["neither"], FL_ALL=fl["neither"] + fl["our_reading"],
            D_N=dq["n"], D_AUROC=f'{dq["auroc"]:.3f}', D_ECE=f'{dq["ece"]:.2f}', D_ACC=f'{dq["accuracy"]*100:.0f}%',
            D_LISTED=len(counts["listed"]), D_NIL=len(counts["nil"]), D_ASSERTED=len(counts["asserted"]), D_MISSED=missed,
            D_CLEAN=len(counts["listed"]) + len(counts["nil"]), R_LISTED=rng("listed"), R_NIL=rng("nil"),
            B_N=T["n"], B_WRONG=T["wrong"], B_CAUGHT=T["caught"], B_FALSE=T["false"], B_RIGHT=T["n"] - T["wrong"],
            B_WFALSE=f'{w_false*100:.0f}%', POP=tot,
            CMP_ROWS=cmp_rows, GAP=f'{served["auroc"]-s9["auroc"]:.2f}', GAP_LO=f"{gaps[50]:.2f}", GAP_HI=f"{gaps[1949]:.2f}",
            U9_S=pct(s9["by_kind"]["unit"]["share_over_half"]),
            N_DOCS=N["contracts"], N_DEC=ns["n"], N_ACC=pct(ns["accuracy"]), N_MAJ=pct(N["majority_baseline"]),
            N_ECE=f'{ns["ece"]:.2f}', N_ECE_CI=f'{ns["ci"]["ece"][0]:.2f} to {ns["ci"]["ece"][1]:.2f}', N_ECE_F=f'{nf["ece"]:.2f}',
            N_LAT=f"{lat[len(lat)//2]/1000:.1f} s", N_REC_S=pct(ns["by_class"]["Contradiction"]["recall"]), N_REC_F=pct(nf["by_class"]["Contradiction"]["recall"]),
            N_SW_S=f'{ns["sure_and_wrong"]*100:.1f}%', N_SW_F=f'{nf["sure_and_wrong"]*100:.1f}%',
            N_DEV_DOCS=nrc["fitted_on"]["contracts"], DIAL_ROWS=dial_rows, N_DEV_ERR=round(dev1["error_among_automated"] * dev1["n_automated"]), N_DEV_AUTO=dev1["n_automated"],
            N_HI_ERR=int((t_hi & ~t_right).sum()), N_16=stm["nda-16"][1][2], STMT_ROWS=stmt_rows,
            N_SAFE=len(safe), N_SAFE_HI=sum(stm[s][1][1] for s in safe), N_SAFE_ERR=sum(stm[s][1][2] for s in safe),
            J_DOCS=J["contracts"], J_DEC=f'{J["decisions"]:,}', J_ROWS=j_rows, J_KEPT=f'{sum(r["kept"] for r in barred)} of {len(barred)}',
            J_OLD_BROKEN=sum(d["error_among_automated"] > float(b) for b, d in OLD.items()),
            J_OVER=max(len(JR[f"global-large-{b}"]["statements_over_promise"]) for b in ("0.05", "0.1")))
for k, v in fill.items():
    page = page.replace("{{" + k + "}}", str(v))
assert "{{" not in page, page[page.index("{{"):][:60]
(ROOT / "site" / "calibration.html").write_text(page, encoding="utf-8")
print(json.dumps({k: v for k, v in fill.items() if not k.startswith(("FIG", "REL", "KIND", "NAT", "CMP", "DIAL", "STMT", "J_ROWS"))}))
