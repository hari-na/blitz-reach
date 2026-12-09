"""The questions the gate puts to the model, and nothing else.

Wording is frozen here before any test case is read. A question is only worth
asking if two people reading the same page would agree on its answer, so each
one is phrased as a check against what is printed, never as a preference.

Things deliberately not asked, because code can settle them: how much money is
at stake, how close a deadline is, who has authority to approve. Those belong to
the deterministic checks. A model asked to do arithmetic is a model given the
chance to get arithmetic wrong.
"""

from __future__ import annotations

REVIEW_WOULD_CHANGE_OUTCOME = {
    "type": "noul",
    "instructions": (
        "An automated reader reported the figure shown under AUTOMATED READING, taken from the "
        "source page printed below it. A reviewer now checks that reading against the page. "
        "Would the reviewer have to correct it? Answer yes if the value, the unit, or the year "
        "of the reading does not match what the page prints for revenue from operations in the "
        "current financial year. Answer no if the value, the unit and the year all match the page."
    ),
    "criteria": {
        "true": "The reading does not match the page and must be corrected.",
        "false": "The reading matches the page and stands as it is.",
    },
}

FAULT_LIES_WITH = {
    "type": "choice",
    "instructions": (
        "Compare the AUTOMATED READING with the source page. If something is wrong, where does "
        "the fault lie?"
    ),
    "criteria": {
        "our_reading": "The page prints the figure clearly, and the automated reading does not match it.",
        "the_document": "The page itself is unclear, contradictory or illegible about this figure, so no reading of it could be relied on.",
        "neither": "The automated reading matches a figure that the page prints clearly.",
    },
}

DISCLOSURE_IS_SUBSTANTIVE = {
    "type": "noul",
    "instructions": (
        "This passage is from an auditor's report on a company's statutory dues. Does it disclose "
        "that the company actually has dues that were not deposited because they are in dispute? "
        "Answer yes if it identifies at least one such disputed due, for example by naming the "
        "statute, the amount, the period or the forum where the dispute is pending. Answer no if "
        "it says there are no such dues, or only repeats standard wording without disclosing any."
    ),
    "criteria": {
        "true": "At least one specific disputed due is disclosed.",
        "false": "No disputed due is disclosed, or the passage is only standard wording.",
    },
}

QUESTIONS = {
    "review_would_change_outcome": REVIEW_WOULD_CHANGE_OUTCOME,
    "fault_lies_with": FAULT_LIES_WITH,
    "disclosure_is_substantive": DISCLOSURE_IS_SUBSTANTIVE,
}

# Which questions each kind of case is asked. A reading is checked against its
# page; a disclosure passage is judged for whether it says anything.
ASKED = {
    "reading": ("review_would_change_outcome", "fault_lies_with"),
    "disclosure": ("disclosure_is_substantive",),
}
