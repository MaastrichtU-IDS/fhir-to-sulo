"""A resource the renderer cannot render is a REFUSAL, not a traceback.

Two defects, one shape.  ``compose.run_context`` grew handlers so that a
designed refusal reaches an operator as a batch line with a reason instead of
an exception out of a mapping run.  Both of the paths below walked past that.

**1. The DR-025 handler could not run.**  It was written as::

    return PipelineOutcome(
        source=context, family=self.family.name,
        transform=_ineligible(TransformStatus.REJECTED, reason, **identity_keys),
        ntriples=(), notes=(reason,))

``ntriples`` is a *property* of ``PipelineOutcome``, not a field, so the
handler raised ``TypeError: __init__() got an unexpected keyword argument
'ntriples'`` the first time it executed -- replacing one traceback with a less
informative one.  It also omitted ``inputs=``, so even constructed it would
have made ``batch_entry`` raise "outcome carries no RunInputs".  No test had
ever executed the handler, so 1097 green tests said nothing about it.

**2. An unrenderable resource was batch-fatal.**  ``FhirRdfRenderer`` refuses
an element outside the pinned table rather than dropping its content -- which
is correct, and is why ``Observation.focus`` never silently attached a fetal
measurement to the mother.  But the refusal arrived as ``ManifestError`` out
of ``ingest_resource``, which ``compose.run_file`` calls outside any handler
(compose.py:213) and ``cli._run_files`` calls inside a list comprehension.
Observed on 2d6b5a1, through the real operator CLI::

    $ ... cli batch --family egfr --out focus-batch.jsonl a-ok b-focus c-ok
    ManifestError: element Observation.focus is not in the pinned element table
    $ ls focus-batch.jsonl
    ls: focus-batch.jsonl: No such file or directory

``a-ok`` was mapped and discarded, ``c-ok`` was never attempted, and no batch
file was written.  Ten conformant R4 Observation elements trigger it: focus,
effectiveTiming, valueBoolean, valueInteger, valueRange, valueRatio,
valueSampledData, valueTime, valueDateTime, valuePeriod.

The guarantee is unchanged: nothing is dropped silently and no target graph is
produced.  Only the delivery changes -- REJECTED with a reason an operator can
read, in the audit trail, with the rest of the batch intact.  WHICH of the ten
to pin, and what each means as a SULO quantity, is review item R15 and is not
decided here.

Found 2026-12-01 by the fifth adversarial pass, inside the fix for DR-025.
"""

import unittest
from pathlib import Path
from unittest import mock

from fhir_sulo.contracts import EligibilityOutcome, TransformStatus
from fhir_sulo.identity.service import PolicyInconsistent
from fhir_sulo.ingest.ingest import ingest_text
from fhir_sulo.pipeline.compose import Pipeline

SCOPE = "fhir-sulo-fixtures-r4"
EGFR = "fixtures/r4/egfr/egfr-baseline/egfr-456.json"

TPL = """{"resourceType":"Observation","id":"probe","meta":{"versionId":"1"},
"status":"final","code":{"coding":[{"system":"http://loinc.org","code":"33914-3"}]},
"subject":{"reference":"Patient/p123"},%s}"""

QTY = ('"valueQuantity":{"value":55.0,"unit":"mL/min/1.73 m2",'
       '"system":"http://unitsofmeasure.org","code":"mL/min/{1.73_m2}"}')
WHEN = '"effectiveDateTime":"2026-09-02T14:00:00Z"'

#: Every one of these is conformant R4 and outside the pinned element table.
UNPINNED = {
    "focus": '%s,%s,"focus":[{"reference":"Patient/fetus-1"}]' % (WHEN, QTY),
    "effectiveTiming": '"effectiveTiming":{"event":["2026-09-02T14:00:00Z"]},%s' % QTY,
    "valueInteger": '%s,"valueInteger":7' % WHEN,
    "valueBoolean": '%s,"valueBoolean":true' % WHEN,
    "valueRange": '%s,"valueRange":{"low":{"value":50,"unit":"mL/min"},'
                  '"high":{"value":60,"unit":"mL/min"}}' % WHEN,
    "valueRatio": '%s,"valueRatio":{"numerator":{"value":1},'
                  '"denominator":{"value":2}}' % WHEN,
    "valueDateTime": '%s,"valueDateTime":"2026-09-02T14:00:00Z"' % WHEN,
    "valuePeriod": '%s,"valuePeriod":{"start":"2026-09-02T14:00:00Z"}' % WHEN,
    "valueTime": '%s,"valueTime":"14:00:00"' % WHEN,
    "valueSampledData": '%s,"valueSampledData":{"origin":{"value":0},"period":1,'
                        '"dimensions":1,"data":"1 2 3"}' % WHEN,
}


