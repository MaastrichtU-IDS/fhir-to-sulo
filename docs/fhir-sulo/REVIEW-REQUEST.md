# Consolidated review request — clinical and ontology interpretations

**Status:** OPEN — 13 of 15 items have a reviewer answer; **R14 and R15 are raised and unanswered**.
The request is **not closed**.
Answered is not signed off: every terminology and vocabulary binding is still
`pilot-provisional` and **nothing is `approved`**. (Corrected 2026-12-03: earlier revisions of
this line, and of the note under R13, said `clinically_signed_off_statuses` *is empty*. It is
not — it reads `["approved"]` in `unit-policy`, `code-interpretation` and
`participation-type-interpretation`, and `identity-policy` has no such field. What is empty is
the set of entries *holding* that status. The intended point was true; the sentence was not,
and in a document whose job is precision about what is signed off that is the wrong place to be
loose.)

**On what would let `approved` return**, revised the same day and for the same reason: the bar
this request has been holding — a `reviewer_decision` block carrying `reviewer_words` — is
*too loose*, and would not have stopped the self-approval it was written for. A test can check
only that those fields exist and are non-empty, and an agent can write all of them in the
commit that sets the status. The mechanism with the property that matters is a **git-history**
check: blame the policy file, find the commit that last set a status to `approved`, and fail
unless it carries no `Co-Authored-By: Claude*` trailer — better, unless it is signed. Measured
here: 138 commits, **none signed**, 117 trailered; of the 21 untrailed, 18 are merges and three
are early agent commits, so **none is human-authored** and the trailer's absence currently means
"merge", not "human". The seam — a merge is an untrailed commit an agent can make at will — is
written up in `tests/contracts/identity/test_reference_target_table_is_coherent.py`, beside the
assertion it would replace. `reference_target_interpretation` was briefly flipped to `approved` on R13's answer and
has been **reverted** — the answer is real and recorded, but the repository holds no artifact a
test can check it against, and the flip rested on a guard the approving agent had rewritten in
the same commit (DR-029 addendum). Three answers also carry live residues — **R2** is explicitly provisional and flagged
for revisiting against other ULOs, **R8b**'s rule is built and demonstrated but no *real-world*
identifier system is enabled yet, and **R9a** enforces a declared subset of `vitalsigns`. None
of these blocks a gate.
**Answered:** R1 · R2 · R3 · R4 · R5 · R6 · R7 · R8 · R9 · R10 · R11 · R12 · **R13**.
**Open:** R14 (DR-025) — address versus carried person identifier · R15 (DR-026) — ten conformant R4 elements the pilot cannot render. R14 raised 2026-11-30, R15 raised 2026-12-01.
**R13 answered 2026-12-02** (option A, with the R13a split): see [DR-029](decisions/DR-029-a-role-is-not-a-person-but-it-names-one.md).
**R13c is OPEN, raised 2026-12-02** by adversarial review: a `RelatedPerson` is not necessarily
human (R4's own examples include *"A Guide Dog"*), and the pipeline mints a person for one today.
**2 of 14 unanswered.** R12 answered 2026-10-03 (DR-013). R3 is answered bar two residues; R7 is signed off; R8 is fully answered (DR-010 OntoClean, DR-011 identifier keying); R9 is answered and applied (DR-012). R5b closed with nothing to implement; **R5c withdrawn** — its premise was false.
R1's namespace `https://w3id.org/ontostart/fhir2sulo/` is applied; R4, R6 and R11 are being
applied to the maps and shapes.
**Raised by:** Agent 1 (integration lead)
**Opened:** 2026-09-29
**Gate:** 0 (plan §4 Gate 0 requires reviewer sign-off on the record/fact distinction
and the PRO/SOLID target patterns before a map is marked usable)

> **None of the items below are approved.** Plan §2: "The human ontology/clinical reviewer
> approves the domain typing and status policies before a map is marked usable." Plan §6
> rule 4: any disagreement becomes a decision record with an example graph.
>
> Engineering continues in parallel against the concept note's literal example graphs, with
> each item below parameterised so that a reviewer answer flips behaviour without re-authoring
> maps. Where an item is unresolved, the affected output is held at `source-only` rather than
> asserted. No item is being treated as settled by default.

## How to answer

Reply per item with **A**, **B**, … or your own wording. Anything you do not answer stays
open and its dependent gate stays blocked. Items are ordered by how much is blocked behind them.

---

## R1 — The domain vocabulary is a placeholder and needs an owner  ✅ ANSWERED

> **Answered 2026-09-30 — option A**, mint a project-local vocabulary.
> Namespace: **`https://w3id.org/ontostart/fhir2sulo/`**, applied 2026-09-30. The reviewer
> first wrote `wi3d.org`; queried before applying rather than after, because it is a graph-key
> input and correcting it later would have been a second migration. Measured effect: every
> quality IRI re-keyed, every person IRI byte-identical apart from the prefix.
>
> **Option B was withdrawn as offered.** `sulo2snomed.ttl` (25 mappings) covers only SNOMED's
> top-level hierarchies, and `sulo2sphn.ttl` types `sphn#BloodPressure` as
> `sulo:InformationObject`. **Neither maps anything to `sulo:Quality`**, so binding to them
> would collapse the quality and quantity layers that the SOLID pattern separates.
>
> **R1b answered:** the LOINC code denotes the **measurement result**; the quality is a
> separate commitment on the same entry. Recorded as `code_denotes: "result_class"`.
>
> **R1d answered:** yes — verified in the emitted graph, the record is a
> `sulo:InformationObject` that `sulo:refersTo` the event.
>
> **Successor recorded:** RAG over OMOP vocabularies with LLM reranking, out of scope for
> Gates 0–4. Detail and the two properties that keep it droppable-in: DR-008.

**Blocks:** Gate 2, Gate 3, and every target shape. **Highest priority.**

The concept note's worked examples use an `ex:` namespace for every domain class:
`ex:RenalFiltrationQuality`, `ex:EGFRResult`, `ex:ObservationRecord`, `ex:ClinicalEncounter`,
`ex:PatientRole`, `ex:ClinicianRole`, `ex:Person`. §4 describes this as "the `ex:` vocabulary
supplies domain classes and stable project IRIs", but does not say what that vocabulary
actually is.

SULO deliberately does not supply these — it is an upper-level ontology with 17 classes
(verified, DR-002). The pilot cannot emit `ex:` placeholders into a semantic graph.

**Options**

- **A.** Mint a small project-local domain vocabulary in this repository, with a stable
  namespace you nominate, defined as subclasses of the SULO classes already verified.
  Smallest scope; the pilot owns and versions it.
- **B.** Reuse an existing clinical ontology (SNOMED CT, LOINC-as-ontology, or the
  `sulo2snomed` / `sulo2sphn` mappings already in `AIDAVA-DEV/sulo/mapping/`) and bind
  domain classes to it through the reviewed code interpretation table.
- **C.** A hybrid: project-local classes now, each carrying a mapping annotation to the
  external ontology, resolved later.

**What we need from you:** the option, and if A or C, the namespace to mint under.

**The concrete instance awaiting you (R1b):** three domain typings are currently transcribed
from the concept note's examples and are *not* a reviewed commitment —
`33914-3 → ex:EGFRResult` with quality `ex:RenalFiltrationQuality`, and the systolic/diastolic
equivalents for `8480-6` / `8462-4`. Approve or correct them. Note the quality classes interact
with **R4**: they presumably need to be `sulo:Quality`, not bare `sulo:Feature`.

**R1d — what class is the *Encounter record*?** §4 names `ex:ObservationRecord`; §6 names
nothing for the Encounter equivalent. `ex:EncounterRecord` is emitted as a placeholder.

**Sequencing consequence, established since:** answering R1 **re-keys every quality IRI**, not
only R2, because the quality class IRI is one of the quality key's inputs. A test asserts this
and also proves nothing else moves. So R1 and R2 are best answered together, and both are
graph migrations rather than configuration changes.

**Meanwhile:** target shapes are authored against SULO upper-level terms only, with domain
typing emitted through a single indirection point. This is verified, not asserted: a test
hard-codes a domain IRI into a schema and requires the build to fail, and another swaps the
whole vocabulary and requires no schema to change.

---

## R2 — Quality identity: does a quality persist across observations?  ✅ ANSWERED

> **Answered 2026-09-30 — option B (per-observation), provisionally.**
>
> The reviewer was explicit that the underlying question is *not* resolved: whether there is a
> single quality of a kind for an individual or several distinct instances "needs revisiting
> in a coherent theory, compared against other upper-level ontologies". One per event with its
> associated value was chosen as **safest**, not as settled.
>
> Recorded in `policies/identity-policy.v1.json` with that caveat, and a test fails if the
> caveat is ever dropped — a provisional answer quietly becoming a conclusion is the failure
> mode here. Both modes stay implemented; switching re-keys every quality IRI.
>
> **No emitted triple moved.** The fixtures were already generated under per-observation, so
> the policy now states what was already true; `build.py --check` reports no drift on either
> the source or the expected graphs.

**Blocks:** Gate 2 node-key rules, Gate 4 idempotence and correction.
Named as a Gate 0 decision in both documents (concept note §8.2, plan Gate 0).

Concept note §4: "The quality URI is reused under a documented *quality identity policy* only
when the project intends one persisting renal-quality entity for that patient. Otherwise key it
by observation, time, and observable code so independent records do not merge unknowingly."

**Options**

- **A. Persisting quality.** One `RenalFiltrationQuality` per patient; successive eGFR results
  all `refersTo` it. Reads naturally ("this patient's renal filtration"), and supports
  trend queries over one entity. Risk: merges records that may not be commensurable
  (different methods, different labs), and a correction to one observation touches a
  shared node.
- **B. Observation-scoped quality.** Key by `(patient, observable code, effective time,
  observation version)`. No unintended merging; correction is cleanly scoped to one resource
  version. Cost: no single entity to hang a trend off; consumers must join.

**What we need from you:** A or B, and if A, what evidence justifies merging two observations
onto one quality (same code only? same code and method? same code, method and specimen?).

**Meanwhile:** implemented as a switchable policy with **both** behaviours and a deliberately
unset default that *rejects every request*, so no run can silently pick one.

**Two things established since this item was written:**

- **Your answer moves every quality IRI**, because the two modes key on different inputs.
  Person IRIs are unaffected. This is a graph migration, not a configuration change — it has to
  be sequenced, not just switched.
- Person IRIs are **stable across unrelated policy edits**: seven edits (version bumps on all
  three tables, adding a code entry, approving a unit, rewording prose, and answering this very
  question) leave every person IRI byte-identical. So answering this does not disturb anything
  else.

**R2b — related, not blocking Gates 0–4.** What counts as recorded evidence for merging two
references *across sources* into one person? Currently impossible by construction: the service
has no merge rule and an empty `accepted_merge_evidence` list, guarded by a test. With synthetic
single-source data this never arises, but it will before any clinical use.

---

## R3 — Status and `value[x]` interpretation policy  ✅ ANSWERED (two residues)

> **Answered 2026-10-01 — "confirm all", plus `amended`/`corrected` eligible.**
>
> Every row that carried a value awaiting confirmation is confirmed; those outcomes are now the
> reviewer's rather than engineering's holding position. Recorded in
> `profiles/fhir-r4-pilot.json` under `reviewer_decisions`.
>
> **`Observation.amended` and `corrected` are ELIGIBLE.** FHIR's `status` conflates two axes —
> verification (`registered` → `preliminary` → `final`) and revision (`final` →
> `amended`/`corrected`). The revision axis does not reduce reliability. Holding them at
> `source-only` applied the verification axis's caution to a position on the revision axis, and
> meant a **correction never reached the semantic layer**: v2 replaced v1's graph and then
> asserted nothing. `preliminary` and `registered` stay `source-only` — those *are* verification
> states. `entered-in-error` stays `source-only`: retraction, not revision.
>
> **Correction, measured 2026-10-01.** When this answer was recorded I stated the consequence
> as "an amendment touching only a `source_only` element yields a new graph version with
> **identical triples**". That is **false** under the quality identity mode R2 actually chose.
> Measured on `egfr-corrected` (v2) against `egfr-amended` (v3, which adds only an
> `Observation.note`):
>
> | | differing triples |
> | --- | ---: |
> | `prov:wasDerivedFrom` naming `_history/2` vs `/3` | 4 — correct and unavoidable |
> | **the quality node** | **10** |
> | total | 14 |
>
> Under `per-observation` the quality is keyed by source version, so **a purely administrative
> amendment mints a new `RenalFiltrationQuality` individual for the patient** — a new
> `sulo:Quality`, a new `isFeatureOf`/`hasFeature` pair, and the result's `refersTo` repointed.
> The patient's renal filtration did not change because someone added a note.
>
> The store behaviour R3 relied on is unaffected — it reports a replacement either way, because
> `source_json_digest` is a graph-key content field — but the reason I gave was not the
> operative one.
>
> **This is new evidence about R2, which was answered provisionally**, with the explicit
> instruction that the caveat must not quietly become a conclusion. It is harder to justify
> than the correction case: a correction minting a new quality is at least arguable, an
> administrative note doing so is less so. Under `persistent-per-person-code` only the 4
> provenance triples differ. Raised for the reviewer's attention; **no behaviour changed on the
> strength of it.**
>
> ### Two residues still open
>
> 1. **A `finished` Encounter with an open-ended period.** Valid FHIR, clinically incoherent. No
>    current value to confirm and no fixture fabricates it. Reject, or represent?
> 2. **The comparator and N4 `Observation.method`** — both still `rejected`. These were new
>    *proposals*, not rows awaiting confirmation, so "confirm all" did not cover them. See below.

**Blocks:** Gate 2 negative fixtures. Concept note §8.3 requires explicit outcomes.

Each row needs an outcome: **mapped**, **source-only**, or **rejected**. The concept note
specifies some directly (§4 "Failure variants"); those are marked *proposed from the note*.
The rest are genuinely open.

| Case | Proposed | Source |
| --- | --- | --- |
| `status = entered-in-error` | no clinical quantity; source record retained | note §2, §4 — confirm |
| `dataAbsentReason` present | no numeric `hasValue`; component record retained | note §4 — confirm |
| `valueQuantity.comparator` (e.g. `<`) | requires a qualified-value mapping | note §4 says "requires"; **what is the qualified-value pattern in SULO?** open |
| missing / unrecognised UCUM unit | **open** — note §4 says it fails the numeric target shape (`rejected`), but `source-only` is equally defensible and parallels `dataAbsentReason`. Visibly different graphs for the same input. | note §4 vs consistency |
| unit needs conversion (e.g. kPa → `mm[Hg]`) | **open** — currently never converted, conversion disabled | not specified |
| unknown or unmapped LOINC code | **open** — source-only or rejected? | not specified |
| `status = preliminary` | **open** | not specified |
| `status = amended` / `corrected` | **open** — treat as a new version, or as current? | not specified |
| `status = registered` | **open** | not specified |
| Encounter `status = in-progress` | **open** — §6 says only what it is *not* ("not treated as a finished interval"). Pinned conservatively as `source-only` pending your answer. A policy here touches R5, because a `StartTime` with no `EndTime` is exactly the closed-world case. | note §6 says nothing positive |
| Encounter `period` with no end | **open** — §2 requires preserving unknown endpoints, which argues for *representable* rather than rejected. Currently paired only with `in-progress`. Interacts with R5. | not specified |
| date-only `effective[x]` (e.g. `2026-09-02`) | **proposed `source-only`, derived not chosen.** The reviewer ruled *"date is not an instant"*. SULO's `Time` is a disjoint union of `Duration`/`TimeInstant`/`TimeInterval`; `Duration` is an elapsed amount, and `TimeInterval` requires a `StartTime` and an `EndTime` which are themselves instants — so deriving one means inventing a timezone the source never gave. Bare `Time` repeats the bare-`Feature` mistake R4 rejected. **No branch fits without fabricating.** DR-009. | reviewer 2026-09-30 + derivation |
| `finished` Encounter *with* an open-ended period | **open** — valid FHIR, clinically incoherent. No fixture fabricates this; say whether it should be rejected or represented. | not specified |

**What we need from you:** an outcome for every **open** row, and confirmation of the proposed
ones. The comparator row additionally needs a modelling answer, not just an outcome.

**Meanwhile:** every open row is held at `rejected` with an explicit diagnostic naming this
item, so no unqualified assertion can escape while the question is open.

---

## R4 — `sulo:Quality` vs bare `sulo:Feature` for the observed quality  ✅ ANSWERED

> **Answered 2026-09-30 — A, `sulo:Quality`.** *"we should not use feature -> it should go to
> a more specific class eg. sulo:Quality."* Ratifies what the maps already emit, and sanctions
> the deliberate divergence from the concept note's literal `a sulo:Feature` in §4.

**Blocks:** Gate 2 target shape. Arises from the SULO 0.2.12 axioms (DR-002).

Concept note §4 types the eGFR referent `a sulo:Feature, ex:RenalFiltrationQuality`.
But in SULO 0.2.12:

```turtle
sulo:Feature owl:disjointUnionOf ( sulo:Capability sulo:InformationObject sulo:Quality sulo:Role ) .
sulo:Quality rdfs:subClassOf sulo:Feature ;
    rdfs:comment "A quality is a feature that is intrinsically associated with its bearer (or its parts)."
```

`Feature` is a disjoint union of four branches, so typing an individual as bare `Feature`
leaves it unpartitioned — a reasoner cannot place it, and it is not wrong so much as
under-specified. `sulo:Quality` appears to be the intended branch for a physiological
characteristic of a patient.

**Options** — **A.** use `sulo:Quality`; **B.** keep bare `sulo:Feature` for a stated reason.

> **Currently emitted: A.** This was not stated when the item was written, and should have
> been. The maps emit
> `ex:quality-… a ex:RenalFiltrationQuality, sulo:Quality`, which **diverges from the concept
> note's literal `a sulo:Feature`** in §4. Engineering chose the more specific branch because
> bare `Feature` leaves the individual outside the disjoint union, but that is a choice the
> reviewer owns.
>
> So the real question is: **ratify what is emitted, or revert to the note's text?**

**What we need from you:** A or B.

---

## R5 — Closed-world shape strictness vs SULO's open-world existentials  ✅ ANSWERED

> **Answered — C, a per-axiom split.** Neither row was answered in isolation:
>
> | row | axiom | answer | how |
> | --- | --- | --- | --- |
> | 1 | `Quantity ⊑ isFeatureOf some (Object ⊔ Process)` | **A — materialize** | via **R11**: *"the results … are features of the individual"* |
> | 2 | `TimeInstant ⊑ hasPart some Unit` | **B — relax** | *"time instants are specified in the has value datatype"* |
>
> Row 2's reasoning: the unit of a time instant is carried by the `xsd` datatype on
> `sulo:hasValue`, which SULO restricts to `xsd:dateTime` or `xsd:dateTimeStamp`. An explicit
> `sulo:Unit` part would restate in RDF what the literal's datatype already fixes.
>
> The policy mode is now `quantity-bearer-only` — a mode Agent 6 had created to *name* this
> position before the reviewer arrived at it. Real map output conforms under it. The unset
> guarantee survives: an unanswered policy still refuses every spelling, now tested against a
> synthetic unset copy rather than the shipped file.
>
> ### R5b — OPEN, raised by this answer
>
> If the datatype carries the specification, **the choice of datatype becomes load-bearing.**
> We emit `xsd:dateTime`; concept note §4's schematic uses `xsd:dateTimeStamp`. The difference
> matters precisely under this answer: `dateTimeStamp` **requires** a timezone, `dateTime`
> permits one to be absent — so `dateTime` can express an under-specified instant, which is
> what the datatype was relied on to prevent.
>
> But a blanket `dateTimeStamp` would be wrong: FHIR `dateTime` legitimately permits a value
> with no offset, and §2 requires preserving temporal precision, so asserting an offset the
> source did not carry would be a fabrication.
>
> **R5b: instructed to apply, and it cannot be applied.** Measured against the live engine
> (CD-7, DR-207, 12 tests). The materializer re-emits the bound source term verbatim, so a
> target declaring `xsd:dateTimeStamp` still emits `xsd:dateTime`; and declaring it anyway
> makes the graph **fail reverse-validation against the schema that produced it**. The source
> RDF is not ours to re-type either — HL7's own Turtle types an offset-bearing value as plain
> `xsd:dateTime`, and re-typing would break the oracle.
>
> **R5 row 2's answer stands** — no unit is emitted. But its reasoning is weaker than it reads:
> the datatype is `xsd:dateTime` for *every* instant, so it does not distinguish a specified
> instant from an under-specified one. What carries the offset is the **lexical form**, and
> nothing requires one to be present. The offset is preserved when present and never invented.
>
> ### R5c — WITHDRAWN. Its premise was false, and the premise was mine.
>
> R5c asked how to treat an offsetless instant. **There are none.** FHIR R4's `dateTime` regex
> puts the timezone group inside the `T` group and does not make it optional, so
> `2026-09-02T14:00:00` is not conformant R4. Anything coarser renders `xsd:date` and is not an
> instant at all (DR-009).
>
> I proposed R5b on the premise that FHIR permits an offsetless clock time, then wrote CD-7
> criticising your reasoning on the same false premise. **Your reasoning was right**: every
> instant that reaches the semantic layer carries an offset, so the literal does specify it.
> Both the proposal and the criticism are withdrawn; CD-7 is corrected.
>
> Nothing to implement, and nothing further to decide here. Now asserted on emitted output by
> `test_every_emitted_instant_carries_an_offset.py`, which also re-checks the R4 regex so that
> if FHIR ever relaxed it, the test names what needs revisiting.


**Blocks:** Gate 2 and Gate 3 target validation. Arises from DR-002 axioms 2, 4 and 5.

SULO states several existential restrictions that an OWL reasoner satisfies silently but a
ShEx/SHACL target shape will flag as missing:

| Axiom | Concept note example | Tension |
| --- | --- | --- |
| `Quantity ⊑ hasPart some Unit` | eGFR quantity has an explicit UCUM unit ✓ | none |
| `Quantity ⊑ InformationObject ⊑ Feature ⊑ isFeatureOf some (Object ⊔ Process)` | `ex:egfr-result-456` has **no** `isFeatureOf` | reasoner infers an anonymous bearer; a shape check sees an omission |
| `TimeInstant ⊑ Time ⊑ Quantity ⊑ hasPart some Unit`, and `Time disjointWith Unit` | `ex:time-egfr-456` has **no** unit part | same, and a time instant cannot be its own unit |

**Options**

- **A. Materialize explicitly.** Emit `isFeatureOf` on quantities and an explicit time unit,
  so the graph is closed-world complete and shapes can be strict. More triples; the extra
  assertions must themselves be justified.
- **B. Relax the shapes.** Shapes check only what the maps promise; the reasoner covers the
  rest. Fewer triples, but the acceptance criterion "no orphan quantity/unit nodes"
  (Gate 2) gets weaker.
- **C. Per-axiom split** — e.g. explicit time unit (A) but leave `isFeatureOf` implicit (B).

**What we need from you:** A, B, or C with the split.

---

## R6 — Person typing and the `Feature` / `SpatialObject` disjointness  ✅ ANSWERED

> **Answered 2026-09-30 — `sulo:SpatialObject`.** *"a person is a Spatial Object."*
> A **change** from the emitted bare `sulo:Object`.
>
> Verified safe before dispatch: `SpatialObject ⊑ Object`, so `hasParticipant`'s range and the
> `Feature ⊑ isFeatureOf some (Object ⊔ Process)` restriction both still hold. Watch
> `SpatialObject ⊑ (hasPart only SpatialObject)`.
>
> **This restores the OWL guard CD-6 recorded as missing.** Under `SpatialObject` a person also
> typed as a Quality or Role is inconsistent and HermiT catches it; bare `Object` could not,
> because `Quality ⊑ Feature ⊑ Object`. CD-6 closes.

**Blocks:** Gate 2, Gate 3 reasoning checks. Depends on R1.

`sulo:Feature owl:disjointWith sulo:SpatialObject`, and `sulo:Feature rdfs:subClassOf sulo:Object`.
So the class chosen for a patient determines whether the graph stays consistent: a patient
typed as a `sulo:SpatialObject` can bear features, but must never itself be typed as any
`Feature` branch.

The concept note writes `ex:person-p123 a ex:Person` without saying where `ex:Person` sits
under SULO.

> **Currently emitted: bare `sulo:Object`** (`ex:person-… a ex:Person, sulo:Object`). Not
> stated when the item was written; stating it now because it is the option with *fewer*
> guarantees, and the reviewer should not ratify it unknowingly.

**The measured consequence**, four tests, all passing:

| person typed | a person also typed as a Role is… |
| --- | --- |
| `sulo:SpatialObject` | **inconsistent** — HermiT catches it |
| bare `sulo:Object` *(current)* | **consistent** — no OWL guard at all |

Because `Quality ⊑ Feature ⊑ Object`, bare `Object` cannot clash with a Feature branch. Both
typings are fine on their own; the difference is only whether the reasoner can catch a
misclassification. SHACL catches it either way, so nothing reaches the store — but the
acceptance matrix's "an OWL reasoner checks consistency" is only true under
`sulo:SpatialObject`. See CD-6.

**What we need from you:** the SULO parent for the patient/practitioner class —
`sulo:SpatialObject`, bare `sulo:Object`, or something else. (This is the specific form R1
takes for the person class, and Gate 3's reasoner check depends on it.)

---

## R7 — Record/fact distinction sign-off (explicit Gate 0 condition)  ✅ SIGNED OFF

> **Signed off 2026-10-03 — "yes to all".** All four statements confirmed, each against
> emitted output rather than intent:
>
> 1. **Two-layer representation.** `grep sameAs` across every emitted graph returns nothing.
>    The FHIR resource and its interpretation are distinct individuals throughout, linked only
>    by `prov:wasDerivedFrom`.
> 2. **SOLID quantity pattern.** `ex:egfr-result a sulo:Quantity ; sulo:hasValue "55.0"^^xsd:decimal ;
>    sulo:hasPart <unit> ; sulo:refersTo <quality> ; sulo:isFeatureOf <person>`, with the quality
>    `sulo:isFeatureOf` the same person.
> 3. **PRO role pattern.** `encounter sulo:hasParticipant <role>`, `role sulo:isFeatureOf <holder>`,
>    for both the patient and the clinician. No `hasPatient` or other shortcut predicate anywhere.
> 4. **The eGFR result is a reported estimate.** No measurement process, device, specimen or
>    diagnosis appears in any emitted graph.
>
> **This is the condition plan §4 names for Gate 0.** With it signed, Gate 0's stated conditions
> are met and Gates 1–4 are released from the ordering hold they have been under since they
> passed their own conditions.
>
> R8, R9 and R12 remain open. They are refinements — the practitioner's entity class, blood
> pressure profiling, and whether a participation type maps to a role class — and none is a
> Gate 0 condition. Plan §2's other sign-off requirement, "the domain typing and status
> policies", is covered by R1 and R3, both answered.

Plan Gate 0 pass condition: *"the reviewer signs off on the record/fact distinction and
PRO/SOLID target patterns."* This is a required sign-off, not a question with options.

What we are asking you to confirm:

1. **Two-layer representation** — the FHIR resource and its semantic interpretation are
   distinct individuals; no `owl:sameAs` between a FHIR resource and a person, process or
   quality; the source layer is always retained. (Concept note §1, §2.)
2. **SOLID quantity pattern** — a `sulo:Quantity` is an information object bearing
   `sulo:hasValue` and a unit part, which `sulo:refersTo` a quality that
   `sulo:isFeatureOf` its bearer. (Concept note §4; verified realisable in SULO 0.2.12.)
3. **PRO role pattern** — a process `sulo:hasParticipant` a typed role, and the role
   `sulo:isFeatureOf` its holder; no `hasPatient` or other resource-specific shortcut.
   (Concept note §6. The property chain is confirmed present in SULO 0.2.12 — DR-002.)
4. **The eGFR result is a reported estimate**, not an asserted physiological fact, and the
   map asserts no measurement process, device, specimen or diagnosis unless the source
   supports it. (Concept note §4.)

**What we need from you:** sign-off, or the specific point you want changed.

---

## R8 — Does a `Practitioner` reference mint a *person*?  ✅ ANSWERED (R8a and R8b)

**Blocks:** Gate 3 Encounter roles.
**R8a answered 2026-10-03; R8b answered 2026-10-04. Both applied.**
What remains is not an unanswered question but an unmade *governance* choice: no real-world identifier system is enabled.

- **R8a.** Is a person the right entity kind for a practitioner, or should it be an
  organisational or agent entity distinct from a patient?
- **R8b.** If someone appears as both a `Practitioner` and a `Patient` in the same source, they
  currently become **two distinct entities** — there is no merge rule. Correct, or should they
  merge, and on what evidence?

### Correction to what this item originally claimed

This section previously read "currently mints a **person** entity, the same entity kind as a
patient." **That was wrong.** `src/fhir_sulo/pipeline/services.py` read
`kind = "person" if expected_type == "Patient" else "practitioner"`, so a practitioner was
minted with entity kind `practitioner` and an IRI `practitioner-<hash>`. The reviewer was asked
to rule on behaviour the document described inaccurately. Recorded rather than quietly fixed.

### R8a — the ruling

> we need to follow ontoclean semantics here and distinguish between rigid and antirigid
> properties. the term "practitioner" refers to a role. we should mint a PractitionerRole, and
> link an individual person to an instance of that role in the process in which they are active

This identified a defect, not a preference. `entity_kind` is one of the six `key_input_fields`
for an entity IRI, so it was an **identity criterion** — and OntoClean requires identity criteria
to come from **rigid** properties. "Practitioner" is anti-rigid: a person can stop being one
without ceasing to exist. The patient side already did this correctly (`person-` IRI +
`ex:PatientRole`); the practitioner side did not.

**Applied** (DR-010):

1. `entity_kind` is now `person` for both Patient and Practitioner references.
2. An **undeclared** entity kind is now **rejected** (`ID-R10-undeclared-entity-kind`). The
   service previously slugified any kind it was handed into an IRI segment, which is how
   `practitioner-` reached an IRI without ever being declared in the identity policy.
3. `ex:ClinicianRole` → `ex:PractitionerRole`, diverging from concept note §6 on the reviewer's
   instruction. Chosen over `ClinicianRole` because `Encounter.participant.individual`
   references a `Practitioner`, so the role name is derived from what the record states rather
   than from a clinical function the source never asserted — which also leaves **R12** free to
   refine it from a reviewed participation-type table.

Practitioner entity IRIs moved (`practitioner-75edba7e…` → `person-afd67e8e…`). Patient IRIs are
unchanged. `tests/contracts/identity/test_ontoclean_rigidity.py` pins all three points.

### R8b — answered 2026-10-03, built out 2026-10-04

**This section has been rewritten.** It previously said R8b was *still open*, offered two
options, and stated that "no merge rule is implemented and none is assumed". All of that was
true when written and none of it is now. The analysis below is kept because it is still
correct and is what the answer rests on.

#### What R8a did and did not achieve

`entity_kind` was a **deterministic function of `resource_type`**: `entity_for_reference` has
four call sites, each passing one literal expected type, and `ID-R5-unexpected-type` rejects
any mismatch. Removing a key field determined by another key field cannot change the partition
the key induces. Measured:

```
Patient/c7      -> person-39be962c396ba29c0b64640d1e5b11df
Practitioner/c7 -> person-afd67e8e52bcff0eda45d940c797e4e2
```

Every hash moved; **not one equivalence class did.**

> The anti-rigid distinction was removed from the entity's **asserted kind** and from its
> **IRI label**. It is retained, unchanged, in the **key**, through `resource_type`.

#### The answer, and a wrong option I should not have offered

> "i do, if there bsn like attributes to uniquely identify"

I had framed the choice as *keep `resource_type` in the key* or *drop it and merge*. **The
second was wrong.** FHIR logical ids are scoped per resource type — the address is
`[base]/[type]/[id]` — so `Patient/c7` and `Practitioner/c7` share `c7` by coincidence.
Dropping `resource_type` would not have implemented a merge rule; it would have created a
**collision** fusing unrelated people.

So `resource_type` stays, for a reason unrelated to rigidity: it is part of the *address*. That
is a better defence of the behaviour than the "provenance" argument this section originally
made, and unlike that one it survives scrutiny.

#### What is built

Reunification is **conditional** — one person where a person-level identifier says so,
separate people otherwise. Staying separate is R2b, not a failure mode.

| record | where |
| --- | --- |
| identifier-keyed identity, not a merge pass | [DR-011](decisions/DR-011-r8b-identifier-keyed-person-identity.md) |
| the person-identifier index, because a BSN lives on a resource we never ingest | [DR-015](decisions/DR-015-person-identifier-index.md) |
| the index belongs in the graph key, and the migration is supersession | [DR-016](decisions/DR-016-the-index-belongs-in-the-graph-key.md) |
| one system has several spellings; canonicalise before keying | [DR-017](decisions/DR-017-one-identifier-system-has-several-spellings.md) |

`accepted_merge_evidence` now has **one** entry, carrying its reviewer attribution — it is no
longer empty, and a test requires exactly that one and no more. Demonstrated end to end in
`fixtures/multi-source/`: two hospitals, two resource ids, one person.

#### A correction to this section's own history

It previously said the behaviour was **untested** until an independent review, following a
finding I repeated without checking. That was wrong.
`test_patient_and_practitioner_with_the_same_id_stay_distinct` has existed since `cc9257b` and,
verified by injection, fails when `resource_type` is dropped from `key_input_fields`.

#### Still outstanding, and it is yours

**No real-world identifier system is enabled.** Only a synthetic namespace is
`pilot-provisional`; BSN and US SSN are `proposed` and type nothing. Enabling BSN is a
governance decision as much as an ontological one. Its canonical URI and OID alias are now
verified against Nictiz rather than written from memory, so the entry itself is ready.

Turning one on **re-keys every entity IRI it covers**.
`python -m fhir_sulo.identity.cli plan` reports exactly which records move and which become one
person, before anything changes.

---

## R9 — Blood pressure profile conformance and panel coding  ✅ ANSWERED

**Answered 2026-10-03. All three applied — see
[DR-012](decisions/DR-012-r9-vitalsigns-conformance-and-the-panel-code.md).**

| Item | Answer |
| --- | --- |
| **R9a** | **`vitalsigns`**, claimed *and enforced* |
| **R9b** | **No** — `85354-9` types nothing; source-only |
| **R9c** | **`85354-9`** on the parent |

### R9c turned out to be a defect, not a choice

All five BP fixtures carried `8480-6` on the parent — the *systolic* code, the same code as
their own systolic component. HL7's own published BP example, which this project's renderer is
already validated graph-isomorphically against, uses `85354-9`. Corrected under all options.

No quality IRI moved and no target graph changed: quality IRIs key on the **component** codes,
and the BP source shape already accepted either parent code.

### R9a changed what a conformance claim means here

`validated_profiles` used to be `manifest_validated | (declared & known)` — a resource that
merely **declared** `vitalsigns` was reported as validated with **nothing checking it**. A test
asserted exactly that, using an eGFR resource. It now asserts the opposite.

It now means **checked and passed**, against five constraints declared as data in the profile
manifest (`vs-cat`, `vs-code-loinc`, `vs-subject`, `vs-effective`, `vs-2`), each proven to fail
when broken. The vital-signs value-set binding, the UCUM unit binding and component slicing are
**not** enforced and therefore **not** claimed.

Scoped to resources that **declare** the profile, not to every Observation — eGFR is not a
vital sign. `bp` stays `candidate`: our corrected fixtures would satisfy it, but claiming it
would assert more than HL7's own example does.

### R9b keeps the panel code out of the semantics

`CODE-LOINC-85354-9` stays `proposed`, `result_class: null`. The panel record remains
`ex:ObservationRecord`. `Observation.category` is now **required to be present and forbidden to
be interpreted** — conformance is checked in the host, and the ShEx shape tolerates the element
with no Map variable so it cannot reach the target graph.

The proof is that `git diff fixtures/expected/` is empty: a panel code that typed something, or
a category that leaked, would appear there.

---

## R10 — Is `pilot-provisional` an acceptable engineering status?  ✅ ANSWERED: A

**Blocks:** nothing yet, but decides how much of Gates 1–3 can run before you answer R1–R9.

The three pinned LOINC codes and two pinned UCUM units carry review status
**`pilot-provisional`**: interpretable, so the eGFR and BP slices can execute on synthetic data,
but every outcome reports `clinical_signoff: False` and a test fails the moment anything claims
`approved`. Nothing is marked approved anywhere.

**Options**

- **A. Accept `pilot-provisional`.** Gates 1–3 run end-to-end on synthetic data now; no output is
  ever presentable as clinically reviewed.
- **B. Reject it.** The three entries drop to `proposed`, and the entire eGFR slice becomes
  `source-only` until you have answered R1, R4 and Q-T-1 — meaning Gate 2 cannot demonstrate a
  materialized graph at all until then.

**Recommendation from engineering (not a decision):** A, because the distinction that matters —
that no output is clinically signed off — is enforced mechanically rather than by convention.

### Answer: A — accepted, 2026-09-29

The `pilot-provisional` tier is ratified. An entry at that status may be interpreted, so a map
may emit a domain class for it and Gates 2 and 3 can demonstrate a materialized graph on
synthetic data.

Recorded in `policies/code-interpretation.v1.json` under `reviewer_decisions.R10`, not only
here, so the machinery can see it. Guarded by
`tests/contracts/terminology/test_r10_provisional_tier.py`.

**What this answer explicitly did not settle**, each held by a test:

- It does **not** approve any individual typing. Whether `33914-3` means
  `RenalFiltrationQuality` is **R1b**, still open.
- It does **not** confer clinical sign-off. `clinically_signed_off_statuses` remains
  `["approved"]` alone, and every outcome from a provisional entry still reports
  `clinical_signoff: false`.
- It promotes nothing to `approved`. **Nothing is approved.**
- The `domain_namespace` is still the **R1** placeholder, so the machinery now runs end to end
  on placeholder vocabulary. "The pipeline runs" is not "the vocabulary is real".

Side effect worth recording: the policy file changed, so `policy_version` moved to
`…+sha256.50a1e206450a01e2`. **Every person IRI is byte-identical**, because keying uses a
sticky `key_revision` rather than the table's semantic version — the property Agent 5 built
and tested for exactly this. No graph migration was needed.

---

## R11 — How does a BP panel record relate to its component results?  ✅ ANSWERED

> **Answered 2026-09-30 — B, `sulo:hasPart`, plus two further relations.**
>
> *"compositionally, a record could indeed be comprised of statements, which could include the
> recording of results. This then captures where the results are located (e.g. the record).
> however, the results are information about the individual - they are features of the
> individual and they also refer to their qualities."*
>
> ```
> record  sulo:hasPart      result     # where the result is located
> result  sulo:isFeatureOf  person     # information about the individual
> result  sulo:refersTo     quality    # unchanged
> ```
>
> **Sub-question closed — it is an entailment, not a judgement call.** Whether the Encounter
> record also takes `hasPart` was sent back for a reading. It does not, and SULO 0.2.12 settles
> it twice over:
>
> - `InformationObject ⊑ (hasPart only InformationObject)` — the encounter process would have
>   to be an InformationObject, hence a Feature, hence an Object; but `Object owl:disjointWith
>   Process` and the encounter is asserted `a sulo:Process`.
> - `Object ⊑ ¬(hasPart some Process)` — the record, being an Object, cannot have a Process
>   part at all.
>
> So the Encounter record keeps `sulo:refersTo`, and the asymmetry raised under R1d is
> principled rather than accidental: **a result is information that sits inside a record; an
> encounter is an event in the world and is not located in its record.** A test derives both
> contradictions from the pinned ontology rather than restating them, so a SULO change fails
> the test instead of leaving stale prose. Nothing further needed from the reviewer unless
> they dispute the ontology.
>
> **Bears on R5.** `result isFeatureOf person` is R5's first row (materialize `isFeatureOf` on
> quantities) answered as **A**. R5's second row — an explicit unit on a `TimeInstant` —
> **remains open** and the policy stays unset.

**Blocks:** Gate 3 BP target graph.

Concept note §5 says only that "the BP panel record relates to both component results". Two
readings give different graphs:

- **A. `sulo:refersTo`** (currently emitted) — mirrors §4's record→result relation, and treats
  the panel record as an information object *about* the two results.
- **B. `sulo:hasPart`** — treats the panel as a composite whose parts are the two results.

Both are valid SULO. A is emitted because it is consistent with §4; that consistency is a guess
about intent, not a decision.

---

## R12 — Should the FHIR participation type map to a role class?  ✅ ANSWERED

**Answered 2026-10-03: BOTH classes on the role node. Applied — see
[DR-013](decisions/DR-013-r12-participation-type-types-the-role.md).**

```turtle
ex:practitioner-role-enc-9  a sulo:Role, ex:PractitionerRole, ex:PrimaryPerformerRole .
```

A new reviewed table, `policies/participation-type-interpretation.v1.json`, binds
`PPRF → ex:PrimaryPerformerRole`. `SBJ` and `ATND` are present as `proposed` and type nothing,
so adding them later is a reviewed edit rather than an invention.

**A concern I raised did not survive.** I argued two classes make one node "two roles at once".
They are not disjoint, and the node sits in their intersection — the role held *qua
practitioner*, and the primary-performer role in this one encounter. One role, two true things
about it.

**A concern that does stand, recorded and not re-litigated:** the two classes are not on equal
evidential footing. `ex:PrimaryPerformerRole` comes from a coded clinical statement via a
reviewed table; `ex:PractitionerRole` comes from the **FHIR resource type** of the referenced
resource, which is record metadata. DR-010's defence of that name — "derived from what the
record states" — was thinner than it sounded. If revisited, the question is whether
`ex:PractitionerRole` should come off the node entirely.

One default deliberately differs from the observation-code table: an unknown participation type
is **rejected**, not source-only. The role node is emitted either way, so ignoring a code that
says what the participation was would assert an under-specified role rather than decline to
assert one.

`policy_version` gained `+part-1.0.0`: a fourth reviewed table that can change emitted triples
must appear in what a `RunRecord` carries.

---

## R13 — A conformant reference that names no human: refuse, or something else?  ✅ ANSWERED

**Raised 2026-11-30 by the third adversarial review of PR #1. See
[DR-022](decisions/DR-022-a-reference-keyed-on-the-type-it-was-expected-to-have.md).
ANSWERED by the reviewer on 2026-12-02: option A, plus the R13a split. See
[DR-029](decisions/DR-029-a-role-is-not-a-person-but-it-names-one.md).**

The pipeline used to key a reference on the type it was *expected* to point at, so
`Observation.subject` → `Device/123` minted `Patient/123`'s person and, with an index loaded,
gave the device that human's national person number. Fixed: a reference now keys on the type it
actually points at.

The fix forces a question that the defect had hidden. In FHIR R4:

| element | legal targets | which of them are humans? |
| --- | --- | --- |
| `Observation.subject` | Patient \| Group \| **Device** \| **Location** | Patient |
| `Encounter.subject` | Patient \| **Group** | Patient |
| `Encounter.participant.individual` | Practitioner \| **PractitionerRole** \| RelatedPerson | Practitioner, RelatedPerson |

The bolded targets are **conformant FHIR with no person in them**. Before the fix they mapped,
to the wrong person. Now they are refused and the resource produces no target graph.

**A.** Refuse, as implemented. A record whose subject is a device or a population is not a
statement about a patient, and this pilot's maps all attach the result to a person.

**B.** Map them, with a non-person subject (`sulo:MaterialEntity` for a Device, some collective
for a Group). Larger: every shipped map assumes a person subject.

**C.** Refuse `Device`/`Location` but treat `Group` differently, if a population-level
observation is in scope for this pilot.

I have implemented **A** because it is the conservative reading — it declines to assert rather
than asserting something unverified — and because ID-R5 and the new ID-R15 already state it.

> **Answered 2026-12-02: A.** The reviewer took option A. B was declined because a graph with a
> device where a person belongs is wrong in a way no downstream consumer can detect; C because a
> case-by-case rule is not a rule, it is a place for a later run to differ from this one. The
> behaviour does not change — it was already A — but it is now a ruling on the record rather than
> an implementation detail nobody had ruled on, and the
> `reference_target_interpretation` table moves from `pilot-provisional` to `approved`.
>
> This answer covers **which conformant references are refused**. It does not move any
> terminology or vocabulary binding off `pilot-provisional`, and
> no entry anywhere holds `approved`, which is what `clinically_signed_off_statuses` names as
> clinical sign-off — that is a separate sign-off.

Two sub-questions travel with it:

- **R13a.** ✅ **Answered 2026-12-02: confirmed, and the reason code is split.**
  `PractitionerRole` stays **not** person-denoting — the human sits behind its `.practitioner`
  reference, which this pilot does not dereference, and minting a person from the role resource
  would repeat the error R8a corrected. The dereference was not requested.

  What changed is what the operator is told. ID-R15's text says *"only Patient denote a human, so
  there is no person to mint"*. Against a `PractitionerRole` that is not something this pipeline
  knows. An operator reading `target-is-not-a-person` about a conformant `PractitionerRole` would
  reasonably go hunting for a defect in a source that has none. New rule
  **ID-R16 `person-behind-an-undereferenced-role`** splits it out. The refusal is identical; only
  the stated reason moved, and it now names the limit as *ours*.

  **Corrected 2026-12-02, same day.** The first version of ID-R16's text asserted the opposite of
  ID-R15 — *"a human IS reachable, `PractitionerRole.practitioner` names them"*. R4 makes that
  reference **optional** (`0..1`), so a conformant `PractitionerRole` may name nobody, and this
  pilot does not dereference it and cannot tell. Replacing one unconditional claim with its
  negation is not a fix. The text now says only that we declined to look.
- **R13b.** ✅ **Answered 2026-12-02: unchanged.** `RelatedPerson` **is** person-denoting in the
  participant slot, which is what repairs the under-merge in DR-022. Whether one should be
  reunified with a Patient record by a shared BSN is the R8b question again, and reunification
  stays **off** — no real-world identifier system is enabled.

  *This item previously read "A RelatedPerson is a human." That claim is withdrawn — see R13c.*

- **R13c.** 🔶 **OPEN. Raised 2026-12-02 by adversarial review. A `RelatedPerson` is not
  necessarily human, and the pipeline mints a person for one today.**

  R4's Scope and Usage examples for RelatedPerson include *"The owner or trainer of a horse"* and
  *"A Guide Dog"*; its Boundaries section says *"The person/animal"*; and the standard
  `practitioner-animalSpecies` extension exists to declare the species of a service animal. It is
  scoped to `RelatedPerson` **and** `Practitioner`, so both rows of the participant entry carry
  this.

  Verified on the live engine: `Encounter.participant.individual = RelatedPerson/rp-dog` →
  `MAPPED`, no note, emitting `ex:person-… rdf:type ex:Person`. **Bounded:** no shipped fixture or
  expected graph contains a RelatedPerson, so nothing stored is wrong and no CI run is lying. It
  fires on the first operator record that has one.

  Interim decision 2026-12-02, **behaviour unchanged**: keep minting, withdraw the claim. The
  table now records `person_denoting` for these types as *"denotes an individual this pilot
  treats as a person because it does not look further"*, not *"is a human"*. The two real
  alternatives are recorded there and are **yours**, not mine:

  **A.** Keep minting with the caveat, as now.
  **B.** Dereference far enough to read `animalSpecies` and refuse when a species is declared.
  This would be the first dereference this pilot performs.
  **C.** Refuse `RelatedPerson` outright — re-opens the under-merge DR-022 fixed, so I do not
  recommend it.

Every entry in the `reference_target_interpretation` table is `pilot-provisional`. It was briefly
`approved` and has been reverted: the contract test asserting *nothing* in the table is approved
is **restored to its original form**, because the version that replaced it could be satisfied by
an agent writing its own attestation into the file the test guards. `approved` returns when a
structured `reviewer_decision` block exists here in the shape `quality_identity` already uses —
carrying `reviewer_words` verbatim, as `code-interpretation.v1.json` does for R10 — and a test
requires its fields.

---

## R14 — When a reference carries both an address and a person identifier, which wins?  🔶 OPEN

**Raised 2026-11-30 by the re-review of `2b56915`. See
[DR-025](decisions/DR-025-the-logical-reference-path-kept-the-whole-defect.md).
OPEN and not answered by me.**

`Reference.reference` and `Reference.identifier` are both legal in one reference, and that is
the ordinary shape of a cross-organisation reference. The pipeline keys on the address and
**discards the identifier** — including a national person number, the one piece of evidence
that would reunify the record with another source's:

```
mumc-r4     subject = {"reference":"Patient/123", "identifier":{BSN, "900001"}}  -> person-fed66683…
radboud-r4  subject = {"reference":"Patient/777", "identifier":{BSN, "900001"}}  -> person-ff406d43…
the same BSN written as an identifier-only reference                             -> person-39e69ed5…
```

**Three IRIs, one human.** The identity policy's own `accepted_merge_evidence` reads *"A
reference carries exactly one FHIR Identifier whose system is listed"* and calls R8b the
primary cross-system identity rule, with **no exclusion** for a reference that also carries an
address. So the code and the policy currently disagree, and the code is winning silently.

**A.** Address wins; a carried identifier is lineage only. Simple, and it means a cross-org
reference written the normal way never reunifies.
**B.** A person-identifying identifier wins over the address when one is present and
allowlisted — which is what the policy text already says.
**C.** Both are used: key on the identifier, keep the address as lineage, and treat a
disagreement between them as an ambiguity to refuse rather than resolve.

**Keying is unchanged**, and that is still the state. But the framing above was measured on
2026-12-03 and found misleading in a way that matters to this ruling, so it is corrected here.
See [DR-030](decisions/DR-030-the-layer-below-already-keys-on-it.md) and
`tests/contracts/identity/test_r14_the_layer_below_already_keys_on_it.py`.

**`IdentityService` already implements B.** Hand it evidence carrying both an address and an
allowlisted identifier and it keys on the identifier under `ID-R12`, ignoring scope and
address — one IRI across two sources, identical to the identifier-only spelling. That is the
policy's text, executed.

**What withholds it is one construction site.** `ingest/references.py` sets
`identifier_system`/`identifier_value` only on the identifier-only path, and the
`ReferenceEvidence` built on the address path in `pipeline/services.py` leaves both unset. The
carried identifier reaches an evidence note and goes no further, so `ID-R12` is unreachable
from any reference that has an address. **No `ID-Rn` rule says so.** The rule set covers an
identifier without an address (`ID-R14`) and an address without an identifier (`ID-R1`); a
reference carrying both is in neither, and `ID-R14`'s `when` excludes itself from it in so many
words — *"has no resource address"*.

So this is not three options at equal cost. ~~**B is three added lines**~~ — **corrected
2026-12-03 by independent review, re-measured and confirmed. The costing below was wrong in
three ways, and the reassurance at the end of it was backwards.**

**B is four lines, not three, and the fourth is in the file this section said needs no change.**
The 3-line patch **regresses** the person-index path. `_allowlisted_person_identifiers`
consults the index only when the candidate carries *no identifier at all*, so passing through a
carried **non-allowlisted** identifier — an MRN, a visit number, a local record number, the
ordinary content of `Reference.identifier` — shadows the index, fails the allowlist, and drops
the person back onto the record address. Measured with an index loaded:

```
                            baseline                 3-line patch
address only                ID-R12 person-39e69ed5   ID-R12 person-39e69ed5
address + NON-allowlisted   ID-R12 person-39e69ed5   ID-R1  person-fed66683   <- regression
address + allowlisted       ID-R12 person-39e69ed5   ID-R12 person-39e69ed5
address + CONFLICTING       ID-R12 person-39e69ed5   ID-R12 person-d304d16b   <- silent
```

That is R14's own defect running backwards, introduced by R14's own fix, in the index-loaded
configuration this pilot is heading for. One further line in `identity/service.py`, falling
back to the index when the carried system is not allowlisted, repairs row two.

**Row four makes option C implementable.** A carried identifier that *conflicts* with the index
wins silently — no note, no refusal, the same rule id as agreement. Whenever an index is
loaded that disagreement is detectable, so C is not an alternative to B; it is the refusal rule
B needs. (Without an index there is nothing within a single reference to compare against, so
"refuse when they disagree" is meaningful exactly where the index is loaded.)

**The test figure was wrong.** "1 of 975" silently omitted `tests/engine` (173 tests). The
suite is **1158** — 743 contracts, 242 integration, 173 engine. Under the 3-line patch **4
fail**, three of them in DR-030's own test file, added after the measurement was taken.

**And the zero was a blind spot, not a safety margin.** No shipped fixture carries a reference
with both an address and an identifier — 0 of 112 fixture files, re-scanned. That was offered
here as reassurance: *"no IRI in the corpus moves either way."* It is the opposite. **1154 of
1158 tests pass with the regression above live**, including the multi-source reunification
integration test, *because* nothing exercises this shape. The zero is the reason this path
cannot be measured by the corpus in either direction.

There is also a **third construction site**: a contained reference carrying an allowlisted
identifier still keys `ID-R8` on the container and ignores it. DR-020 may well be right to keep
contained resources out of this, but that should be a ruling rather than the same omission a
third time.

**A better shape, measured 2026-12-03, which subsumes the fourth line.** Make
`_allowlisted_person_identifiers` **collect both** sources for a candidate — the carried
identifier and the indexed one — instead of treating the index as a fallback. The
non-allowlisted row returns to `ID-R12`, an agreeing identifier dedups to one pair and keys
normally, and a conflicting one produces two pairs that hit `ID-R13`'s **existing** arity check
and refuse. Full suite under that shape: 4 failed, 1154 passed — the same four deliberate pins.

So **option C needs no new mechanism**; the ambiguity machinery already covers it. What it does
need is a **new reason code**: `ID-R13` says *"reference %r carries %d discordant
person-identifying identifiers"*, but here the reference carries **one** and the other came
from the index, so an operator is sent hunting for a second identifier that is not in their
data. Correct refusal, false stated reason — exactly the situation DR-029 settled when it split
`ID-R16` out of `ID-R15`.

**The contained reference is R14's third sub-case and should be ruled on, not inherited.**
DR-020's reasoning does not reach it — DR-020 is about index-key collision on
`(scope, type, id)`, and a BSN arriving *on* the reference involves no id matching at all — but
part of its risk survives, and a contained resource is where the record/fact distinction is
thinnest. Details in DR-030's second addendum.

`tests/contracts/identity/test_a_carried_identifier_must_not_shadow_the_index.py` pins the trap
so whoever implements B meets it rather than discovers it.

**A is the one that needs work**, because choosing it means writing the rule that does not
exist — the address-wins case currently rests on an omission, not a ruling, and `cost_accepted`
in the policy already accepts that an IRI moves when a record starts carrying an allowlisted
identifier.

One caveat against over-reading the three-IRI figure: when a **person index** is loaded, the
address path already reunifies, because the index maps (scope, resource type, resource id) to
the person number on the `Patient` *resource*. The carried identifier is the only evidence
available precisely when that resource is **not in the corpus** — the cross-organisation case,
which is the case this item is about.

The dropped identifier is **recorded in the evidence notes** rather than vanishing, because
settling this by silence is how it went unnoticed, and the gap is now recorded in the identity
policy itself (`reference_scope.accepted_merge_evidence_r14_gap`) so that reading the policy
and reading the code give the same picture.
`tests/contracts/ingest/test_carried_identifier_is_not_silent.py` pins both halves: the note is
present, and keying has *not* moved.

---

## R15 — Ten conformant R4 elements the pilot cannot render: which to pin, and what each means?  🔶 OPEN

**Raised 2026-12-01 by the fifth adversarial pass on `2d6b5a1`. See
[DR-026](decisions/DR-026-a-refusal-that-aborted-the-batch-and-a-handler-that-could-not-run.md).
OPEN and not answered by me.**

The pinned element table covers 35 `Observation` elements. Ten conformant R4 elements are
outside it, and a resource carrying any of them cannot be rendered, so no graph is produced:

| element | why it matters |
| --- | --- |
| `focus` | the spec's own case is *"fetus observations in a mother's record"*. **Corrected 2026-12-03:** an earlier revision said "part of the Normative resource". `Observation` is Normative from v4.0.0, but `focus` is the one element in the structure table flagged **Trial Use** — and it was the sentence doing most of the work to put `focus` first |
| `valueInteger`, `valueRange`, `valueRatio`, `valueSampledData` | ordinary shapes for a lab result |
| `effectiveTiming`, `valueDateTime`, `valuePeriod`, `valueTime`, `valueBoolean` | |

**What has been fixed is the failure mode only.** These used to abort the entire batch with a
traceback, discarding resources already mapped and writing no output file. They are now
`REJECTED` with the element named, in the batch line and the audit trail, and the rest of the
run completes. Nothing is dropped silently and no graph is asserted.

**Corrected 2026-12-03 by independent review: the ten is right for what it measures, and what
it measures is Observation's top level only.** The review's own diff against the R4
StructureDefinitions puts the full gap near ~125 conformant spellings once
`Observation.component.value[x]` (8), `Encounter`'s top level (15, including `reasonCode`,
`priority`, `serviceType`, `location`, `length`, `diagnosis`, `hospitalization`), five Encounter
backbone types pinned nowhere, and the contained `Patient`/`Practitioner` types are included.
Measuring instead against this repo's own `profiles/fhir-r4-element-table.json` — a narrower
universe, since that table is itself a subset of R4 and does not list `Encounter.reasonCode` at
all — gives **111** unpinned spellings. The two numbers use different denominators and are both
recorded rather than merged; the agreement that matters is that the figure is an order of
magnitude above ten, and that **`Encounter` has never been audited for this at all** although
it is one of the pilot's two map families.

