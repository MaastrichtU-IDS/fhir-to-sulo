"""One human at two hospitals becomes one person, through the real pipeline.

This is R8b demonstrated rather than unit-tested. Everything up to now proved
the identity service would key on an identifier if handed one; nothing proved
the pipeline could get there from FHIR JSON on disk, because the corpus had no
Patient resources and only one source.

The scenario, from ``fixtures/multi-source/``:

    mumc-r4     Patient/123  person number 900001   eGFR 61.5
    radboud-r4  Patient/987  person number 900001   eGFR 55.0
    radboud-r4  Patient/555  person number 900009   eGFR 72.0

``Patient/123`` and ``Patient/987`` share nothing but the person number. The
two eGFR results must attach to ONE person; ``Patient/555`` must stay someone
else.
"""

from __future__ import annotations

import contextlib
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from fhir_sulo.contracts import TransformStatus  # noqa: E402
from fhir_sulo.engine.docker import EngineImage  # noqa: E402
from fhir_sulo.identity.cli import allowlist_from_policy  # noqa: E402
from fhir_sulo.identity.person_index import PersonIdentifierIndex  # noqa: E402
from fhir_sulo.ingest import ingest_file  # noqa: E402
from fhir_sulo.pipeline.compose import Pipeline  # noqa: E402

CORPUS = REPO / "fixtures/multi-source"
SOURCES = {"mumc-r4": CORPUS / "mumc-r4", "radboud-r4": CORPUS / "radboud-r4"}
PERSON = re.compile(r"<(https://w3id\.org/ontostart/fhir2sulo/person-[0-9a-f]{32})>")

_IMAGE = None


def image():
    global _IMAGE
    if _IMAGE is None:
        _IMAGE = EngineImage()
        _IMAGE.ensure_built()
    return _IMAGE


def build_index() -> PersonIdentifierIndex:
    allow = allowlist_from_policy()
    index = PersonIdentifierIndex.empty()
    for scope_id, path in SOURCES.items():
        index = index.merged_with(
            PersonIdentifierIndex.from_directory(path, scope_id=scope_id, allowlist=allow))
    return index


def run(scope_id: str, observation: Path, index) -> str:
    """Map one Observation under its own source scope. Returns the person IRI."""
    pipe = Pipeline.for_family("egfr", REPO, engine=image(),
                               quality_mode="per-observation", person_index=index)
    context = ingest_file(str(observation), source_scope_id=scope_id)
    out = pipe.run_context(context)
    assert out.transform.status is TransformStatus.MAPPED, out.transform.status
    people = set(PERSON.findall("\n".join(out.transform.target_quads)))
    assert len(people) == 1, people
    return people.pop()


class OneHumanTwoHospitals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = build_index()
        cls.a = run("mumc-r4", SOURCES["mumc-r4"] / "Observation-egfr-a.json", cls.index)
        cls.b = run("radboud-r4", SOURCES["radboud-r4"] / "Observation-egfr-b.json", cls.index)
        cls.c = run("radboud-r4", SOURCES["radboud-r4"] / "Observation-egfr-c.json", cls.index)

    def test_the_index_was_built_from_the_patient_files(self):
        """Three Patients indexed; the local MRNs on them are not allowlisted."""
        self.assertEqual(len(self.index), 3)

    def test_the_two_hospitals_results_attach_to_one_person(self):
        """The whole point. Two scopes, two resource ids, one human."""
        self.assertEqual(self.a, self.b)

    def test_a_different_person_number_stays_a_different_person(self):
        """So a pass means the right people merged, not that everyone did."""
        self.assertNotEqual(self.a, self.c)

    def test_without_the_index_the_same_two_are_two_people(self):
        """The control. Nothing but the index links these records."""
        empty = PersonIdentifierIndex.empty()
        a = run("mumc-r4", SOURCES["mumc-r4"] / "Observation-egfr-a.json", empty)
        b = run("radboud-r4", SOURCES["radboud-r4"] / "Observation-egfr-b.json", empty)
        self.assertNotEqual(a, b)

    def test_the_index_digest_reaches_the_graph_key(self):
        """DR-016: two indexes must not name one graph."""
        obs = SOURCES["mumc-r4"] / "Observation-egfr-a.json"
        context = ingest_file(str(obs), source_scope_id="mumc-r4")
        with_index = Pipeline.for_family("egfr", REPO, engine=image(),
                                         quality_mode="per-observation",
                                         person_index=self.index)
        without = Pipeline.for_family("egfr", REPO, engine=image(),
                                      quality_mode="per-observation")
        self.assertEqual(without.person_index_digest, "none")
        self.assertEqual(with_index.person_index_digest, self.index.digest)
        self.assertNotEqual(with_index.run_inputs(context).graph_key,
                            without.run_inputs(context).graph_key)

    def test_the_digest_cannot_disagree_with_the_index(self):
        """It is derived, not a field someone can set beside the index."""
        pipe = Pipeline.for_family("egfr", REPO, engine=image(),
                                   quality_mode="per-observation", person_index=self.index)
        with self.assertRaises(AttributeError):
            pipe.person_index_digest = "a lie"




