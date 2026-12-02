#!/usr/bin/env python3
"""Which error paths has the test suite ever actually executed?

    PYTHONPATH=src .venv/bin/python tools/error-path-census.py
    PYTHONPATH=src .venv/bin/python tools/error-path-census.py --rules
    PYTHONPATH=src .venv/bin/python tools/error-path-census.py --json out.json

Why this exists
---------------
Three consecutive adversarial passes on this branch found the defect **inside
the previous pass's fix** (DR-022 -> DR-025 -> DR-026). Each diagnosis was
right. What failed every time was that the fix was reasoned about and not run:
DR-025's handler was written, reviewed, recorded in a decision record, shipped
in a PR, and raised ``TypeError`` the first time it executed. 1097 passing
tests and ``gate-check --all`` reporting 5 of 5 said nothing about it, because
nothing in the suite raised the exception it catches.

A passing suite measures the paths that have tests. This measures the rest.
It answers one question mechanically -- *which `except` handlers and `raise`
statements has the suite never run?* -- so that "a handler with no test that
executes it is a claim, not a fix" is something anyone can check in one
command instead of something rediscovered by shipping a dead handler.

Reading the output
------------------
A high never-executed count is NOT by itself a defect. Most of the 273 ``raise``
statements are defensive guards on inputs that should never occur, and a guard
that never fires is doing its job. What matters is the subset that encodes a
**reviewed decision** -- a rejection carrying a rule id, a reason code, and an
audit-trail entry. ``--rules`` reports exactly those: every ``self._reject(...)``
site naming an ``ID-Rn`` rule. Those should all execute, because each one is a
decision somebody signed off on and nothing has ever produced.

The census traces in-process only. Anything a test runs in a subprocess (the
engine container, CLI invocations via subprocess) is invisible to it, so an
"unexecuted" line in those paths may simply be out of view. It is a floor on
coverage, never a ceiling.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import sys

ROOT = os.path.abspath("src/fhir_sulo")


def error_paths():
    """(abspath, first executable line) -> (kind, source text)."""
    found = {}
    for dirpath, _dirs, files in os.walk(ROOT):
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(dirpath, name)
            source = io.open(path, encoding="utf-8").read()
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue
            lines = source.split("\n")
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    found[(path, node.body[0].lineno)] = (
                        "except", lines[node.lineno - 1].strip())
                elif isinstance(node, ast.Raise):
                    found[(path, node.lineno)] = (
                        "raise", lines[node.lineno - 1].strip())
    return found


_ID_RULE = re.compile(r"\b(ID-R\d+)\b")


def _const_str(node):
    return node.value if (isinstance(node, ast.Constant)
                          and isinstance(node.value, str)) else None


def _leading_str(node):
    """The literal text a message argument starts with.

    Every one of these messages is built with ``%``, so the argument is a
    ``BinOp``, not a ``Constant``. Reading only ``Constant`` is why the first
    version of this matcher found nothing and reported a clean 12 of 12.
    """
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _leading_str(node.left)
    if isinstance(node, ast.JoinedStr) and node.values:
        return _leading_str(node.values[0])
    return _const_str(node)


def rule_sites():
    """Every site that rejects under a reviewed ``ID-Rn`` rule.

    Two spellings, and missing the second is a defect this tool had on the day
    it shipped. ``IdentityService`` rejects with ``self._reject("ID-Rn-...")``,
    which is what the first version looked for -- and it reported "12 of 12
    reviewed rules executed" while **ID-R15 was not in the denominator at
    all**. ID-R15 and ID-R16 live in ``pipeline/services.py`` and reject by
    raising ``ReferenceNotAPerson(reason_code, "ID-Rn. ...")``, a different
    spelling the AST matcher could not see.

    A coverage number computed over a denominator that silently drops cases is
    worse than no number: it reads as reassurance. That is the same shape as
    the defects DR-027 built this tool to find, which is the argument for
    writing it down here rather than quietly widening the regex.
    """
    found = {}
    for dirpath, _dirs, files in os.walk(ROOT):
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(dirpath, name)
            tree = ast.parse(io.open(path, encoding="utf-8").read())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                # 1. self._reject("ID-Rn-...", ...)
                if (isinstance(node.func, ast.Attribute)
                        and node.func.attr == "_reject"
                        and _const_str(node.args[0])):
                    found[(path, node.lineno)] = ("rule", _const_str(node.args[0]))
                    continue
                # 2. raise ReferenceNotAPerson("reason-code", "ID-Rn. ...")
                name_of = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name_of != "ReferenceNotAPerson" or len(node.args) < 2:
                    continue
                reason_code = _const_str(node.args[0])
                message = _leading_str(node.args[1])
                if not reason_code or not message:
                    continue
                rule = _ID_RULE.search(message)
                if rule:                      # a refusal with no ID-Rn is not
                    found[(path, node.lineno)] = (   # a reviewed rule, by design
                        "rule", "%s-%s" % (rule.group(1), reason_code))
    return found


def trace_suite(targets, pytest_args):
    """Run the suite, recording which of ``targets`` executed."""
    seen = set()
    wanted_files = {path for path, _line in targets}

    def dispatch(frame, event, arg):
        return record if frame.f_code.co_filename in wanted_files else None

    def record(frame, event, arg):
        if event == "line":
            key = (frame.f_code.co_filename, frame.f_lineno)
            if key in targets:
                seen.add(key)
        return record

    import pytest

    sys.settrace(dispatch)
    try:
        code = pytest.main(list(pytest_args))
    finally:
        sys.settrace(None)
    return seen, int(code)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rules", action="store_true",
                        help="only ID-Rn rejection sites; these should ALL execute")
    parser.add_argument("--json", metavar="FILE", help="also write the full result")
    parser.add_argument("pytest_args", nargs="*", default=None,
                        help="passed to pytest (default: tests -q)")
    args = parser.parse_args(argv)

    targets = rule_sites() if args.rules else error_paths()
    pytest_args = args.pytest_args or ["tests", "-q", "-p", "no:cacheprovider"]
    seen, code = trace_suite(targets, pytest_args)
    never = sorted(set(targets) - seen, key=lambda k: (k[0], k[1]))

    label = "ID-Rn rejection rules" if args.rules else "error paths"
    print("\n=== %s the suite has NEVER executed ===" % label)
    for path, line in never:
        kind, text = targets[(path, line)]
        print("   %-34s:%-5d %s" % (os.path.relpath(path), line, text[:58]))
    print("\n%d of %d %s executed (pytest exit %d)"
          % (len(targets) - len(never), len(targets), label, code))

    if args.json:
        io.open(args.json, "w", encoding="utf-8").write(json.dumps({
            "pytest_exit": code,
            "total": len(targets),
            "executed": len(targets) - len(never),
            "never": [{"file": os.path.relpath(p), "line": l,
                       "kind": targets[(p, l)][0], "text": targets[(p, l)][1]}
                      for p, l in never],
        }, indent=1))

    # A never-executed REVIEWED rule is a finding; a never-executed defensive
    # guard is not. Only --rules is allowed to fail the command.
    if args.rules and never:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
