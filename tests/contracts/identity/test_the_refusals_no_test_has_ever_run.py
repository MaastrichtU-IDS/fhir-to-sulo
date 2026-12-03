"""Six operator-facing refusals the suite had never executed. Five are now
covered here; the sixth is named, with why it is not.

Where this came from
--------------------
``tools/error-path-census.py --rules`` reports **15 of 15 ID-Rn rejection
rules executed**, and ``gate-check --all`` reports 5 of 5. Both are true. Both
are also computed over a denominator that excludes most of the refusals an
operator can actually receive from ``pipeline/services.py``:

* 14 refusal sites raise ``ReferenceNotAPerson`` with a reason code.
* **3** of them carry an ``ID-Rn`` in the message, so 3 are what "15 of 15"
  ranges over.
* Of the other 11, **6 had never been executed by any of the 1163 tests.**

This is the shape DR-027 and DR-030 already name -- a clean ratio over a set
that cannot contain the misses -- showing up this time inside the instrument
built to detect it. The census's own docstring warns that a number computed
over a silently narrowed denominator "reads as reassurance"; ``--rules`` was
computing one.

What each of these guards, and why an untested one matters
----------------------------------------------------------
``element-not-in-reference-target-table`` is **DR-022's guard**: the one that
exists because defaulting to the expected type let
``Observation.subject -> Device/123`` mint ``Patient/123``. It had never run.
It cannot run from the pipeline as shipped, because all three
``entity_for_reference`` call sites in ``families.py`` are hardcoded to the
three elements the table declares -- so the guard is live only for the next
element somebody adds, which is exactly when it must work.

``ambiguous-reference`` at ``services.py`` had never run either, and this is
the sharper one: the string it produces is stored verbatim in
``fixtures/expected/egfr/egfr-reference-ambiguous/outcome.json``. Four tests
assert the reason code ``ambiguous-reference`` and all four exercise a
*different* site -- ``identity/service.py`` under ID-R3, which emits a
different message. A shipped expected-outcome artifact was quoting a line of
code no test ran.

Five of the six are now executed; the census measured it, 117 -> 122 error
paths overall. The sixth, ``reference-target-unparsed`` (``services.py``
line 320), needs a reference that resolved to a target but parsed no id from
it, which no input tried so far produces. Its reachability is **not
established**, and leaving it uncovered with that said is better than a test
that fabricates the state to turn a number green.

Written 2026-12-03, Agent 1, after the corpus census (DR-031).
"""

import ast
import io
import json
import re
import unittest
from pathlib import Path

from fhir_sulo.identity import IdentityService
from fhir_sulo.ingest import ingest_text
from fhir_sulo.pipeline.services import ReferenceNotAPerson, entity_for_reference

REPO = Path(__file__).resolve().parents[3]
SCOPE = "mumc-r4"
BASE = "https://mumc-r4.example/fhir/"


def _ctx(*parts):
    """Ingest a shipped fixture.

    ``json.load`` then ``json.dumps`` is NOT equivalent: the project's
    ``jsonio`` refuses ``float``, so a round trip through the stdlib turns
    ``55.0`` into a TypeError. The bytes on disk are what gets ingested.
    """
    text = io.open(REPO.joinpath(*parts), encoding="utf-8").read()
    return ingest_text(text, source_scope_id=SCOPE, fhir_base_url=BASE)


def _refusal(ctx, element, expected):
    try:
        entity_for_reference(IdentityService(), ctx, element, expected)
    except ReferenceNotAPerson as exc:
        return str(exc.args[0])
    raise AssertionError("%s was MAPPED; this test exists because it must be "
                         "refused" % element)


class TheUndeclaredElementGuardFires(unittest.TestCase):
    """DR-022's guard, executed for the first time.

    Driven by ``fixtures/r4/_oracle/observation-example-bloodpressure.json``
    -- HL7's own published example, already in the corpus. It carries
    references at two elements the reviewed table does not rule on, so no
    resource had to be invented to reach this.
    """

    ORACLE = ("fixtures", "r4", "_oracle", "observation-example-bloodpressure.json")

    def test_a_reference_at_an_unruled_element_is_refused_not_defaulted(self):
        reason = _refusal(_ctx(*self.ORACLE), "Observation.performer[0]", "Practitioner")
        self.assertIn("element-not-in-reference-target-table", reason)

    def test_the_reason_names_the_element_and_the_table(self):
        """An operator must be able to tell 'nobody ruled on this element'
        from 'this data is wrong'. The first is our gap."""
        reason = _refusal(_ctx(*self.ORACLE), "Observation.performer[0]", "Practitioner")
        self.assertIn("Observation.performer", reason)
        self.assertIn("reference_target_interpretation", reason)

    def test_the_index_is_stripped_before_the_table_is_consulted(self):
        """``Observation.performer[0]`` and ``Observation.basedOn[0]`` must
        report the unindexed element, or every repeat gets its own entry in a
        table a human maintains by hand."""
        reason = _refusal(_ctx(*self.ORACLE), "Observation.basedOn[0]", "Patient")
        self.assertIn("'Observation.basedOn'", reason)

    def test_the_corpus_really_does_carry_these_elements(self):
        """Guards the test above against passing for the wrong reason. If the
        oracle fixture stops carrying a performer, the refusal would come
        from ``reference-element-absent`` instead and this file would still be
        green while testing nothing."""
        ctx = _ctx(*self.ORACLE)
        self.assertIn("Observation.performer[0]", ctx.resolved_references)
        self.assertIn("Observation.basedOn[0]", ctx.resolved_references)


