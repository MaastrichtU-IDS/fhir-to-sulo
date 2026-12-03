# DR-030 — the layer below already keys on it

**Owner:** Agent 1 (integration)
**Status:** accepted — **finding only. R14 remains OPEN and unanswered.**
**Gate:** 0 (R14) · corrects the framing in [DR-025](DR-025-the-logical-reference-path-kept-the-whole-defect.md)

## What this is not

It is not an answer to R14. Keying has not moved, no fixture changed, and no
IRI in the corpus is different after this commit than before it. What changed
is that the question is now posed against measurements instead of against a
summary, because the summary was wrong about the only thing a reviewer would
use to choose.

## The finding

R14 asks which wins when a reference carries both `Reference.reference` and
`Reference.identifier`. REVIEW-REQUEST presented three options as though all
three were unbuilt and roughly comparable in cost. Measured on `c73f271`:

**The identity service already implements option B.** Hand `IdentityService`
evidence carrying an address *and* an allowlisted identifier and it keys under
`ID-R12` on the identifier, ignoring source scope and record address:

```
address only,              Patient/123, mumc-r4     -> person-fed66683…  ID-R1
address + carried id 900001, Patient/123, mumc-r4   -> person-39e69ed5…  ID-R12
address + carried id 900001, Patient/777, radboud-r4-> person-39e69ed5…  ID-R12
identifier-only 900001                              -> person-39e69ed5…  ID-R12
```

Two sources, two record addresses, one human, one IRI — and the same IRI the
identifier-only spelling of the same claim produces. That is
`accepted_merge_evidence` executed as written: *"A reference carries exactly
one FHIR Identifier whose system is listed"*, with no exclusion for a reference
that also has an address.

**The pipeline never hands it one.** `ingest/references.py` sets
`identifier_system`/`identifier_value` only on the identifier-only path. On the
address path the carried identifier reaches an evidence note — added by DR-025
precisely so it would stop vanishing — and goes no further. The
`ReferenceEvidence` built in `pipeline/services.py` on the address path sets
`resource_type`, `resource_id`, `canonical_url` and `resource_version_id` and
leaves the two identifier fields unset. `ID-R12` is therefore unreachable from
any reference that has an address.

**Nothing states that as a rule.** The rule set has `ID-R14` for an identifier
*without* an address and `ID-R1` for an address without an identifier. A
reference carrying both falls in neither, and `ID-R14`'s own `when` excludes
itself from the case in so many words — *"has no resource address"*. That
precondition is the strongest evidence available that the both-case was in
view and left unwritten. Everywhere else this pipeline declines to use
evidence, an `ID-Rn` says so; here there is a code comment.

## What it costs to go either way

Option B, injected in a throwaway worktree on 2026-12-03 and then discarded:
two added lines at the literal-reference sites in `ingest/references.py`, one
at the construction site in `pipeline/services.py`. Three lines. The three
IRIs above collapse to one, and **1 test of 975 fails** — the deliberate pin in
`tests/contracts/ingest/test_carried_identifier_is_not_silent.py`, which exists
to make exactly this change visible. 733 contract tests and 242 integration
tests against the live engine were otherwise unaffected.

**No shipped fixture carries a reference of this shape.** All of `fixtures/`
was scanned: zero references carry both an address and an identifier. So no
IRI in the corpus moves under either option — and the ordinary shape of a
cross-organisation reference has never been exercised end to end by this
pilot's corpus at all, which is worth knowing beside the Gate 4 numbers.

Option A is the one with work attached, because choosing it means writing the
rule that does not exist. `cost_accepted` in the policy already accepts that a
person's IRI moves when a record starts carrying an allowlisted identifier, so
the cost A avoids is not the re-keying one.

## One thing that cuts against over-reading the three-IRI figure

When a **person index** is loaded, the address path reunifies already: the
index maps (scope, resource type, resource id) to the person number carried on
the `Patient` *resource*, which the pipeline otherwise never sees
([DR-015](DR-015-person-identifier-index.md)). A carried identifier is the only
evidence available precisely when that resource is **not in the corpus** — the
cross-organisation case. That is a narrower target than "three IRIs, one
human" suggests on its own, and it is exactly the case R14 is about.

