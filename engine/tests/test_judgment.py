"""Tests for the decisions, not the plumbing.

Each test below pins a judgment the engine has to get right. Three of them pin a
refusal, because refusing is the behavior that makes the output worth reading and
the behavior most likely to erode as hypotheses get added.

Run: python -m pytest tests -q   (or: python tests/test_judgment.py)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grounds.compose import check_no_new_numbers, compose  # noqa: E402
from grounds.loader import load_all, load_company  # noqa: E402
from grounds.provenance import (  # noqa: E402
    ProvenanceError,
    ScaleError,
    Signal,
    SignalSet,
    Source,
)
from grounds.verdict import assess  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "companies"

GOOD_SOURCE = Source(
    doc_type="annual_report",
    title="Test Co Annual Report",
    year="FY2025",
    locator="Note 1, page 1",
)


def _assess(name: str):
    cf = load_company(FIXTURES / name)
    return assess(
        cf.signals,
        company=cf.company,
        fiscal_year=cf.fiscal_year,
        capture=cf.capture,
        slug=cf.path.stem,
    )


def test_signal_cannot_exist_without_a_citation() -> None:
    """The reliability claim is structural, so it is enforced at construction."""
    try:
        Signal(key="revenue", value=1.0, unit="INR", kind="money", source=None)  # type: ignore[arg-type]
    except ProvenanceError:
        pass
    else:
        raise AssertionError("a Signal with no Source was constructed")

    try:
        Source(doc_type="annual_report", title="X", year="FY2025", locator="")
    except ProvenanceError:
        pass
    else:
        raise AssertionError("a Source with no locator was constructed")


def test_a_scale_error_cannot_be_captured() -> None:
    """The India Cements trap, made impossible.

    Its MSMED note is denominated in lakhs while the first scale declared in the
    document says crore. A survey of ten FY2025-26 reports found the scale
    stated on the note's own page in only six of nine readable ones, so anyone
    automating this will be tempted to take it from the document. That is a
    hundredfold error. Recording the printed figure and its scale makes the
    conversion checkable, and a mismatch raises instead of screening.
    """
    # 123.34 lakhs is the real figure: Rs 12,334,000.
    ok = Signal(
        key="mse_interest_accrued_unpaid",
        value=12_334_000,
        unit="INR",
        kind="money",
        source=GOOD_SOURCE,
        as_filed="123.34",
        filed_unit="lakh",
    )
    assert ok.num == 12_334_000

    # The same value labelled crore is the mistake. It must not be constructible.
    try:
        Signal(
            key="mse_interest_accrued_unpaid",
            value=12_334_000,
            unit="INR",
            kind="money",
            source=GOOD_SOURCE,
            as_filed="123.34",
            filed_unit="crore",
        )
    except ScaleError as exc:
        assert "does not reconcile" in str(exc), str(exc)
    else:
        raise AssertionError("a hundredfold scale error was accepted")

    # Half a provenance record is not a provenance record.
    try:
        Signal(
            key="revenue",
            value=1.0,
            unit="INR",
            kind="money",
            source=GOOD_SOURCE,
            as_filed="123.34",
        )
    except ProvenanceError:
        pass
    else:
        raise AssertionError("as_filed without filed_unit was accepted")


def test_every_real_capture_reconciles_to_its_printed_figure() -> None:
    """Not a unit test. A standing audit of the three hand captures."""
    for name in ("india-cements.yaml", "lmw.yaml", "seshasayee-paper.yaml"):
        cf = load_company(FIXTURES / name)
        checked = 0
        for key in cf.signals.keys():
            sig = cf.signals.get(key)
            assert sig is not None
            if sig.as_filed:
                checked += 1  # construction already verified the arithmetic
        assert checked >= 4, "{n} records only {c} checkable figures".format(
            n=name, c=checked
        )


def test_immaterial_findings_do_not_produce_a_brief() -> None:
    """Interview 02. Real filed numbers, correctly judged not worth anyone's time."""
    a = _assess("nilgiri-textiles.yaml")
    assert a.verdict == "abstain", a.verdict
    assert a.lead is None
    assert len(a.discarded) == 2, a.discarded
    assert "materiality floor" in a.reason


def test_no_revenue_means_abstain_before_anything_runs() -> None:
    """No denominator, no materiality test, so no claim about a named company."""
    a = _assess("vaigai-paper.yaml")
    assert a.verdict == "abstain", a.verdict
    assert a.lead is None
    assert not a.discarded and not a.skipped
    assert "No revenue figure" in a.reason


