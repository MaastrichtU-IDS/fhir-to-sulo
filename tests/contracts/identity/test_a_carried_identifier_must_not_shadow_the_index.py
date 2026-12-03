"""The trap waiting for whoever implements R14 option B.

``IdentityService._allowlisted_person_identifiers`` consults the person index
only in the branch where the candidate carries **no identifier at all**
(``identity/service.py``, ``if not system or not value``). A candidate that
carries an identifier takes the other path, and if that identifier is not on
the reviewed allowlist the candidate contributes nothing and the person falls
back to the record address.

Today that is unreachable, because ``pipeline/services.py`` never sets the
identifier fields on the address path (R14, DR-030). The moment anyone passes
the carried identifier through -- which is what option B is -- it becomes
reachable, and the first thing it does is **lose** reunification that works
today. Measured 2026-12-03 in a detached worktree, index loaded, Patient/123
carrying the synthetic person number 900001::

                                baseline                 3-line option B
    address only                ID-R12 person-39e69ed5   ID-R12 person-39e69ed5
    address + NON-allowlisted   ID-R12 person-39e69ed5   ID-R1  person-fed66683
    address + allowlisted       ID-R12 person-39e69ed5   ID-R12 person-39e69ed5
    address + CONFLICTING       ID-R12 person-39e69ed5   ID-R12 person-d304d16b

Row two is the common row: an MRN, a visit number, a local record number --
the ordinary content of ``Reference.identifier`` on a cross-organisation
reference. It is R14's own defect running backwards, introduced by R14's own
fix, and **1154 of 1158 tests pass with it live** because no shipped fixture
carries a reference of that shape.

So this file pins the trap at the level where it lives, so that whoever
implements B meets it rather than discovers it. These tests assert the CURRENT
behaviour of the service, which is a defect waiting to happen rather than a
defect today; each says what to do when it fails.

Found 2026-12-03 by independent review of DR-030. R14 is OPEN.
"""

import unittest

from fhir_sulo.identity import IdentityService
from fhir_sulo.identity.person_index import PersonIdentifierIndex
from fhir_sulo.identity.types import IdentityRequest, ReferenceEvidence, SourceScope

SYN = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"
MRN = "https://hospital.example/mrn"      # conformant, ordinary, NOT allowlisted
SCOPE = "mumc-r4"


def _service():
    patient = {"resourceType": "Patient", "id": "123",
               "identifier": [{"system": SYN, "value": "900001"}]}
    index = PersonIdentifierIndex.build([patient], scope_id=SCOPE,
                                        allowlist={SYN: SYN})
    return IdentityService(person_index=index)


def _resolve(svc, **identifier_fields):
    evidence = ReferenceEvidence(
        evidence_id="Observation.subject", kind="literal-reference",
        source_scope=SourceScope(scope_id=SCOPE),
        resource_type="Patient", resource_id="123",
        canonical_url="https://mumc.example/fhir/Patient/123",
        **identifier_fields)
    outcome = svc.resolve(IdentityRequest(
        "Patient/123", ("Patient",), (evidence,), entity_kind="person",
        referring_resource_url="https://example.org/Observation/probe"))
    assert outcome.is_resolved, outcome.reason
    return outcome.unwrap()


class TheIndexIsWhatReunifiesToday(unittest.TestCase):
    """The control. Without it the rest proves nothing."""

    def test_an_address_with_no_identifier_reaches_the_index(self):
        got = _resolve(_service())
        self.assertEqual(got.rule_id, "ID-R12-identifier-keyed-person")
        self.assertEqual(got.key_inputs["identifier_value"], "900001")


class ACarriedIdentifierTakesTheOtherBranch(unittest.TestCase):
    """The trap, asserted as the service's current behaviour."""

    def test_a_non_allowlisted_carried_identifier_shadows_the_index(self):
        """If this ever passes, someone has fixed the trap -- rewrite this
        file to assert the fix, do not delete it."""
        got = _resolve(_service(), identifier_system=MRN, identifier_value="A77")
        self.assertEqual(
            got.rule_id, "ID-R1-single-candidate",
            "the index is now consulted despite a carried non-allowlisted "
            "identifier; R14 option B may be safe to implement as costed")
        self.assertNotIn("identifier_value", got.key_inputs)

    def test_an_allowlisted_carried_identifier_is_unaffected(self):
        """Bounds the trap: it is the NON-allowlisted case that breaks."""
        got = _resolve(_service(), identifier_system=SYN, identifier_value="900001")
        self.assertEqual(got.rule_id, "ID-R12-identifier-keyed-person")

    def test_a_carried_identifier_conflicting_with_the_index_wins_silently(self):
        """R14 option C's case, and it IS detectable whenever an index is
        loaded. The reference says 999999, the index says 900001, and the
        reference wins under the same rule id as agreement would."""
        agreeing = _resolve(_service(), identifier_system=SYN,
                            identifier_value="900001")
        conflicting = _resolve(_service(), identifier_system=SYN,
                               identifier_value="999999")
        self.assertNotEqual(agreeing.entity_iri, conflicting.entity_iri)
        self.assertEqual(agreeing.rule_id, conflicting.rule_id,
                         "a rule now distinguishes the conflicting case; R14 "
                         "option C may have been implemented")


class TheCorpusCannotSeeAnyOfThis(unittest.TestCase):
    """Why the suite did not catch the regression, pinned as a fact."""

    def test_no_fixture_carries_both_an_address_and_an_identifier(self):
        import json
        import os
        repo = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))))
        fixtures = os.path.join(repo, "fixtures")
        self.assertTrue(os.path.isdir(fixtures), fixtures)
        files, both = 0, []

        def walk(node, path, origin):
            if isinstance(node, dict):
                if "reference" in node and "identifier" in node:
                    both.append((origin, path))
                for k, v in node.items():
                    walk(v, path + "." + k, origin)
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    walk(v, "%s[%d]" % (path, i), origin)

        for root, _dirs, names in os.walk(fixtures):
            for name in sorted(names):
                if not name.endswith(".json"):
                    continue
                full = os.path.join(root, name)
                try:
                    with open(full, "r", encoding="utf-8") as fh:
                        doc = json.load(fh)
                except ValueError:
                    continue
                files += 1
                walk(doc, "", os.path.relpath(full, repo))

        self.assertGreater(files, 50, "the fixture walk found almost nothing; "
                                      "a ratio over an empty set reads as success")
        self.assertEqual(
            both, [],
            "a fixture now exercises this shape. That is good -- but DR-030's "
            "'no IRI in the corpus moves' no longer holds, and the R14 "
            "measurements need retaking")


if __name__ == "__main__":
    unittest.main()
