# DR-031 — a census of the inputs, not the code

**Owner:** Agent 1 (integration)
**Status:** accepted — instrument and coverage. **No ruling. Nothing approved.**
**Refines:** DR-027 (error-path census), DR-026 (a branch with no test is a claim)
**Bears on:** DR-022, DR-025, DR-029 §3, DR-030, review item R15

## What this adds

`tools/error-path-census.py` answers *which `except` and `raise` sites has the
suite executed?* — a census of the **code**. `tools/corpus-shape-census.py`
answers the other half: *which reviewed rulings does the stored corpus contain
a case for?* — a census of the **inputs**.

Three defects on this branch lived in the gap between those two questions, and
in all three the zero was reported, by me, as reassurance:

| | the zero I reported | what it actually meant |
| --- | --- | --- |
| DR-029 §3 | "no fixture contains a RelatedPerson" — offered as the bound on a guide dog being minted as `ex:Person` | no run could ever have caught it |
| DR-030 | "no IRI in the corpus moves either way" — offered as a reason R14's change was safe | the change is **unmeasurable**; 1154 of 1158 pass with a live wrong-keying regression |
| R15 | `Encounter` coverage "not audited" | nothing had ever looked |

An empty cell means the suite is silent about that ruling **in both
directions**. The instrument exists so nobody rediscovers that by shipping a
wrong graph a fourth time.

## Finding 1 — 3 of 9 reviewed target-type rulings have a stored case

```
Encounter.participant.individual -> Practitioner      person              4
Encounter.participant.individual -> PractitionerRole  no-person (role)    .
Encounter.participant.individual -> RelatedPerson     person              .
Encounter.subject -> Group                            no-person           .
Encounter.subject -> Patient                          person              5
Observation.subject -> Device                         no-person           .
Observation.subject -> Group                          no-person           .
Observation.subject -> Location                       no-person           .
Observation.subject -> Patient                        person             31
```

Six reviewed rulings, no case either way. The one DR-029 §3 is about —
`RelatedPerson` — is among them, still empty.

The R14 shape is a separate axis and also empty: of 44 references in the
corpus, 43 carry an address only, one an identifier only, and **none carries
both**. That is DR-030's cell.

Pinned by `test_the_corpus_cannot_test_most_of_the_table.py`, which fails in
*either* direction — a cell that gains a fixture invalidates the DR-029 and
DR-030 measurements that rest on "no fixture has this shape", and a cell that
loses one means a reviewed ruling went dark.

## Finding 2 — "15 of 15" ranges over 3 of 14 refusals

This is the sharper one, because it is in the instrument built to catch this.

`error-path-census.py --rules` reports **15 of 15 ID-Rn rejection rules
executed**, and `gate-check --all` reports 5 of 5. Both true. But
`pipeline/services.py` raises `ReferenceNotAPerson` at **14** sites with a
reason code an operator receives, and only **3** carry an `ID-Rn` — so the
other 11 are not in that denominator at all. Measured: **6 of those 11 had
never been executed by any of the 1163 tests.**

DR-027's addendum already recorded this failure shape once — the census
counting 12 of 12 while ID-R15 was missing from the denominator. The fix then
was to widen the matcher from one exception class to any string containing
`ID-Rn`. That closed the case in front of it and left refusals carrying **no**
rule id exactly as invisible as ID-R15 had been.

Among the six:

- **`element-not-in-reference-target-table`** is DR-022's guard — the one that
  exists because defaulting to the expected type let
  `Observation.subject -> Device/123` mint `Patient/123`. Never run. It
  *cannot* run from the pipeline as shipped: all three `entity_for_reference`
  call sites in `families.py` are hardcoded to the three declared elements. It
  is live only for the next element somebody adds, which is when it must work.
- **`reference-element-absent`** is DR-025's handler — the one DR-027's own
  docstring describes as "written, reviewed, recorded in a decision record,
  shipped in a PR, and raised `TypeError` the first time it executed". It was
  fixed. The fix still had no test that ran it, which is precisely the
  condition DR-026 says makes a fix a claim.