def test_material_but_not_enough_comes_out_thin() -> None:
    """Two findings clear materiality and neither earns an approach.

    H03 is medium confidence but only 0.33% of revenue, under the 0.5% lead
    floor. H05 clears materiality and is hard-capped at low confidence, so it
    can never lead however little else is on the page. Both facts have to hold
    at once or an engine with nothing good to say starts promoting its weakest
    signal, which is the failure mode of every tool in this category.
    """
    a = _assess("palani-sugars.yaml")
    assert a.verdict == "thin", a.verdict
    assert a.lead is None, a.lead
    assert [f.hypothesis_id for f in a.supporting] == ["H03", "H05"], a.supporting

    by_id = {f.hypothesis_id: f for f in a.supporting}
    assert by_id["H03"].confidence == "medium", by_id["H03"].confidence
    assert a.share(by_id["H03"]) < 0.005, a.share(by_id["H03"])
    assert by_id["H05"].confidence == "low", by_id["H05"].confidence
    assert a.share(by_id["H05"]) >= 0.001, a.share(by_id["H05"])


def test_filed_and_material_leads_with_its_arithmetic() -> None:
    a = _assess("kaveri-cements.yaml")
    assert a.verdict == "actionable", a.verdict
    assert a.lead is not None
    assert a.lead.confidence == "high"
    assert a.share(a.lead) >= 0.005
    # A lead with no sources, or arithmetic that cannot be written out, is not a lead.
    assert a.lead.sources()
    assert a.lead.derivation.substituted
    assert a.lead.kills_if


def test_ranking_prefers_confidence_over_size() -> None:
    """A bigger number on weaker evidence must not outrank a smaller filed one."""
    a = _assess("kaveri-cements.yaml")
    order = [f.confidence for f in a.material]
    ranks = {"high": 3, "medium": 2, "low": 1}
    assert order == sorted(order, key=lambda c: -ranks[c]), order


def test_nil_filed_interest_means_say_nothing() -> None:
    """LMW Limited, real filing, and the best test in this suite.

    Every interest line in its MSMED note is nil, which is an audited statement
    that it pays micro and small suppliers inside the appointed day. Its
    principal balance is Rs 75.52 crore, and an engine that sized off that
    balance would announce a problem at a company whose own auditors say there
    isn't one. The first version of H01 did exactly that. This pins the fix.
    """
    a = _assess("lmw.yaml")
    assert a.verdict == "abstain", a.verdict
    assert a.lead is None, a.lead
    assert "mse_principal_outstanding" in a.signals_present, a.signals_present
    fired = [f.hypothesis_id for f in a.material] + [
        d.finding.hypothesis_id for d in a.discarded
    ]
    assert "H01" not in fired, fired


def test_disputed_dues_are_sized_on_the_gst_slice_only() -> None:
    """The India Cements Limited, real filing.

    Its disputed-dues annexure totals Rs 930.26 crore, most of it excise and
    sales tax litigation running from 1995-96 and sitting at the Supreme Court,
    plus Rs 438.62 crore of electricity, stamp duty and mining cases. Thirty
    years of tax law under appeal is not a reconciliation failure. H03 takes the
    GST slice, Rs 190.48 crore, and the test fails if anyone widens it back.
    """
    a = _assess("india-cements.yaml")
    found = {f.hypothesis_id: f for f in a.material}
    assert "H03" in found, list(found)
    h03 = found["H03"]

    gst_slice = 1_904_811_038
    expected = gst_slice * 0.18
    assert abs(h03.magnitude - expected) < 1.0, h03.magnitude
    # Sized off the grand total this would be more than four times larger.
    assert h03.magnitude < 9_302_553_773 * 0.18 / 4, h03.magnitude
    # And the brief has to admit what it left out.
    assert "pre-GST" in h03.mechanism, h03.mechanism
    assert a.share(h03) >= 0.005, a.share(h03)


