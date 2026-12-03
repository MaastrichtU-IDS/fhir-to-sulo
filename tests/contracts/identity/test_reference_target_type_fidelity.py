"""A reference keys on the type it POINTS AT, not the type it was expected to.

``ReferenceEvidence.target_resource_type`` was written by the reference
resolver (``ingest/references.py:197,221``) and read **nowhere**.  The identity
bridge substituted ``expected_type`` -- what the element is *supposed* to point
at -- for the type it actually points at::

    resource_type=expected_type,                          # services.py:199
    IdentityRequest(ev.raw_reference, (expected_type,), ...)

Both sides of ID-R5's type check therefore came from the same value, so the
rule could not fire on any pipeline path.  Observed on 982068b, through the
real pipeline, scope ``mumc-r4``::

    Patient/123       -> person-fed66683cfc082719cfff8fe69a46558
    Device/123        -> person-fed66683cfc082719cfff8fe69a46558
    Group/123         -> person-fed66683cfc082719cfff8fe69a46558
    Practitioner/123  -> person-fed66683cfc082719cfff8fe69a46558
    Location/123      -> person-fed66683cfc082719cfff8fe69a46558

all with ``key_inputs["resource_type"] == "Patient"``, so nothing in the
emitted lineage named the type the reference really had.

``Observation.subject`` targets Patient | Group | Device | Location in R4 and
``Encounter.participant.individual`` targets Practitioner | PractitionerRole |
RelatedPerson, so none of those rows is malformed input.  A device measurement
became a named human.

Found 2026-11-30 by the third adversarial review of PR #1, after DR-014..021
had each been closed.  DR-022.
"""

import copy
import unittest

from fhir_sulo.identity import IdentityService
from fhir_sulo.identity.person_index import PersonIdentifierIndex
from fhir_sulo.ingest import ingest_resource, jsonio
from fhir_sulo.pipeline.services import ReferenceNotAPerson, entity_for_reference

BSN = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"
EGFR = "fixtures/r4/egfr/egfr-baseline/egfr-456.json"
ENC = "fixtures/r4/encounter/enc-baseline/enc-9.json"
SCOPE = "mumc-r4"
BASE = "https://mumc.example/fhir/"


def _load(path):
    with open(path, "r", encoding="utf-8") as fh:
        return jsonio.loads(fh.read())


def _index(*resources):
    return PersonIdentifierIndex.build(
        list(resources), scope_id=SCOPE, allowlist={BSN: BSN})


def _subject(svc, reference):
    r = copy.deepcopy(_load(EGFR))
    r["id"] = "probe"
    r["subject"] = {"reference": reference}
    ctx = ingest_resource(r, source_scope_id=SCOPE, fhir_base_url=BASE)
    return entity_for_reference(svc, ctx, "Observation.subject", "Patient")


def _logical_subject(svc, declared_type, value="900001"):
    """A logical reference: Reference.type + Reference.identifier, no address."""
    r = copy.deepcopy(_load(EGFR))
    r["id"] = "probe"
    ref = {"identifier": {"system": BSN, "value": value}}
    if declared_type is not None:
        ref["type"] = declared_type
    r["subject"] = ref
    ctx = ingest_resource(r, source_scope_id=SCOPE, fhir_base_url=BASE)
    return entity_for_reference(svc, ctx, "Observation.subject", "Patient")


def _individual(svc, reference):
    r = copy.deepcopy(_load(ENC))
    r["id"] = "probe"
    r["participant"][0]["individual"] = {"reference": reference}
    ctx = ingest_resource(r, source_scope_id=SCOPE, fhir_base_url=BASE)
    return entity_for_reference(
        svc, ctx, "Encounter.participant[0].individual", "Practitioner")


