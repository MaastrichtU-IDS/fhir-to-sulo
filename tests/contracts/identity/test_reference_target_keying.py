"""The key triple comes from the reference's TARGET, not from string surgery.

Three false merges found by adversarial review on 2026-10-04, all reachable
through the shipped pipeline and all silent -- status ``mapped``, no note:

1. ``resource_id = ev.resolved_target.rsplit("/", 1)[-1]`` turned
   ``Patient/123/_history/2`` into the id ``"2"``, so a versioned reference
   to patient 123 was attributed to **patient 2**. Not merely a merge: a
   misattribution.
2. An absolute reference to ANOTHER server was keyed in the ingesting
   source's scope, so ``https://radboud.example/fhir/Patient/987`` and the
   local ``Patient/987`` became one person.
3. ``Pipeline.run_file`` ingested for itself with no scope, so DR-014's fix
   reached ``run_context`` and stopped short of the path operators use.

``references.py`` had parsed type, id, version and server base all along and
discarded them into prose. Re-deriving identity by parsing a display string is
the mistake DR-011 already named once.

These are BEHAVIOURAL guards. The source-level one they replace
(``test_no_module_constant_is_used_for_scoping_any_more``) checks for a
substring, and review demonstrated a regression that keeps the substring,
reintroduces the bug, and passes 630 tests.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path

from fhir_sulo.identity import IdentityService
from fhir_sulo.ingest import ingest_file
from fhir_sulo.pipeline.services import ReferenceNotAPerson, entity_for_reference

REPO = Path(__file__).resolve().parents[3]
BASE = json.loads((REPO / "fixtures/r4/egfr/egfr-baseline/egfr-456.json").read_text())


def person_iri(reference, scope_id="mumc-r4"):
    doc = dict(BASE)
    doc["subject"] = {"reference": reference}
    path = os.path.join(tempfile.mkdtemp(), "o.json")
    Path(path).write_text(json.dumps(doc), encoding="utf-8")
    context = ingest_file(path, source_scope_id=scope_id)
    return entity_for_reference(
        IdentityService(), context, "Observation.subject", "Patient").entity_iri


class AVersionedReferenceNamesThePersonNotTheVersion(unittest.TestCase):
    def test_it_is_the_same_person_as_the_unversioned_reference(self):
        """A record version does not make a new person."""
        self.assertEqual(person_iri("Patient/123/_history/2"), person_iri("Patient/123"))

    def test_it_is_not_the_patient_whose_id_equals_the_version(self):
        """The defect: Patient/123/_history/2 resolved to patient "2"."""
        self.assertNotEqual(person_iri("Patient/123/_history/2"), person_iri("Patient/2"))

    def test_two_versions_of_one_patient_are_one_person(self):
        self.assertEqual(person_iri("Patient/123/_history/1"),
                         person_iri("Patient/123/_history/7"))

    def test_the_version_is_kept_as_lineage(self):
        doc = dict(BASE)
        doc["subject"] = {"reference": "Patient/123/_history/2"}
        path = os.path.join(tempfile.mkdtemp(), "o.json")
        Path(path).write_text(json.dumps(doc), encoding="utf-8")
        context = ingest_file(path, source_scope_id="mumc-r4")
        evidence = context.resolved_references["Observation.subject"].evidence
        self.assertEqual(evidence.target_version_id, "2")
        self.assertEqual(evidence.target_resource_id, "123")


class AReferenceIntoAnotherServerIsRefused(unittest.TestCase):
    def test_it_does_not_key_in_the_ingesting_sources_scope(self):
        """Keying it locally asserts their Patient/987 and ours are one
        person -- the unrecorded cross-source merge the policy refuses."""
        with self.assertRaises(ReferenceNotAPerson) as caught:
            person_iri("https://radboud.example/fhir/Patient/987")
        self.assertEqual(caught.exception.reason_code, "cross-server-reference-unscoped")

    def test_a_reference_to_the_pinned_server_still_resolves(self):
        """The guard must not refuse ordinary absolute references."""
        self.assertEqual(person_iri("https://fhir.example/Patient/987"),
                         person_iri("Patient/987"))


class _Stop(Exception):
    """Stops run_file once the recorder has seen the call."""


class RunFileHonoursThePipelinesScope(unittest.TestCase):
    """Behavioural, through the entry point operators actually use."""

    def _scope(self, path, scope_id):
        from fhir_sulo.pipeline.services import source_context

        return source_context(Path(path), source_scope_id=scope_id).source_scope_id

    def test_two_sources_do_not_collapse_through_the_run_file_path(self):
        a = self._scope("fixtures/multi-source/mumc-r4/Observation-egfr-a.json", "mumc-r4")
        b = self._scope("fixtures/multi-source/radboud-r4/Observation-egfr-b.json",
                        "radboud-r4")
        self.assertNotEqual(a, b)

    def test_run_file_hands_its_scope_and_base_to_ingest(self):
        """Behavioural, not a source-text match.

        This replaces an ``inspect.getsource`` assertion looking for the
        literal ``source_scope_id=self.source_scope_id``. A guard that reads
        the source passes whenever the text survives and fails whenever it is
        merely reworded -- it tracks spelling, not behaviour (DR-021, DR-024).
        Here the real ``source_context`` is replaced by a recorder, so the
        test observes the arguments ``run_file`` actually passes.
        """
        from unittest import mock

        from fhir_sulo.pipeline import compose

        pipeline = object.__new__(compose.Pipeline)
        object.__setattr__(pipeline, "source_scope_id", "radboud-umc")
        object.__setattr__(pipeline, "fhir_base_url", "https://radboud.example/fhir/")
        seen = {}

        def recorder(path, **kwargs):
            seen.update(kwargs)
            raise _Stop()

        with mock.patch.object(compose, "source_context", recorder):
            with self.assertRaises(_Stop):
                compose.Pipeline.run_file(pipeline, Path("irrelevant.json"))

        self.assertEqual(seen.get("source_scope_id"), "radboud-umc")
        self.assertEqual(seen.get("fhir_base_url"), "https://radboud.example/fhir/")

    def test_the_operator_cli_can_set_the_scope_and_the_index(self):
        """Without these the only cross-system rule can never fire from the
        operator path, and two hospitals' Patient/123 stay one person."""
        import argparse
        import contextlib
        import io

        from fhir_sulo.pipeline.cli import main

        for sub in ("map", "batch"):
            with self.subTest(subcommand=sub):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
                    main([sub, "--help"])
                printed = buf.getvalue()
                self.assertIn("--source-scope", printed)
                self.assertIn("--person-index", printed)




