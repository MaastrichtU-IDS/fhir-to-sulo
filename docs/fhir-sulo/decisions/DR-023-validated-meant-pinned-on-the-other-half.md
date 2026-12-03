# DR-023 — "Validated" still meant "pinned", on the half R9a did not touch

**Status:** Found by the third adversarial review 2026-11-30; fixed
**Gate:** 1 · corrects the fix recorded for **R9a**

## The same rubber stamp, in the other operand

R9a found that `validated_profiles` meant "declared and recognised": a resource could claim
`vitalsigns` with nothing checking it, and a test asserted exactly that using an *eGFR*. The
fix added real constraint checking and closed the `declared & known` half of the expression.
It left the other half alone:

```python
validated = tuple(sorted(set(m.validated_profiles(rtype)) | conformant))
#                        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ unconditional
```

`Manifest.validated_profiles` takes the resource **type** and returns every profile pinned
`role: "validated"`. For Observation that is `vitalsigns`, which carries five enforceable
constraints. It never looks at the resource. Observed on 982068b:

```
Observation-egfr-a.json    declared=()    validated=('…/Observation', '…/vitalsigns')
```

An eGFR that **declares** `vitalsigns` is rejected on `vs-cat`. The same eGFR that stays
**silent** was credited with having passed it. Rejected for claiming it, awarded it for saying
nothing.

## The fix

A pinned profile now counts as validated on one of two grounds, never on the strength of being
pinned:

- it carries enforceable constraints → it must be **declared and have passed them**;
- it carries none → structural source validation is the whole of what it asserts, so the base
  profile is genuinely checked and is still reported.

The guard is written as the general rule rather than the `vitalsigns` instance of it: for every
profile in `validated_profiles` that was not declared, `enforceable_profiles` must be empty.

## A claim in the review that did not hold

The review reported this as pinned by `tests/contracts/ingest/test_eligibility.py:279`. It is
not: that assertion names the **base** `…/StructureDefinition/Observation` profile, which this
fix preserves. The finding was real; the attribution was wrong, and it was checked rather than
repeated.

## Bounded

`validated_profiles` is a reporting field. It is not a graph-key input, does not appear in the
run record's identity inputs, and emits no triples. Nothing was mis-keyed by this — it was a
false statement about what had been checked, which for a conformance pilot is its own kind of
serious.
