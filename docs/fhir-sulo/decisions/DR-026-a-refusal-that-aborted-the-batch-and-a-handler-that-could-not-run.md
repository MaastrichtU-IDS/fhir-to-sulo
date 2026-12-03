# DR-026 — A refusal that aborted the batch, and a handler that could not run

**Status:** Found by the fifth adversarial pass on `2d6b5a1` 2026-12-01; fixed
**Gate:** 0 · corrects [DR-025](DR-025-the-logical-reference-path-kept-the-whole-defect.md),
whose own fix is the second defect below
**Review items:** **R15 (new, open)** — which unpinned elements to pin, and what each means

## How it was found

Not by looking for it. The question on the table was R13 — whether a conformant
reference that names no human should be refused — and reading the R4 spec for
`Observation.subject` turned up the neighbouring sentence:

> If the actual focus of the observation is different from the subject (or a sample of,
> part, or region of the subject), the `focus` element or the `code` itself specifies the
> actual focus of the observation.

`Observation.focus` is the element for "this measurement is not about the subject of
record" — the spec's own example is *"fetus observations in a mother's record"*. It
appears nowhere in this repository. The prediction was DR-022's shape again: a fetal
measurement silently attached to the mother.

**The prediction was wrong, and the safeguard that made it wrong is worth naming.**
`FhirRdfRenderer` refuses any element outside the pinned table instead of dropping it:

```
ManifestError: element Observation.focus is not in the pinned element table; the
renderer refuses unknown elements rather than dropping their content
(acceptance matrix row 'Source fidelity')
```

Nothing is mis-attributed, because nothing renders. That is the correct design and it
held. What did not hold is how the refusal is delivered.

## 1. One conformant resource aborted the whole batch

`ingest_resource` raised; `compose.run_file` calls it at `compose.py:213` outside any
handler; `cli._run_files` calls that inside a list comprehension; `cli.main` catches only
`EngineUnavailable`. Observed at `2d6b5a1` through the real operator CLI, three files
with `focus` in the middle:

```
$ python -m fhir_sulo.pipeline.cli batch --family egfr \
    --source-scope fhir-sulo-fixtures-r4 --out focus-batch.jsonl \
    a-ok.json b-focus.json c-ok.json

  Traceback (most recent call last):
  ...
  ManifestError: element Observation.focus is not in the pinned element table
  exit 1

$ ls focus-batch.jsonl
  ls: focus-batch.jsonl: No such file or directory
```

`a-ok` was mapped and **discarded**. `c-ok` was **never attempted**. No batch file was
written at all, because `cmd_batch` opens the output only after `_run_files` returns. In
a 10,000-resource run, one such resource at position 4,312 costs the entire run and
leaves nothing to resume from.

The trigger set is ten conformant R4 `Observation` elements, each verified through
`ingest_text`:

| | |
| --- | --- |
| `focus` | part of the Normative resource |
| `effectiveTiming`, `valueDateTime`, `valuePeriod`, `valueTime`, `valueBoolean` | |
| `valueInteger`, `valueRange`, `valueRatio`, `valueSampledData` | ordinary for lab results |

This also qualifies the Gate 4 benchmark. "10,000 resources in 235s" was measured on
generated fixtures that by construction use only pinned elements. A real feed containing
one `valueRange` observation produces no output at all.

### Fix

The render is guarded and an unrenderable resource becomes `REJECTED`, with a reason
naming the element, carrying every fact its graph key is a function of — digest, address,
version, scope, renderer — so the refusal reaches the batch line and the audit trail. It
deliberately carries **no** `rdf_graph`, **no** `resolved_references` and
**`validated_profiles=()`**: reference resolution and eligibility both walk the resource
through the same element table that just refused it, and reporting a profile as validated
on a resource that never rendered is the DR-023 mistake with a new cause.

The Source fidelity guarantee is unchanged — nothing dropped silently, no target graph
produced. Only the delivery changes, to the same refusal every other declining path in
this pipeline already uses. Same command, after:

```
wrote 3 entry(ies) to focus-batch.jsonl (2 mapped)
  a-ok      mapped
  b-focus   rejected   unrenderable-source: element Observation.focus is not in the pinned…
  c-ok      mapped
```

An unknown `resourceType` still raises. That is a caller error — the pilot was asked to
do something it has no maps for — not a fact about a resource it was asked to map.

## 2. The DR-025 handler raised `TypeError` the first time it ran

DR-025 recorded that `PolicyInconsistent` escaped `compose.py` as a traceback and that a
refusal must reach an operator as a rejection they can read. The handler written to fix
it:

```python
return PipelineOutcome(
    source=context, family=self.family.name,
    transform=_ineligible(TransformStatus.REJECTED, reason, **identity_keys),
    ntriples=(), notes=(reason,))
```

`ntriples` is a **property** of `PipelineOutcome`, not a field:

```
TypeError: __init__() got an unexpected keyword argument 'ntriples'
```

So the fix for a traceback was a different, less informative traceback. `inputs=` was
missing as well, so even constructed it would have made `batch_entry` raise *"outcome
carries no RunInputs"* and killed the batch a second way.

**No test ever executed the handler.** It was added with the exception class it catches,
and nothing raised that class through the pipeline. 1097 passing tests said nothing about
it, and `gate-check --all` reported 5 of 5 with this in place.

## What this says about the method

Three passes in a row now have found the defect **inside the previous pass's fix**:
DR-022 → DR-025 → DR-026. The common factor is not carelessness about the diagnosis; each
diagnosis was right. It is that the fix was reasoned about and not **executed**:

- DR-025's handler was read and believed, never run.
- DR-022's logical branch was assumed to share the literal branch's fix.
- Here, "the renderer refuses unknown elements" was true, and the conclusion drawn from
  it — that the pipeline therefore handles them — was not.

The rule the tests now encode: **a handler with no test that executes it is not a fix, it
is a claim.** `TheRefusalHandlersActuallyExecute` exists for that and nothing else; both
of its cases would have passed vacuously as an `assertRaises`.

## R15, raised and not answered

Which of the ten elements should be pinned, and what each means in SULO, is **not decided
here**. Each is a mapping question with a clinical answer:

- `valueRange` / `valueRatio` as a SULO SOLID quantity — a range is not a magnitude.
- `valueInteger` for a count-valued observation.
- `focus`: does an observation whose focus differs from its subject mean *refuse*, or
  *map to the focus*? The spec's fetus case argues these are clinically distinct, not
  interchangeable.

Until R15 is answered the conservative outcome stands: such a resource is rejected with
its element named, and no graph is asserted about it.
