# Exhaustive bitemporal property run (wo-20261219-fdffa647)

Follow-up to `wo-20261218-a27a2eb6` / PR #10. The earlier campaign drew 500
random histories; this one enumerates the store's complete finite operation
space instead of sampling it.

`docs/prototypes/bitemporal_exhaustive.py`:

- alphabet: 2 keys × 7 valid times × 3 values → 98 operations per step
  (42 insert, 42 correct, 14 retract).
- every length-1 (98) and length-2 (9,604) sequence, three variants, four
  invariants;
- every length-3 sequence (941,192) for the correct store on as-of and
  no-overlap.

## Result

| variant | as-of | no overlap | idempotence | round-trip |
|---|---|---|---|---|
| `correct` | 0 / 9,604 | 0 / 9,604 | 0 / 9,604 | 0 / 9,604 |
| `retract_bug` | **504 / 9,604** | 0 / 9,604 | 0 / 9,604 | 0 / 9,604 |
| `append_bug` | 1,764 / 9,604 | 2,352 / 9,604 | 9,408 / 9,604 | 0 / 9,604 |

Correct store at length 3: 0 / 941,192 as-of, 0 / 941,192 no-overlap.

First retract failure: `as_of(a, valid_time=1, tx_time=1)` oracle `None`,
store `0`. The append store already fails idempotence on 84 / 98 single
operations (every insert/correct).

**Finding:** exhaustive enumeration confirms the sampled result and makes it
complete to the enumerated depth — oracle-based as-of consistency is the only
invariant that catches the retract class, and round-trip catches none of the
variants.

## Honest limits

- Still the prototype `SegmentStore`, not a production `tessryx==1.0.0`
  bitemporal module: the worktree has no engine storage source.
- `hypothesis` still raises `ModuleNotFoundError`, so PR #10's Hypothesis port
  remains unexecuted; this runs the merged stdlib checks.

Run: `python3 docs/prototypes/bitemporal_exhaustive.py`
Tests: `python3 -m unittest tests.test_bitemporal_exhaustive -v` (5 tests).