class ADeviceIsNotTheSamePersonAsAPatient(unittest.TestCase):
    """C1. The over-merge, on the record-address path and the index path."""

    def test_a_device_subject_does_not_become_the_patient_of_the_same_id(self):
        svc = IdentityService()
        patient = _subject(svc, "Patient/123")
        with self.assertRaises(ReferenceNotAPerson) as caught:
            _subject(svc, "Device/123")
        self.assertNotEqual(getattr(caught.exception, "entity_iri", None),
                            patient.entity_iri)

    def test_a_device_subject_does_not_inherit_a_patients_person_number(self):
        """The worst form: the device gets a national person number."""
        svc = IdentityService(person_index=_index(
            {"resourceType": "Patient", "id": "123",
             "identifier": [{"system": BSN, "value": "900001"}]}))
        patient = _subject(svc, "Patient/123")
        self.assertEqual(patient.rule_id, "ID-R12-identifier-keyed-person")
        with self.assertRaises(ReferenceNotAPerson):
            _subject(svc, "Device/123")

    def test_every_non_person_subject_target_is_refused(self):
        """All of these are CONFORMANT R4 and none of them is a person."""
        svc = IdentityService()
        for ref in ("Device/123", "Group/123", "Location/123"):
            with self.subTest(reference=ref):
                with self.assertRaises(ReferenceNotAPerson):
                    _subject(svc, ref)

    def test_a_patient_subject_still_resolves(self):
        """The fix must not refuse the case the pipeline exists to serve."""
        self.assertTrue(_subject(IdentityService(), "Patient/p123").entity_iri)


class WhoeverIsInTheClinicianSlotIsKeyedAsThemselves(unittest.TestCase):
    """C2 and C3. Over-merge, and the RelatedPerson under-merge beside it."""

    def test_a_patient_in_the_clinician_slot_is_not_that_practitioner(self):
        """On 982068b this returned the practitioner's IRI, person number and
        all. A Patient is not a legal participant.individual target in R4, so
        the refusal is ID-R5 rather than a second person."""
        svc = IdentityService(person_index=_index(
            {"resourceType": "Practitioner", "id": "c7",
             "identifier": [{"system": BSN, "value": "777777"}]}))
        practitioner = _individual(svc, "Practitioner/c7")
        self.assertEqual(practitioner.rule_id, "ID-R12-identifier-keyed-person")
        with self.assertRaises(ReferenceNotAPerson) as caught:
            _individual(svc, "Patient/c7")
        self.assertEqual(caught.exception.reason_code, "unexpected-resource-type")

    def test_a_related_person_clinician_is_a_person_and_is_found_in_the_index(self):
        """C3, the under-merge. RelatedPerson is a legal target here in R4,
        PERSON_RESOURCE_TYPES indexes it, and the lookup key was never once
        'RelatedPerson' -- so the entry could not be reached and one human
        got a second IRI."""
        svc = IdentityService(person_index=_index(
            {"resourceType": "RelatedPerson", "id": "rp1",
             "identifier": [{"system": BSN, "value": "555555"}]},
            {"resourceType": "Practitioner", "id": "c9",
             "identifier": [{"system": BSN, "value": "555555"}]}))
        related = _individual(svc, "RelatedPerson/rp1")
        practitioner = _individual(svc, "Practitioner/c9")
        self.assertEqual(related.rule_id, "ID-R12-identifier-keyed-person")
        self.assertEqual(related.entity_iri, practitioner.entity_iri)

    def test_a_device_in_the_clinician_slot_is_not_a_person(self):
        with self.assertRaises(ReferenceNotAPerson):
            _individual(IdentityService(), "Device/c7")