class ContainedResourcesAreNotLookedUpInTheIndex(unittest.TestCase):
    """DR-020. A contained resource has no existence outside its container.

    The index lookup used the raw scope and raw resource id, not the
    effective container-scoped key the service uses everywhere else, so a
    contained ``#p-inline`` matched a TOP-LEVEL ``Patient/p-inline`` and the
    two fused -- on a coincidence of ids, not on evidence.
    """

    SYN = "https://w3id.org/ontostart/fhir2sulo/synthetic/person-number"

    def _service(self):
        from fhir_sulo.identity.person_index import PersonIdentifierIndex

        index = PersonIdentifierIndex.build(
            [{"resourceType": "Patient", "id": "p-inline",
              "identifier": [{"system": self.SYN, "value": "900001"}]}],
            scope_id="mumc", allowlist=[self.SYN])
        return IdentityService(person_index=index)

    def _resolve(self, kind, container=None):
        from fhir_sulo.identity import IdentityRequest, ReferenceEvidence, SourceScope

        evidence = ReferenceEvidence(
            evidence_id="e", kind=kind,
            source_scope=SourceScope("mumc", "https://mumc.example/fhir/"),
            resource_type="Patient", resource_id="p-inline", container_url=container)
        outcome = self._service().resolve(
            IdentityRequest("ref", ("Patient",), (evidence,), entity_kind="person"))
        self.assertTrue(outcome.is_resolved, getattr(outcome, "reason", None))
        return outcome.unwrap()

    def test_a_contained_resource_does_not_fuse_with_a_top_level_record(self):
        top = self._resolve("literal-reference")
        contained = self._resolve("contained", "https://mumc.example/fhir/Observation/o1")
        self.assertNotEqual(top.entity_iri, contained.entity_iri)

    def test_the_contained_one_keys_under_its_container(self):
        contained = self._resolve("contained", "https://mumc.example/fhir/Observation/o1")
        self.assertEqual(contained.rule_id, "ID-R8-contained-scoped-to-its-container")

    def test_the_top_level_one_still_keys_on_the_identifier(self):
        """The fix must not switch the index off for records it does cover."""
        self.assertEqual(self._resolve("literal-reference").rule_id,
                         "ID-R12-identifier-keyed-person")


