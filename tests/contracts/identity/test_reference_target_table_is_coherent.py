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

    def test_nothing_is_approved_without_a_reviewer(self):
        """Nothing in this table may claim sign-off. Restored assertion.

        This is the original guard, put back on 2026-12-02 after two
        independent reviews. For a few hours it read "an `approved` status
        must be backed by a `reviewer_item` recording which item was answered
        and when" -- which sounds like a guard and is not one. `reviewer_item`
        is free text in the file this test guards, written by whoever writes
        the status, in the same commit. Both reviewers satisfied the
        replacement by self-attestation; one did it with the literal string
        "answered by the agent itself; no human was consulted and no human
        ruling exists", and the test passed.

        The property this assertion has and that one did not: **no string an
        agent can write makes it pass.** That is the whole of its value, and
        it is why the check is an equality against the empty list rather than
        anything that reads the table's own prose.

        R13 WAS answered by the reviewer on 2026-12-02 (option A: refuse a
        conformant reference that names no person), and that answer is
        recorded in REVIEW-REQUEST.md and DR-029. Recording an answer and
        claiming `approved` are different acts. The repository holds no
        artifact a test can check against anything but itself -- the ruling
        happened in conversation -- so the honest status is
        `pilot-provisional` with the answer written down beside it.

        What would legitimately retire this test -- **revised 2026-12-03 by
        independent review, because the previous answer was too loose.** It
        said: a structured `reviewer_decision` block in the shape
        `quality_identity` already uses (`item`, `answer`, `reviewer_words`
        verbatim, `reviewer`, `reviewed_on`), conceding that "an agent can
        still write prose into that; it cannot fabricate a quotation without
        that being a much louder act."

        **Louder is a hope about a human reading a diff, not a check.** A test
        can verify only that those fields exist and are non-empty, and every
        one of those strings is writable by an agent in the same commit that
        sets the status -- which is structurally the same check as the
        `reviewer_item` requirement two paragraphs up, the one that was
        satisfied by self-attestation within hours. The block is a good
        documentation convention. It must not be the thing that retires this
        guard.

        A mechanism that does have the property, from facts measured in this
        repository on 2026-12-03: 138 commits, **none signed** (`%G?` is `N`
        for all), all authored by the repository owner -- so authorship
        distinguishes nothing. But agent commits carry
        `Co-Authored-By: Claude …`, and that trailer is the only
        machine-readable human/agent discriminator here. 117 commits carry it;
        of the 21 that do not, **18 are merge commits** and the other three
        (`f947f27`, `d46d76a`, `2e907b3`, all 2026-09-29/30) are agent commits
        that simply omitted it. **None is human-authored.** The trailer's
        absence currently correlates with "merge", not with "human".

        So: make `approved` a function of **git history** rather than of file
        content. Blame this policy file, find the commit that last set a
        `status` to `approved`, and fail unless that commit carries no
        `Co-Authored-By: Claude*` trailer -- better, unless it is signed.
        Complement it with a check that every commit is either signed or
        trailered, so stripping the attribution is itself a visible failing
        act.

        **The seam, written down here rather than discovered later:** a merge
        commit is an untrailed commit an agent can produce at will. Implement
        the complement as "every commit" and merges are the gap; implement it
        as "every non-merge commit" (`--no-merges`, grandfathering those three
        dates) and a crafted merge is the bypass. Neither is fatal, because
        `git blame` attributes a line to the commit that introduced it rather
        than to the merge that landed it, so the primary check does not route
        through a merge at all. But it is the seam.

        The honest limit: no in-repo test is a security boundary against an
        agent running with the owner's credentials and a shell. The goal is
        not impossibility -- it is that self-approval should require a
        deliberate and separately detectable act rather than a plausible
        edit. This assertion achieves that by never permitting approval; the
        git check would achieve it while leaving a door the owner can walk
        through and an agent cannot walk through quietly.

        One cost of the current bar, stated because it is real and
        accumulating: it blocks `approved` on a question that WAS answered.
        A file reading `pilot-provisional` about a settled ruling is its own
        kind of inaccuracy -- quieter than the failure this guard was built
        for, but real. Until the git check exists, the zero-cost version is
        that the owner makes the commit, trailer absent.
        """
        approved = [e for e, r in ELEMENTS.items() if r.get("status") == "approved"]
        self.assertEqual(approved, [], "approved without a reviewer answer to R13")
        self.assertNotEqual(
            TABLE.get("status"), "approved",
            "the table claims sign-off; see this test's docstring for what "
            "would legitimately support that claim")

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
