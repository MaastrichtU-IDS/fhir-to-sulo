"""``validated_profiles`` names profiles that were CHECKED and PASSED.

R9a found that it meant "declared and recognised": a resource could claim
``vitalsigns`` with nothing enforcing it, and a test asserted exactly that
using an *eGFR*.  The fix added real constraint checking -- and closed only
half of the expression.  ``ingest/ingest.py`` read::

    validated = sorted(set(m.validated_profiles(rtype)) | conformant)

``Manifest.validated_profiles`` takes the resource *type* and returns every
profile pinned ``role: "validated"``.  For Observation that is ``vitalsigns``.
It never looks at the resource.  So on 982068b::

    Observation-egfr-a.json   declared=()   validated=('Observation', 'vitalsigns')

An eGFR that *declares* vitalsigns is rejected on ``vs-cat``.  The same eGFR
that stays silent was credited with it.  Rejected for claiming it, awarded it
for saying nothing.

Found 2026-11-30 by the third adversarial review of PR #1.  DR-023.
"""

import unittest

from fhir_sulo.ingest import ingest_file

VITALSIGNS = "http://hl7.org/fhir/StructureDefinition/vitalsigns"
EGFR_NO_PROFILE = "fixtures/multi-source/mumc-r4/Observation-egfr-a.json"
BP_DECLARES_VITALSIGNS = "fixtures/r4/bp/bp-component-omitted/bp-1.json"


class ValidatedMeansChecked(unittest.TestCase):
    def test_an_egfr_that_declares_nothing_is_not_credited_with_vitalsigns(self):
        ctx = ingest_file(EGFR_NO_PROFILE)
        self.assertEqual(tuple(ctx.declared_profiles), ())
        self.assertNotIn(VITALSIGNS, ctx.validated_profiles)

    def test_a_resource_that_declares_and_passes_keeps_the_credit(self):
        """The fix must not over-correct into reporting nothing."""
        ctx = ingest_file(BP_DECLARES_VITALSIGNS)
        self.assertIn(VITALSIGNS, ctx.declared_profiles)
        self.assertIn(VITALSIGNS, ctx.validated_profiles)

    def test_the_base_profile_is_still_reported(self):
        """Structural source validation does check it, so it is not a claim
        about nothing -- and dropping it would be over-correction."""
        ctx = ingest_file(EGFR_NO_PROFILE)
        self.assertIn("http://hl7.org/fhir/StructureDefinition/Observation",
                      ctx.validated_profiles)

    def test_no_profile_with_enforceable_constraints_is_awarded_undeclared(self):
        """The general rule, not just the vitalsigns instance of it."""
        from fhir_sulo.ingest.manifest import default_manifest
        from fhir_sulo.ingest.profile_conformance import enforceable_profiles

        m = default_manifest()
        ctx = ingest_file(EGFR_NO_PROFILE)
        enforceable = enforceable_profiles(m, "Observation")
        for profile in ctx.validated_profiles:
            if profile in ctx.declared_profiles:
                continue
            with self.subTest(profile=profile):
                self.assertFalse(
                    enforceable.get(profile),
                    "%s has enforceable constraints and was not declared, so nothing "
                    "ran them against this resource" % profile)