## What was changed

- `tests/contracts/identity/test_r14_the_layer_below_already_keys_on_it.py` —
  nine tests pinning all of the above: that the service keys on a carried
  identifier, that the bridge withholds it, that the two spellings of one human
  disagree end to end, that no rule covers the both-case, and that the policy
  text still says the other thing. If keying ever moves, these fail and say to
  rewrite the file rather than relax it.
- `policies/identity-policy.v1.json` 1.2.0 → **1.2.1**:
  `reference_scope.accepted_merge_evidence_r14_gap` records the discrepancy in
  the reviewed artefact. A note, not a rule change — no behaviour and no IRI
  moves, but the bundle digest does, so every graph re-keys its
  `policy_version` on the next run and supersedes in place.
- `tests/contracts/identity/test_lineage_and_audit.py` — the pinned version.
- REVIEW-REQUEST R14 — the corrected framing.

## Why the policy and not only a test

A gap recorded in a test docstring is a gap the next person reading the policy
does not see. The policy is the artefact under review; the code is what
implements it. When the two disagree and only the code knows, the review is
being conducted against a document that is not true. That is the same shape as
DR-027's census reporting a ratio over a denominator that silently dropped a
rule, and as DR-022's type check whose two sides came from one value: the
instrument said the thing was fine, so nobody looked.

## A numbering collision, raised again

Identity rule `ID-R14` and review item `R14` are unrelated and collide. So do
`ID-R15` and `R15`. The first draft of this work's test asserted "no rule
mentions both an address and an identifier" and failed on `ID-R14`, which is
about something else entirely. An offer to renumber the review items is
outstanding and unanswered.


---

## Addendum, 2026-12-03 — independent review, and three of these numbers were wrong

An independent Opus review of this record re-measured its claims. The structural
finding stands and was confirmed: `IdentityService` already keys on a carried
identifier, the bridge withholds it, and no `ID-Rn` covers the both-case. The
**costing** does not stand. All three corrections below were reproduced here
before being written down.

**1. The three-line patch regresses the person-index path.**
`_allowlisted_person_identifiers` consults the index only in the branch where
the candidate carries no identifier at all. Pass a carried **non-allowlisted**
identifier through — an MRN, a visit number, a local record number, the
ordinary content of `Reference.identifier` on a cross-organisation reference —
and the index lookup is skipped, the allowlist check fails, the candidate
contributes nothing, and the person falls back to the record address. Measured
with an index loaded, `Patient/123` carrying the synthetic person number:

```
                            baseline                 3-line patch
address only                ID-R12 person-39e69ed5   ID-R12 person-39e69ed5
address + NON-allowlisted   ID-R12 person-39e69ed5   ID-R1  person-fed66683
address + allowlisted       ID-R12 person-39e69ed5   ID-R12 person-39e69ed5
address + CONFLICTING       ID-R12 person-39e69ed5   ID-R12 person-d304d16b
```

Row two is R14's own defect running backwards, introduced by R14's own fix. A
fourth line in `identity/service.py`, falling back to the index when the
carried system is not allowlisted, repairs it — verified. **So option B is
four lines, and the fourth is in the file this record says needs no change.**

**2. Row four makes option C implementable.** A carried identifier that
conflicts with the index wins silently: no note, no refusal, the same rule id
as agreement. That is detectable whenever an index is loaded, so C is not an
alternative to B — it is the refusal rule B needs.

**3. "1 test of 975" is 4 of 1158.** The suite is 743 contracts + 242
integration + **173 engine**; 975 omitted `tests/engine` entirely and
miscounted the rest. Three of the four current failures are in this record's
own test file, added in `e24ee59` after the measurement was taken. `tests/engine`
does pass, so the conclusion survived; the number as printed did not.

**4. A third construction site.** A contained reference carrying an allowlisted
identifier still keys `ID-R8` on the container. "Two in ingest" is two of three
literal branches. DR-020 may be right to keep contained resources out of this,
but it should be a ruling rather than the same omission a third time.