`tests/contracts/ingest/test_unrenderable_is_a_refusal.py` holds a hand-written `UNPINNED` dict
of exactly those ten, so the project's *machine-checked* record of the gap carries the same
scope limit as the prose. That is both why the undercount persisted and the place to fix it.

**Added 2026-12-03 — a third denominator, this one checkable without reading R4
([DR-031](decisions/DR-031-a-census-of-the-inputs-not-the-code.md)).** The two figures above
both compare against an external universe. Inside this repository the same gap is **3 of 5**:

- `ingest.EXPECTED_REFERENCE_TYPES` names five reference-valued elements.
- `reference_target_interpretation.elements` rules on three.
- The two in the gap — `Observation.encounter` and `Observation.performer` — are resolved into
  `SourceContext.resolved_references` and then never interpreted.

No wrong graph results: `families.py` only ever asks about the three, and the table's default
for an unlisted element is `rejected`. Two things are worth your attention anyway.

First, that `rejected` default — DR-022's guard, installed after defaulting to the expected type
let `Observation.subject -> Device/123` mint `Patient/123` — **had never been executed by any
test** until this week. It cannot fire from the pipeline as shipped, because all three call
sites are hardcoded to the three declared elements. It is live only for the next element
somebody adds, which is exactly when it has to work. It now has tests, driven by HL7's own
published blood-pressure example, which carries references at both unruled elements.

