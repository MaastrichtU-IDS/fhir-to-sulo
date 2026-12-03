"""Every `pipeline.cli` command this repo tells a human to run must be accepted.

`make verify-clean-clone` is the one command PR #1 tells a reviewer to run to
reproduce everything, and on 2026-11-30 it **exited 1**:

    == 5/5  end to end: FHIR JSON -> maps -> store ==
    policy declares reference_scope.deployment_mode = 'multi-source', so
    --source-scope is required  ...  (DR-014)
    make: *** [verify-clean-clone] Error 1

DR-021 made the OPERATOR path refuse to run without `--source-scope`.
`verify-clean-clone.sh` *is* the operator path and was still invoking the
pre-DR-021 command line. Nothing caught it: that script is run by neither
pytest nor `gate-check.py`, so the break sat behind a claim of
`== clean clone verified ==`.

This is the DR-021 pattern one level up -- there, a flag that could not be
used; here, the verification target that could not run.

Behavioural, not a text match: each documented command line is handed to the
REAL argument parser and the REAL policy gate, with only the work stubbed out.
A command that the operator path would reject fails here. DR-025.
"""

import os
import re
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
SOURCES = [
    REPO / "tools" / "verify-clean-clone.sh",
    REPO / "docs" / "fhir-sulo" / "OPERATOR-GUIDE.md",
]
INVOCATION = re.compile(
    r"python3?\s+-m\s+fhir_sulo\.pipeline\.cli\s+((?:[^\n\\]|\\\s*\n)+)")


_SCRATCH = tempfile.mkdtemp(prefix="documented-commands-")
_SHELL_VAR = re.compile(r"\$\{?\w+\}?")


def _scratch(arg):
    replaced = _SHELL_VAR.sub(_SCRATCH, arg)
    if replaced is not arg and os.sep in replaced:
        os.makedirs(os.path.dirname(replaced) or _SCRATCH, exist_ok=True)
    return replaced


_OUTPUT_FLAGS = ("--out", "--load", "--state", "--person-index-out")


def _redirect_outputs(argv):
    out = list(argv)
    for i, token in enumerate(out[:-1]):
        if token in _OUTPUT_FLAGS:
            out[i + 1] = os.path.join(_SCRATCH, os.path.basename(out[i + 1]) or "out")
    return out


def documented_commands():
    """Every `-m fhir_sulo.pipeline.cli ...` command line, line continuations joined."""
    found = []
    for path in SOURCES:
        text = path.read_text(encoding="utf-8")
        for match in INVOCATION.finditer(text):
            argv_text = re.sub(r"\\\s*\n", " ", match.group(1))
            argv_text = argv_text.split(">")[0].split("|")[0]
            try:
                argv = shlex.split(argv_text)
            except ValueError:
                continue
            # Shell variables ($DEST, $STORE) and doc placeholders stand in for
            # paths. Substitute a scratch directory: this test is about whether
            # the operator path ACCEPTS the command, not about where it writes.
            argv = [_scratch(a) for a in argv]
            # Every OUTPUT path goes to scratch, whether or not it looked like
            # a shell variable. The first version of this test left a real
            # batch.jsonl and store/ in the repo, because the operator guide
            # writes to relative paths and the substitution only caught $VARs.
            # A test that writes into the working tree is a defect in the test.
            argv = _redirect_outputs(argv)
            if argv:
                found.append((path.name, argv))
    return found


class _GateCleared(Exception):
    """Raised once the operator-path policy gate has let the command through."""


class EveryDocumentedCommandIsAccepted(unittest.TestCase):
    def test_at_least_one_command_was_found(self):
        """A regex that silently matches nothing would pass vacuously."""
        self.assertTrue(documented_commands(),
                        "no pipeline.cli invocations found; the pattern needs updating")

    def test_no_documented_command_is_refused_by_the_operator_path(self):
        from fhir_sulo.pipeline import cli

        for name, argv in documented_commands():
            with self.subTest(source=name, argv=" ".join(argv[:4])):
                # Stub the PIPELINE, never _run_files: the multi-source policy
                # gate lives inside _run_files, so stubbing that function
                # removes the very check this test exists to exercise. The
                # first version of this test did exactly that and passed with
                # --source-scope deleted (DR-025).
                def reached(*a, **k):
                    raise _GateCleared()

                with mock.patch.object(cli.Pipeline, "for_family",
                                       staticmethod(reached)), \
                        mock.patch.object(cli, "_resolve_engine", lambda *a, **k: None):
                    try:
                        cli.main(argv)
                    except _GateCleared:
                        pass          # the policy gate accepted this command
                    except SystemExit as exc:
                        if exc.code not in (0, None):
                            self.fail("documented command refused: %s" % exc)
                    except Exception as exc:          # noqa: BLE001
                        self.fail("documented command raised %s: %s"
                                  % (type(exc).__name__, exc))
