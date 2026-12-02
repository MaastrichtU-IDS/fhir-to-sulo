"""R13a. Two refusals that were one, because they are not the same refusal.

``_person_target_type`` used to answer one question -- is this target type in
``person_denoting``? -- and give every "no" the same reason code::

    ID-R15 target-is-not-a-person
      Observation.subject -> Device/123          no human exists
      Observation.subject -> Group/123           no human exists
      Observation.subject -> Location/123        no human exists
      Encounter.participant.individual
                          -> PractitionerRole/r1 A HUMAN EXISTS

The last row is the odd one and the text made it a lie. A ``PractitionerRole``
names a human: ``PractitionerRole.practitioner`` points at them. We refuse it
because this pilot does not dereference that hop, which is a limit of **this
pipeline**, not a fact about the operator's data. Told
``target-is-not-a-person`` about a conformant ``PractitionerRole``, an
operator's correct next move is to go looking for a defect in a source that
does not have one.

R13 was answered by the reviewer on 2026-12-02: option A, refuse. R13a with
it: split the reason code. **The outcome is deliberately unchanged** -- still
refused, still no person minted, because minting one from a role resource
would give a role's identity to a human, the OntoClean error R8a corrected
(DR-010). Only the stated reason moved, and the tests below pin both halves:
that the new code fires, and that it did not quietly start resolving.

DR-029.
"""

import copy
import unittest

from fhir_sulo.identity import IdentityService
from fhir_sulo.ingest import ingest_resource, jsonio
from fhir_sulo.pipeline.services import ReferenceNotAPerson, entity_for_reference

ENC = "fixtures/r4/encounter/enc-baseline/enc-9.json"
EGFR = "fixtures/r4/egfr/egfr-baseline/egfr-456.json"
SCOPE = "mumc-r4"
BASE = "https://mumc.example/fhir/"


def _load(path):
    with open(path, "r", encoding="utf-8") as fh:
        return jsonio.loads(fh.read())


def _individual(svc, reference):
    r = copy.deepcopy(_load(ENC))
    r["id"] = "probe"
    r["participant"][0]["individual"] = {"reference": reference}
    ctx = ingest_resource(r, source_scope_id=SCOPE, fhir_base_url=BASE)
    return entity_for_reference(
        svc, ctx, "Encounter.participant[0].individual", "Practitioner")


def _subject(svc, reference):
    r = copy.deepcopy(_load(EGFR))
    r["id"] = "probe"
    r["subject"] = {"reference": reference}
    ctx = ingest_resource(r, source_scope_id=SCOPE, fhir_base_url=BASE)
    return entity_for_reference(svc, ctx, "Observation.subject", "Patient")


def _refusal(fn, svc, reference):
    try:
        fn(svc, reference)
    except ReferenceNotAPerson as exc:
        return exc
    raise AssertionError("%s was resolved, not refused" % reference)


class TheNewRuleActuallyFires(unittest.TestCase):
    """DR-026's rule: a branch with no test that executes it is a claim."""

    def test_a_practitioner_role_is_refused_as_id_r16(self):
        exc = _refusal(_individual, IdentityService(), "PractitionerRole/pr1")
        self.assertEqual(exc.reason_code, "person-behind-an-undereferenced-role")
        self.assertIn("ID-R16", str(exc))

    def test_the_reason_names_the_hop_we_declined_to_take(self):
        """The operator's actual question is "why not?", and the answer is
        not "there is nobody there"."""
        exc = _refusal(_individual, IdentityService(), "PractitionerRole/pr1")
        text = str(exc)
        self.assertIn("PractitionerRole.practitioner", text)
        self.assertIn("dereference", text)
        self.assertIn("PractitionerRole/pr1", text)

    def test_the_reason_does_not_claim_there_is_no_human(self):
        """The whole defect, stated as a test. If this assertion ever has to
        be removed, the reason code has drifted back into a falsehood."""
        exc = _refusal(_individual, IdentityService(), "PractitionerRole/pr1")
        self.assertNotIn("target-is-not-a-person", str(exc))
        self.assertNotIn("ID-R15", str(exc))
        self.assertNotIn("no person to mint", str(exc))


class TheOtherRefusalIsUnchanged(unittest.TestCase):
    """The control. Without it the split could have renamed every refusal."""

    def test_a_device_group_or_location_is_still_id_r15(self):
        svc = IdentityService()
        for reference in ("Device/123", "Group/123", "Location/123"):
            with self.subTest(subject=reference):
                exc = _refusal(_subject, svc, reference)
                self.assertEqual(exc.reason_code, "target-is-not-a-person")
                self.assertIn("ID-R15", str(exc))

    def test_the_two_reason_codes_are_distinct(self):
        """An operator filtering a batch on reason_code must be able to tell
        "your data names no person" from "we did not look"."""
        svc = IdentityService()
        self.assertNotEqual(
            _refusal(_subject, svc, "Device/123").reason_code,
            _refusal(_individual, svc, "PractitionerRole/pr1").reason_code)


class TheSplitChangedNothingButTheReason(unittest.TestCase):
    """R13 option A, still in force. The risk in splitting a refusal is that
    one half stops refusing."""

    def test_a_practitioner_role_still_mints_no_person(self):
        with self.assertRaises(ReferenceNotAPerson):
            _individual(IdentityService(), "PractitionerRole/pr1")

    def test_a_practitioner_still_resolves(self):
        """The person-denoting path is untouched."""
        got = _individual(IdentityService(), "Practitioner/c7")
        self.assertTrue(got.entity_iri)

    def test_a_related_person_still_resolves(self):
        """R13b, previously answered: RelatedPerson IS person-denoting."""
        got = _individual(IdentityService(), "RelatedPerson/rp1")
        self.assertTrue(got.entity_iri)

    def test_a_role_and_a_practitioner_of_the_same_id_are_not_merged(self):
        """The failure this refusal exists to prevent, stated directly:
        PractitionerRole/x must never key as Practitioner/x's human."""
        svc = IdentityService()
        practitioner = _individual(svc, "Practitioner/x")
        exc = _refusal(_individual, svc, "PractitionerRole/x")
        self.assertIsNone(getattr(exc, "entity_iri", None))
        self.assertTrue(practitioner.entity_iri)


class TheTableAndTheCodeAgree(unittest.TestCase):
    """A role list that overlaps person_denoting would make the order of two
    `if` statements decide whether a human is minted."""

    def _table(self):
        import json
        from pathlib import Path
        repo = Path(__file__).resolve().parents[3]
        policy = json.loads(
            (repo / "policies/identity-policy.v1.json").read_text(encoding="utf-8"))
        return policy["reference_target_interpretation"]["elements"]

    def test_no_type_is_both_a_person_and_a_role_we_decline(self):
        for element, rule in self._table().items():
            with self.subTest(element=element):
                overlap = (set(rule.get("person_behind_an_undereferenced_role") or ())
                           & set(rule["person_denoting"]))
                self.assertEqual(overlap, set(), "%s: %s" % (element, overlap))

    def test_every_declared_role_type_is_a_legal_target(self):
        """Otherwise the table states a refusal that can never fire."""
        for element, rule in self._table().items():
            with self.subTest(element=element):
                self.assertTrue(
                    set(rule.get("person_behind_an_undereferenced_role") or ())
                    <= set(rule["fhir_r4_targets"]))
