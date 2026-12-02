"""The refusal handlers in ``compose.py``, executed through the real pipeline.

An error-path census of ``src/fhir_sulo`` (``tools/error-path-census.py``) run
against 1106 passing tests found **192 of 304** error paths had never executed.
Most of that is defensive guards, which is fine. Two things in it were not.

**1. ``compose.py``'s ``except ReferenceNotAPerson`` had never run.**  It is
one of the two rules the module docstring says the file exists to keep -- *"an
unresolved or ambiguous reference is not a person"* -- and the fifteen tests in
``tests/contracts/identity/test_reference_target_type_fidelity.py`` all call
``entity_for_reference`` **directly**.  Nothing had ever observed what the
pipeline does with a non-person subject.

That matters because it is the implemented behaviour of **review item R13**,
which is open and which the reviewer is being asked to approve.  The evidence
for what option A actually does should come from the pipeline, not from a
unit-level helper two layers below it.  It does now:

    subject=Patient/p123   -> mapped
    subject=Device/123     -> source-only   target-is-not-a-person: ID-R15 ...
    subject=Group/123      -> source-only   target-is-not-a-person: ID-R15 ...
    subject=Location/123   -> source-only   target-is-not-a-person: ID-R15 ...

**2. The two fixtures named for that outcome do not reach it.**
``egfr-reference-ambiguous`` and ``egfr-reference-unresolvable`` are both
refused at *ingest eligibility* -- step 1 of ``run_context``, before identity
runs at all -- and are REJECTED rather than SOURCE_ONLY.  They are good tests
of a real guarantee; they are not coverage of the handler they are named after,
and that is pinned below so the two are not confused again.

Found 2026-12-01 by the error-path census.  No defect: every handler probed
behaved correctly once forced.  The gap was in what had been *observed*.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from fhir_sulo.contracts import TransformStatus  # noqa: E402
from fhir_sulo.engine.docker import EngineImage  # noqa: E402
from fhir_sulo.ingest import jsonio  # noqa: E402
from fhir_sulo.pipeline.compose import Pipeline  # noqa: E402

SCOPE = "fhir-sulo-fixtures-r4"
BASELINE = REPO / "fixtures/r4/egfr/egfr-baseline/egfr-456.json"
ENC_BASELINE = REPO / "fixtures/r4/encounter/enc-baseline/enc-9.json"


def requires_docker(test):
    if EngineImage.docker_present():
        return test
    if os.environ.get("FHIR_SULO_REQUIRE_ENGINE") == "1":
        return test          # the gate asked for real evidence; fail, don't skip
    return unittest.skipUnless(False, "docker is unavailable; A SKIP IS NOT A PASS")(test)


_PIPELINE = {}


def pipeline(family: str = "egfr") -> Pipeline:
    if family not in _PIPELINE:
        image = EngineImage()
        image.ensure_built()
        _PIPELINE[family] = Pipeline.for_family(
            family, REPO, engine=image, quality_mode="per-observation",
            source_scope_id=SCOPE)
    return _PIPELINE[family]


def _with_subject(tmp: Path, reference: str) -> Path:
    with open(BASELINE, "r", encoding="utf-8") as fh:
        resource = jsonio.loads(fh.read())
    resource["id"] = "probe-" + reference.split("/")[0].lower()
    resource["subject"] = {"reference": reference}
    path = tmp / (resource["id"] + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(jsonio.dumps(resource))
    return path


@requires_docker
class ANonPersonSubjectIsRefusedByTheWholePipeline(unittest.TestCase):
    """R13, option A as implemented. OPEN and not approved -- this test states
    what the behaviour IS, so the reviewer decides against evidence."""

    def test_a_non_person_subject_is_source_only_not_mapped(self):
        with tempfile.TemporaryDirectory() as d:
            for reference in ("Device/123", "Group/123", "Location/123"):
                with self.subTest(subject=reference):
                    outcome = pipeline().run_file(_with_subject(Path(d), reference))
                    self.assertIs(outcome.transform.status,
                                  TransformStatus.SOURCE_ONLY)
                    self.assertEqual(outcome.ntriples, ())

    def test_the_refusal_names_the_rule_and_the_type_it_refused(self):
        """A refusal an operator cannot read is not better than a crash."""
        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline().run_file(_with_subject(Path(d), "Device/123"))
        self.assertTrue(outcome.notes)
        note = outcome.notes[0]
        self.assertIn("target-is-not-a-person", note)
        self.assertIn("ID-R15", note)
        self.assertIn("Device", note)

    def test_the_refusal_can_be_written_to_a_batch(self):
        """It carries RunInputs, so the refusal reaches the store's audit trail
        rather than only the operator's terminal."""
        from fhir_sulo.pipeline.cli import batch_entry

        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline().run_file(_with_subject(Path(d), "Device/123"))
        entry = batch_entry(outcome)
        self.assertEqual(entry["status"], "source-only")
        self.assertIn("target-is-not-a-person", entry["reason"])
        self.assertTrue(entry["inputs"])

    def test_a_patient_subject_still_maps(self):
        """The control. Without it the three above pass on a pipeline that
        refuses everything."""
        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline().run_file(_with_subject(Path(d), "Patient/p123"))
        self.assertIs(outcome.transform.status, TransformStatus.MAPPED)
        self.assertTrue(outcome.ntriples)


