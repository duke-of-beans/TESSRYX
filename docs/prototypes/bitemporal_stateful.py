"""Stateful property test for bitemporal as-of queries (prototype).

This is the smallest runnable version of the idea in wo-20261210-c7ff0da6:
generate random insert / correct / retract sequences over valid time and
transaction time, then check every as-of query against a naive replay model.

There is no bitemporal storage module in this repo and the `hypothesis`
package is not installed, so the state machine, generator and shrinker are
implemented here with the standard library only. The class
`BitemporalStateMachine` mirrors `hypothesis.stateful.RuleBasedStateMachine`:
rules are the operations, and every rule re-checks the model versus the store.

The store under test comes in two flavours:

* ``SegmentStore(buggy=False)`` -- a reference implementation that agrees with
  the replay oracle by construction. Used to validate the oracle.
* ``SegmentStore(buggy=True)`` -- the same store with a common, realistic
  retract bug: it closes only the segment whose start equals the retraction
  point, instead of truncating the timeline from that point on. The harness is
  expected to localise this bug to a minimal sequence.

Run:  python3 -c "import runpy; runpy.run_path('docs/prototypes/bitemporal_stateful.py', run_name='__main__')"
"""

from __future__ import annotations

import copy
import json
import random
from dataclasses import dataclass, field

KEYS = ["a", "b"]
VALUES = [0, 1, 2]
MAX_VALID = 6


@dataclass(frozen=True)
class Event:
    op: str          # "insert" | "correct" | "retract"
    key: str
    valid_from: int
    value: int | None
    tx: int

    def label(self) -> str:
        if self.op == "retract":
            return f"retract({self.key}, valid_from={self.valid_from}) @tx={self.tx}"
        return f"{self.op}({self.key}, value={self.value}, valid_from={self.valid_from}) @tx={self.tx}"


def value_at(segments: list[tuple[int, int | None]], valid_time: int) -> int | None:
    """Piecewise-constant read: last segment starting at or before valid_time."""
    result = None
    for start, value in segments:
        if start <= valid_time:
            result = value
        else:
            break
    return result


def apply_event(segments: list[tuple[int, int | None]], event: Event) -> None:
    """Canonical (correct) application used by the replay oracle."""
    if event.op in ("insert", "correct"):
        segments[:] = [(s, v) for (s, v) in segments if s < event.valid_from]
        segments.append((event.valid_from, event.value))
        segments.sort(key=lambda sv: sv[0])
    elif event.op == "retract":
        segments[:] = [(s, v) for (s, v) in segments if s < event.valid_from]
        segments.append((event.valid_from, None))
    else:  # pragma: no cover - guarded by generator
        raise ValueError(event.op)


# --------------------------------------------------------------------------- #
# Naive in-memory reference model: replay the whole event log per query.
# --------------------------------------------------------------------------- #
class ReplayModel:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def apply(self, event: Event) -> None:
        self.events.append(event)

    def as_of(self, key: str, valid_time: int, tx_time: int) -> int | None:
        relevant = sorted(
            (e for e in self.events if e.key == key and e.tx <= tx_time),
            key=lambda e: e.tx,
        )
        segments: list[tuple[int, int | None]] = []
        for event in relevant:
            apply_event(segments, event)
        return value_at(segments, valid_time)


# --------------------------------------------------------------------------- #
# Store under test: incremental segments + a snapshot per transaction.
# --------------------------------------------------------------------------- #
class SegmentStore:
    def __init__(self, buggy: bool = False) -> None:
        self.buggy = buggy
        self.segments: dict[str, list[tuple[int, int | None]]] = {k: [] for k in KEYS}
        self.history: list[tuple[int, dict[str, list[tuple[int, int | None]]]]] = []

    def _apply(self, event: Event) -> None:
        seg = self.segments[event.key]
        if event.op in ("insert", "correct"):
            seg[:] = [(s, v) for (s, v) in seg if s < event.valid_from]
            seg.append((event.valid_from, event.value))
            seg.sort(key=lambda sv: sv[0])
        elif event.op == "retract":
            if self.buggy:
                for i, (s, v) in enumerate(seg):
                    if s == event.valid_from:
                        seg[i] = (s, None)
                        break
            else:
                apply_event(seg, event)

    def apply(self, event: Event) -> None:
        self._apply(event)
        self.history.append((event.tx, copy.deepcopy(self.segments)))

    def as_of(self, key: str, valid_time: int, tx_time: int) -> int | None:
        snapshot: dict[str, list[tuple[int, int | None]]] = {k: [] for k in KEYS}
        for tx, snap in self.history:
            if tx <= tx_time:
                snapshot = snap
        return value_at(snapshot[key], valid_time)


