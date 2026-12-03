# Remediation plan: reference type fidelity, profile-validation honesty

**Opened** 2026-11-30 · **Branch** `integration/gate0-1` · **Base commit** `982068b`
**Trigger** Third adversarial review pass on PR #1 (findings F1 HIGH, F2 MEDIUM).
**Status** COMPLETE — Gates R0–R6 passed. R13 and R14 are open and belong to the reviewer.

This plan is written to be falsifiable. Every gate below states a command and an
expected output. A gate that cannot be mechanised says `MANUAL` and names who
decides. No gate is marked passed on the strength of an argument.

---

## The defect being remediated

`ReferenceEvidence.target_resource_type` is written in two places
(`ingest/references.py:197,221`) and read in **none**. The identity bridge
substitutes `expected_type` — the type an element is *supposed* to point at —
for the type it *actually* points at:

```python
# pipeline/services.py:136 and :199
resource_type=expected_type,          # ev.target_resource_type discarded
...
IdentityRequest(ev.raw_reference, (expected_type,), (evidence,), ...)
```

Both sides of ID-R5's type check therefore derive from the same value, so the
rule is unreachable from production.

### Consequences, all demonstrated

| # | Direction | Input | Wrong output |
|---|---|---|---|
| C1 | over-merge | `Observation.subject = "Device/123"` | mints `Patient/123`'s person IRI, inherits their person identifier |
| C2 | over-merge | `Encounter.participant[0].individual = "Patient/c7"` | becomes `Practitioner/c7` |
| C3 | under-merge | person indexed from a `RelatedPerson` record | never found; second IRI for one human |
| C4 | undetectable | any of the above | `key_inputs["resource_type"]` records the expected type; lineage shows a clean derivation |
| C5 | dead rule | type mismatch | ID-R5 never fires on any pipeline path |

C1 and C2 are **conformant FHIR R4**: `Observation.subject` targets
Patient | Group | Device | Location.

### Second defect (F2)

`ingest/ingest.py:91` unions conformance results with
`m.validated_profiles(rtype)`, which takes only the resource *type* and returns
every profile pinned `role: "validated"` — for Observation that is
`vitalsigns`. An eGFR that **declares** `vitalsigns` is rejected on `vs-cat`;
the same eGFR that stays **silent** is credited with it. R9a closed the
`declared & known` half of this expression and left the manifest half.

---

## Non-negotiable constraints

1. **No expected graph may be weakened to make a test pass.**
2. **Zero re-key.** No shipped fixture has a reference whose actual target type
   differs from its expected type (verified: 0 of all fixture references), so
   every committed expected graph must be **bit-identical** after this work.
   A changed expected graph means the fix did something it should not have.
3. **No source-text assertion counts as a guard.** Every new guard must fail
   when the production code implementing it is reverted.
4. **The Group/Device question is the reviewer's**, not mine. It is recorded as
   an open review item, not marked approved.

---

## Gate R0 — Reproduction

Encode each consequence as a test that fails **on `982068b`** with the specific
wrong output, before any production code changes.

| Criterion | Command | Expected |
|---|---|---|
| R0.1 | new tests, before any fix | ✅ **8 failed, 1 passed** — the 1 is the control (a `Patient` subject must still resolve) |
| R0.2 | `pytest tests -q` | ✅ no pre-existing test changed verdict |
| R0.3 | collection check | ✅ 9 collected, none skipped |

**R0.3 exists because a fault injection here has twice reported a clean result
by not running.** A red result must name the assertion; "no tests ran" is a
failed gate, not a pass.

## Gate R1 — F1: reference type fidelity

Pass `ev.target_resource_type` at both call sites; reject when absent rather
than falling back to the expected type.

| Criterion | Command | Expected |
|---|---|---|
| R1.1 | Gate R0 tests | ✅ 10 passed |
| R1.2 | ID-R5 reachability | ✅ `unexpected-resource-type` raised from a real `Encounter` whose participant is a `Patient`; `target-is-not-a-person` (ID-R15) for a conformant `Device` subject |
| R1.3 | `key_inputs["resource_type"]` | ✅ records `RelatedPerson`, not `Practitioner` |
| R1.4 | builders `--check` | ✅ all `ok`, **no expected graph moved** |
| R1.5 | `pytest tests -q` | ✅ 1072 passed |
| R1.6 | fault injection | ✅ diff confirmed applied, 10 collected, **9 failed** |

**R1.2 found a flaw in the obvious fix.** Passing the actual type against a *single* expected
type would make ID-R5 reject a conformant `RelatedPerson` clinician — turning an over-merge
into a wrong refusal of a real person. Hence the two-part table rather than a one-line change.

## Gate R2 — F2: profile validation honesty

`validated_profiles` must mean *checked and passed* on both halves of the union.

| Criterion | Command | Expected |
|---|---|---|
| R2.1 | eGFR with no `meta.profile` | ✅ `vitalsigns` absent |
| R2.2 | conformant BP that declares it | ✅ `vitalsigns` present — not lost to over-correction |
| R2.3 | `tools/gate-check.py --all` | see Gate R5 |
| R2.4 | fault injection | ✅ diff applied, **2 failed** |

The review attributed this to `tests/contracts/ingest/test_eligibility.py:279`. **That was
wrong** — the assertion there names the *base* profile, which this fix preserves. Checked
rather than repeated.

## Gate R3 — Guards and latent defects

