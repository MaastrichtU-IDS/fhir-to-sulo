# DR-029 — a role is not a person, but it names one

**Owner:** Agent 1 (integration)
**Status:** accepted — **R13 answered by the reviewer, 2026-12-02**
**Supersedes nothing. Refines:** DR-022 (ID-R15), DR-010 (R8a, OntoClean)

## The ruling

R13 asked whether a conformant FHIR reference that names no human should be
refused (**A**), mapped with a non-person subject (**B**), or decided case by
case (**C**). The reviewer took **A**.

B was declined because a graph with a `Device` where a person belongs is wrong
in a way no downstream consumer can detect — it type-checks, it validates, it
answers queries, and every answer is false. C because a case-by-case rule is
not a rule; it is a place for a later run to differ from this one.

The pipeline already behaved as A. What changes is that A is now a ruling on
the record rather than an implementation detail nobody had ruled on, and
`reference_target_interpretation` moves from `pilot-provisional` to `approved`.

## R13a — the part that was actually wrong

`_person_target_type` asked one question — is this target type in
`person_denoting`? — and gave every "no" the same reason code:

```
ID-R15 target-is-not-a-person
  Observation.subject              -> Device/123            no human exists
  Observation.subject              -> Group/123             no human exists
  Observation.subject              -> Location/123          no human exists
  Encounter.participant.individual -> PractitionerRole/pr1  A HUMAN EXISTS
```

The last row is not like the others, and ID-R15's own text made it a lie. It
says *"only Practitioner, RelatedPerson denote a human, so there is no person
to mint."* Against a `PractitionerRole` that is **false**. A PractitionerRole
names a human by construction: `PractitionerRole.practitioner` points at them.
We refuse it because this pilot does not dereference that hop.

That is a limit of **this pipeline**, not a fact about the operator's data, and
the difference is operational, not philosophical. Told
`target-is-not-a-person` about a conformant `PractitionerRole`, an operator's
correct next move is to go looking for a defect in a source that has none.

**ID-R16 `person-behind-an-undereferenced-role`** splits it out. The refusal is
byte-for-byte the same decision — no person minted, no target graph — because
minting one from a role resource would give a role's identity to a human, which
is precisely the OntoClean error R8a corrected (DR-010). Only the stated reason
moved, and it now names the limit as ours.

## What was NOT decided

- The dereference was **not** requested. Following `PractitionerRole.practitioner`
  stays out of scope.
- **R13b** is unchanged: `RelatedPerson` is person-denoting, and reunification
  stays off because no real-world identifier system is enabled.
- No terminology or vocabulary binding moved. `clinically_signed_off_statuses`
  is still empty. R13 ruled on which conformant references are refused; it is
  not clinical sign-off, and the review request now says so explicitly.

## The test that had to change, and why that is worth reading twice

`test_nothing_is_approved_without_a_reviewer` asserted that **nothing** in the
table was approved. Its docstring: *"R13 is open. Nothing in this table may
claim sign-off yet."* It existed to stop an agent marking its own ontological
interpretation as reviewed — which is to say, it existed to stop me.

R13 is now answered, so the assertion contradicts a real ruling. The guard is
**re-pointed, not removed**: an `approved` status must now be backed by a
`reviewer_item` recording which item was answered and when, and an element may
not be approved under a table that is not. An approval with nothing behind it
still fails, which is the only property that mattered.

This is the one change in this record a reviewer should check by hand. A test
written to constrain the agent, edited by that agent, is worth more scrutiny
than the feature it guards.

## Evidence

ID-R16 is executed, not merely written — DR-026's rule, that a branch with no
test that runs it is a claim rather than a fix. Disabling the branch
(`if False and actual in behind_a_role`) fails four tests:

```
TheNewRuleActuallyFires::test_a_practitioner_role_is_refused_as_id_r16
TheNewRuleActuallyFires::test_the_reason_names_the_hop_we_declined_to_take
TheNewRuleActuallyFires::test_the_reason_does_not_claim_there_is_no_human
TheOtherRefusalIsUnchanged::test_the_two_reason_codes_are_distinct
```

The other seven keep passing, which is the point: the outcome did not change.
Pipeline-level evidence is in `tests/integration/test_refusals_reach_the_operator.py`,
through the `encounter` family against the live engine, including that the new
reason code reaches the batch line an operator triages on.

## Cost

`policy_version` is a graph-key content field, so editing the policy re-keys
every graph. That is the designed behaviour and it is not a fork: the re-keyed
graph lands in the same replacement slot and supersedes in place, so the cost
is a re-run. Identity IRIs are untouched — `key_revision` did not move, and
nothing that resolved before resolves differently now.

`identity-policy.v1.json` goes 1.1.0 → 1.2.0.