Second, the guard that was supposed to cover this is named
`EveryElementThePipelineResolvesHasAnEntry` — and it matches `entity_for_reference` call sites,
which are the elements the pipeline *interprets*, not the ones it *resolves*. It passes with the
gap open, and its name says it does not. That is the same shape as the `focus` miscount and the
`UNPINNED` dict above: the check is real, and its denominator is narrower than its name.

None of this changes R15's options. It changes how much of R15 can be settled by measurement
rather than by reading the specification — and the in-repo part is small enough to close
whichever way you rule.

**What is not decided is which of them to support**, because each is a clinical and ontological
question, not a parsing one:

- **R15a.** `valueRange` and `valueRatio` as SULO SOLID quantities. A range is not a magnitude;
  "eGFR between 50 and 60" is a different claim from "eGFR is 55" and may need a different
  quality pattern rather than a different value slot.
- **R15b.** `focus`. When an observation's focus differs from its subject, should the pilot
  **refuse** it (the measurement is not about the patient of record) or **map it to the
  focus**? The fetus case suggests these are clinically distinct and not interchangeable, and
  getting it wrong is the DR-022 error with a different cause.
- **R15c.** Whether pinning more of the table is in scope for this pilot at all, or whether the
  right answer is that the pilot declares a narrow element set and refuses the rest — which is
  what it now does, visibly.

Note for the Gate 4 benchmark: "10,000 resources in 235s" was measured on generated fixtures
that by construction use only pinned elements. A real feed containing one `valueRange`
observation would, before this fix, have produced no output at all.

---

## Items explicitly *not* on this list

These are engineering decisions and are being made by the agents with recorded rationale,
not sent to you:

- Implementation repository (DR-001), SULO version pin (DR-002), ShEx.js build selection
  and any engine feature gaps (Agent 4, Gate 1), FHIR RDF renderer choice (Agent 2),
  identity *keying mechanism* as distinct from identity *policy* (Agent 5), graph key
  and correction mechanics (Agent 6).

Concept note §8.5 — where the runtime belongs in SULOizer, and how reviewed pairs are
published from the ShExMap Repository — is a deployment decision. It is out of scope for
Gates 0–4 and is not blocking; flag it if you want it decided sooner.