| Criterion | Target | Expected |
|---|---|---|
| R3.1 | the weak guard | ✅ rewritten behaviourally; **4 failed** under the exact DR-014 injection it previously passed |
| R3.2 | `ingest/ingest.py` | ✅ per-source base, and `source_scope_id` now travels in `SubjectContext` |
| R3.3 | `ingest/identity_port.py` | ✅ mock keys on the scope id and **refuses** when it is absent |
| R3.4 | source-text sweep | ✅ 2 rewritten, 2 kept deliberately (Docker invocation shape, unassertable without Docker) |

**R3.4 exposed a real hole rather than tidying one.** Deleting
`source_scope_id=source_scope_id` from `_run_files` left **all 1077 tests green** — the
source-text assertion was the only thing watching it. Both halves of that wiring are now
observed by recording the arguments actually passed, and each of the three kwargs was deleted
in turn and confirmed caught.

## Gate R4 — Claims, records, review item

| Criterion | Target | Expected |
|---|---|---|
| R4.1 | PR #1 body | ✅ all three corrected; the new work described |
| R4.2 | `test_docs_are_current.py` | ✅ 9 passed, including a **new** guard that the index's stated record count is the real one — the staleness class that produced two of the three wrong claims |
| R4.3 | DR-022, DR-023, DR-024 | ✅ written, ★-marked, indexed (48 records) |
| R4.4 | `REVIEW-REQUEST.md` | ✅ **R13** raised with sub-items R13a/R13b, `Status: OPEN`, option A implemented and explicitly **not** approved |

## Gate R5 — Whole-system verification

| Criterion | Command | Expected |
|---|---|---|
| R5.1 | `pytest tests -q` | ✅ **1097 passed** |
| R5.2 | `tools/gate-check.py --all` | ✅ **5 of 5**, no FAIL, no MANUAL |
| R5.3 | builders `--check` | ✅ all ok — zero re-key end to end |
| R5.4 | `make verify-clean-clone` | ✅ `== clean clone verified ==` — **after fixing a real break it exposed** |
| R5.5 | fault-injection matrix | ✅ re-run from a clean tree, each confirmed applied and collected |
| R5.6 | independent re-review | ✅ ran, and **found an eighth false merge** — see Gate R6 |

**R5.2 needed a quiescent tree to mean anything.** `check_mock_services` runs the whole pytest
suite against the *working tree*, so gate-check runs launched in the background while fault
injections were applied reported `Gate 1 BLOCKED` and `Gates passing: 1 of 5`. That was the
harness observing my own injections. Re-run alone: 5 of 5.

**R5.4 was the highest-value criterion in this plan.** `make verify-clean-clone` is the command
the PR tells a reviewer to run, and it **exited 1**: DR-021 made the operator path refuse
without `--source-scope`, and this script *is* the operator path, still on the pre-DR-021
command line. Neither pytest nor gate-check runs it, so the break sat behind a published claim
of `== clean clone verified ==`. Both commands in the operator guide's "normal path" were
unrunnable for the same reason. Now guarded by
`tests/contracts/test_documented_commands_run.py`, which hands every documented command to the
real parser and the real policy gate.

That guard was itself broken twice, and both were found only by injecting into it: it stubbed
`cli._run_files`, *where the policy gate lives*, and passed with `--source-scope` deleted; and
it wrote a real `batch.jsonl` and `store/` into the repo. Its output in both states was two
green dots.

R5.6 is in the plan because the previous two passes each found defects *after*
the prior pass's findings were closed. Closing findings is not evidence of
correctness.

---

## Out of scope

Gate 5. Enabling a real-world identifier system. Clinical sign-off on
`pilot-provisional` bindings. All three remain the reviewer's.


---

# Gate R6 — the eighth, found by R5.6 inside the fix for the seventh

R5.6 required an independent pass against the fixed HEAD, on the reasoning that every prior
pass found defects *after* the previous pass's findings were closed. It did so again.

**DR-025.** `2b56915` fixed the literal-reference path and left the logical one carrying the
whole defect: `Reference.type` was parsed into a note and never consulted, and the branch
called `_target_rule` but never `_person_target_type`, so neither ID-R5 nor ID-R15 ran.
`{"type": "Device", "identifier": {BSN, "900001"}}` returned a human's national person number
while `"Device/123"` was refused — the same assertion, opposite answers.

| Criterion | Expected | Result |
|---|---|---|
| R6.1 | the two spellings of one claim agree | ✅ property asserted, not the instance |
| R6.2 | a logical reference with no `Reference.type` is refused, not defaulted | ✅ `reference-target-type-unparsed` |
| R6.3 | full fault injection (**both** halves of the fix) | ✅ 4 of the 4 new tests red |
| R6.4 | the reviewed table has contract tests | ✅ 7, incl. every resolved element has an entry |
| R6.5 | the two traceback escapes become refusals | ✅ `reference-element-absent`; `PolicyInconsistent` → REJECTED |
| R6.6 | F2 recorded, not decided | ✅ **R14** raised; keying unchanged; the drop is now noted and pinned |
| R6.7 | `pytest tests -q` | ✅ **1095 passed** |
| R6.8 | builders `--check` | ✅ all ok — still zero re-key |

**Two method notes, both the kind that has produced false clean results here before.**

An injection reverting only `services.py` turned 2 of 4 tests red; the resolver half of the fix
was still in place and the identity service's own ID-R5 then fired. Reverting both halves — the
true `2b56915` behaviour — turned all 4 red. *An injection that reverts part of a fix measures
the part it reverted.*

`tools/gate-check.py`'s `check_mock_services` runs the whole pytest suite against the **working
tree**. Gate-check runs launched in the background while fault injections were being applied
reported `Gate 1 BLOCKED` and `Gates passing: 1 of 5`. That was the harness observing my own
injections, not a regression. *A gate-check is only meaningful on a quiescent tree* — it is
re-run below with nothing else touching the repo.
