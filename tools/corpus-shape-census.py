#!/usr/bin/env python3
"""Which reviewed rulings does the stored corpus actually contain a case for?

    PYTHONPATH=src .venv/bin/python tools/corpus-shape-census.py
    PYTHONPATH=src .venv/bin/python tools/corpus-shape-census.py --json out.json

Why this exists
---------------
``error-path-census.py`` answers *which `except`/`raise` sites has the suite
executed?*  It is a census of the **code**. This is the other half: a census of
the **inputs**, and three separate defects on this branch lived in the gap
between them.

Each was found by hand, late, and each had the same shape -- a reviewed ruling
with no stored case that could exercise it:

* DR-029 S3. ``Encounter.participant.individual -> RelatedPerson`` mapped a
  guide dog to ``ex:Person``. No fixture contains a RelatedPerson, so every
  run was green.
* DR-030. A reference carrying an address **and** an allowlisted identifier
  keys one way at the service and another through the bridge. No fixture
  carries that shape; 1154 of 1158 tests pass with the regression live.
* R15. ``Encounter`` element coverage had never been audited at all.

In each case a zero was read, by me, as reassurance -- "no fixture has this
shape, so nothing is wrong". It is the opposite. **An empty cell means the
corpus cannot test that ruling in either direction.** A green suite over an
empty cell says nothing about the cell, and this tool exists so that nobody has
to rediscover that by shipping a wrong graph.

What this does NOT see
----------------------
Three limits, stated here rather than discovered later:

1. **Stored fixtures only.** Contract tests build resources inline in Python
   (``copy.deepcopy(_egfr())`` and mutate). A cell empty here may still be
   exercised by a test. The ``mentions`` column is a weak text signal for that
   and is **not** evidence of execution.
2. **Occupied is not reachable.** ``pipeline/families.py`` consults only
   ``Encounter.participant[0].individual`` (DR-201). A fixture carrying a
   RelatedPerson at ``participant[1]`` would occupy the cell and still never
   reach the identity service. Occupancy is a floor on coverage, never a
   ceiling, and the report flags indices above 0.
3. **The declared set is the policy's, not FHIR's.** R15 is open precisely
   because the table names 3 elements where R4 has far more. A cell that is
   not declared cannot be counted empty here; it is simply absent, which is
   the larger gap R15 asks about.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = os.path.join(REPO, "policies", "identity-policy.v1.json")
CORPUS_ROOTS = ("fixtures",)
TEST_ROOT = "tests"

_INDEX = re.compile(r"\[\d+\]")


def _norm(path):
    """``Encounter.participant[0].individual`` -> ``Encounter.participant.individual``."""
    return _INDEX.sub("", path)


def _load(path):
    return json.loads(io.open(path, encoding="utf-8").read())


def declared_cells(policy):
    """(element, target type) pairs the policy carries a ruling for.

    The ruling is whichever of ``person_denoting`` /
    ``person_behind_an_undereferenced_role`` / neither the type falls in. All
    three are decisions somebody signed off on, so all three are cells.
    """
    cells = {}
    elements = policy["reference_target_interpretation"]["elements"]
    for element, entry in sorted(elements.items()):
        denoting = set(entry.get("person_denoting", ()))
        behind = set(entry.get("person_behind_an_undereferenced_role", ()))
        for target in entry.get("fhir_r4_targets", ()):
            if target in denoting:
                ruling = "person"
            elif target in behind:
                ruling = "no-person (role)"
            else:
                ruling = "no-person"
            cells[(element, target)] = ruling
    return cells


def _target_type(ref, contained_types):
    """The resource type a Reference names, and how we know.

    ``Reference.type`` is authoritative when present. Otherwise the address is
    parsed -- NOT with ``rsplit("/", 1)``, which is the string surgery DR-018
    removed after it turned ``Patient/123/_history/2`` into the id ``2``.
    """
    explicit = ref.get("type")
    if isinstance(explicit, str) and explicit:
        return explicit, "Reference.type"
    address = ref.get("reference")
    if isinstance(address, str) and address:
        if address.startswith("#"):
            return contained_types.get(address[1:], "<<contained-missing>>"), "contained"
        parts = [p for p in address.split("/") if p]
        if len(parts) >= 2 and parts[-2] == "_history":
            parts = parts[:-2]
        if len(parts) >= 2:
            return parts[-2], "address"
        return "<<unparsed>>", "address"
    if ref.get("identifier"):
        return "<<identifier-only>>", "identifier"
    return "<<unparsed>>", "none"


def _is_reference(node):
    if not isinstance(node, dict):
        return False
    return any(k in node for k in ("reference", "identifier", "type", "display"))


def walk_references(resource):
    """Yield (indexed path, normalised path, reference dict) for the resource.

    Walks every node rather than following the declared paths, so a reference
    at an element the table does NOT declare is still seen. That is the whole
    point of the ``undeclared`` section of the report: R15's question is about
    elements nobody has ruled on, and a walker that only visits declared paths
    could not have raised it.
    """
    contained_types = {}
    for item in resource.get("contained", ()) or ():
        if isinstance(item, dict) and item.get("id"):
            contained_types[item["id"]] = item.get("resourceType", "<<untyped>>")

    root = resource.get("resourceType", "<<untyped>>")
    out = []

    def descend(node, path):
        if isinstance(node, dict):
            if "reference" in node or ("identifier" in node and "system" not in node):
                out.append((path, _norm(path), node, contained_types))
                return
            for key in sorted(node):
                if key in ("contained", "resourceType"):
                    continue
                descend(node[key], "%s.%s" % (path, key))
        elif isinstance(node, list):
            for index, item in enumerate(node):
                descend(item, "%s[%d]" % (path, index))

    for key in sorted(resource):
        if key in ("contained", "resourceType"):
            continue
        descend(resource[key], "%s.%s" % (root, key))
    return out


def corpus_files():
    found = []
    for root in CORPUS_ROOTS:
        base = os.path.join(REPO, root)
        if not os.path.isdir(base):
            raise SystemExit("corpus-shape-census: %s does not exist; refusing "
                             "to report a ratio over nothing" % base)
        for dirpath, _dirs, files in os.walk(base):
            for name in sorted(files):
                if not name.endswith(".json"):
                    continue
                path = os.path.join(dirpath, name)
                try:
                    doc = _load(path)
                except ValueError:
                    continue
                if isinstance(doc, dict) and doc.get("resourceType"):
                    found.append((os.path.relpath(path, REPO), doc))
    return found


def test_mentions(types):
    """Text occurrences of each type name under ``tests/``.

    A mention is NOT an execution. It is reported only so that an empty corpus
    cell with a non-zero mention count can be told apart from one with none --
    the first may have an inline test, the second has nothing anywhere.
    """
    counts = dict((t, 0) for t in types)
    base = os.path.join(REPO, TEST_ROOT)
    patterns = dict((t, re.compile(r"\b%s\b" % re.escape(t))) for t in types)
    for dirpath, _dirs, files in os.walk(base):
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            text = io.open(os.path.join(dirpath, name), encoding="utf-8").read()
            for t, pattern in patterns.items():
                counts[t] += len(pattern.findall(text))
    return counts


def census():
    policy = _load(POLICY)
    cells = declared_cells(policy)
    occupancy = dict((cell, []) for cell in cells)
    undeclared = {}
    unresolved = {}
    shapes = {"address only": [], "identifier only": [],
              "address and identifier": [], "neither": []}
    systems = {}
    high_index = []

    files = corpus_files()
    for relpath, resource in files:
        for indexed, normalised, ref, contained in walk_references(resource):
            target, how = _target_type(ref, contained)
            has_address = bool(ref.get("reference"))
            has_identifier = bool(ref.get("identifier"))
            if has_address and has_identifier:
                shapes["address and identifier"].append((relpath, indexed))
            elif has_address:
                shapes["address only"].append((relpath, indexed))
            elif has_identifier:
                shapes["identifier only"].append((relpath, indexed))
            else:
                shapes["neither"].append((relpath, indexed))

            identifier = ref.get("identifier")
            if isinstance(identifier, dict) and identifier.get("system"):
                systems.setdefault(identifier["system"], []).append(relpath)

            cell = (normalised, target)
            if cell in occupancy:
                occupancy[cell].append((relpath, indexed, how))
                if _INDEX.search(indexed) and "[0]" not in indexed:
                    high_index.append((relpath, indexed))
            elif target.startswith("<<"):
                # NOT a target-type gap. A reference that does not resolve to a
                # type has no type to rule on, and filing it under "nobody
                # ruled on this type" would be the tool inventing a governance
                # gap out of a deliberate negative fixture -- `#nobody` exists
                # precisely to fire ID-R9.
                unresolved.setdefault((normalised, target), []).append(relpath)
            elif normalised in set(e for e, _t in cells):
                # Declared element, target type nobody ruled on.
                undeclared.setdefault(("UNRULED TARGET", normalised, target), []).append(relpath)
            else:
                undeclared.setdefault(("UNDECLARED ELEMENT", normalised, target), []).append(relpath)

    # Identifier systems the corpus carries, against the three policy lists.
    allow = dict((e["system"], e.get("status")) for e
                 in policy.get("person_identifying_identifier_systems", ()))
    excluded = set(e["system"] for e
                   in policy.get("person_identifying_identifier_systems_excluded", ()))

    return {
        "files": files,
        "cells": cells,
        "occupancy": occupancy,
        "undeclared": undeclared,
        "unresolved": unresolved,
        "shapes": shapes,
        "systems": systems,
        "allow": allow,
        "excluded": excluded,
        "high_index": high_index,
        "mentions": test_mentions(sorted(set(t for _e, t in cells))),
    }


def report(data, stream=sys.stdout):
    w = stream.write
    cells = data["cells"]
    occupancy = data["occupancy"]
    occupied = [c for c in cells if occupancy[c]]
    empty = [c for c in cells if not occupancy[c]]

    w("corpus shape census -- %d resource files under %s\n"
      % (len(data["files"]), ", ".join(CORPUS_ROOTS)))
    w("=" * 78 + "\n\n")

    w("reviewed (element, target type) rulings with a stored case\n")
    w("-" * 78 + "\n")
    width = max(len("%s -> %s" % c) for c in cells)
    for cell in sorted(cells):
        label = "%s -> %s" % cell
        hits = occupancy[cell]
        mark = "%4d" % len(hits) if hits else "   ." 
        note = "" if hits else "   <- no case, either direction"
        w("  %-*s  %-16s %s%s\n" % (width, label, cells[cell], mark, note))
    w("\n  %d of %d cells occupied.\n" % (len(occupied), len(cells)))
    if empty:
        w("\n  An empty cell is NOT a clean result. It means no stored case can\n"
          "  exercise that ruling, so the suite is silent about it in both\n"
          "  directions. Mentions under tests/ (text, not execution):\n")
        for cell in sorted(empty):
            w("    %-*s  %d mention(s) of %r\n"
              % (width, "%s -> %s" % cell, data["mentions"].get(cell[1], 0), cell[1]))

    w("\nreference shapes carried by the corpus\n")
    w("-" * 78 + "\n")
    for name in ("address only", "identifier only", "address and identifier", "neither"):
        hits = data["shapes"][name]
        w("  %-24s %4d\n" % (name, len(hits)))
    if not data["shapes"]["address and identifier"]:
        w("\n  'address and identifier' is the R14 shape (DR-030). Zero here is\n"
          "  why the service and the bridge can disagree about it undetected.\n")

    w("\nidentifier systems in the corpus\n")
    w("-" * 78 + "\n")
    if not data["systems"]:
        w("  none\n")
    for system, files in sorted(data["systems"].items()):
        if system in data["allow"]:
            status = "allowlist: %s" % data["allow"][system]
        elif system in data["excluded"]:
            status = "excluded"
        else:
            status = "not in any policy list"
        w("  %-62s %-24s %d\n" % (system[:62], status, len(files)))
    unseen = [s for s in data["allow"] if s not in data["systems"]]
    if unseen:
        w("\n  declared but absent from the corpus:\n")
        for system in sorted(unseen):
            w("    %-62s %s\n" % (system[:62], data["allow"][system]))

    if data["undeclared"]:
        w("\nreferences at elements the table does not rule on (R15's question)\n")
        w("-" * 78 + "\n")
        for (kind, element, target), files in sorted(data["undeclared"].items()):
            w("  %-20s %-40s -> %-18s %d\n" % (kind, element, target, len(files)))

    if data["unresolved"]:
        w("\nreferences that resolve to no type at all\n")
        w("-" * 78 + "\n")
        for (element, target), files in sorted(data["unresolved"].items()):
            w("  %-40s -> %-22s %d\n" % (element, target, len(files)))
        w("\n  These are NOT target-type gaps -- there is no type to rule on.\n"
          "  `<<contained-missing>>` is what ID-R9 exists to refuse.\n")

    if data["high_index"]:
        w("\noccupied at an index the pipeline does not consult (DR-201)\n")
        w("-" * 78 + "\n")
        for relpath, indexed in sorted(data["high_index"]):
            w("  %s  %s\n" % (relpath, indexed))

    w("\n")
    return len(occupied), len(cells)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--json", metavar="PATH",
                        help="also write the full census as JSON")
    args = parser.parse_args(argv)
    data = census()
    occupied, total = report(data)
    if args.json:
        serialisable = {
            "files": [f for f, _doc in data["files"]],
            "cells": [{"element": e, "target": t, "ruling": r,
                       "occupied_by": [list(h) for h in data["occupancy"][(e, t)]]}
                      for (e, t), r in sorted(data["cells"].items())],
            "occupied": occupied,
            "declared": total,
            "shapes": dict((k, [list(x) for x in v]) for k, v in data["shapes"].items()),
            "systems": data["systems"],
            "undeclared": dict(("%s | %s -> %s" % k, v)
                               for k, v in data["undeclared"].items()),
            "unresolved": dict(("%s -> %s" % k, v)
                               for k, v in data["unresolved"].items()),
            "mentions": data["mentions"],
        }
        io.open(args.json, "w", encoding="utf-8").write(
            json.dumps(serialisable, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
