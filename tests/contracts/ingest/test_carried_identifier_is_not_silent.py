"""A person identifier dropped during keying must leave a trace.

`Reference.reference` and `Reference.identifier` are both legal together, and
that is the ordinary shape of a cross-organisation reference. Only the address
is used for keying, so a carried national person number -- the one piece of
evidence that would reunify this record with another source's -- was discarded
with nothing recording it. Demonstrated by the re-review of 2b56915:

    mumc-r4    subject={"reference":"Patient/123","identifier":{BSN,"900001"}}
                 -> person-fed66683…   ID-R1, keyed on the address
    radboud-r4 subject={"reference":"Patient/777","identifier":{BSN,"900001"}}
                 -> person-30ef6675…   ID-R1
    the identifier-only spelling of the same BSN
                 -> person-39e69ed5…

Three IRIs, one human. The identity policy's own `accepted_merge_evidence`
says "A reference carries exactly one FHIR Identifier whose system is listed"
and names R8b the primary cross-system identity rule -- with no exclusion for
references that also carry an address.

**Keying is deliberately unchanged here.** Whether the address should win over
a carried person identifier is a reviewed decision (**R14**, open), and
settling it by silence is what this test exists to prevent. DR-025.
"""

import unittest

from fhir_sulo.ingest.references import ReferenceResolver

BSN = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"


def _resolve(ref):
    return ReferenceResolver().resolve(
        ref, source_element="Observation.subject", expected_type="Patient")


class ACarriedIdentifierIsRecorded(unittest.TestCase):
    def test_an_identifier_beside_an_address_is_noted(self):
        got = _resolve({"reference": "Patient/123",
                        "identifier": {"system": BSN, "value": "900001"}})
        self.assertTrue(any("R14" in n for n in got.evidence.notes),
                        "the carried identifier vanished without a note: %r"
                        % (got.evidence.notes,))
        self.assertTrue(any("900001" in n for n in got.evidence.notes))

    def test_keying_is_unchanged_until_r14_is_answered(self):
        """The note must not quietly become a merge rule."""
        got = _resolve({"reference": "Patient/123",
                        "identifier": {"system": BSN, "value": "900001"}})
        self.assertIsNone(got.evidence.identifier_system)
        self.assertIsNone(got.evidence.identifier_value)

    def test_an_ordinary_reference_gains_no_such_note(self):
        got = _resolve({"reference": "Patient/123"})
        self.assertFalse([n for n in got.evidence.notes if "R14" in n])

    def test_an_absolute_reference_with_an_identifier_is_noted_too(self):
        got = _resolve({"reference": "https://fhir.example/Patient/123",
                        "identifier": {"system": BSN, "value": "900001"}})
        self.assertTrue(any("R14" in n for n in got.evidence.notes))