@requires_docker
class TheAmbiguousFixturesDoNotCoverThatHandler(unittest.TestCase):
    """Pins WHICH guarantee those two fixtures actually exercise.

    Both are refused at ingest eligibility, before identity runs. Reading them
    as coverage of ``except ReferenceNotAPerson`` is how that handler went
    unexecuted while looking tested.
    """

    CASES = {
        "egfr-reference-ambiguous": "egfr-456-ambigref.json",
        "egfr-reference-unresolvable": "egfr-456-badref.json",
    }

    def test_they_are_rejected_at_eligibility_not_source_only_at_identity(self):
        for case, name in sorted(self.CASES.items()):
            with self.subTest(case=case):
                path = REPO / "fixtures/r4/egfr" / case / name
                outcome = pipeline().run_file(path)
                self.assertIs(outcome.transform.status, TransformStatus.REJECTED)
                self.assertEqual(outcome.ntriples, ())


if __name__ == "__main__":
    unittest.main()


def _with_individual(tmp: Path, reference: str) -> Path:
    with open(ENC_BASELINE, "r", encoding="utf-8") as fh:
        resource = jsonio.loads(fh.read())
    resource["id"] = "probe-" + reference.split("/")[0].lower()
    resource["participant"][0]["individual"] = {"reference": reference}
    path = tmp / (resource["id"] + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(jsonio.dumps(resource))
    return path


@requires_docker
class ARoleRefusalReachesTheOperatorSayingWhy(unittest.TestCase):
    """R13a, answered 2026-12-02, through the real pipeline.

    The refusal was already correct; its stated reason was not. ID-R15 told an
    operator "there is no person to mint" about a ``PractitionerRole``, which
    names a person by construction. Splitting it to ID-R16 is only worth doing
    if the new text actually reaches the operator and the batch line, so that
    is what is checked here rather than the raise site.
    """

    def test_a_practitioner_role_participant_is_source_only(self):
        """Option A, unchanged: refused, no target graph."""
        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline("encounter").run_file(
                _with_individual(Path(d), "PractitionerRole/pr1"))
        self.assertIs(outcome.transform.status, TransformStatus.SOURCE_ONLY)
        self.assertEqual(outcome.ntriples, ())

    def test_the_note_names_id_r16_and_the_hop_not_taken(self):
        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline("encounter").run_file(
                _with_individual(Path(d), "PractitionerRole/pr1"))
        self.assertTrue(outcome.notes)
        note = outcome.notes[0]
        self.assertIn("ID-R16", note)
        self.assertIn(".practitioner", note)
        self.assertNotIn("ID-R15", note)
        # The text must not promise a human either: PractitionerRole.practitioner
        # is 0..1 in R4 and this pipeline does not dereference it, so it cannot
        # know. The first version of this message asserted one was there.
        self.assertIn("neither confirms nor denies", note)
        self.assertNotIn("a human IS reachable", note)

    def test_the_batch_line_carries_the_new_reason_code(self):
        """An operator triaging a batch sorts on reason_code. If the split
        stopped at the exception it would not have been worth making."""
        from fhir_sulo.pipeline.cli import batch_entry

        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline("encounter").run_file(
                _with_individual(Path(d), "PractitionerRole/pr1"))
        entry = batch_entry(outcome)
        self.assertEqual(entry["status"], "source-only")
        self.assertIn("person-behind-an-undereferenced-role", entry["reason"])
        self.assertNotIn("target-is-not-a-person", entry["reason"])

    def test_a_practitioner_participant_still_maps(self):
        """The control, again. A refusal test on a pipeline that refuses
        everything proves nothing."""
        with tempfile.TemporaryDirectory() as d:
            outcome = pipeline("encounter").run_file(
                _with_individual(Path(d), "Practitioner/c7"))
        self.assertIs(outcome.transform.status, TransformStatus.MAPPED)
        self.assertTrue(outcome.ntriples)