def test_a_real_finding_is_vetoed_when_the_company_cannot_act() -> None:
    """India Cements is the case that justifies a second signal source.

    H03 fires on filed evidence at 0.765% of revenue, well past the lead floor.
    And Crisil revised the company to BB/Stable Issuer Not Cooperating in March
    2023, then withdrew its ratings at the company's own request, after chasing
    it by letter on four dates and receiving nothing. A company that stops
    answering its own rating agency will not answer an outbound approach about
    its accounts payable, so the approach is wasted either way.

    The verdict must flip to abstain, the finding must stay visible so a reader
    sees both halves, and the reason must cite the rating document.
    """
    a = _assess("india-cements.yaml")
    assert a.verdict == "abstain", a.verdict
    assert a.lead is None, a.lead
    assert a.material, "the finding must still be reported"
    assert len(a.vetoes) == 3, [v.qualifier_id for v in a.vetoes]
    assert {v.qualifier_id for v in a.vetoes} == {"Q01", "Q02", "Q03"}
    assert all("crisil" in v.citation.lower() for v in a.vetoes), a.vetoes
    assert "should still not be approached" in a.reason, a.reason


def test_a_qualifier_never_invents_a_finding() -> None:
    """Qualifiers only subtract. A company with no rating data is unaffected."""
    for name in ("lmw.yaml", "seshasayee-paper.yaml"):
        a = _assess(name)
        assert a.vetoes == (), (name, a.vetoes)


def test_real_interest_that_was_actually_paid_is_still_immaterial() -> None:
    """India Cements paid Rs 1.41 crore of MSMED penal interest. It does not matter.

    H01 fires on real filed evidence of habitual late payment, and the
    materiality floor throws it out at 0.059% of revenue. Both halves have to
    work: detecting it, and then declining to lead with it.
    """
    a = _assess("india-cements.yaml")
    discarded = {d.finding.hypothesis_id: d for d in a.discarded}
    assert "H01" in discarded, list(discarded)
    assert discarded["H01"].share < 0.001, discarded["H01"].share


def test_a_half_finished_capture_says_so() -> None:
    """Seshasayee's disputed-dues figure was never captured, and the brief says so.

    This test used to expect four skipped hypotheses including H04, because I
    searched for the auditor's six-month clause by hand and could not find it.
    The extractor located it on its first run, so H04 now runs and comes back
    clear. The remaining gap is real and must still be named: without
    disputed GST dues, H03 cannot be tested, and H03 is the only hypothesis
    that has ever fired on a real company.
    """
    a = _assess("seshasayee-paper.yaml")
    assert a.verdict == "abstain", a.verdict

    skipped = {s.hypothesis_id for s in a.skipped}
    cleared = {cid for cid, _ in a.cleared}
    assert "H03" in skipped, skipped
    assert "H04" in cleared, cleared
    assert "H04" not in skipped, skipped

    needed = {m for s in a.skipped for m in s.missing}
    assert "disputed_gst_dues" in needed, needed


def test_capacity_view_leaves_slots_empty_rather_than_padding() -> None:
    """The prioritiser has to be able to say there is no second company.

    An FDE team with N slots does not want a list of length N. It wants the
    companies worth a slot, which may be fewer. A tool that always returns N is
    a lead generator with a different label, and it reproduces the problem it
    was built to fix: a pipeline full of companies nobody can name a reason for.
    """
    from grounds.render import render_capacity

    files = load_all(FIXTURES)
    assessments = [
        assess(
            cf.signals,
            company=cf.company,
            fiscal_year=cf.fiscal_year,
            capture=cf.capture,
            slug=cf.path.stem,
        )
        for cf in files
    ]
    qualified = [a for a in assessments if a.lead is not None]
    assert qualified, "fixtures must include at least one actionable company"

    out = render_capacity(assessments, capacity=len(qualified) + 2)
    assert "2 slots unfilled" in out, out[:400]
    assert "The constraint is not people. It is evidence." in out

    # Everything without a lead has to appear with a stated reason, not vanish.
    for a in assessments:
        if a.lead is None:
            assert a.company in out, a.company

    # And a smaller capacity must not promote an unqualified company.
    tight = render_capacity(assessments, capacity=1)
    assert "slots unfilled" not in tight, tight[:400]
    for a in assessments:
        if a.lead is None:
            assert "1. **{c}**".format(c=a.company) not in tight


