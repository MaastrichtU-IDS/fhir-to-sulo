"""R14: the identity SERVICE already does what the policy says. The bridge doesn't.

REVIEW-REQUEST R14 presents three options for a reference that carries both
``Reference.reference`` and ``Reference.identifier`` -- the ordinary shape of a
cross-organisation reference -- as though all three were unbuilt. Measured on
``c73f271``, that framing is wrong in a way that matters to the reviewer, and
this file pins what is actually true so the ruling is made against evidence
rather than against a summary.

**The policy says B.** ``reference_scope.accepted_merge_evidence`` reads *"A
reference carries exactly one FHIR Identifier whose system is listed in
person_identifying_identifier_systems"* -- with no exclusion for a reference
that also carries an address -- and calls R8b *"the primary cross-system
identity rule"*.

**``IdentityService`` already implements B.** Hand it evidence carrying both an
address and an allowlisted identifier and it keys on the identifier under
ID-R12, ignoring scope and address, exactly as the policy states.

**``pipeline/services.py`` withholds the identifier from it.** The
``ReferenceEvidence`` built on the address path sets ``resource_type``,
``resource_id``, ``canonical_url`` and ``resource_version_id`` and leaves
``identifier_system``/``identifier_value`` unset. ``ingest/references.py``
likewise sets them only on the identifier-only path; on the address path the
carried identifier reaches a note and nothing else. So ID-R12 is unreachable
from any reference that has an address, and no ID-Rn rule says so.

Three spellings of one human, through ``ingest`` + the identity bridge::

    mumc-r4    {"reference":"Patient/123","identifier":{syn,"900001"}}
                 -> person-fed66683cfc082719cfff8fe69a46558   ID-R1
    radboud-r4 {"reference":"Patient/777","identifier":{syn,"900001"}}
                 -> person-ff406d43592fbd86b5b743ca258facfd   ID-R1
    mumc-r4    {"type":"Patient","identifier":{syn,"900001"}}
                 -> person-39e69ed5eeace2cbc2e0f28ed5026299   ID-R12

Three IRIs. Hand the SAME identifier to the service directly and all three
collapse to ``person-39e69ed5…`` -- the third row's IRI -- under ID-R12.

**So option B is three added lines, not an architecture.** Measured in a
throwaway worktree on 2026-12-03: set ``identifier_system``/``_value`` from the
carried identifier at the two literal-reference sites in ``ingest`` and pass
them through at the one construction site in the bridge. Result: the three IRIs
above become one, and **one test fails across 975** -- the deliberate pin in
``tests/contracts/ingest/test_carried_identifier_is_not_silent.py`` that exists
to make exactly this change visible. 733 contract tests and 242 integration
tests against the live engine were otherwise unaffected, and no shipped fixture
carries a reference of this shape at all (0 of them, scanned).

**Nothing here changes keying.** R14 is open and is the reviewer's. What this
file prevents is the gap being re-described as a design trade-off when it is
one layer declining to pass evidence to the layer the policy points at.

DR-030. Raised 2026-12-03 while picking R14 up for review.
"""

import copy
import unittest

from fhir_sulo.identity import IdentityService
from fhir_sulo.identity.types import IdentityRequest, ReferenceEvidence, SourceScope
from fhir_sulo.ingest import ingest_resource, jsonio
from fhir_sulo.pipeline.services import entity_for_reference
from fhir_sulo.policy import PolicyBundle

SYN = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"
EGFR = "fixtures/r4/egfr/egfr-baseline/egfr-456.json"


def _egfr():
    with open(EGFR, "r", encoding="utf-8") as fh:
        return jsonio.loads(fh.read())


def _through_the_bridge(subject, scope="mumc-r4"):
    """ingest -> identity bridge, the path a real resource takes."""
    resource = copy.deepcopy(_egfr())
    resource["id"] = "probe"
    resource["subject"] = subject
    ctx = ingest_resource(resource, source_scope_id=scope,
                          fhir_base_url="https://%s.example/fhir/" % scope)
    return entity_for_reference(IdentityService(), ctx, "Observation.subject", "Patient")


def _straight_to_the_service(**evidence_fields):
    """The same facts, handed to IdentityService without the bridge."""
    evidence = ReferenceEvidence(
        evidence_id="Observation.subject",
        source_scope=SourceScope(scope_id=evidence_fields.pop("scope", "mumc-r4")),
        **evidence_fields)
    outcome = IdentityService().resolve(IdentityRequest(
        "probe", ("Patient",), (evidence,), entity_kind="person",
        referring_resource_url="https://example.org/Observation/probe"))
    assert outcome.is_resolved, outcome.reason
    return outcome.unwrap()


class TheServiceKeysOnACarriedIdentifierAlready(unittest.TestCase):
    """ID-R12 does not require the identifier to arrive alone."""

    def test_an_identifier_beside_an_address_keys_under_id_r12(self):
        got = _straight_to_the_service(
            kind="literal-reference", resource_type="Patient", resource_id="123",
            canonical_url="https://mumc.example/fhir/Patient/123",
            identifier_system=SYN, identifier_value="900001")
        self.assertEqual(got.rule_id, "ID-R12-identifier-keyed-person")
        self.assertEqual(got.key_inputs["identifier_system"], SYN)
        self.assertEqual(got.key_inputs["identifier_value"], "900001")

    def test_it_keys_on_neither_the_address_nor_the_scope(self):
        """Two sources, two record addresses, one human -> one IRI."""
        mumc = _straight_to_the_service(
            kind="literal-reference", resource_type="Patient", resource_id="123",
            canonical_url="https://mumc.example/fhir/Patient/123",
            scope="mumc-r4", identifier_system=SYN, identifier_value="900001")
        radboud = _straight_to_the_service(
            kind="literal-reference", resource_type="Patient", resource_id="777",
            canonical_url="https://radboud.example/fhir/Patient/777",
            scope="radboud-r4", identifier_system=SYN, identifier_value="900001")
        self.assertEqual(mumc.entity_iri, radboud.entity_iri)

    def test_it_agrees_with_the_identifier_only_spelling(self):
        """The same claim written two ways must get the same answer. The
        service does that; it is the bridge that makes the two differ."""
        with_address = _straight_to_the_service(
            kind="literal-reference", resource_type="Patient", resource_id="123",
            canonical_url="https://mumc.example/fhir/Patient/123",
            identifier_system=SYN, identifier_value="900001")
        logical = _straight_to_the_service(
            kind="logical-identifier", resource_type="Patient", resource_id="",
            identifier_system=SYN, identifier_value="900001")
        self.assertEqual(with_address.entity_iri, logical.entity_iri)