# --------------------------------------------------------------------------- #
# The state machine: random rules, invariant checked after each step.
# --------------------------------------------------------------------------- #
def check_all(model: ReplayModel, store: SegmentStore, tx_time: int) -> str | None:
    """Return a description of the first disagreement, or None."""
    for key in KEYS:
        for valid_time in range(0, MAX_VALID + 2):
            expected = model.as_of(key, valid_time, tx_time)
            actual = store.as_of(key, valid_time, tx_time)
            if expected != actual:
                return (
                    f"as_of(key={key}, valid_time={valid_time}, tx_time={tx_time}) "
                    f"model={expected} store={actual}"
                )
    return None


class BitemporalStateMachine:
    def __init__(self, buggy: bool = False, seed: int = 0) -> None:
        self.model = ReplayModel()
        self.store = SegmentStore(buggy=buggy)
        self.rng = random.Random(seed)
        self.tx = 0
        self.log: list[Event] = []

    def run(self, steps: int) -> list[Event] | str | None:
        for _ in range(steps):
            failure = self.step()
            if failure is not None:
                return failure
        return None

    def step(self) -> str | None:
        op = self.rng.choice(["insert", "correct", "retract", "retract"])
        key = self.rng.choice(KEYS)
        valid_from = self.rng.randint(0, MAX_VALID)
        value = self.rng.choice(VALUES) if op != "retract" else None
        event = Event(op=op, key=key, valid_from=valid_from, value=value, tx=self.tx)
        self.tx += 1
        self.model.apply(event)
        self.store.apply(event)
        self.log.append(event)
        return check_all(self.model, self.store, self.tx - 1)


def replay(events: list[Event], buggy: bool) -> str | None:
    model = ReplayModel()
    store = SegmentStore(buggy=buggy)
    for event in events:
        model.apply(event)
        store.apply(event)
        failure = check_all(model, store, event.tx)
        if failure is not None:
            return failure
    return None


def shrink(events: list[Event], buggy: bool = True) -> list[Event]:
    """Greedy deletion shrinker: keep deleting ops while it still fails."""
    current = list(events)
    changed = True
    while changed:
        changed = False
        for i in range(len(current)):
            candidate = current[:i] + current[i + 1:]
            if not candidate:
                continue
            if replay(candidate, buggy) is not None:
                current = candidate
                changed = True
                break
    return current


def main() -> dict:
    sequences = 500
    steps = 6
    oracle_disagreements = 0
    buggy_failures = 0
    minimal: list[Event] | None = None
    minimal_failure = None

    for seed in range(sequences):
        machine = BitemporalStateMachine(buggy=False, seed=seed)
        if machine.run(steps) is not None:
            oracle_disagreements += 1

        naive = BitemporalStateMachine(buggy=True, seed=seed)
        failure = naive.run(steps)
        if failure is not None:
            buggy_failures += 1
            if minimal is None or len(naive.log) < len(minimal):
                shrunk = shrink(naive.log, buggy=True)
                if minimal is None or len(shrunk) < len(minimal):
                    minimal = shrunk
                    minimal_failure = replay(shrunk, buggy=True)

    summary = {
        "sequences": sequences,
        "steps_per_sequence": steps,
        "queries_per_step": len(KEYS) * (MAX_VALID + 2),
        "oracle_vs_correct_store_disagreements": oracle_disagreements,
        "naive_store_failing_sequences": buggy_failures,
        "minimal_counterexample_len": len(minimal) if minimal else None,
        "minimal_counterexample": [e.label() for e in minimal] if minimal else [],
        "minimal_counterexample_failure": minimal_failure,
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
