# DR-025 — The logical-reference path kept the whole of DR-022's defect

**Status:** Found by the re-review of `2b56915` 2026-11-30; fixed
**Gate:** 0 · corrects [DR-022](DR-022-a-reference-keyed-on-the-type-it-was-expected-to-have.md),
which claimed to close this
**Review items:** R13 (open), **R14 (new, open)**

## The eighth false merge, in the fix for the seventh

DR-022 fixed the literal-reference path and left the sibling branch untouched.
`pipeline/services.py` called `_target_rule` for the element's person types and **never called
`_person_target_type`**, so neither the legality check (ID-R5) nor the person-denoting check
(ID-R15) ran. `references.py` parsed `Reference.type` into `declared_type` and used it in a
**note only**, so `ev.target_resource_type` was always `None` on this path and
`logical_type = ev.target_resource_type or expected_type` was always `expected_type`.

The comment I wrote to justify it was false:

> A logical reference carries no address and no parsed target type, so the element's declared
> person types are all there is to go on.

`Reference.type` is the type. It was being read and thrown away, which is the identical
mistake — a field parsed, recorded in prose, and never consulted — that DR-022 exists to
record.

Observed at `2b56915`, index holding `Patient/123` with person number `900001`:

```
reference = "Device/123"                               -> REFUSED target-is-not-a-person
{"type": "Device",   "identifier": {BSN, "900001"}}    -> person-39e69ed5…  ID-R12, MAPPED
{"type": "Group",    "identifier": {BSN, "900001"}}    -> person-39e69ed5…
{"type": "Location", "identifier": {BSN, "900001"}}    -> person-39e69ed5…
```

**The same assertion written logically instead of literally got the opposite answer**, and the
answer it got was a human's national person number attached to a device. `PractitionerRole` —
the one type the new table explicitly calls out as *not* person-denoting — passed too.

This path is not an obscure corner: the identity policy calls R8b *"the primary cross-system
identity rule"*, and ID-R12 keys on the identifier **alone**, so the type check was the only
thing standing between a device and a person.

### Fix

`Reference.type` is recorded as `target_resource_type`, and the branch calls
`_person_target_type` like its sibling. A logical reference with **no** `Reference.type` is
**refused** (`reference-target-type-unparsed`) rather than defaulted to the expected type —
defaulting is how this went wrong twice.

The new tests assert the property rather than the instance: *the two spellings of one claim
must get the same answer*, whatever that answer is.

## Two escapes that were tracebacks, not refusals

- `Encounter.participant[0].individual` absent while `participant` is present (0..1 in R4, and
  it ingests as ELIGIBLE) raised a bare `KeyError` out of `entity_for_reference`. Declining is
  a designed outcome of that function; crashing is not. It is now
  `reference-element-absent`.
- `PolicyInconsistent`, raised when a caller and the reviewed table disagree, escaped
  `compose.py`, which caught only `ReferenceNotAPerson`. A self-contradictory policy is a
  defect in the policy, but it must still reach an operator as a rejection they can read.

## The table had no contract test at all

DR-022 shipped `reference_target_interpretation` — the table that decides whether a reference
names a human — with nothing checking it. `test_reference_target_table_is_coherent.py` now
asserts `person_denoting ⊆ fhir_r4_targets`, that every entry declares a status, that nothing
is `approved` while R13 is open, and that **every element the families actually resolve has an
entry** — because an element with no entry is refused, so an unlisted one is a hard failure
the day a family resolves it.

## R14, raised and not answered

`Reference.reference` and `Reference.identifier` are both legal together, and that is the
ordinary shape of a cross-organisation reference. Only the address is used for keying, so a
carried national person number is discarded:

```
mumc-r4     {"reference":"Patient/123", "identifier":{BSN,"900001"}}  -> person-fed66683…
radboud-r4  {"reference":"Patient/777", "identifier":{BSN,"900001"}}  -> person-30ef6675…
the identifier-only spelling of that same BSN                         -> person-39e69ed5…
```

Three IRIs, one human. The policy's `accepted_merge_evidence` says *"A reference carries
exactly one FHIR Identifier whose system is listed"* with no exclusion for references that
also carry an address — so the code and the policy disagree, and the code was winning
silently.

**Keying is unchanged.** Which wins is a reviewed decision (**R14**), and deciding it myself is
exactly what this project's review process exists to prevent. The only change is that the
dropped identifier is now **recorded in the evidence notes**, with a test pinning both that
the note appears and that keying has *not* moved.

## Method note

A fault injection reverting only `services.py` caught 2 of the 4 new tests, because the
resolver half of the fix was still in place and the identity service's own ID-R5 then fired.
Reverting **both** halves — the true `2b56915` behaviour — turned all 4 red. An injection that
reverts part of a fix measures the part it reverted, not the fix.


## The one command the PR tells a reviewer to run exited 1

`make verify-clean-clone` is the reproduction instruction in the PR description and in
`GATE-0-4-SUMMARY.md`. Run as part of this plan's Gate R5.4, it **failed at step 5/5**:

```
== 5/5  end to end: FHIR JSON -> maps -> store ==
policy declares reference_scope.deployment_mode = 'multi-source', so --source-scope is
required ... (DR-014)
make: *** [verify-clean-clone] Error 1
```

DR-021 made the *operator path* refuse to run without `--source-scope`.
`tools/verify-clean-clone.sh` **is** the operator path and was still invoking the pre-DR-021
command line. Neither pytest nor `gate-check.py` runs that script, so the break sat behind a
published claim of `== clean clone verified ==`. Both commands in `OPERATOR-GUIDE.md`'s
"normal path" section were unrunnable for the same reason — the page whose purpose is telling
an operator how to run this.

This is the DR-021 pattern one level up: there, a flag that could not be used; here, the
verification target that could not run, and the guide that could not be followed.

`tests/contracts/test_documented_commands_run.py` now extracts every `pipeline.cli` invocation
from the script and the guide and hands it to the **real** parser and the **real** policy gate.
The scope in the script is read from `PILOT_SOURCE_SCOPE_ID` rather than typed, so it cannot
drift from the policy.

### Two defects in that guard, caught by injecting into it

**It stubbed the thing it was testing.** The first version patched `cli._run_files` — which is
where the multi-source policy gate lives — so it passed with `--source-scope` deleted. It now
stubs `Pipeline.for_family`, letting the gate run. Fixed only because the plan requires a
fault injection on every new guard; the guard's own output was a confident two green dots.

**It wrote into the working tree.** The guide's commands use relative paths, so the first
version left a real `batch.jsonl` and `store/` in the repo. Output flags are now redirected to
a scratch directory.

Both are the same failure as the one being recorded: a check that looks like it is watching
something and is not.
