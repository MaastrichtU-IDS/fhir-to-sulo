"""No test class may sit below a module's ``if __name__ == "__main__"`` block.

A silent skip, found by adversarial review on 2026-12-02 and mentioned only as
a caveat -- which is what made it worth chasing.

`tests/integration/test_refusals_reach_the_operator.py` had its four newest
tests appended *after* the trailing `unittest.main()` call. Under pytest and
under `unittest discover` the module is imported in full first, so all nine ran
and nothing looked wrong. Run the file the way its own `__main__` block invites
(`python tests/integration/test_refusals_reach_the_operator.py`) and
`unittest.main()` executes before those classes exist:

    as committed in 08d5c35   Ran 5 tests   OK
    with the block moved      Ran 9 tests   OK

Both say OK. One of them is running half the file. This project's standing rule
is that **a skip is not a pass**, and a test that cannot be collected is the
quietest skip there is -- it is not reported, not counted, and not yellow.

Appending to the end of a test file is the most natural edit there is, and on
any file whose `__main__` block is not last it silently disables what you
added. So this is a property of every test module, not a one-off repair.
"""

import ast
import io
import os
import unittest

# tests/contracts/<this file> -> tests/contracts -> tests -> repo root.
# THREE dirnames. The first version of this line had two, so TESTS pointed at
# `tests/tests`, os.walk yielded nothing, and both assertions below passed over
# an empty list. It reported OK while checking zero files -- which is the exact
# defect this module exists to catch, and the exact defect fixed in
# tools/error-path-census.py in the same commit. A path computed wrong does not
# fail; it succeeds quietly, which is why `test_the_walk_found_the_test_tree`
# exists and why every tool here that walks a tree should have one.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TESTS = os.path.join(REPO, "tests")


def _modules():
    for dirpath, _dirs, files in os.walk(TESTS):
        for name in sorted(files):
            if name.startswith("test_") and name.endswith(".py"):
                yield os.path.join(dirpath, name)


def _main_guard_line(tree):
    """Line of an ``if __name__ == "__main__":`` statement, or None."""
    for node in tree.body:
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if (isinstance(test, ast.Compare)
                and isinstance(test.left, ast.Name)
                and test.left.id == "__name__"):
            return node.lineno
    return None


class NothingRunnableHidesBelowTheMainGuard(unittest.TestCase):
    def test_the_walk_found_the_test_tree(self):
        """Without this, every assertion below passes over an empty list.

        A check that silently examines nothing is worse than no check: it is
        green, and it is cited. This asserts the denominator before anything
        is concluded from the numerator.
        """
        self.assertTrue(os.path.isdir(TESTS), "no test tree at %s" % TESTS)
        found = list(_modules())
        self.assertGreater(
            len(found), 50,
            "walked only %d test module(s) under %s; this repo has far more, "
            "so the path is wrong and the checks below mean nothing"
            % (len(found), TESTS))
        self.assertTrue(
            any(f.endswith("test_refusals_reach_the_operator.py") for f in found),
            "the module this guard was written for is not in the walk")

    def test_no_test_class_is_defined_after_main(self):
        offenders = []
        for path in _modules():
            tree = ast.parse(io.open(path, encoding="utf-8").read())
            guard = _main_guard_line(tree)
            if guard is None:
                continue
            for node in tree.body:
                if (isinstance(node, ast.ClassDef)
                        and node.lineno > guard
                        and any(f.name.startswith("test_") for f in node.body
                                if isinstance(f, ast.FunctionDef))):
                    offenders.append("%s:%d %s (guard at :%d)" % (
                        os.path.relpath(path, REPO), node.lineno, node.name, guard))
        self.assertEqual(
            offenders, [],
            "test class(es) defined below the __main__ guard; running the file "
            "directly skips them silently:\n  " + "\n  ".join(offenders))

    def test_no_module_level_test_function_is_defined_after_main(self):
        offenders = []
        for path in _modules():
            tree = ast.parse(io.open(path, encoding="utf-8").read())
            guard = _main_guard_line(tree)
            if guard is None:
                continue
            for node in tree.body:
                if (isinstance(node, ast.FunctionDef)
                        and node.name.startswith("test_")
                        and node.lineno > guard):
                    offenders.append("%s:%d %s" % (
                        os.path.relpath(path, REPO), node.lineno, node.name))
        self.assertEqual(offenders, [], "\n  ".join(offenders))


if __name__ == "__main__":
    unittest.main()