def test_the_prior_year_is_scale_checked_as_well() -> None:
    """A trend is only worth having if last year's figure is as guarded as this year's."""
    ok = Signal(
        key="msme_sourcing_share",
        value=0.59,
        unit="share",
        kind="ratio",
        source=GOOD_SOURCE,
        as_filed="59",
        filed_unit="percent",
        prior_value=0.51,
        prior_as_filed="51",
    )
    assert ok.direction() == "rising", ok.direction()
    assert ok.change_ratio is not None and ok.change_ratio > 0.15

    try:
        Signal(
            key="msme_sourcing_share",
            value=0.59,
            unit="share",
            kind="ratio",
            source=GOOD_SOURCE,
            as_filed="59",
            filed_unit="percent",
            prior_value=51.0,  # forgot to scale the prior year
            prior_as_filed="51",
        )
    except ScaleError:
        pass
    else:
        raise AssertionError("an unscaled prior year was accepted")


def test_a_context_never_changes_a_verdict() -> None:
    """Contexts carry no magnitude and must not leak into the decision.

    Seshasayee carries both contexts. Stripping them has to leave the verdict,
    the lead and the findings exactly as they were, or a fact with no money
    figure has started deciding who gets called.
    """
    cf = load_company(FIXTURES / "seshasayee-paper.yaml")
    with_ctx = assess(
        cf.signals, company=cf.company, fiscal_year=cf.fiscal_year, capture=cf.capture
    )
    assert with_ctx.contexts, "fixture should carry contexts"

    stripped = SignalSet(
        cf.signals.get(k)  # type: ignore[misc]
        for k in cf.signals.keys()
        if k not in ("msme_sourcing_share", "subsidiary_count")
    )
    without = assess(
        stripped, company=cf.company, fiscal_year=cf.fiscal_year, capture=cf.capture
    )
    assert without.contexts == ()
    assert with_ctx.verdict == without.verdict, (with_ctx.verdict, without.verdict)
    assert with_ctx.lead == without.lead
    assert len(with_ctx.material) == len(without.material)


def test_exposure_says_when_a_silence_means_nothing() -> None:
    """The point of C01: H01's nil is only evidence if there was exposure.

    Seshasayee buys 59% of its inputs from small suppliers and reports nil
    interest, so the nil is real discipline. At a low enough share the same nil
    would be an artifact, and the brief has to say so rather than let a reader
    treat the company as cleared.
    """
    from grounds.contexts import MSME_RELEVANCE_FLOOR, small_supplier_exposure

    high = _assess("seshasayee-paper.yaml")
    c01 = next(c for c in high.contexts if c.context_id == "C01")
    assert "59.00%" in c01.statement, c01.statement
    assert "51.00% last year" in c01.statement, c01.statement
    assert "not evidence of discipline" not in c01.bearing

    thin_exposure = SignalSet(
        [
            Signal(
                key="msme_sourcing_share",
                value=0.0269,
                unit="share",
                kind="ratio",
                source=GOOD_SOURCE,
                as_filed="2.69",
                filed_unit="percent",
            )
        ]
    )
    low = small_supplier_exposure(thin_exposure)
    assert low is not None
    assert "not evidence of discipline" in low.bearing, low.bearing
    assert MSME_RELEVANCE_FLOOR == 0.05


def test_composer_rejects_invented_numbers() -> None:
    facts = "Amount at stake per year: Rs 47.50 cr\nShare of revenue: 1.131%"
    assert check_no_new_numbers("Rs 47.50 cr, which is 1.131% of revenue.", facts) == ""
    problem = check_no_new_numbers("This is costing them Rs 92.40 cr a year.", facts)
    assert "92.40" in problem, problem


def test_a_clean_recorded_draft_survives_the_guard() -> None:
    """The whole project has to run with no API key, so this path is load-bearing."""
    a = _assess("kaveri-cements.yaml")
    prose = compose(a, mode="replay", take="accepted")
    assert prose.origin == "replay", prose.origin
    assert "47.50" in prose.opening, prose.opening
    assert "Replayed take" in prose.note, prose.note


def test_a_dirty_recorded_draft_is_caught_and_replaced() -> None:
    """The rejected take invents a total and a share of revenue. Both must be named."""
    a = _assess("kaveri-cements.yaml")
    prose = compose(a, mode="replay", take="rejected")
    assert prose.origin == "deterministic", prose.origin
    assert "number guard" in prose.note, prose.note
    assert "126.00" in prose.note and "3.2" in prose.note, prose.note
    # The invented figures must not reach the reader at all.
    assert "126.00" not in prose.opening and "3.2%" not in prose.opening


def test_composing_without_a_lead_is_refused() -> None:
    a = _assess("nilgiri-textiles.yaml")
    assert a.lead is None
    try:
        compose(a)
    except ValueError:
        pass
    else:
        raise AssertionError("composed prose for a company we decided to say nothing to")