class ThePipelineAmbiguityRefusalFires(unittest.TestCase):
    """The site whose message a shipped expected-outcome file quotes."""

    FIXTURE = ("fixtures", "r4", "egfr", "egfr-reference-ambiguous",
               "egfr-456-ambigref.json")
    EXPECTED = ("fixtures", "expected", "egfr", "egfr-reference-ambiguous",
                "outcome.json")

    def test_an_ambiguous_reference_is_refused_by_the_pipeline_site(self):
        reason = _refusal(_ctx(*self.FIXTURE), "Observation.subject", "Patient")
        self.assertIn("ambiguous-reference", reason)
        self.assertIn("no reviewed merge rule exists", reason)

    def test_the_stored_expected_outcome_matches_the_line_that_produced_it(self):
        """The artifact and the code must not be able to drift apart silently.

        This is the assertion that was missing: the file recorded a diagnostic
        from ``pipeline/services.py`` while every test asserting that reason
        code exercised ``identity/service.py`` under ID-R3 instead.
        """
        stored = json.loads(io.open(REPO.joinpath(*self.EXPECTED),
                                    encoding="utf-8").read())
        reason = _refusal(_ctx(*self.FIXTURE), "Observation.subject", "Patient")
        self.assertEqual(stored["diagnostic"]["reason_code"], "ambiguous-reference")
        self.assertIn(stored["diagnostic"]["reason"], reason)

    def test_this_is_not_the_identity_services_id_r3(self):
        """ID-R3 refuses discordant *candidates*; this refuses a reference the
        resolver could not pin to one target at all. Same reason code, two
        sites, two messages -- which is why asserting the code alone let one
        of them go unexecuted."""
        reason = _refusal(_ctx(*self.FIXTURE), "Observation.subject", "Patient")
        self.assertNotIn("distinct (source scope, resource type, resource id)", reason)


class TheZeroCandidateRefusalFires(unittest.TestCase):
    """``#nobody``: a contained reference with no ``contained`` array."""

    FIXTURE = ("fixtures", "r4", "egfr", "egfr-reference-unresolvable",
               "egfr-456-badref.json")

    def test_an_unresolvable_reference_yields_no_entity(self):
        reason = _refusal(_ctx(*self.FIXTURE), "Observation.subject", "Patient")
        self.assertIn("unresolved-reference", reason)

    def test_nothing_is_minted_from_an_address_that_resolved_to_nothing(self):
        """The whole point: a reference that resolved to no candidate must not
        fall back to keying on the literal text of the reference."""
        reason = _refusal(_ctx(*self.FIXTURE), "Observation.subject", "Patient")
        self.assertIn("no candidate", reason)


class TheAbsentElementHandlerFires(unittest.TestCase):
    """DR-025's handler, executed by a test for the first time.

    The error-path census's own docstring tells this story: DR-025's handler
    was "written, reviewed, recorded in a decision record, shipped in a PR,
    and raised ``TypeError`` the first time it executed". It was then fixed
    -- and the fix still had no test that ran it, which is the condition
    DR-026 says makes a fix a claim. Three passes later it was still a claim.
    """

    BASELINE = ("fixtures", "r4", "egfr", "egfr-baseline", "egfr-456.json")

    def test_an_element_the_resolver_never_saw_declines_rather_than_crashes(self):
        """``Encounter.participant`` is 0..1 and may carry a ``type`` with no
        ``individual``, which ingests as ELIGIBLE. Before DR-025 that reached
        the operator as a bare ``KeyError``."""
        reason = _refusal(_ctx(*self.BASELINE), "Observation.performer", "Practitioner")
        self.assertIn("reference-element-absent", reason)

    def test_the_reason_lists_what_resolution_did_see(self):
        """So an operator can tell 'the element is missing' from 'the element
        is there and we could not key it'."""
        reason = _refusal(_ctx(*self.BASELINE), "Observation.performer", "Practitioner")
        self.assertIn("Reference resolution saw", reason)
        self.assertIn("Observation.subject", reason)

    def test_it_declines_rather_than_raising_keyerror(self):
        """The regression DR-025 fixed, pinned at last."""
        ctx = _ctx(*self.BASELINE)
        try:
            entity_for_reference(IdentityService(), ctx, "Observation.performer",
                                 "Practitioner")
        except ReferenceNotAPerson:
            pass
        except KeyError as exc:                      # pragma: no cover
            raise AssertionError("DR-025 regressed: bare KeyError %r" % (exc,))


