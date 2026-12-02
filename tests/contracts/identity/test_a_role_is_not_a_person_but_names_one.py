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
        self.assertIn(".practitioner", text)
        self.assertIn("dereference", text)
        self.assertIn("PractitionerRole/pr1", text)

    def test_the_reason_does_not_promise_a_human_either(self):
        """The overcorrection, pinned so it cannot come back.

        The first version of this message said "a human IS reachable --
        PractitionerRole.practitioner names them". R4 makes that reference
        OPTIONAL (0..1), so a conformant PractitionerRole may name nobody,
        and this pipeline does not dereference it and cannot tell. Swapping
        ID-R15's unconditional "there is no person" for an unconditional
        "there is a person" is not a fix -- it is the same defect pointing
        the other way, and it shipped. Found by adversarial review 2026-12-02.

        What the text may claim is that we did not look. Nothing stronger.
        """
        text = str(_refusal(_individual, IdentityService(), "PractitionerRole/pr1"))
        self.assertIn("neither confirms nor denies", text)
        self.assertIn("0..1", text,
                      "the optionality is the whole reason the strong claim is "
                      "unavailable; if it is not stated the text reads as a promise")
        for promise in ("a human IS reachable", "names them", "by construction"):
            with self.subTest(promise=promise):
                self.assertNotIn(promise, text)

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


class TheTableActuallyDrivesTheBehaviour(unittest.TestCase):
    """The gap an adversarial review found on 2026-12-02, and the only one of
    its findings that was structural rather than textual.

    Replacing the policy lookup in ``_target_rule`` with a hardcoded
    ``("PractitionerRole",)`` passes **1139 of 1139** tests. Every test above
    asserts that PractitionerRole is refused under ID-R16, and every one of
    them keeps passing when the reviewed table is cut out of the circuit
    entirely.

    That matters more than it first looks. The whole governance story of this
    pipeline is that ``policies/identity-policy.v1.json`` is the reviewed
    artifact and the code obeys it -- the reviewer reads the table, and the
    table decides. A suite that cannot tell the difference between obeying
    the table and agreeing with it by coincidence is not evidence for that
    story; it just happens to be consistent with it.

    These tests therefore assert the LINK, not the value: change the table,
    and the behaviour must change with it. They are the tests that fail under
    a hardcoded list.
    """

    def _service_with(self, **table_edits):
        """An IdentityService whose reference-target table has been edited."""
        from fhir_sulo.policy import PolicyBundle

        bundle = PolicyBundle.load()
        identity = copy.deepcopy(dict(bundle.identity))
        entry = identity["reference_target_interpretation"]["elements"][
            "Encounter.participant.individual"]
        entry.update(table_edits)
        return IdentityService(policy=PolicyBundle(
            identity=identity,
            code_interpretation=bundle.code_interpretation,
            participation_type=bundle.participation_type,
            unit=bundle.unit,
            source_dir=bundle.source_dir))

    def test_moving_a_type_into_the_role_list_changes_the_refusal(self):
        """RelatedPerson resolves today. Declared a role, it must stop."""
        svc = self._service_with(
            person_denoting=["Practitioner"],
            person_behind_an_undereferenced_role=["PractitionerRole", "RelatedPerson"])
        exc = _refusal(_individual, svc, "RelatedPerson/rp1")
        self.assertEqual(exc.reason_code, "person-behind-an-undereferenced-role")

    def test_emptying_the_role_list_sends_it_back_to_id_r15(self):
        """With no role list, PractitionerRole must fall through to ID-R15.
        Under a hardcoded list it stays ID-R16 and this fails."""
        svc = self._service_with(person_behind_an_undereferenced_role=[])
        exc = _refusal(_individual, svc, "PractitionerRole/pr1")
        self.assertEqual(exc.reason_code, "target-is-not-a-person")

    def test_adding_a_type_to_person_denoting_lets_it_resolve(self):
        """The table can also turn minting ON. Without this the two above are
        satisfied by code that refuses everything the table mentions."""
        svc = self._service_with(
            person_denoting=["Practitioner", "RelatedPerson", "PractitionerRole"],
            person_behind_an_undereferenced_role=[])
        self.assertTrue(_individual(svc, "PractitionerRole/pr1").entity_iri)