class TheCanonicalUrlNamesTheSourceItCameFrom(unittest.TestCase):
    """DR-020. It was built from the PINNED manifest's base, so every source
    produced the same URL for one resource id -- and that URL is a graph key
    input and the replacement slot."""

    def _url(self, path, **kw):
        return ingest_file(path, **kw).canonical_url

    def test_two_sources_give_two_canonical_urls(self):
        a = self._url("fixtures/multi-source/mumc-r4/Observation-egfr-a.json",
                      source_scope_id="mumc-r4", fhir_base_url="https://mumc.example/fhir/")
        b = self._url("fixtures/multi-source/radboud-r4/Observation-egfr-b.json",
                      source_scope_id="radboud-r4",
                      fhir_base_url="https://radboud.example/fhir/")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith("https://mumc.example/fhir/"), a)

    def test_the_default_is_the_pinned_base_so_nothing_re_keys(self):
        self.assertTrue(
            self._url("fixtures/multi-source/mumc-r4/Observation-egfr-a.json")
            .startswith("https://fhir.example/"))

    def test_the_operator_cli_can_set_it(self):
        import contextlib
        import io

        from fhir_sulo.pipeline.cli import main

        for sub in ("map", "batch"):
            with self.subTest(subcommand=sub):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
                    main([sub, "--help"])
                self.assertIn("--fhir-base", buf.getvalue())


class TheOperatorPathRefusesToGuessTheSource(unittest.TestCase):
    """DR-021. The policy declares multi-source; defaulting the scope fuses.

    The library default stays, for fixtures and tests. The OPERATOR path
    refuses, because that is where being wrong costs something: without a
    scope every source keys alike and two systems holding Patient/123 become
    one person, silently.
    """

    FIXTURE = "fixtures/r4/egfr/egfr-baseline/egfr-456.json"

    def test_the_cli_refuses_without_a_source_scope(self):
        from fhir_sulo.pipeline.cli import main

        with self.assertRaises(SystemExit) as caught:
            main(["map", "--family", "egfr", self.FIXTURE])
        message = str(caught.exception)
        self.assertIn("--source-scope is required", message)
        self.assertIn("multi-source", message)

    def test_the_refusal_is_driven_by_the_policy_not_hardcoded(self):
        """Set the policy to single-source and the refusal must lift."""
        import copy
        from unittest import mock

        from fhir_sulo.policy import PolicyBundle

        base = PolicyBundle.load()
        identity = copy.deepcopy(dict(base.identity))
        identity["reference_scope"]["deployment_mode"] = "single-source"
        import dataclasses

        single = dataclasses.replace(base, identity=identity)
        with mock.patch.object(PolicyBundle, "load", classmethod(lambda cls: single)):
            from fhir_sulo.pipeline import cli

            # Reaches the engine rather than the refusal; EngineUnavailable or
            # a real run are both fine, SystemExit about the scope is not.
            try:
                cli._run_files("egfr", [], __import__("pathlib").Path("."), None, None)
            except SystemExit as exc:  # pragma: no cover - only on regression
                self.fail("refused under single-source policy: %s" % exc)
            except Exception:
                pass

    def test_the_library_default_still_works_for_fixtures(self):
        """Tests and fixtures must not need a scope they do not have."""
        from fhir_sulo.ingest import ingest_file

        self.assertTrue(ingest_file(self.FIXTURE).source_scope_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
