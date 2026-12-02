"""The CI workflow is configuration that can silently stop checking things.

On 2026-11-30 `ubuntu-latest` rolled from Ubuntu 24.04 to 26.04, which has no
CPython 3.9 build. Every job died in `setup-python` before a single test ran::

    ##[error]The version '3.9' with architecture 'x64' was not found
             for Ubuntu 26.04.

Three days and six commits went onto this branch with **no CI coverage at
all**, and nothing said so. The runs were red, but red in 9-16 seconds against
a ~19 minute baseline, and the first red one was an unrelated push that merely
happened to land after GitHub's image roll -- so the run list read as "the
remediation work broke CI" rather than "CI stopped running".

`requirements-dev.txt` has pinned `pyyaml` for "the CI workflow structural
test" since before DR-005. No such test existed. This is it. DR-028.

The first test here needs no YAML parser on purpose: it is the guard for the
exact failure above, and it must also run under `make contracts-stdlib`, which
has no venv and therefore no pyyaml. A skip is not a pass.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github/workflows/ci.yml"
TEXT = WORKFLOW.read_text(encoding="utf-8")

try:
    import yaml
    WORKFLOW_YAML = yaml.safe_load(TEXT)
except ImportError:                                   # stdlib fallback path
    yaml = None
    WORKFLOW_YAML = None

# The interpreter this project is verified on. Both requirements files record
# CPython 3.9.6; CI on anything else is green without being evidence about the
# thing being shipped. Changing this is a project decision (DR-028), and
# changing it here alone would make CI and the pilot host disagree silently.
PINNED_PYTHON = "3.9"

# Images that actually ship the pinned interpreter. `not -latest` is NOT the
# property: an adversarial review pinned `ubuntu-26.04` -- the exact image that
# caused DR-028, which has no CPython 3.9 -- and the first version of this file
# passed it, because it checked a spelling rather than a fact. Adding an image
# here is a deliberate act that should be checked against
# actions/python-versions, not a convenience.
IMAGES_WITH_PINNED_PYTHON = {"ubuntu-22.04", "ubuntu-24.04"}


class TheRunnerIsPinned(unittest.TestCase):
    """Stdlib only: this must run even where pyyaml is not installed."""

    def test_every_runner_is_an_image_that_has_the_pinned_interpreter(self):
        """DR-028 itself, as a property rather than a spelling.

        `ubuntu-26.04` is pinned, contains no `-latest`, and breaks CI exactly
        as the image roll did. A review injected it and the first version of
        this file reported 8 passed.
        """
        images = re.findall(r"runs-on:\s*(\S+)", TEXT)
        self.assertTrue(images, "no runs-on lines at all")
        for image in images:
            with self.subTest(image=image):
                self.assertIn(
                    image, IMAGES_WITH_PINNED_PYTHON,
                    "%r is not known to ship CPython %s. Check "
                    "actions/python-versions before adding it to "
                    "IMAGES_WITH_PINNED_PYTHON." % (image, PINNED_PYTHON))

    def test_no_job_runs_on_a_floating_latest_image(self):
        """The whole of DR-028, as one assertion.

        `ubuntu-latest` is not a version, it is a promise to change under you
        on someone else's schedule. This project pins the SULO release, the
        engine image, the reasoner and the gate suite; the runner was the one
        input left floating and it is the one that broke.
        """
        floating = re.findall(r"runs-on:\s*(\S*-latest)", TEXT)
        self.assertEqual(
            floating, [],
            "floating runner image(s) %s: pin an explicit version, or CI will "
            "break again on an image roll and look like a code defect" % floating)

    def test_the_actions_are_off_the_deprecated_node_20_majors(self):
        """checkout@v4 and setup-python@v5 target Node 20. The runner force-
        upgrades them to Node 24 and warns; when that stops, they fail exactly
        as the image roll did. The floor is recorded so a revert is loud."""
        for action, floor in (("actions/checkout", 7), ("actions/setup-python", 7)):
            used = set(re.findall(re.escape(action) + r"@v(\d+)", TEXT))
            self.assertTrue(used, "%s is not used at all" % action)
            for major in used:
                with self.subTest(action=action, major=major):
                    self.assertGreaterEqual(int(major), floor)


@unittest.skipUnless(yaml is not None, "pyyaml is not installed (requirements-dev.txt)")
class TheWorkflowStillChecksWhatItClaimsTo(unittest.TestCase):
    """The comments in ci.yml make promises. These assert them."""

    def jobs(self):
        return WORKFLOW_YAML["jobs"]

    def test_every_job_declares_an_explicit_runner(self):
        """A job added later without a runs-on cannot exist, but one added
        with a floating one can -- and the text guard above only catches the
        spellings it knows. This counts jobs properly."""
        for name, job in self.jobs().items():
            with self.subTest(job=name):
                image = str(job.get("runs-on", ""))
                self.assertTrue(image, "job %r declares no runner" % name)
                self.assertNotIn("latest", image)

    def test_every_job_uses_the_pinned_interpreter(self):
        """CI on an interpreter the pilot is not verified on is not evidence."""
        found = []
        for name, job in self.jobs().items():
            for step in job.get("steps", []):
                if "setup-python" in str(step.get("uses", "")):
                    found.append((name, str(step["with"]["python-version"])))
        self.assertTrue(found, "no job sets up Python at all")
        for name, version in found:
            with self.subTest(job=name):
                self.assertEqual(version, PINNED_PYTHON)

    def test_the_engine_job_forbids_skipping(self):
        """ci.yml says: "Without this job the Gate 1/2/3 suites never execute
        in CI: the map and driver tests skip unless FHIR_SULO_ENGINE_TESTS=1,
        and a skip is not a pass." That is only true while the env is set."""
        engine = self.jobs()["engine"]
        required = [s for s in engine["steps"]
                    if str(s.get("env", {}).get("FHIR_SULO_REQUIRE_ENGINE")) == "1"]
        self.assertTrue(
            required,
            "no step in the engine job sets FHIR_SULO_REQUIRE_ENGINE=1, so every "
            "engine test may skip and the job would be green having checked nothing")
        for step in required:
            with self.subTest(step=step.get("name")):
                self.assertEqual(str(step["env"].get("FHIR_SULO_ENGINE_TESTS")), "1")

    def test_the_gate_job_waits_for_the_jobs_it_reports_on(self):
        """A gate report that runs before the suites reports on nothing."""
        self.assertEqual(sorted(self.jobs()["gates"]["needs"]), ["contracts", "engine"])

    def test_the_gate_job_fails_only_on_mechanical_conditions(self):
        """ci.yml: "--fail-on mechanical: red when a condition FAILED, green
        when the only thing outstanding is the human sign-off. Without this the
        job is red from the day it is added ... and a permanently red check is
        one nobody reads." Losing the flag makes the check meaningless."""
        runs = " ".join(str(s.get("run", "")) for s in self.jobs()["gates"]["steps"])
        self.assertIn("gate-check.py", runs)
        self.assertIn("--fail-on mechanical", runs)

    def _runs(self, job):
        return [str(s.get("run", "")).strip() for s in self.jobs()[job]["steps"]]

    def test_both_contract_runners_stay_green(self):
        """pytest is authoritative; the stdlib fallback exists so a zero-
        dependency checkout still exercises the invariants (DR-005).

        This used to be `assertIn("make contracts", runs)` over the joined
        text of every step -- which the string "make contracts-stdlib"
        satisfies on its own. A review deleted the authoritative 1139-test
        step and got 8 passed. The whole suite could leave CI unnoticed.
        """
        runs = self._runs("contracts")
        self.assertTrue(
            any(r == "make contracts" for r in runs),
            "no step runs the authoritative `make contracts`; a substring of "
            "`make contracts-stdlib` must not satisfy this. Steps: %r" % runs)
        self.assertTrue(any(r == "make contracts-stdlib" for r in runs), runs)

    def test_the_engine_job_still_runs_the_map_and_integration_suites(self):
        """Nothing used to assert that any test step existed at all: deleting
        the pytest invocation, or narrowing it to a single file, both passed."""
        runs = " ".join(self._runs("engine"))
        self.assertIn("make engine-live", runs)
        self.assertIn("tests/contracts/maps", runs)
        self.assertIn("tests/integration", runs)

    def test_no_job_or_step_is_allowed_to_fail_or_be_switched_off(self):
        """`continue-on-error: true` makes a red job green; `if: false` stops
        it running. Neither was inspected, and both passed."""
        for name, job in self.jobs().items():
            with self.subTest(job=name):
                self.assertNotIn("continue-on-error", job, name)
                self.assertNotIn("if", job, "%s is conditional" % name)
                for step in job.get("steps", []):
                    self.assertNotIn("continue-on-error", step,
                                     "%s: %r" % (name, step.get("name")))

    def test_ci_still_triggers_on_push_and_pull_request(self):
        """Reducing `on:` to workflow_dispatch stops CI running at all, and
        every assertion in this file would still have passed."""
        # PyYAML parses a bare `on:` key as the boolean True (YAML 1.1).
        triggers = WORKFLOW_YAML.get("on", WORKFLOW_YAML.get(True))
        self.assertIsInstance(triggers, dict, "no `on:` mapping: %r" % (triggers,))
        self.assertIn("pull_request", triggers)
        self.assertIn("push", triggers)
        branches = (triggers.get("push") or {}).get("branches") or []
        for required in ("main", "integration/**"):
            with self.subTest(branch=required):
                self.assertIn(required, branches)
