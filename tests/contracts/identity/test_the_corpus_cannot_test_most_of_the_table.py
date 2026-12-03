"""Six of the nine reviewed target-type rulings have no stored case.

``tools/corpus-shape-census.py`` measures which ``(element, target type)``
pairs the reviewed table rules on, and which of them any resource in
``fixtures/`` actually contains. Today: **3 of 9**.

Why this is pinned rather than just reported
--------------------------------------------
Three separate defects on this branch lived in an empty cell, and in each one
the zero was read -- by me -- as reassurance:

* DR-029 S3. ``Encounter.participant.individual -> RelatedPerson`` mapped a
  guide dog to ``ex:Person``. "No fixture contains a RelatedPerson" was
  offered as the bound on the damage. It is also the reason no run could ever
  have caught it.
* DR-030. "No IRI in the corpus moves either way" was reported as a reason
  R14's change was safe. It is the reason the change is **unmeasurable**:
  1154 of 1158 tests pass with a live wrong-keying regression because nothing
  exercises the shape.
* R15. ``Encounter`` element coverage had never been audited at all.

An empty cell means the suite is silent about that ruling **in both
directions**. This file makes the silence fail loudly the moment it changes,
in either direction:

* a cell gains a case  -> good, and the measurements in DR-029/DR-030 that
  rest on "no fixture has this shape" must be retaken;
* a cell loses one     -> a reviewed ruling just went dark.

Written 2026-12-03, Agent 1. DR-031.
"""

import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

_spec = importlib.util.spec_from_file_location(
    "corpus_shape_census", REPO / "tools" / "corpus-shape-census.py")
census = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(census)

#: Measured 2026-12-03. Each is a reviewed ruling with nothing to exercise it.
EMPTY = {
    ("Encounter.participant.individual", "PractitionerRole"),
    ("Encounter.participant.individual", "RelatedPerson"),
    ("Encounter.subject", "Group"),
    ("Observation.subject", "Device"),
    ("Observation.subject", "Group"),
    ("Observation.subject", "Location"),
}
OCCUPIED = {
    ("Encounter.participant.individual", "Practitioner"),
    ("Encounter.subject", "Patient"),
    ("Observation.subject", "Patient"),
}


class TheCensusMeasuresSomething(unittest.TestCase):
    """Guards every assertion below from passing over an empty corpus."""

    def test_the_corpus_walk_finds_the_fixtures(self):
        data = census.census()
        self.assertGreater(len(data["files"]), 30,
                           "the corpus walk found almost nothing; every ratio "
                           "below would then be computed over nothing and read "
                           "as success")

    def test_every_declared_cell_is_accounted_for(self):
        data = census.census()
        self.assertEqual(set(data["cells"]), EMPTY | OCCUPIED,
                         "the reviewed table changed shape. Re-run "
                         "tools/corpus-shape-census.py and update this pin -- "
                         "a new ruling with no case is exactly what this file "
                         "exists to surface")


class TheZerosAreWhereTheyWere(unittest.TestCase):
    def test_six_reviewed_rulings_still_have_no_case(self):
        data = census.census()
        empty = set(c for c in data["cells"] if not data["occupancy"][c])
        self.assertEqual(
            empty, EMPTY,
            "the set of untestable rulings moved. If a cell gained a fixture, "
            "that is an improvement -- update EMPTY, and retake the DR-029 and "
            "DR-030 measurements that rest on 'no fixture has this shape'. If "
            "a cell lost one, a reviewed ruling just went dark")

    def test_the_three_that_work_still_work(self):
        data = census.census()
        occupied = set(c for c in data["cells"] if data["occupancy"][c])
        self.assertEqual(occupied, OCCUPIED)

    def test_the_guide_dog_cell_is_still_the_empty_one(self):
        """DR-029 S3 named this exact cell. It is the one that mints a Person
        for a RelatedPerson, and nothing in the corpus reaches it."""
        data = census.census()
        cell = ("Encounter.participant.individual", "RelatedPerson")
        self.assertEqual(data["cells"][cell], "person")
        self.assertEqual(data["occupancy"][cell], [])


class TheR14ShapeIsStillAbsent(unittest.TestCase):
    """DR-030's shape: a reference carrying an address AND an identifier."""

    def test_no_fixture_carries_both(self):
        data = census.census()
        self.assertEqual(
            data["shapes"]["address and identifier"], [],
            "a fixture now carries the R14 shape. DR-030's costing was taken "
            "against a corpus that had none, so it needs retaking")

    def test_the_other_shapes_are_present_so_this_is_a_real_zero(self):
        """Without this, a walker that found no references at all would make
        the assertion above pass."""
        data = census.census()
        self.assertGreater(len(data["shapes"]["address only"]), 20)


class TheTableDoesNotCoverEveryElementTheIngestResolves(unittest.TestCase):
    """R15, measured inside this repository rather than against R4.

    ``ingest.EXPECTED_REFERENCE_TYPES`` names **five** reference-valued
    elements. ``reference_target_interpretation.elements`` rules on **three**.
    The two in the gap are resolved into ``SourceContext.resolved_references``
    and then never interpreted.

    No wrong graph today: ``families.py`` only ever asks about the three. But
    ``test_reference_target_table_is_coherent.py`` carries a class named
    ``EveryElementThePipelineResolvesHasAnEntry`` which matches
    ``entity_for_reference`` call sites -- elements the pipeline *interprets*,
    not elements it *resolves*. It passes with the gap open, and its name says
    it does not.
    """

    def test_the_two_tables_differ_and_the_gap_is_the_known_one(self):
        from fhir_sulo.ingest.ingest import EXPECTED_REFERENCE_TYPES
        import json
        policy = json.loads(
            (REPO / "policies/identity-policy.v1.json").read_text(encoding="utf-8"))
        ruled = set(policy["reference_target_interpretation"]["elements"])
        resolved = set(EXPECTED_REFERENCE_TYPES)
        self.assertEqual(
            sorted(resolved - ruled),
            ["Observation.encounter", "Observation.performer"],
            "the gap between what ingest resolves and what the reviewed table "
            "rules on changed. Either is fine; R15 is open and this is its "
            "concrete in-repo instance. Update DR-031 to say which way it moved")

    def test_the_unruled_elements_are_refused_rather_than_defaulted(self):
        """The gap is safe only because the refusal is the default. If an
        element with no entry ever started defaulting to its expected type,
        that is DR-022's original defect returning."""
        import json
        policy = json.loads(
            (REPO / "policies/identity-policy.v1.json").read_text(encoding="utf-8"))
        defaults = policy["reference_target_interpretation"]["defaults"]
        self.assertEqual(defaults["element_not_in_this_table"], "rejected")


if __name__ == "__main__":
    unittest.main()
