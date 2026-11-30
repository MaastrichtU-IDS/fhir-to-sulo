# DR-024 — Guards that tracked spelling, and two scoping formulas left behind

**Status:** Found by the third adversarial review 2026-11-30; fixed
**Gate:** 0 · completes the guard work begun in
[DR-021](DR-021-a-flag-that-could-not-be-used-and-guards-that-did-not-guard.md)

## A regression guard that the regression walked straight past

DR-021 rewrote several source-text assertions as behavioural tests. One survived:

```python
def test_no_module_constant_is_used_for_scoping_any_more(self):
    body = inspect.getsource(services.entity_for_reference)
    self.assertNotIn("SourceScope(SCOPE_ID", body)
```

Review reinstated the DR-014 false merge **inside `_scope_of`** — a function this guard never
inspects — and it **passed with the bug live.** Four behavioural tests did catch it, so the
guard was redundant rather than vacuous; but the PR claimed source-text guards had been
rewritten, and this one had not been.

It is now stated behaviourally: N distinct source scopes must yield N distinct scopes, and
three hospitals' `Patient/p123` must be three people. Both go red under the exact injection the
old assertion passed.

## Two more, and one of them was load-bearing

`tests/integration/test_multi_source_reunification.py` checked that the CLI flags reached the
pipeline by matching source text — under a comment reading *"and behaviourally:"*, followed by
three more source-text matches.

Replacing it exposed a real hole. Deleting `source_scope_id=source_scope_id` from
`_run_files` left **all 1077 tests green**: that source-text assertion was the only thing
watching it. Both halves of the wiring are now observed rather than read — `main` → `_run_files`
and `_run_files` → `Pipeline` — by recording the arguments actually passed. Each of the three
kwargs was deleted in turn and each injection is now caught.

`test_the_pipeline_carries_the_scope_to_run_file` was rewritten the same way.

The two remaining `inspect.getsource` assertions, in `tests/contracts/maps/test_order_independence.py`,
check that every engine invocation is `docker run --rm` and that the harness creates no
container of its own. Those are kept deliberately: asserting them behaviourally requires Docker,
and the proxy is honest about what it is.

## Two scoping formulas that outlived the fix

**`ingest/ingest.py`.** DR-020 corrected `canonical_url` to use the per-source FHIR base and
left its neighbour two lines below reading the pinned manifest base:

```python
canonical_url = (fhir_base_url or m.server_base) + rtype + "/" + str(resource["id"])
subject_ctx = SubjectContext(source_server_base=m.server_base, ...)   # the pinned one
```

Latent rather than live — it feeds only `identity.establish`, whose production default refuses —
but it is the DR-014 shape sitting in the code.

**`ingest/identity_port.py`.** The mock identity service still keyed on
`source_server_base|dataset_id`: the **pre-DR-014 formula**, which merges every source sharing
a pinned base. `SubjectContext` now carries `source_scope_id`, both consumers use it, and the
mock **refuses** rather than guesses when it is absent. A mock that answers multi-source
questions wrongly is worse than one that declines to answer them.