## The part that matters more than the arithmetic

This record reported that no shipped fixture carries a reference with both an
address and an identifier, and offered it as reassurance: *"no IRI in the
corpus moves either way."*

That reading is backwards. **1154 of 1158 tests pass with the regression in (1)
live** — including `tests/integration/test_multi_source_reunification.py`,
the one test written specifically to prove reunification works end to end —
*because* nothing in the corpus exercises this shape. The zero is not a safety
margin. It is the reason this path cannot be measured by the corpus in either
direction, and it was printed here as though it were evidence of safety.

That is the same failure the rest of this record diagnoses in somebody else's
code: an instrument reporting a clean result over a set that cannot contain the
defect. DR-027 found it in the census denominator, DR-022 in a type check whose
two sides came from one value. This is the third, and it is in the record that
names the first two.

`tests/contracts/identity/test_a_carried_identifier_must_not_shadow_the_index.py`
pins the trap at the service level, so whoever implements option B meets it
rather than discovers it. Keying remains unchanged; R14 remains the reviewer's.


---

## Second addendum, 2026-12-03 — a better shape, measured

The first addendum says option B needs a fourth line in `identity/service.py`
to stop a carried non-allowlisted identifier shadowing the index. There is a
better shape and it **subsumes** that repair. Reproduced here before writing.

Make `_allowlisted_person_identifiers` **collect both** sources for a
candidate — the carried identifier and the indexed one — instead of treating
the index as a fallback reached only when the carried fields are empty. With
the ingest/bridge passthrough also applied, index holding
`Patient/123 -> SYN|900001`:

```
address only                ID-R12  person-39e69ed5
address + NON-allowlisted   ID-R12  person-39e69ed5        regression gone
address + allowlisted       ID-R12  person-39e69ed5        dedups to one pair
address + CONFLICTING       REFUSED ambiguous-person-identifier
```

Full suite: **4 failed, 1154 passed** — the same four deliberate pins, nothing
else.

**So option C needs no new mechanism.** Two distinct `(canonical, value)` pairs
hit `ID-R13`'s existing arity check at `service.py:209`; an agreeing pair
dedups to one and never fires. The ambiguity machinery this project already
has covers the conflict case exactly.

**But it needs a new reason code, and the reason is one this project has
already ruled on.** `ID-R13`'s message reads *"reference %r carries %d
discordant person-identifying identifiers"*. Here the reference carries
**one**; the other came from the index. The refusal is correct and its stated
reason is false about the operator's data — which is precisely the situation
DR-029 addressed when it split `ID-R16` out of `ID-R15`. Same mechanism, same
outcome, new reason code, dispatched on the provenance of each pair. The arity
check itself does not change.

## R14's third sub-case: the contained reference

`{"reference":"#p1","identifier":{BSN,…}}` still keys `ID-R8` on the container
and ignores the identifier. **DR-020's reasoning does not reach it.** DR-020 is
about index-key collision on `(scope, resource_type, resource_id)`: a contained
id coinciding with a top-level id matched the wrong record and fused the two
*on a coincidence of ids, not on evidence*. A BSN arriving **on the reference**
involves no id matching at all, and `why_this_is_keying_and_not_merging` argues
the other way — a business identifier in an agreed namespace is an identity
criterion for the person, as true of one named by a contained stub as by a
top-level record.

Two cautions, because this is the place not to decide quietly. Part of DR-020's
*risk* survives although its reasoning does not: a contained `Patient` and a
top-level `Patient` carrying the same BSN become one person — right when the
BSN is right, and DR-020's failure mode again when someone populates an
identifier carelessly on a stub, except now it fuses on an assertion rather
than a coincidence. Better evidence, worse error when wrong. And this is where
the record/fact distinction is thinnest: `ingest/references.py`'s own module
docstring says concept note §2 *"bites hardest here"*, because a contained
resource has no independent existence.

It should be ruled on as R14's third sub-case rather than inherited from the
main answer — and if it passes through, in the same change as the other two
sites, so there is no fourth round of this.