def test_hypotheses_that_cannot_run_are_reported_not_hidden() -> None:
    sigs = SignalSet(
        [
            Signal(
                key="revenue",
                value=1_000_000_000,
                unit="INR",
                kind="money",
                source=GOOD_SOURCE,
            )
        ]
    )
    a = assess(sigs, company="Bare Co", fiscal_year="FY2025", capture="synthetic")
    assert a.verdict == "abstain"
    assert len(a.skipped) == 5, a.skipped





# --------------------------------------------------------------------------
# related party trade volume, and the traps found while reading it


def test_one_party_row_is_not_proof_of_a_total() -> None:
    """A block total is accepted because it reconciles, not because it is there.

    With a single party row, "printed total equals the sum above it" holds for
    any repeated pair of numbers, so the arithmetic proves nothing. The first
    version of this reader accepted those and reported four company names as
    trade blocks for Vardhman.
    """
    from grounds.extract_rpt import _blocks

    one_row = [
        "Sale of Goods",
        "Some Subsidiary Limited",
        "17.40",
        "22.04",
        "17.40",
        "22.04",
    ]
    assert _blocks(one_row) == [], "a single row must not count as a proved total"

    two_rows = [
        "Sale of Goods",
        "First Party Limited",
        "10.00",
        "4.00",
        "Second Party Limited",
        "7.40",
        "18.04",
        "17.40",
        "22.04",
    ]
    proved = _blocks(two_rows)
    assert len(proved) == 1
    assert proved[0][0] == "Sale of Goods"
    assert proved[0][2] == 17.40 and proved[0][3] == 22.04


def test_a_block_whose_total_does_not_reconcile_is_dropped() -> None:
    """The block boundary is proved by arithmetic or it is not used.

    This is the bug that read India Cements' purchase of goods as 24,173.17
    instead of 27,405.14: the block ran on past a heading the reader did not
    know, and the total picked up belonged to a different section.
    """
    from grounds.extract_rpt import _blocks

    lines = [
        "Purchase of Goods",
        "First Party Limited",
        "10.00",
        "4.00",
        "Second Party Limited",
        "7.40",
        "18.04",
        "999.99",  # a total from somewhere else
        "888.88",
    ]
    assert _blocks(lines) == []


def test_an_unpinned_matters_section_is_refused_not_read() -> None:
    """An unbounded read of the auditor's matters lies in both directions.

    Too short and the boilerplate paragraph is mistaken for the section, which
    reported Dalmia as silent when its matters sit forty pages later. Too long
    and the section swallows what follows, which reported JSW Steel as naming
    related parties when the phrase was CARO text about loans to promoters.
    """
    from grounds.extract import Refused
    from grounds.extract_rpt import extract_kam_related_party

    # The boilerplate sentence and nothing else.
    too_short = [
        "Key Audit Matters are those matters that, in our professional judgement, "
        "were of most significance in our audit. Other Information follows."
    ]
    got = extract_kam_related_party(too_short)
    assert isinstance(got, Refused)

    # No closing heading, so the section runs into everything after it, with
    # the phrase present only as unrelated prose.
    runaway = [
        "Key Audit Matters\n"
        + ("padding about the audit approach. " * 900)
        + "advances in the nature of loans granted to promoters or related parties"
    ]
    got2 = extract_kam_related_party(runaway)
    assert isinstance(got2, Refused), "a runaway section must not yield a hit"


def test_a_matters_title_must_start_with_a_capital() -> None:
    """`re.I` over the whole pattern made `[A-Z]` match lowercase.

    That single flag turned the sentence fragment "the other liabilities
    payable such as liquidated" into a key audit matter for Suzlon. The
    structure is matched case-sensitively; only the topic word is not.
    """
    from grounds.extract_rpt import _numbered_titles

    titles = _numbered_titles(
        "1.\nVerification of Significant Related Party Transactions\n"
        "2.\nthe other liabilities payable such as liquidated damages\n"
    )
    assert "Verification of Significant Related Party Transactions" in titles
    assert not any(t.startswith("the ") for t in titles)