class AnUnrenderableResourceIsRejectedNotRaised(unittest.TestCase):

    def test_focus_is_rejected_with_a_reason_rather_than_raising(self):
        ctx = ingest_text(TPL % UNPINNED["focus"], source_scope_id=SCOPE)
        self.assertIs(ctx.eligibility, EligibilityOutcome.REJECTED)
        self.assertIn("Observation.focus", ctx.eligibility_reason)

    def test_every_unpinned_element_is_rejected_not_raised(self):
        for name, frag in sorted(UNPINNED.items()):
            with self.subTest(element=name):
                ctx = ingest_text(TPL % frag, source_scope_id=SCOPE)
                self.assertIs(ctx.eligibility, EligibilityOutcome.REJECTED)

    def test_a_rejected_resource_still_carries_the_facts_its_key_needs(self):
        """Without these the batch line cannot be written and the refusal is
        invisible to the store -- which is the point of rejecting rather than
        crashing."""
        ctx = ingest_text(TPL % UNPINNED["focus"], source_scope_id=SCOPE)
        self.assertTrue(ctx.canonical_url)
        self.assertTrue(ctx.source_json_digest)
        self.assertTrue(ctx.renderer_id)
        self.assertEqual(ctx.source_scope_id, SCOPE)
        self.assertEqual(ctx.rdf_graph, "")

    def test_the_refusal_names_the_element_it_refused(self):
        """Source fidelity: not dropped, and not anonymous either."""
        ctx = ingest_text(TPL % UNPINNED["valueRange"], source_scope_id=SCOPE)
        self.assertIn("valueRange", ctx.eligibility_reason)

    def test_an_unrenderable_resource_produces_no_target_graph(self):
        ctx = ingest_text(TPL % UNPINNED["focus"], source_scope_id=SCOPE)
        self.assertEqual(ctx.rdf_graph, "")
        self.assertEqual(dict(ctx.resolved_references), {})
        self.assertEqual(ctx.validated_profiles, ())

    def test_a_renderable_resource_is_untouched(self):
        with open(EGFR, "r", encoding="utf-8") as fh:
            ctx = ingest_text(fh.read(), source_scope_id=SCOPE)
        self.assertIs(ctx.eligibility, EligibilityOutcome.ELIGIBLE)
        self.assertTrue(ctx.rdf_graph)

    def test_an_unknown_resource_type_still_raises(self):
        """Not every refusal is a rejection. A resourceType outside the pinned
        set is a caller error -- the pilot was asked to do something it has no
        maps for -- not a fact about a resource it was asked to map."""
        with self.assertRaises(ValueError):
            ingest_text('{"resourceType":"Appointment","id":"x"}',
                        source_scope_id=SCOPE)


class TheRefusalHandlersActuallyExecute(unittest.TestCase):
    """Each of these would have passed vacuously as an ``assertRaises``."""

    def _pipeline(self):
        return Pipeline.for_family("egfr", Path("."), quality_mode="per-observation",
                                   source_scope_id=SCOPE)

    def test_the_policy_inconsistent_handler_returns_an_outcome(self):
        p = self._pipeline()
        with mock.patch.object(type(p.family), "resolve",
                               side_effect=PolicyInconsistent("probe: contradictory")):
            outcome = p.run_file(Path(EGFR))
        self.assertIs(outcome.transform.status, TransformStatus.REJECTED)
        self.assertIn("identity-policy-inconsistent",
                      outcome.transform.rejection_reason)

    def test_the_policy_inconsistent_outcome_can_be_written_to_a_batch(self):
        """It omitted ``inputs=``, so ``batch_entry`` raised 'no RunInputs'."""
        from fhir_sulo.pipeline.cli import batch_entry

        p = self._pipeline()
        with mock.patch.object(type(p.family), "resolve",
                               side_effect=PolicyInconsistent("probe: contradictory")):
            outcome = p.run_file(Path(EGFR))
        entry = batch_entry(outcome)
        self.assertEqual(entry["status"], "rejected")
        self.assertIn("identity-policy-inconsistent", entry["reason"])
        self.assertTrue(entry["inputs"])


if __name__ == "__main__":
    unittest.main()
