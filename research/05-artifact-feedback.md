# Feedback on the Hemant artifact, to apply later

Running list. Captured 2026-11-29 on Hari's instruction to note and not fix yet.
Artifact: https://claude.ai/artifact/UNiqFJ9NneL2r5yEzNoK87 (currently version 4)

---

## The root correction, which keeps resurfacing

**The four interviews were open-ended discovery. They were not tests of a
hypothesis.** Hari called four business owners to find out what problems they
face, with the intention of turning one into a Zamp feature. He did not arrive
with a pattern in mind and go looking for instances of it.

What he found was that the gap is not a missing feature. These businesses do
not know Zamp or its category exists, and are wary of the kind of company that
sells it. So the real problem is how Zamp spends limited resources on outreach:
which companies to approach, and why.

I have now written the hypothesis-driven version twice and had it corrected
twice. Every remaining instance has to go, not just the two he caught.

## Lines still carrying the wrong frame

Checked by grep against version 4. Line numbers are in the scratchpad file.

| Where | Current text | Problem |
|---|---|---|
| Travel card, L296 | "He had already removed the exact link in the chain that creates **the problem I came looking for**." | Hari caught this one. Implies an arrival hypothesis. There was none. |
| Section 1 lede, L270 | "I was not **testing a theory**. I was looking for **a gap in the product**." | Half right. The second clause is accurate, the first still frames it as theory-versus-not. Say plainly what he was doing: asking what goes wrong. |
| Section 1 conclusion, L413 | "I **went looking for a feature gap** and did not find one." | Closer, but "went looking for" still reads as a predetermined target. He was asking an open question. |
| Anish card, L370 | "Here is **the pattern** in his world." | "The pattern" presupposes a pattern established beforehand. It was not established until after the calls. |
| Section 5, L621 | "And one thing **I was not looking for**" | Only works if there was a thing he *was* looking for. Reword to something like "And one thing nobody had flagged". |
| Q4, L858 | "**I set out to find a feature** and the research told me there wasn't one to find." | This one is probably fine and actually true, since finding a feature was the intention. Keep, but check it reads as intention rather than hypothesis. |

L257 ("stopped looking for something to build") and L802 ("anything looking
for a number next to a label") are fine. The first describes a real change of
direction; the second is about the parser.

## What the replacement frame should say

1. He called four owners and asked what actually goes wrong, week to week.
2. Nobody was missing a feature. Two of them described software that exists and
   said they did not think it existed.
3. So the gap is awareness and trust, not product.
4. Which makes the question who to reach and what to open with, together,
   because a specific verifiable reason is itself the trust mechanism.

The supplier-absorbs-the-difference material stays. It is real and Anish lived
it. It just has to be presented as what the calls turned up, never as what the
calls were for.

## Still open from earlier

- Jargon pass was done in version 3. Watch for it creeping back in any rewrite.
- Nothing has been sent to Hemant yet. Sharing is set to anyone with the link.