- **`ambiguous-reference`** at `services.py` produces a string stored verbatim
  in `fixtures/expected/egfr/egfr-reference-ambiguous/outcome.json`. Four tests
  assert that reason code; all four exercise a **different** site —
  `identity/service.py` under ID-R3, with a different message. A shipped
  expected-outcome artifact was quoting a line no test ran.

**Fixed:** five of the six now execute, measured 117 → 122 error paths.

**Not fixed:** `reference-target-unparsed` (`services.py:320`) needs a
reference that resolved to a target but parsed no id from it. No input tried
produces that. Its reachability is **not established** — recorded as unknown
rather than covered by a test that fabricates the state.

## Finding 3 — the repo's two element tables differ (R15, measured here)

`ingest.EXPECTED_REFERENCE_TYPES` names **five** reference-valued elements.
`reference_target_interpretation.elements` rules on **three**. The gap is
`Observation.encounter` and `Observation.performer`: resolved into
`SourceContext.resolved_references`, then never interpreted.

No wrong graph today — `families.py` only ever asks about the three, and the
table's default for an unlisted element is `rejected`. What is wrong is the
guard: `test_reference_target_table_is_coherent.py` carries a class named
**`EveryElementThePipelineResolvesHasAnEntry`** which matches
`entity_for_reference` call sites — elements the pipeline *interprets*, not
elements it *resolves*. It passes with the gap open, and its name says it does
not.

This is R15's question with a denominator that does not depend on reading R4:
3 of 5, inside this repository. It does not replace the ~125-spelling gap
against the R4 StructureDefinitions; it is the part that can be checked
mechanically.

## Finding 4 — "LIVE and testable end to end" is overstated

`identity-policy.v1.json` says the synthetic person-number system is
allowlisted so that

> the R8b mechanism is LIVE and testable end to end rather than
> implemented-but-unreachable.

`tests/integration/test_composed_pipeline.py` says, of the same mechanism:

> It cannot be reached through the pipeline, because every shipped source
> schema requires `Reference.reference` and a FHIR *logical* reference carries
> only `Reference.identifier`.

Both are in the repository; they cannot both be right about "end to end". The
measurement: R8b fires through `entity_for_reference` **only when the logical
reference also carries `Reference.type`** — without it the type check refuses
first, at `reference-target-type-unparsed`. R4 does not require `type`. And
the full pipeline refuses earlier still, at source-schema validation.

So the mechanism is live at the service and at the bridge, and unreachable
end to end. The policy note is corrected to say that; **no allowlist entry
moved**, and this is a wording correction to a note, not a ruling.

The corpus agrees: the one identifier-only reference it carries sits at
`Observation.basedOn`, an element the table does not rule on, and none of the
three declared identifier systems appears in any fixture.

## What was NOT decided

- **No reviewer item is answered.** R13c, R14, R15 and the `approved` question
  are all still open and all still the reviewer's.
- **No keying moved.** `src/` is unchanged by this record. Policy edits are a
  note correction and two recorded measurements; `policy_version` moves, which
  re-keys graphs into the same replacement slot as designed, and identity IRIs
  are untouched.
- **No new gate.** The census is a tool, not a gate condition. Making it one
  changes what "5 of 5" means and is the reviewer's call.
- Whether the 11 ID-less refusals *should* carry rule ids is a reviewer
  question, left open. What is pinned is that the ratio stays visible, so "15
  of 15" is never again read as "everything is covered".

## The pattern, fourth instance

DR-022 → DR-025 → DR-026 → DR-027 each found the defect inside the previous
fix. This is the same series continuing one level up: DR-027 built an
instrument to stop reasoning about untested paths, DR-027's addendum found the
instrument's denominator was narrow, widened it — and the widened denominator
was still narrow in the same way, by the same mechanism, for the same reason.

The honest statement of my failure mode has not changed since DR-029: *I am
reliable at finding a defect once I look, and unreliable at deciding where to
look.* What is new is that both censuses now make "where to look" a question
with a mechanical answer, and that **neither census was what found this** —
reading DR-030's own write-up with the question "what is this zero actually
telling me?" was.
