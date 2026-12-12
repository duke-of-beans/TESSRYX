# Prototype — Hypothesis-style stateful test for bitemporal as-of queries

Work order: `wo-20261210-c7ff0da6`. Idea: hammer TESSRYX's bitemporal storage with
random insert / correct / retract sequences and check every as-of query against a
naive replay model, so any disagreement shows up as a minimal failing sequence.

## What is actually here

Two things the idea assumes are **not** in this repo, plainly:

- **No Python storage module.** `git ls-files` on this checkout is docs only
  (`README.md`, `BACKLOG.md`, `STATUS.md`, `docs/zone-tiers/*`, `docs/next-steps/*`).
  There is no source tree, no `pyproject.toml`, and no bitemporal storage layer to
  import. `docs/next-steps/2026-11-28-tessryx.md` already records this.
- **No `hypothesis` dependency.** `python3 -c "import hypothesis"` raises
  `ModuleNotFoundError`, and this run has no network and cannot `pip install`. So a
  `hypothesis.stateful.RuleBasedStateMachine` cannot be imported or run here.

To still have the smallest runnable version, `bitemporal_stateful.py` implements the
same shape with the standard library only: a rule/step loop, a random sequence
generator, and a greedy shrinker. It is a stand-in for `RuleBasedStateMachine`, not
the library itself.

## What was built

`docs/prototypes/bitemporal_stateful.py`, self-contained (stdlib only):

- `ReplayModel` — the naive oracle: filters the event log by transaction time, replays
  events in tx order, and reads a piecewise-constant value at a valid time.
- `SegmentStore` — the store under test, with a per-transaction snapshot so as-of
  queries at any `(valid_time, tx_time)` are answerable.
  - `buggy=False` is a correct reference store (validates the oracle).
  - `buggy=True` reproduces a common retract bug: it closes only the segment whose
    start equals the retraction point instead of truncating the timeline from there.
- `BitemporalStateMachine` — the state machine. Each step draws a random rule
  (insert / correct / retract), applies it to both model and store, then checks every
  as-of query and returns the first disagreement.
- `shrink` — greedy op deletion that drives a failing sequence down to a minimal one.

`tests/test_bitemporal_stateful.py` covers the oracle, transaction-time visibility,
the state machine, and the shrinker (7 tests, all pass).

## How to try it

From the repo root:

```bash
python3 -c "import runpy; runpy.run_path('docs/prototypes/bitemporal_stateful.py', run_name='__main__')"
python3 -c "import unittest; loader=unittest.TestLoader(); suite=loader.discover('tests'); r=unittest.TextTestRunner(verbosity=2).run(suite); raise SystemExit(0 if r.wasSuccessful() else 1)"
```

## Result of the run

- 500 sequences × 6 operations × 16 as-of queries (2 keys × 8 valid times).
- Correct store vs replay oracle: **0 disagreements** — the oracle is self-consistent.
- Naive-retract store: **337 / 500 sequences disagree**.
- Shrinker reduced the failure to a **2-operation counterexample**:

  ```
  correct(a, value=0, valid_from=2) @tx=0
  retract(a, valid_from=0)          @tx=2
  => as_of(key=a, valid_time=2, tx_time=2): model=None, store=0
  ```

This is a demonstration on a **local** store, not on TESSRYX v1.0.0. It shows the
harness and shrinker work and can localise a realistic retract bug; it does not yet
make any claim about the real package's storage.

## What I would do next

1. Point the harness at the real `tessryx==1.0.0` bitemporal API once it is installed,
   replacing `SegmentStore` with a thin adapter over the public as-of calls.
2. Port `BitemporalStateMachine` to a real `hypothesis.stateful.RuleBasedStateMachine`
   in a dev environment that has `hypothesis`, keeping this stdlib version as a
   dependency-free fallback.
3. Add generated bitemporal round-trip sequences to the YUMA acceptance gate so Zone 3
   candidates are checked against the replay oracle, not just fixed fixtures.
