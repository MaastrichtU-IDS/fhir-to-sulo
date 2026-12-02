"""The reviewed reference-target table must be internally consistent.

DR-022 added ``reference_target_interpretation`` to the identity policy and
shipped it with **no contract test at all**: nothing asserted that
``person_denoting`` was a subset of ``fhir_r4_targets``, that every entry
declared a status, or that every element the pipeline actually resolves had
an entry. A table that decides whether a reference names a human is exactly
the thing that should not be trusted to stay coherent on its own.

Raised by the re-review of 2b56915. DR-025.
"""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
POLICY = json.loads((REPO / "policies/identity-policy.v1.json").read_text(encoding="utf-8"))
TABLE = POLICY["reference_target_interpretation"]
ELEMENTS = TABLE["elements"]
STATUSES = {"approved", "pilot-provisional", "proposed", "rejected"}


class TheTableIsCoherent(unittest.TestCase):
    def test_person_denoting_is_a_subset_of_the_legal_targets(self):
        """Otherwise the table says a type is a person at an element that
        cannot point at it -- a rule that can never fire, stated as if it can."""
        for element, rule in ELEMENTS.items():
            with self.subTest(element=element):
                self.assertTrue(
                    set(rule["person_denoting"]) <= set(rule["fhir_r4_targets"]),
                    "%s: person_denoting %s is not within fhir_r4_targets %s"
                    % (element, rule["person_denoting"], rule["fhir_r4_targets"]))

    def test_every_entry_declares_a_status(self):
        for element, rule in ELEMENTS.items():
            with self.subTest(element=element):
                self.assertIn(rule.get("status"), STATUSES)

    def test_nothing_is_approved_without_a_recorded_reviewer_answer(self):
        """No entry may claim sign-off that the table cannot point to.

        This test used to read "R13 is open; nothing in this table may claim
        sign-off yet" and assert that NOTHING was approved. It existed to stop
        an agent marking its own ontological interpretation as reviewed.

        R13 was answered by the reviewer on 2026-12-02 (option A: refuse a
        conformant reference that names no person), so the old assertion now
        contradicts a real ruling. The guard is not dropped, because what it
        was protecting is still worth protecting -- it is re-pointed at the
        part that does not expire: an `approved` status must be backed by a
        `reviewer_item` that records WHICH item was answered and WHEN. An
        approval with no answer behind it still fails here, which is the only
        way this test could have been weakened and the thing it must not stop
        catching.
        """
        item = str(TABLE.get("reviewer_item", ""))
        approved = [e for e, r in ELEMENTS.items() if r.get("status") == "approved"]
        if not approved and TABLE.get("status") != "approved":
            return  # nothing claims sign-off; nothing to substantiate.
        self.assertRegex(
            item, r"answered \d{4}-\d{2}-\d{2}",
            "entries are approved (%s) but reviewer_item does not record an "
            "answered item and date: %r" % (", ".join(approved) or "table-level", item))
        self.assertIn("R13", item)

    def test_an_element_is_not_approved_while_the_table_is_not(self):
        """Sign-off cannot be claimed per element while the table as a whole
        is still provisional: the table's status is where a reviewer looks."""
        approved = [e for e, r in ELEMENTS.items() if r.get("status") == "approved"]
        if approved:
            self.assertEqual(TABLE.get("status"), "approved",
                             "%s approved under a table that is not" % approved)

    def test_no_entry_is_empty_of_person_types(self):
        """An element with no person-denoting type can never yield a person;
        if that is intended it does not belong in the table at all."""
        for element, rule in ELEMENTS.items():
            with self.subTest(element=element):
                self.assertTrue(rule["person_denoting"])

    def test_the_declared_defaults_are_the_ones_the_code_implements(self):
        self.assertEqual(TABLE["defaults"]["element_not_in_this_table"], "rejected")
        self.assertEqual(TABLE["defaults"]["target_type_unparsed"], "rejected")


class EveryElementThePipelineResolvesHasAnEntry(unittest.TestCase):
    """The hard one: the table is consulted by element path, and an element
    with no entry is REFUSED. A family that resolves an unlisted element
    therefore stops working the day it is added -- silently at authoring
    time, loudly in production."""

    def test_every_entity_for_reference_call_site_is_in_the_table(self):
        source = (REPO / "src/fhir_sulo/pipeline/families.py").read_text(encoding="utf-8")
        called = set(re.findall(
            r'entity_for_reference\(\s*\w+,\s*\w+,\s*"([^"]+)"', source))
        self.assertTrue(called, "no call sites found; the pattern needs updating")
        for element in called:
            with self.subTest(element=element):
                self.assertIn(re.sub(r"\[\d+\]", "", element), ELEMENTS)

    def test_the_call_sites_ask_for_a_type_the_table_calls_a_person(self):
        """A caller and the table disagreeing is a defect in one of them, and
        the code raises PolicyInconsistent rather than guessing."""
        source = (REPO / "src/fhir_sulo/pipeline/families.py").read_text(encoding="utf-8")
        for element, expected in re.findall(
                r'entity_for_reference\(\s*\w+,\s*\w+,\s*"([^"]+)",\s*"(\w+)"', source):
            with self.subTest(element=element, expected=expected):
                rule = ELEMENTS[re.sub(r"\[\d+\]", "", element)]
                self.assertIn(expected, rule["person_denoting"])
