# DR-022 — A reference keyed on the type it was *expected* to have

**Status:** Found by the third adversarial review 2026-11-30; fixed
**Gate:** 0 · follows [DR-021](DR-021-a-flag-that-could-not-be-used-and-guards-that-did-not-guard.md)
**Review item:** R13 (OPEN — the reviewer decides, not me)

## The field that was written twice and read nowhere

`ReferenceEvidence.target_resource_type` was set by the reference resolver at
`ingest/references.py:197` and `:221`. A sweep of `src/` and `tests/` found **zero reads.**
The identity bridge substituted the type the element was *supposed* to point at:

```python
# pipeline/services.py:136 and :199, on 982068b
resource_type=expected_type,                               # the parsed type, discarded
IdentityRequest(ev.raw_reference, (expected_type,), (evidence,), ...)
```

Both sides of ID-R5's type check — the candidate's type and the expected set — therefore came
from one value. **The rule could not fire on any pipeline path.** It was exercised only by unit
tests that hand-built the evidence, which is the shape DR-021 had just finished correcting
elsewhere: a guard that cannot fire where it matters.

The field was added during the R8b work *specifically* to carry the real type, and was never
wired to its consumer. The comment left beside the defect —

> `Patient/c7` and `Practitioner/c7` still stay distinct: `resource_type` is also a key input

— is true only when each is referenced from the slot that expects it.

## What it did, observed through the real pipeline

Scope `mumc-r4`, an index built from `fixtures/multi-source/` by the shipped
`allowlist_from_policy()`:

```
Patient/123       -> person-fed66683cfc082719cfff8fe69a46558   key_inputs.resource_type=Patient
Device/123        -> person-fed66683cfc082719cfff8fe69a46558   key_inputs.resource_type=Patient
Group/123         -> person-fed66683cfc082719cfff8fe69a46558   key_inputs.resource_type=Patient
Practitioner/123  -> person-fed66683cfc082719cfff8fe69a46558   key_inputs.resource_type=Patient
Location/123      -> person-fed66683cfc082719cfff8fe69a46558   key_inputs.resource_type=Patient
```

With an index loaded, all five instead resolved to the cross-hospital
`person-39e69ed5…` of the PR description's own Turtle block — so **a device inherited a
human's national person number.**

`Observation.subject` targets Patient | Group | Device | Location in R4 and
`Encounter.participant.individual` targets Practitioner | PractitionerRole | RelatedPerson.
None of those rows is malformed input. A device measurement became a named human, status
`MAPPED`, and `key_inputs` recorded `Patient`, so the emitted lineage showed a clean Patient
derivation. **Nothing in the output named the type the reference actually had.**

Second face, in the clinician slot: a `Patient/c7` placed in
`Encounter.participant[0].individual` became `Practitioner/c7`, person number and all.

### The under-merge, same root cause, opposite direction

`PERSON_RESOURCE_TYPES` indexes `RelatedPerson`. The lookup key was always the *expected* type,
and the only expected types in the system are four positional literals in `pipeline/families.py`
— `Patient` ×3 and `Practitioner` ×1. So a human whose person identifier was learned from a
`RelatedPerson` record **could never be found**: they fell through to record-address keying and
received a second IRI, with the index entry that would have prevented it sitting unread.

This is the seventh false merge found in this identity path, and it was found *after*
DR-014…DR-021 had each been closed. 1,062 tests were green over it.

## The fix, and why it is not the one-liner it looks like

The obvious repair — pass `ev.target_resource_type` instead of `expected_type` — is wrong on
its own. `RelatedPerson` **is** a legal `Encounter.participant.individual` target and **is** a
person, so checking the actual type against a single expected type of `Practitioner` would turn
an over-merge into a wrong *refusal* of a conformant human reference. An element needs a set of
legal targets and a person-denoting subset of it, not one expected type.

`policies/identity-policy.v1.json` (now `1.1.0`) gains `reference_target_interpretation`, which
keeps two questions apart that the old code had fused:

| | question | kind of claim | on violation |
|---|---|---|---|
| `fhir_r4_targets` | may this element point at this type? | a fact about the FHIR R4 spec | **ID-R5**, non-conformant input |
| `person_denoting` | does this legal type denote a human? | an ontological interpretation, with a review status | **ID-R15**, conformant but no person |

```
Observation.subject                 Patient|Group|Device|Location   person: Patient
Encounter.subject                   Patient|Group                   person: Patient
Encounter.participant.individual    Practitioner|PractitionerRole|RelatedPerson
                                                                    person: Practitioner, RelatedPerson
```

`PractitionerRole` is deliberately **not** person-denoting: it is a role resource, the human
sits behind its `.practitioner` reference, and this pilot does not dereference it. Minting a
person from it would repeat the OntoClean error R8a corrected.

The contained branch of the resolver now carries the contained resource's own type too; it had
been recorded in a note only.

An element with no entry in the table is **rejected**, not defaulted. Defaulting to the expected
type is precisely what produced this defect.

## Zero re-key

No shipped fixture holds a reference whose actual target type differs from its expected type
(checked: 0 across every fixture). `fixtures/expected/build.py --check`, `fixtures/r4/build.py
--check` and `maps/r4/rehash.py --check` all stayed `ok` and **no expected graph moved.** A
changed expected graph would have meant the fix did something it should not have.

## What the reviewer still owns

Refusing `Observation.subject` → `Group` or `→ Device` changes the outcome for **conformant
FHIR**: these resources previously mapped (to the wrong person) and now produce no person at
all. That is a safer answer, not an approved one. It is **R13**, `Status: OPEN`.

Every entry in the new table is `pilot-provisional`. Nothing here is signed off.