def test_trade_volume_is_context_and_never_moves_a_verdict() -> None:
    """The biggest filed figure in the engine is still not allowed to decide.

    Every rupee of intercompany trade has to be matched and eliminated, which
    is close work. But no filing states the cost of reconciling an
    intercompany invoice, so turning the volume into a finding would need a
    rate invented here. It stays a context.
    """
    cf = load_company(FIXTURES / "india-cements.yaml")
    full = assess(
        cf.signals, company=cf.company, fiscal_year=cf.fiscal_year, capture=cf.capture
    )
    assert any(c.context_id == "C03" for c in full.contexts), "fixture should carry C03"

    stripped = SignalSet(
        cf.signals.get(k)  # type: ignore[misc]
        for k in cf.signals.keys()
        if k not in ("related_party_trade_value", "kam_related_party")
    )
    without = assess(
        stripped, company=cf.company, fiscal_year=cf.fiscal_year, capture=cf.capture
    )
    assert not any(c.context_id == "C03" for c in without.contexts)
    assert full.verdict == without.verdict
    assert full.lead == without.lead
    assert len(full.material) == len(without.material)

    # The guarantee is structural, not a matter of wording: a context has
    # nowhere to put a cost. If a magnitude field ever appears on Context,
    # this is the test that should fail.
    c03 = next(c for c in full.contexts if c.context_id == "C03")
    assert not hasattr(c03, "magnitude")
    assert c03.context_id not in {f.hypothesis_id for f in full.material}
    assert full.lead is None or full.lead.hypothesis_id != "C03"


def test_an_entity_count_does_not_clear_a_busy_close() -> None:
    """C02 counted four entities and said the close argument was not the way in.

    C03 then showed 62% of revenue running between those same four. An entity
    count is the weaker measure, so it does not get to clear the company.
    """
    cf = load_company(FIXTURES / "india-cements.yaml")
    full = assess(
        cf.signals, company=cf.company, fiscal_year=cf.fiscal_year, capture=cf.capture
    )
    c02 = next(c for c in full.contexts if c.context_id == "C02")
    assert "not the way in" not in c02.bearing, c02.bearing
    assert "C03" in c02.bearing


REV = re.compile(r"revenue\s+from\s+operations", re.I)


def _words(row: str, y: float = 100.0) -> list[tuple]:
    """Fake a row of PyMuPDF words: (x0, y0, x1, y1, text, block, line, word)."""
    out: list[tuple] = []
    x = 0.0
    for tok in row.split():
        width = len(tok) * 5.0
        out.append((x, y, x + width, y + 9.0, tok, 0, 0, len(out)))
        x += width + 5.0
    return out


def test_row_values_takes_the_current_year_and_drops_the_note_reference() -> None:
    """A statement row is label, note number, this year, last year.

    Anlon Technology Solutions is why this matters. Its prose states both years,
    so the inline reader found "Rs. 5,023.30 Lakhs" in a comparative sentence
    and reported last year's revenue as this year's. The row reads 10,591.69
    first because that is the column the label sits against.
    """
    from grounds.extract import row_values

    got = row_values(_words("Revenue from operations 18 10,591.69 5,023.30"), REV, want=2)
    assert got == ["10591.69", "5023.30"], got


def test_row_values_keeps_a_small_number_that_is_the_only_one() -> None:
    """The note-reference rule must not eat a genuine value."""
    from grounds.extract import row_values

    assert row_values(_words("Revenue from operations 26"), REV, want=1) == ["26"]


def test_row_values_refuses_a_label_matched_inside_a_ratio_formula() -> None:
    """India Cements prints the words inside a ratio, where the value is 9.40.

    Reading that row would make a company with 4,484 crore of revenue look like
    it earned nine. A row label sits at the left edge of its row, so anything
    with real text in front of it is not one.
    """
    from grounds.extract import row_values

    row = _words("Debtors Turnover (Times) Revenue from Operations / Average Trade 9.40 5.83")
    assert row_values(row, REV, want=1) == []


def test_statement_page_needs_both_a_total_and_a_tax_line() -> None:
    """Many pages mention a total income. A set of accounts also runs down to tax."""
    from grounds.extract import is_statement_page

    assert is_statement_page("Total income 1,000\nProfit before tax 90")
    assert is_statement_page("Total revenue 1,000\nProfit/(loss) before tax 90")
    assert not is_statement_page("Total income from the segment was 1,000")
    assert not is_statement_page("Profit before tax grew over the year")


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS  {n}".format(n=name))
            except AssertionError as exc:
                failures += 1
                print("FAIL  {n}: {e}".format(n=name, e=exc))
    print()
    print("{n} failed".format(n=failures) if failures else "all passed")
    sys.exit(1 if failures else 0)
