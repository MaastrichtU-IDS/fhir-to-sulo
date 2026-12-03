# DR-027 — Measuring which error paths have ever run

**Status:** Census run 2026-12-01 on `5286d38`; tool added, two coverage gaps closed
**Gate:** 0 · method change following
[DR-026](DR-026-a-refusal-that-aborted-the-batch-and-a-handler-that-could-not-run.md)
**Review items:** none raised; supplies evidence for **R13**, which stays OPEN

## Why

Three consecutive adversarial passes found the defect **inside the previous
pass's fix**: DR-022 → DR-025 → DR-026. Each diagnosis was correct. What failed
every time was that the fix was reasoned about and not executed. DR-025's
handler was written, reviewed, recorded in a decision record, described in a
commit message, shipped in a pull request — and raised `TypeError` the first
time it ran. 1097 passing tests and `gate-check --all` reporting 5 of 5 said
nothing about it, because nothing in the suite raised the exception it catches.

A passing suite measures the paths that have tests. Nothing was measuring the
rest. `tools/error-path-census.py` does: it enumerates every `except` handler
and every `raise` in `src/fhir_sulo` with `ast`, runs the suite under a line
tracer scoped to that tree, and reports what never executed.

## The result

```
                                as found     after the two gaps below
error paths in src/fhir_sulo    304          304   (46 except, 273 raise)
ever executed by the suite      112          116
never executed                  192 (63%)    188 (62%)
```

The headline number barely moves, and that is the point: closing the gaps that
mattered changed it by four lines. A census is not a score to improve. It is a
way to find the handful of never-run paths that carry a decision.

**No new defect.** Every handler probed behaved correctly once forced to run.
That is worth stating plainly, because the expectation going in was the
opposite and twice in this session the prediction was wrong.

A high count is not itself a finding. Most of the 273 `raise` statements are
defensive guards on inputs that should never occur, and a guard that never
fires is doing its job. The subset that matters is the one encoding a
**reviewed decision** — a rejection carrying a rule id, a reason code and an
audit-trail entry. `--rules` reports exactly those:

```
10 of 12 ID-Rn rejection rules executed
  identity/service.py:419   ID-R11-policy-self-contradiction   NEVER
  identity/service.py:422   ID-R10-undeclared-entity-kind      NEVER
```

## The two gaps, and what they were

**1. The identifier-path twins.** `IdentityService` implements ID-R10 and
ID-R11 twice: once in `_resolve_on_record_address`, once in
`_resolve_on_identifier`. The first pair executed; the second never had. That
asymmetry — one spelling of a rule tested, its sibling branch carrying whatever
it carries — is the exact shape of DR-022 and DR-025, and on both of those
occasions the sibling was broken. **Here it is not.** Forced, both build the
right rejection with the right rule id. ID-R12 keys on the identifier alone and
the policy calls R8b *"the primary cross-system identity rule"*, so this is the
path a national person number takes; a rule deciding whether a person IRI is
minted on that path should not be one nothing has ever produced.
`tests/contracts/identity/test_identifier_path_rule_rejections.py` now produces
both, with a control asserting the identifier path is really the one under test.

**2. `compose.py`'s `except ReferenceNotAPerson` had never run.** It implements
one of the two rules the module docstring says the file exists to keep. The
fifteen tests in `test_reference_target_type_fidelity.py` all call
`entity_for_reference` **directly**, two layers below the pipeline.

That one matters beyond coverage: it is the implemented behaviour of **review
item R13**, which is open and which the reviewer is being asked to approve. The
evidence for what option A does should come from the pipeline, not from a
unit-level helper. It does now:

```
subject=Patient/p123   -> mapped
subject=Device/123     -> source-only   target-is-not-a-person: ID-R15 ...
subject=Group/123      -> source-only   target-is-not-a-person: ID-R15 ...
subject=Location/123   -> source-only   target-is-not-a-person: ID-R15 ...
```

**And the two fixtures named for that outcome do not reach it.**
`egfr-reference-ambiguous` and `egfr-reference-unresolvable` are refused at
*ingest eligibility* — step 1 of `run_context`, before identity runs — and are
REJECTED, not SOURCE_ONLY. They are good tests of a real guarantee. They are
not coverage of the handler they are named after, and reading them as such is
how that handler stayed unexecuted while looking tested. That is now pinned.

## What is deliberately NOT done

**No coverage floor is enforced for `raise` statements.** A threshold on a
number that is 63% defensive guards would be answered by writing tests for
guards, which buys nothing and crowds out the tests that matter.

`--rules` exits non-zero when a reviewed rule has never executed, because that
set is small, principled, and every member is a decision somebody signed off on.
It is not wired into `gate-check`: tracing doubles the suite's runtime, and a
check that makes every gate run twice as slow will be the first thing disabled.
It is a periodic check, to be run after any change to a refusal path.

**The census traces in-process only.** Anything a test runs in a subprocess —
the engine container, CLI invocations via `subprocess` — is invisible to it, so
an "unexecuted" line on those paths may simply be out of view. It is a floor on
coverage, never a ceiling.

## The rule this encodes

**A handler with no test that executes it is not a fix. It is a claim.**
`TheRefusalHandlersActuallyExecute` (DR-026) and the two files above exist for
that and nothing else. Every one of their cases would have passed vacuously as
an `assertRaises`.

---

## Addendum — 2026-12-02: the census was counting the wrong denominator

Adding ID-R16 (DR-029) should have moved `--rules` from 12 to 13. It stayed at
**12 of 12**, and the reason is a defect in this tool rather than in the rule.

`rule_sites()` matched exactly one spelling, `self._reject("ID-Rn-...")`, which
is how `IdentityService` rejects. It is not how `pipeline/services.py` rejects:
there a rule raises `ReferenceNotAPerson(reason_code, "ID-Rn. ..." % (...))`.
Three sites were invisible to the matcher:

```
pipeline/services.py:163   ID-R5-unexpected-resource-type
pipeline/services.py:177   ID-R16-person-behind-an-undereferenced-role
pipeline/services.py:188   ID-R15-target-is-not-a-person
```

**ID-R15 is DR-022's rule** — the one this project wrote a decision record, a
policy table and fifteen tests for — and yesterday's census reported "12 of 12
reviewed rules executed" without it being counted at all. The number was not
wrong about the twelve it measured; it was wrong about being complete.

Two causes, both worth naming. The matcher only looked for one spelling, and it
read the message argument as an `ast.Constant` when every one of these messages
is built with `%` and is therefore an `ast.BinOp` — so even once the call was
matched, the rule id could not be extracted from it.

Corrected, the census finds 15 sites and all 15 execute. No rule was unreached;
the finding is entirely about the measurement.

This is the failure mode DR-027 exists to catch, committed by DR-027's own
tool on the day after it shipped, which is the third time on this branch that a
pass has found its defect inside the previous pass's fix (DR-022 → DR-025 →
DR-026 → this). The durable lesson is narrower than "test your tools": **a
coverage number computed over a denominator the tool derives for itself is a
claim about the denominator first**, and that claim is the one nobody checks.
A green "12 of 12" reads as reassurance in a way that "12 of 14" never would.
