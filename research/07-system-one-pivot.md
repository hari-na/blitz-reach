# System One models, and the pivot they make possible

Written 2026-12-10, after Hari raised Jev and Kev.

## What Jev and Kev are

Verified against search results and vendor-adjacent sources on 2026-12-10. Both
shipped after the assistant's knowledge cutoff, so none of this was assumed.

**Jev**, TypeSafe AI, early access from 2026-09-15. A "System One" model. It
generates no free-form text at all. It takes an input state plus a set of typed
questions and returns typed answers with calibrated probabilities, evaluating
all questions in one non-autoregressive pass.

- Question types: boolean (yes/no with a probability), choice (a distribution
  over a named set), score (a level on an ordered scale).
- Latency 70-500 ms quoted by the vendor; independent write-ups report a median
  around 216-276 ms.
- $0.042 per million input tokens, output free. Early pricing may be subsidized.
- Endpoint `POST https://api.typesafe.ai/v1/systemone`, model route
  `jev-latest`. Also on OpenRouter as `typesafe/jev-1.13`.
- Trained with Reinforcement Learning for Calibrated Decisions (RLCD), which
  targets calibrated probability rather than human preference.

**Kev**, Jared Palmer. Open weight, Apache-2.0, self-hostable. LoRA adapters and
pointer heads on Qwen bases. Sizes 0.8B, 4B, 9B, 27B. Mirrors Jev's
`/v1/systemone` contract, so the TypeSafe SDK runs against a local Kev server
unchanged. 64k document window on the 27B. Kev 4B is on OpenRouter.

Caveats worth carrying into any pitch:

- One source calls Jev "never hallucinates." Another notes it can still pick the
  wrong value from the allowed set. The calibrated confidence is the safeguard,
  not infallibility. Boolean outputs may need threshold tuning.
- Independent evaluation is thin. One arXiv preprint tested jev-1.13.0 zero-shot
  on 37 datasets and reported well-calibrated probabilities. Another paper notes
  no peer-reviewed independent evaluation yet.
- Sources disagree on Kev's release date, base model naming, and OpenRouter
  price. Treat third-party numbers as approximate.

So any calibration claim we make must come from our own measurement, not from
the vendor's materials.

## Why this matters to what we already built

The engine has one hard architectural rule: no language model decides whether
there is a problem, and no language model produces a number. Every verdict is
regex plus arithmetic.

That rule was correct. It is also the direct cause of our result: 3,694 of 3,825
reports abstain. Deterministic detectors can only catch a company admitting a
failure in a mandated disclosure, and mandated disclosures arrive as templates
filled with nil. Everything that needed judgment, we had no safe way to do, so
we did not do it.

A System One model is the missing piece, and it does not break the rule:

- The output is a member of a set we define. There is no prose, so there is
  nothing to hallucinate a figure into.
- The confidence is a number we can threshold on, measure against ground truth,
  and log. That is categorically different from an LLM writing "I am 90%
  confident," which is uncalibrated.
- At sub-500 ms and $0.042 per million input tokens, it runs inline on every
  case rather than in a nightly batch.

## Where it lands in Zamp's own architecture

From Zamp's published governed operating model, quoted in 06:

> Cases outside authority, policy, or confidence go to a named reviewer.

Confidence is already load-bearing in their architecture. It gates the single
most consequential decision the system makes: whether a human sees this case or
the agent acts alone.

With an LLM-based agent, that number is either self-reported by a model that
emits it as text, or a hand-tuned heuristic. Neither is calibrated.

**The confidence threshold that gates human escalation is the most important
number in Zamp's architecture, and a text-generating model cannot produce a
trustworthy one. A System One model can.**

## The product thesis

A calibrated escalation gate for agentic back-office work.

Deterministic checks run first and keep everything arithmetic: totals, required
fields, duplicates, thresholds, date logic. The System One model is asked only
the questions that need judgment, as typed questions:

- Does this case need a human? (boolean, with probability)
- What kind of problem is it? (choice: arithmetic, missing authority, policy
  breach, duplicate, unreadable source)
- How urgent? (score)
- Which reviewer role? (choice)

Every decision is logged with its probability and the evidence it saw, so a
reviewer can reconstruct it without reading any summary the agent wrote about
itself. That is Zamp's own published standard.

Then the part that makes it a product rather than a demo: the operator tunes one
dial. "I accept one false alarm in twenty." "I accept missing one real problem
in a hundred." The system shows what that costs in review hours and what it
risks in rupees. That conversation is only possible with calibrated
probabilities, and it is exactly the conversation a finance leader at a
regulated enterprise wants before handing a process to an agent.

## Why this is also the vision answer

The hiring page grades two things: a vision for where Zamp's product should be
in a year, and clear articulation of product direction.

Zamp's stated bottleneck is that automating one process takes 4-6 months of
scarce engineering resources, and that fragile agents need constant support
after deployment. Their answer today is to embed their own experts until it
runs.

A large part of what those experts do is calibrate judgment: deciding what the
agent may do alone and what a human must see. That is tacit, per-customer, and
does not scale with headcount.

**Where the product should be in a year: the customer sets their own risk
tolerance and sees the cost, instead of trusting Zamp's experts to tune it.**
A calibrated gate is the mechanism that makes deployment stop being expert-led.

This also closes the loop on the interviews. Four owner calls said the gap was
not a missing feature, it was trust. A dial the customer sets themself, with the
cost shown, is what trust looks like as a product surface.

## What transfers from the existing work

More than previously estimated.

- **The corpus becomes the eval set.** 3,825 annual reports are a large supply
  of realistic, messy financial documents with real numbers and real exceptions.
  Revenue extraction already reads 1,731 of them with page provenance. That is
  the raw material for a labeled calibration set.
- **The evidence model transfers unchanged.** Every figure carries its page, the
  arithmetic is written out, abstention is a first-class verdict.
- **Abstention becomes tunable instead of hard-coded.** The engine already
  refuses rather than guesses, at a hand-set materiality floor. A calibrated
  probability turns that floor into a measured precision and recall tradeoff.
- **The GPU server answers the data-residency objection.** A regulated
  enterprise cannot send financial records to a third-party decision API. Kev
  self-hosted is the answer, and a 3090 with 24 GB runs Kev-9B at fp16 or
  Kev-27B quantized. That is a product argument, not a convenience.

What does not transfer: the lead-scoring thesis, and detectors H01 through H05.

## Risks

1. **No Jev key yet.** Jev is three months old and launched as early access.
   Kev is downloadable now, so the self-hosted path is not blocked, but we
   should not pitch a dependency we cannot demonstrate.
2. **Calibration has to be measured by us.** Quoting the vendor is worthless
   here, and the one independent paper is a preprint. Producing our own
   reliability diagram is extra work and also the most convincing part.
3. **Novelty cuts both ways.** Building on a three-month-old model reads as
   sharp or as chasing a shiny thing. The test is whether the thesis survives
   swapping the model out. It does: the thesis is that calibrated typed
   decisions should gate human escalation. Jev and Kev are the first models that
   make it practical, which is an implementation detail.
4. **Scope.** There is no video and no site decision yet. One narrow thing built
   well beats a platform.
