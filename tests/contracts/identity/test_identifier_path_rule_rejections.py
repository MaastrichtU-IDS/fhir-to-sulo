"""ID-R10 and ID-R11 on the IDENTIFIER-keyed path, executed.

``IdentityService`` implements the same two rejections twice: once in
``_resolve_on_record_address`` (service.py:270, 278) and once in
``_resolve_on_identifier`` (service.py:419, 422).  An error-path census against
1106 passing tests found the first pair executing and **the second pair never
running at all** -- 10 of 12 rule-bearing rejection sites covered, and the two
misses were the identifier-path twins.

That asymmetry is the exact shape of DR-022 and DR-025: one spelling of a rule
tested, its sibling branch carrying whatever it carries.  On those two
occasions the sibling was broken.  Here it is **not** -- both handlers build the
right rejection with the right rule id and reason code.  The defect was in what
had been observed, not in the code.

ID-R12 keys on the identifier alone and the identity policy calls R8b *"the
primary cross-system identity rule"*, so this is not a quiet corner: it is the
path a national person number takes.  A rule that decides whether a person IRI
is minted, on that path, should not be a rule nothing has ever produced.

Found 2026-12-01 by ``tools/error-path-census.py``.
"""

import copy
import unittest

from fhir_sulo.identity import IdentityService
from fhir_sulo.identity import service as identity_service
from fhir_sulo.identity.person_index import PersonIdentifierIndex
from fhir_sulo.ingest import ingest_resource, jsonio
from fhir_sulo.pipeline.services import ReferenceNotAPerson, entity_for_reference

BSN = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"
SCOPE = "mumc-r4"
BASE = "https://mumc.example/fhir/"
EGFR = "fixtures/r4/egfr/egfr-baseline/egfr-456.json"


def _context():
    with open(EGFR, "r", encoding="utf-8") as fh:
        resource = jsonio.loads(fh.read())
    resource["id"] = "probe"
    resource["subject"] = {"reference": "Patient/p123"}
    return ingest_resource(resource, source_scope_id=SCOPE, fhir_base_url=BASE)


def _service():
    index = PersonIdentifierIndex.build(
        [{"resourceType": "Patient", "id": "p123",
          "identifier": [{"system": BSN, "value": "900001"}]}],
        scope_id=SCOPE, allowlist={BSN: BSN})
    return IdentityService(person_index=index)


class TheIdentifierPathIsReallyTheOneUnderTest(unittest.TestCase):
    """The control. Without it the two tests below could be exercising the
    record-address path and reporting it as the identifier path."""

    def test_the_resolution_is_identifier_keyed(self):
        entity = entity_for_reference(_service(), _context(),
                                      "Observation.subject", "Patient")
        self.assertEqual(entity.rule_id, "ID-R12-identifier-keyed-person")


class TheIdentifierPathRejectsRatherThanCrashing(unittest.TestCase):
    """Force ``_entity_kind_segment`` to fail *on that path* and check the
    handler builds a rejection an audit trail can carry."""

    def _forced(self, exception):
        service, context = _service(), _context()
        real = identity_service.IdentityService._entity_kind_segment

        def boom(self, kind):
            raise exception("probe: forced on the identifier path")

        identity_service.IdentityService._entity_kind_segment = boom
        try:
            with self.assertRaises(ReferenceNotAPerson) as caught:
                entity_for_reference(service, context,
                                     "Observation.subject", "Patient")
            return caught.exception
        finally:
            identity_service.IdentityService._entity_kind_segment = real

    def test_an_undeclared_entity_kind_is_id_r10(self):
        exc = self._forced(ValueError)
        self.assertEqual(exc.reason_code, "undeclared-entity-kind")

    def test_a_self_contradictory_policy_is_id_r11(self):
        """Not the caller's fault. Blaming the request's entity_kind for a
        policy that contradicts itself would be the wrong diagnosis, in the
        audit trail -- which is why these are two rules and not one."""
        exc = self._forced(identity_service.PolicyInconsistent)
        self.assertEqual(exc.reason_code, "identity-policy-inconsistent")

    def test_the_two_rules_are_not_the_same_rejection(self):
        self.assertNotEqual(self._forced(ValueError).reason_code,
                            self._forced(identity_service.PolicyInconsistent).reason_code)


if __name__ == "__main__":
    unittest.main()