class TheKeyRecordsTheTypeTheReferenceReallyHad(unittest.TestCase):
    """C4. Without this the lineage shows a clean Patient derivation."""

    def test_key_inputs_carry_the_actual_target_type(self):
        """Record-address keying, so resource_type IS a key input here.
        It read "Practitioner" for a RelatedPerson reference before, which is
        what made the over-merge invisible to anyone reading the lineage."""
        got = _individual(IdentityService(), "RelatedPerson/rp2")
        self.assertEqual(got.key_inputs.get("resource_type"), "RelatedPerson")

    def test_same_id_different_type_are_different_people(self):
        """RelatedPerson/x and Practitioner/x are two humans, not one."""
        svc = IdentityService()
        self.assertNotEqual(_individual(svc, "RelatedPerson/x").entity_iri,
                            _individual(svc, "Practitioner/x").entity_iri)


class ThePipelineCanActuallyReachIDR5(unittest.TestCase):
    """C5. The rule existed and was unreachable from every production path."""

    def test_a_type_mismatch_is_refused_with_a_reason_a_reader_can_act_on(self):
        with self.assertRaises(ReferenceNotAPerson) as caught:
            _subject(IdentityService(), "Device/123")
        self.assertIn(caught.exception.reason_code,
                      ("target-is-not-a-person", "unexpected-resource-type"))
        self.assertIn("Device", str(caught.exception))


class TheSameClaimWrittenTwoWaysGetsTheSameAnswer(unittest.TestCase):
    """DR-025. The logical-reference path kept the whole DR-022 defect.

    ``services.py`` called ``_target_rule`` for the person types and never
    ``_person_target_type``, and the resolver recorded ``Reference.type`` in a
    note only -- so ``logical_type`` was always ``expected_type``. Observed on
    2b56915, with an index holding Patient/123's person number::

        reference="Device/123"                      -> REFUSED
        {"type": "Device", "identifier": {...}}     -> person-39e69ed5…

    Both are the same assertion about the same human. One was refused and the
    other returned that human's national person number to a device. The index
    lookup is not even involved: ID-R12 keys on the identifier alone, so the
    only thing standing between a Device and a person was a type check that
    this branch never ran.
    """

    def setUp(self):
        self.svc = IdentityService(person_index=_index(
            {"resourceType": "Patient", "id": "123",
             "identifier": [{"system": BSN, "value": "900001"}]}))

    def test_a_logical_patient_reference_still_resolves(self):
        got = _logical_subject(self.svc, "Patient")
        self.assertEqual(got.rule_id, "ID-R12-identifier-keyed-person")

    def test_the_two_spellings_of_one_claim_agree(self):
        """Whatever the answer is, it must not depend on the spelling."""
        for declared in ("Device", "Group", "Location"):
            with self.subTest(declared_type=declared):
                with self.assertRaises(ReferenceNotAPerson) as logical:
                    _logical_subject(self.svc, declared)
                with self.assertRaises(ReferenceNotAPerson) as literal:
                    _subject(self.svc, "%s/123" % declared)
                self.assertEqual(logical.exception.reason_code,
                                 literal.exception.reason_code)

    def test_a_logical_non_person_does_not_get_a_persons_number(self):
        patient = _logical_subject(self.svc, "Patient")
        for declared in ("Device", "Group", "Location", "Practitioner"):
            with self.subTest(declared_type=declared):
                with self.assertRaises(ReferenceNotAPerson) as caught:
                    _logical_subject(self.svc, declared)
                self.assertNotEqual(getattr(caught.exception, "entity_iri", None),
                                    patient.entity_iri)

    def test_an_illegal_logical_target_is_ID_R5_not_ID_R15(self):
        """Practitioner is not a legal Observation.subject target at all."""
        with self.assertRaises(ReferenceNotAPerson) as caught:
            _logical_subject(self.svc, "Practitioner")
        self.assertEqual(caught.exception.reason_code, "unexpected-resource-type")

    def test_a_logical_reference_with_no_type_is_refused_not_defaulted(self):
        """Defaulting to the expected type is how this went wrong twice."""
        with self.assertRaises(ReferenceNotAPerson) as caught:
            _logical_subject(self.svc, None)
        self.assertEqual(caught.exception.reason_code, "reference-target-type-unparsed")
