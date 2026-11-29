# What Zamp actually does, and who actually buys it

Read from zamp.ai and the hiring page on 29 Nov 2026. This document exists
because the engine was built on a premise nobody checked.

## The premise that was wrong

I had been treating Zamp as an Indian finance and tax compliance product, and
built a screener over Indian listed small caps using Indian statutory
disclosures: MSMED interest, CARO clause vii(a), disputed GST demands.

Zamp does not sell that, and does not sell to those companies.

## What it is

Zamp sells **AI employees**: agents that own an entire recurring back-office
job end to end, not a tool a team configures. Co-founder and CEO Amit Jain was
previously a Managing Director at Sequoia Capital and Head of Asia Pacific at
Uber. Roughly $22M seed from Sequoia / Peak XV. Office in HSR Layout,
Bengaluru; LinkedIn lists San Francisco as headquarters.

Their own framing of the problem they solve is not "finance teams are
overworked." It is that **AI agents are still engineering projects**:

> Automating a single process takes 4-6 months of scarce engineering
> resources, piecing together fragmented process knowledge, and retraining
> teams. Even after deployment, fragile agents require constant engineering
> support.

So the product is the delivery model as much as the software. Three stages:
capture the tacit knowledge of how the job is really done, redesign the
process to be agent-native, then own the job and improve with every run. A
team of Zamp experts embeds with the customer from discovery to production and
is accountable to the outcome.

Two named concepts worth knowing:

- **Agent Operating Procedure (AOP).** The written record of how the
  organization runs a job: outcome, sequence, sources, policies, tolerances,
  tools, approvals, recovery, evidence, known exceptions. The process owner
  edits it in plain language with no engineering ticket.
- **Company Brain.** A persistent, reviewable record of how each job is
  actually run, so a correction becomes policy instead of being repeated every
  quarter.

## It is not a finance company

This matters and I had it wrong. Their own words: the governed operating model
"isn't a finance-specific invention," it is the same architecture they run for
procurement in biopharma, freight-order settlement in logistics, and
multi-entity billing in IT services. Finance was simply where it was proven
first, under the strictest audit requirements.

Industries listed: banking and financial services, healthcare, pharma and life
sciences, insurance, retail and consumer goods, manufacturing and industrials,
technology media and telecom, transportation and logistics.

## What they claim, with numbers

From the homepage, each against a named or described customer:

| Outcome | Process |
|---|---|
| 75% of human touchpoints eliminated | accounting close |
| AP approvals from 2 weeks to 2 days, 80% of manual work automated | accounts payable |
| 85% of purchase requisitions automated through approval, turnaround down 60% | procurement |
| carrier audit from 1 day to 1 hour, 30% below BPO cost | logistics |
| chargebacks filed in under 10 minutes, zero missed network deadlines | payments |
| systematic literature review from 6 months to 2 weeks | pharma regulatory |
| dozens of complex banking processes | bank operations division |

Customers and proof points: Mindbody (quoted by name), WIO Bank (CPO quoted),
DoorDash and Uber per third-party directories, a Global Top 3 and a Global Top
5 pharma. Gartner Cool Vendor for Agentic AI 2026. AWS AI/ML Disruptor of the
Year 2025.

Compliance posture: SOX, SOC 1 Type II, SOC 2 Type II, ISO 27001:2022, GDPR,
HIPAA. Deployable as multi-tenant SaaS, in the customer's own cloud, or fully
on-prem.

## Who actually buys, derived from their own qualification criteria

Their guide states when a first job is a fit. This is the closest thing to a
published ICP and it is far more useful than anything in an annual report:

- the work recurs often enough to measure
- a named process owner can explain policy and approve changes
- inputs and outputs are identifiable even when formats vary
- the agent can reach the systems and records needed
- exceptions are recognizable and have owners
- the result can be checked without relying on the agent's own statement
- the first permission set can be narrow and widen in stages

Read against the rest of the site, the buyer profile is:

1. **Large and regulated.** SOX and SOC matter to them because their buyers
   are audited. SOX implies US-listed.
2. **High exception load.** The value is in the cases that fall out of
   straight-through processing, not the happy path.
3. **Fragmented and partly legacy systems.** They sell agents that "navigate
   legacy terminals and desktop apps like a person would," and integrate
   through browser, desktop, API and SFTP. A company with one clean modern ERP
   and an API for everything is a weaker prospect, not a stronger one.
4. **Multi-entity.** Entity selection, multi-entity billing, multiple ERPs
   from acquisitions.
5. **Already paying people to do this.** They benchmark against BPO cost, so
   the incumbent is a shared services centre or an outsourcing contract, and
   the budget already exists.

## What this means for the screener

The engine aims at the wrong population and measures the wrong thing. An
Indian small cap with Rs 40 crore of revenue is not a Zamp customer at any
price, and a nil MSMED disclosure says nothing about exception load.

If a targeting tool is still the right thing to build, the observable signals
that match the real ICP are different and mostly not in an annual report:

- a shared services or global capability centre, and where it is
- active outsourcing or BPO contracts, and their renewal dates
- recent acquisitions, which produce exactly the system fragmentation they sell against
- number of ERPs and whether any are legacy or on-prem
- open headcount in AP, reconciliation, collections and shared services
- regulatory regime: SOX, HIPAA, PCI, banking supervision
- entity count across jurisdictions

Worth noting: **H05, the hypothesis hard-capped at low confidence because
hiring is lumpy, is the closest thing we built to a signal that matches the
real ICP.** A company advertising fifteen AP clerk roles is a company with
manual AP volume, which is the pitch. We put our weakest confidence on our
most aligned signal because we were measuring against the wrong buyer.

## What the engine does demonstrate

Not wasted. Their own governed operating model asks for, in their words,
deterministic checks for arithmetic and rules, judgment only where it is
needed, evidence retained per case, and this:

> A reviewer can reconstruct the full decision from that log alone, without
> relying on any summary the agent wrote about itself.

That is precisely what the engine already enforces: no language model decides
whether there is a problem, no language model produces a number, every figure
carries the page it came from, the arithmetic is written out, and it refuses
rather than guesses. The engine is a working miniature of the control
philosophy Zamp publishes, built independently.

That is a defensible thing to put in front of Amit regardless of what the
screener is pointed at.

## What the assignment actually asks

From the hiring page, and worth re-reading before building anything else:

- Build something. "It can be anything, a feature layer on top of Zamp, or
  something you've already shipped on your own."
- One video pitch, roughly two minutes. Top 50 pitch to Amit directly. Top 2
  hired. Email to Palak@zamp.ai, subject "Product Manager - [Your Name]".
  Rolling review, reply within a week.
- Not graded on polish. They want "a sharp insight, a wedge that's actually
  defensible, and proof you can go from idea to a thing that works without
  anyone holding your hand."
- The two things they say they care about: **a vision for where Zamp's product
  should be in a year**, and articulating product direction clearly. Judgment
  and critical thinking over project execution.

The last point reframes the whole exercise. A lead scoring tool answers a
go-to-market question. The question they are grading is a product question.
Their stated bottleneck is that deploying an agent takes months of expert
attention, and their answer today is to send their own experts. The obvious
year-ahead gap is how that stops being expert-led.