class TheBridgeNeverLetsItGetThere(unittest.TestCase):
    """The gap, stated as behaviour rather than as a code reading."""

    SUBJECT = {"reference": "Patient/123",
               "identifier": {"system": SYN, "value": "900001"}}

    def test_the_address_wins_and_the_identifier_is_not_a_key_input(self):
        got = _through_the_bridge(self.SUBJECT)
        self.assertEqual(got.rule_id, "ID-R1-single-candidate")
        self.assertNotIn("identifier_system", got.key_inputs)
        self.assertNotIn("identifier_value", got.key_inputs)
        self.assertEqual(got.key_inputs["resource_id"], "123")

    def test_the_two_spellings_of_one_human_disagree(self):
        """The whole of R14 in one assertion."""
        addressed = _through_the_bridge(self.SUBJECT)
        logical = _through_the_bridge(
            {"type": "Patient", "identifier": {"system": SYN, "value": "900001"}})
        self.assertNotEqual(addressed.entity_iri, logical.entity_iri)
        self.assertEqual(logical.rule_id, "ID-R12-identifier-keyed-person")

    def test_two_sources_one_human_three_iris(self):
        mumc = _through_the_bridge(self.SUBJECT, scope="mumc-r4")
        radboud = _through_the_bridge(
            {"reference": "Patient/777",
             "identifier": {"system": SYN, "value": "900001"}}, scope="radboud-r4")
        logical = _through_the_bridge(
            {"type": "Patient", "identifier": {"system": SYN, "value": "900001"}})
        self.assertEqual(
            3, len({mumc.entity_iri, radboud.entity_iri, logical.entity_iri}),
            "R14 has been answered or keying has moved; this file and "
            "REVIEW-REQUEST R14 both need rewriting, not relaxing")

    def test_the_rule_set_has_a_hole_exactly_where_r14_is(self):
        """Every other place this pipeline declines to use evidence has an
        ID-Rn behind it. This one has a code comment.

        The rule set covers an identifier WITHOUT an address (``ID-R14``,
        which is a different thing from review item R14 -- see the note at the
        foot of this file) and an address without an identifier (``ID-R1``).
        A reference carrying BOTH is in neither, and ``ID-R14``'s own ``when``
        rules itself out of it in so many words: *"has no resource address"*.
        That precondition is the clearest evidence available that the
        both-case was in view and left unwritten.
        """
        rules = PolicyBundle.load().identity.get("resolution_rules") or ()
        by_id = {str(r.get("rule_id", "")): r for r in rules}

        identifier_rule = by_id["ID-R14-identifier-not-person-identifying"]
        self.assertIn("no resource address", identifier_rule["when"].lower(),
                      "ID-R14 no longer excludes the address-present case, so "
                      "the hole this test describes has moved")

        covers_both = [
            rid for rid, rule in by_id.items()
            if "address" in str(rule.get("when", "")).lower()
            and "identifier" in str(rule.get("when", "")).lower()
            and "no resource address" not in str(rule.get("when", "")).lower()]
        self.assertEqual(
            covers_both, [],
            "a rule now covers a reference carrying both; review item R14 may "
            "have been answered, in which case this test should state the rule "
            "rather than its absence")


class ThePolicyStillSaysTheOtherThing(unittest.TestCase):
    """If the policy text is ever narrowed to match the code, that is an
    ANSWER to R14 (option A) and must be recorded as one, not as a tidy-up."""

    def test_the_merge_evidence_condition_does_not_exclude_an_address(self):
        scope = PolicyBundle.load().identity["reference_scope"]
        entries = [e for e in scope["accepted_merge_evidence"]
                   if e["evidence_id"] == "person-identifying-business-identifier"]
        self.assertEqual(len(entries), 1)
        when = entries[0]["when"].lower()
        self.assertIn("carries exactly one fhir identifier", when)
        for exclusion in ("no reference.reference", "without an address",
                          "only when the reference has no address"):
            self.assertNotIn(exclusion, when)

    def test_the_discrepancy_is_recorded_in_the_policy_itself(self):
        """Not only in this docstring. A gap that lives in a test file is a
        gap the next person reading the policy will not see."""
        scope = PolicyBundle.load().identity["reference_scope"]
        note = str(scope.get("accepted_merge_evidence_r14_gap", ""))
        self.assertIn("R14", note)
        self.assertIn("pipeline/services.py", note)


# A note on the numbering, because it caught this file out while it was being
# written: identity rule ``ID-R14`` and review item ``R14`` are unrelated and
# collide. ``ID-R15``/``R15`` collide too. An offer to renumber the review
# items is outstanding and unanswered; until it is taken, read every bare
# "R14" in this repository as the REVIEW ITEM and every "ID-R14" as the rule.


if __name__ == "__main__":
    unittest.main()
