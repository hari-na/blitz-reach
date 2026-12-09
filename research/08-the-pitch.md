# One Dial

The pitch, written 2026-12-10.

## The problem

Zamp's bottleneck and Zamp's sales friction are the same problem seen from two
sides.

Their own homepage says automating a single process takes 4-6 months of scarce
engineering resources, and that fragile agents need constant engineering support
even after deployment. Their answer is to embed their own experts with the
customer until the agent runs in production.

So what are those experts doing for four months? Some of it is plumbing. The
expensive part is deciding, exception by exception, what the agent may do alone
and what a human must see. That judgment is tacit. It cannot be written down as
rules, because the hard cases are exactly the ones rules do not cover. So it
gets tuned by hand, per customer, by the scarcest people in the company.

Now the customer's side. Four owner calls told me the gap was not a missing
feature. It was trust. A finance lead is asked to accept that 80% of AP
approvals are automated, with no way to know which 80%, what happens to the
other 20%, or what it costs them when the agent is wrong.

Same cause, both times. **The expert is the instrument.** There is no way for
the customer to see the calibration, let alone set it, so trust has to be
transferred person to person. That is why deployment takes months and why
adoption is slow, and it is one problem, not two.

## Why nobody has fixed it

Because until three months ago the only part available was a text-generating
model.

An LLM can make a judgment call. But it emits prose, and prose has three fatal
properties here. The figure inside it can be invented. The confidence inside it
is a word that sounds like a probability instead of being one. And you cannot
threshold on it, measure it, or tune it.

You cannot build an instrument out of that. You can only build something that
needs an expert watching it. Hence experts.

**Deployment is expert-led because no component in the stack could produce a
number anyone could trust.**

## The solution

In September, TypeSafe shipped Jev. Jared Palmer shipped Kev, open weight, a few
weeks later. Neither generates text at all. You hand them a state and a set of
typed questions, and they return typed answers with calibrated probabilities, all
in one pass, under half a second, at close to zero cost.

That is a new part, and it makes a new thing buildable.

A calibrated escalation gate. Deterministic checks own everything checkable:
arithmetic, authority limits, dates, duplicates. The model is asked only the
questions that need judgment, and only as typed values. A threshold the customer
sets decides what reaches a human.

Then the product itself: **one dial.** The customer says "I accept one false
alarm in twenty," or "I accept missing one real problem in a hundred." The
system shows what that costs in review hours and what it leaves exposed in
rupees.

That dial is the instrument. It takes the judgment out of the expert's head and
puts it in the customer's hands as a number they own.

**Where the product should be in a year: the customer sets their own risk
tolerance and sees the cost, instead of trusting Zamp's experts to tune it.**

That answers the question the hiring page actually asks, it attacks the
bottleneck Zamp names itself, and it is what the interviews said the market is
missing.

## How we build it

The order is counterintuitive. The gate is not first.

**Phase 0, the proof.** A labeled set of a few hundred real cases, run through
the pipeline, predicted probability plotted against observed frequency. If the
model says 0.8 and is right four times in five, the dial means something. If it
says 0.8 and is right half the time, the dial is a lie with a decimal point on
it. Kev runs locally on the 3090, so this costs nothing but labeling time, and
if the answer is bad we know inside a day.

**Phase 1, the gate.** Three bands instead of two: act alone, gather more
evidence and ask again, escalate to a named role with one specific decision.
Plus the authority override, where a rule can raise an escalation and the model
can never lower one. Plus the log, where every figure carries its page.

**Phase 2, the dial.** The operating surface.

Already built: the extractor that reads figures off primary statement rows with
page provenance, the deterministic checks with their arithmetic written out, the
evidence model, 3,825 real filings as labeling material, and the GPU that makes
the self-hosted story real.

## What I would be betting on

Three things could sink this.

**The model category is three months old.** What protects us is that the thesis
is about calibrated typed decisions gating escalation, not about Jev
specifically. Swap the model and the argument stands.

**We have no measured calibration on this domain.** The vendor's own numbers are
worthless here and the one independent study is a preprint on generic datasets.
Nobody has measured it on filings where the scale is declared per page and the
note reference sits in the first numeric column. One-day test, and better to
fail it now.

**I am inferring that Zamp's escalation gating is crude today.** I read that off
their published architecture, not their code. If they already calibrate well,
the pitch lands naive. The framing is what protects it: I am not saying their
gate is broken, I am saying the customer should hold the dial. Given their model
is expert-led by design, a customer-facing calibration surface is almost
certainly not something they have.

## The two minutes

- 0:00 to 0:30, what I found. I called finance owners expecting a feature gap
  and found a trust gap.
- 0:30 to 1:00, the reframe. Trust and the deployment bottleneck are one
  problem, and the cause is that no part of the stack produced a trustworthy
  number.
- 1:00 to 1:40, the build. The dial moving, and the reliability diagram behind
  it.
- 1:40 to 2:00, the vision sentence.

Answer the obvious question before it is asked: I used Indian filings because
they are the hardest messy financial documents available legally, and because
demonstrating calibration on synthetic data is self-defeating. You cannot prove
your probabilities are honest against a generator you tuned yourself.