class RunFileItselfHonoursTheScopeAndTheBase(unittest.TestCase):
    """Through ``Pipeline.run_file``, not through ``source_context``.

    Review found three features that could be disabled with the whole suite
    still green: ``run_file`` ignoring the scope, ``run_inputs`` dropping it
    from the graph key, and the CLI parsing all three flags and discarding
    them. The guards that existed were source-text assertions -- in the same
    file whose docstring criticises source-text assertions -- and a sabotage
    that keeps the inspected text walks past them.

    These go through the real engine and look at what comes out, which is the
    only thing a source-text check cannot fake.
    """

    OBS = CORPUS / "mumc-r4" / "Observation-egfr-a.json"

    def _run(self, **kw):
        pipe = Pipeline.for_family("egfr", REPO, engine=image(),
                                   quality_mode="per-observation", **kw)
        out = pipe.run_file(self.OBS)
        assert out.transform.status is TransformStatus.MAPPED, out.transform.status
        people = set(PERSON.findall("\n".join(out.transform.target_quads)))
        assert len(people) == 1, people
        return out, people.pop()

    def test_two_scopes_through_run_file_give_two_people(self):
        _, a = self._run(source_scope_id="mumc-r4")
        _, b = self._run(source_scope_id="radboud-r4")
        self.assertNotEqual(a, b, "run_file ignored the pipeline's source scope")

    def test_the_scope_reaches_the_graph_key(self):
        a, _ = self._run(source_scope_id="mumc-r4")
        b, _ = self._run(source_scope_id="radboud-r4")
        self.assertNotEqual(a.transform.output_graph_key, b.transform.output_graph_key)

    def test_the_scope_reaches_the_replacement_slot(self):
        """Or one source's graph supersedes the other's."""
        from fhir_sulo.store.graph_key import subject_key

        slots = set()
        for scope in ("mumc-r4", "radboud-r4"):
            pipe = Pipeline.for_family("egfr", REPO, engine=image(),
                                       quality_mode="per-observation",
                                       source_scope_id=scope)
            context = pipe.run_file(self.OBS).source
            slots.add(subject_key(pipe.run_inputs(context).key_inputs()))
        self.assertEqual(len(slots), 2, "two sources shared one replacement slot")

    def test_the_fhir_base_reaches_the_emitted_graph(self):
        """It was accepted and then ignored by the renderer, so the graph's
        root IRI and the canonical URL disagreed and every file failed
        source validation. A flag that cannot be used is worse than absent."""
        out, _ = self._run(source_scope_id="mumc-r4",
                           fhir_base_url="https://mumc.example/fhir/")
        self.assertTrue(out.source.canonical_url.startswith("https://mumc.example/fhir/"),
                        out.source.canonical_url)
        # And it MAPPED: the renderer used the same base, so the engine's
        # focus node existed. That is what the flag broke before.
        self.assertIs(out.transform.status, TransformStatus.MAPPED)

    def test_the_cli_flags_reach_the_pipeline_not_just_the_help_text(self):
        """Parsed-and-dropped passes a --help assertion, and passed a
        source-text one too.

        This test used to read ``inspect.getsource(cli._run_files)`` for the
        literal ``source_scope_id=source_scope_id``, under a comment claiming
        the second half was behavioural -- it was three more source-text
        matches (DR-024). Now ``_run_files`` is replaced by a recorder, so
        what is asserted is the arguments ``main`` really passes it.
        """
        from unittest import mock

        from fhir_sulo.pipeline import cli

        seen = {}

        def recorder(family, files, repo, image, quality_mode, metadata=None, **kwargs):
            seen.update(kwargs)
            seen["files"] = [str(f) for f in files]
            return []

        index_path = Path(tempfile.mkdtemp()) / "index.json"
        build_index().save(str(index_path))
        argv = ["map", "--family", "egfr",
                "--source-scope", "radboud-umc",
                "--fhir-base", "https://radboud.example/fhir/",
                "--person-index", str(index_path),
                str(SOURCES["radboud-r4"] / "Observation-egfr-b.json")]
        with mock.patch.object(cli, "_run_files", recorder):
            with contextlib.suppress(SystemExit):
                cli.main(argv)

        self.assertEqual(seen.get("source_scope_id"), "radboud-umc",
                         "--source-scope was parsed and dropped")
        self.assertEqual(seen.get("fhir_base_url"), "https://radboud.example/fhir/",
                         "--fhir-base was parsed and dropped")
        self.assertEqual(seen.get("person_index_path"), str(index_path),
                         "--person-index was parsed and dropped")

    def test_run_files_hands_all_three_to_the_pipeline(self):
        """The OTHER half of the wiring, and the half that was uncovered.

        Deleting ``source_scope_id=source_scope_id`` from ``_run_files``
        left the entire suite green on 2026-11-30: the only thing watching
        it was the source-text assertion this file used to carry, and a
        source-text assertion is not a guard. ``Pipeline.for_family`` is
        replaced by a recorder, so the kwargs are observed, not read.
        """
        from unittest import mock

        from fhir_sulo.pipeline import cli

        index_path = Path(tempfile.mkdtemp()) / "index.json"
        build_index().save(str(index_path))
        seen = {}

        class _Stub:
            def run_file(self, path):
                return "ran"

        def recorder(family, repo, **kwargs):
            seen.update(kwargs)
            return _Stub()

        with mock.patch.object(cli.Pipeline, "for_family", staticmethod(recorder)):
            cli._run_files(
                "egfr", [SOURCES["radboud-r4"] / "Observation-egfr-b.json"],
                REPO, image=None, quality_mode=None,
                source_scope_id="radboud-umc",
                fhir_base_url="https://radboud.example/fhir/",
                person_index_path=str(index_path))

        self.assertEqual(seen.get("source_scope_id"), "radboud-umc",
                         "_run_files dropped the scope on the way to the Pipeline")
        self.assertEqual(seen.get("fhir_base_url"), "https://radboud.example/fhir/",
                         "_run_files dropped the base on the way to the Pipeline")
        self.assertIsNotNone(seen.get("person_index"),
                             "_run_files dropped the index on the way to the Pipeline")


if __name__ == "__main__":
    unittest.main(verbosity=2)
