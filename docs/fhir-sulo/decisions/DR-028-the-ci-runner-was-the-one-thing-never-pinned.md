# DR-028 — the CI runner was the one thing this project never pinned

**Owner:** Agent 1 (integration)
**Status:** accepted
**Date:** 2026-12-02

## What happened

Every CI run from 2026-11-30 onward failed. Not one of them ran a test.

```
##[error]The version '3.9' with architecture 'x64' was not found for Ubuntu 26.04.
```

`ubuntu-latest` rolled from Ubuntu 24.04 to 26.04, and `actions/setup-python`
has no CPython 3.9 build for 26.04. Both `contracts` and `engine` died at the
setup step; `gates` never started, because it `needs` them.

The failure wore a disguise worth naming. The first red run is the push of
`A reference keyed on the type it was expected to have`, and the five after it
are the DR-022…DR-027 commits. Read down the run list, the obvious story is
"the remediation work broke CI." It did not. The commits are innocent; the one
that happened to land after GitHub's image roll simply went first. The tell is
in the timing column, not the commit column: healthy runs took ~19 minutes,
every red one took 9–16 seconds. A suite that fails cannot fail that fast.

## Why 3.9, and why this is permanent

Python 3.9 is end of life. `actions/python-versions` ships it for 20.04, 22.04
and 24.04; there will never be a 26.04 build. Waiting this out is not a plan.

3.9 is not an incidental choice here. `requirements-dev.txt` and
`requirements-runtime.txt` both record CPython 3.9.6 as the verified pilot
interpreter, and `make contracts-stdlib` exists precisely so the suite runs on
a bare interpreter with no install step. CI on a different interpreter would
still be green, and would no longer be evidence about the thing being shipped.

## The decision

Pin all three jobs to `runs-on: ubuntu-24.04`.

This project pins the SULO release (DR-002), the engine image (DR-301), the
reasoner (DR-602) and the gate suite (DR-204). The runner was the one input
left floating, and it is the one that broke. The pin is not a workaround for
GitHub's schedule; it is the same rule applied to the last unpinned input.

When 24.04 retires this breaks again — loudly, and on a date that can be looked
up, rather than silently on someone else's release schedule.

## What this decision is NOT

It is **not** a decision to stay on Python 3.9. Moving the pilot interpreter is
a project decision with a blast radius this record does not cover: the pinned
renderer, the engine container and the benchmark numbers in DR-604 and DR-606
were all measured on 3.9.6. Until that decision is taken deliberately, the pin
is what keeps CI and the pilot host describing the same system.

## Known next expiry

`actions/checkout@v4` and `actions/setup-python@v5` target Node 20, which is
deprecated; the runner currently forces them onto Node 24 and emits a warning.
That warning becomes an error on GitHub's timetable, and will present exactly
as this did: every job red, in seconds, with the commits looking guilty.