class TheCarriedIdentifierRefusalFires(unittest.TestCase):
    """R8b's refusal branch: a logical reference whose system is not on the
    reviewed allowlist.

    This one needs a crafted subject rather than a shipped fixture, and that
    is itself the finding -- see the census: the corpus carries exactly one
    identifier-only reference, at an element the table does not rule on.

    Note the precondition. A logical reference with no ``Reference.type``
    refuses earlier, at ``reference-target-type-unparsed``, because the type
    check runs first and an identifier-only reference has no parsed type. R8b
    is reachable here ONLY because ``type`` is set. R4 does not require it.
    """

    SYNTHETIC = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"

    def _with_subject(self, subject):
        doc = json.loads(io.open(REPO.joinpath(
            "fixtures", "r4", "egfr", "egfr-baseline", "egfr-456.json"),
            encoding="utf-8").read())
        doc["subject"] = subject
        return ingest_text(json.dumps(doc), source_scope_id=SCOPE, fhir_base_url=BASE)

    def test_a_non_allowlisted_system_is_refused_not_keyed(self):
        ctx = self._with_subject(
            {"type": "Patient",
             "identifier": {"system": "https://mumc.example/mrn", "value": "M-1"}})
        reason = _refusal(ctx, "Observation.subject", "Patient")
        self.assertIn("identifier-not-person-identifying", reason)

    def test_an_allowlisted_system_still_keys(self):
        """The control. Without it the test above passes if R8b breaks
        entirely, which is the failure it is least able to notice."""
        ctx = self._with_subject(
            {"type": "Patient",
             "identifier": {"system": self.SYNTHETIC, "value": "PN-1"}})
        entity = entity_for_reference(IdentityService(), ctx, "Observation.subject",
                                      "Patient")
        self.assertEqual(entity.rule_id, "ID-R12-identifier-keyed-person")

    def test_without_reference_type_it_never_reaches_r8b_at_all(self):
        """The precondition, asserted rather than described. R4 permits a
        logical reference with no ``type``; on one, R8b cannot fire."""
        ctx = self._with_subject(
            {"identifier": {"system": self.SYNTHETIC, "value": "PN-1"}})
        reason = _refusal(ctx, "Observation.subject", "Patient")
        self.assertIn("reference-target-type-unparsed", reason)


class TheDenominatorThatReportsAHundredPercent(unittest.TestCase):
    """Pins the gap between 'ID-Rn rules' and 'refusals an operator receives'.

    This does not require every refusal to carry an ``ID-Rn``; whether they
    should is a reviewer question (and renumbering is already an open offer).
    It requires the RATIO to stay visible, so that "15 of 15" is never again
    read as "everything is covered".
    """

    SERVICES = REPO / "src/fhir_sulo/pipeline/services.py"

    def _refusals(self):
        """(reason code, carries an ID-Rn) per ``raise ReferenceNotAPerson``.

        Parsed, not pattern-matched. The first version of this used a regex
        for ``"code",\\n "ID-Rn``, and it silently dropped
        ``target-is-not-a-person`` because a ten-line comment sits between the
        two strings. A matcher that quietly narrows its own denominator is the
        exact defect this class is here to pin, so it is not allowed to be one.
        """
        tree = ast.parse(io.open(self.SERVICES, encoding="utf-8").read())
        out = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Raise)
                    and isinstance(node.exc, ast.Call)
                    and getattr(node.exc.func, "id", "") == "ReferenceNotAPerson"
                    and node.exc.args):
                continue
            code = node.exc.args[0]
            code = code.value if isinstance(code, ast.Constant) else None
            text = " ".join(
                a.left.value if isinstance(a, ast.BinOp) and isinstance(a.left, ast.Constant)
                else (a.value if isinstance(a, ast.Constant) else "")
                for a in node.exc.args if a is not None)
            out.append((code, bool(re.search(r"\bID-R\d+\b", text))))
        return out

    def test_most_operator_facing_refusals_carry_no_rule_id(self):
        refusals = self._refusals()
        self.assertGreater(len(refusals), 6, "the AST walk found almost nothing; "
                                             "a ratio over an empty set reads as success")
        with_id = [c for c, has in refusals if has and c]
        self.assertEqual(
            sorted(with_id),
            ["person-behind-an-undereferenced-role", "target-is-not-a-person",
             "unexpected-resource-type"],
            "the set of refusals carrying an ID-Rn changed. That is fine -- but "
            "tools/error-path-census.py --rules ranges over exactly this set, "
            "so its headline now means something different and DR-031 needs "
            "updating to say what")

    def test_the_census_tool_still_exists_to_be_run(self):
        """A finding recorded only in prose is one nobody can re-measure."""
        self.assertTrue((REPO / "tools/corpus-shape-census.py").exists())
        self.assertTrue((REPO / "tools/error-path-census.py").exists())


if __name__ == "__main__":
    unittest.main()
