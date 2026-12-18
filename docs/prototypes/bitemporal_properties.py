"""Property runner for the four bitemporal invariants in wo-20261218-a27a2eb6.

The repo has no production bitemporal storage module (see README); the only
implementation is ``bitemporal_stateful.SegmentStore``. This module attacks it
with the four invariants the work order names:

* as-of consistency      -- every (key, valid_time, tx_time) query matches the
                            replay oracle.
* no overlapping valid   -- each snapshot's valid-time intervals are ordered,
  intervals                 non-empty and non-overlapping.
* retroactive-correction -- applying the same correction (or retraction) twice
  idempotence               leaves the store byte-identical.
* round-trip             -- dump -> JSON -> load reproduces every as-of answer.

Three store variants are exercised so each invariant's detection power is
measurable, not assumed:

* ``correct``     -- the reference store (all four should pass).
* ``retract_bug`` -- only closes the segment whose start equals the retraction
                     point; the common, realistic retract bug.
* ``append_bug``  -- appends corrections without truncating forward, producing
                     overlapping/duplicate valid intervals.

``hypothesis`` is not installed in this environment, so this file ships its own
stdlib generator and greedy shrinker. The real Hypothesis port lives in
``bitemporal_hypothesis_props.py`` and runs automatically where hypothesis is
available.

Run: python3 docs/prototypes/bitemporal_properties.py
"""

from __future__ import annotations

import copy
import json
import random

from bitemporal_stateful import (
    KEYS,
    MAX_VALID,
    VALUES,
    Event,
    ReplayModel,
    SegmentStore,
    check_all,
    value_at,
)

PROPERTIES = (
    "as_of_consistency",
    "no_overlapping_valid_intervals",
    "retroactive_correction_idempotence",
    "round_trip",
)
VARIANTS = ("correct", "retract_bug", "append_bug")


class AppendOnlyCorrectionStore(SegmentStore):
    """Corrections append instead of truncating forward: overlapping intervals."""

    def _apply(self, event: Event) -> None:
        if event.op in ("insert", "correct"):
            self.segments[event.key].append((event.valid_from, event.value))
        else:
            super()._apply(event)


def make_store(variant: str) -> SegmentStore:
    if variant == "correct":
        return SegmentStore(buggy=False)
    if variant == "retract_bug":
        return SegmentStore(buggy=True)
    if variant == "append_bug":
        return AppendOnlyCorrectionStore(buggy=False)
    raise ValueError(f"unknown variant {variant!r}")


def snapshot_at(store: SegmentStore, tx_time: int):
    snapshot = {key: [] for key in KEYS}
    for tx, snap in store.history:
        if tx <= tx_time:
            snapshot = snap
    return snapshot


def intervals(segments):
    """Half-open intervals implied by the piecewise-constant segments."""
    result = []
    for i, (start, value) in enumerate(segments):
        end = segments[i + 1][0] if i + 1 < len(segments) else None
        result.append((start, end, value))
    return result


def overlap_failure(key: str, segments) -> str | None:
    previous_start = None
    for start, end, _value in intervals(segments):
        if previous_start is not None and start <= previous_start:
            return (
                f"{key}: interval starting {start} at or before previous start "
                f"{previous_start} (overlap/duplicate)"
            )
        if end is not None and end <= start:
            return f"{key}: interval [{start},{end}) is empty or reversed"
        previous_start = start
    return None


def check_as_of(events, variant: str) -> str | None:
    model, store = ReplayModel(), make_store(variant)
    for event in events:
        model.apply(event)
        store.apply(event)
        failure = check_all(model, store, event.tx)
        if failure is not None:
            return failure
    return None


def check_overlap(events, variant: str) -> str | None:
    store = make_store(variant)
    for event in events:
        store.apply(event)
        snapshot = snapshot_at(store, event.tx)
        for key in KEYS:
            failure = overlap_failure(key, snapshot[key])
            if failure is not None:
                return f"tx={event.tx}: {failure}"
    return None


def check_idempotence(events, variant: str) -> str | None:
    """Apply the same retroactive correction twice in a row; state must not move.

    Replaying an *old* correction after later writes legitimately truncates those
    writes, so idempotence is only meaningful for two consecutive applications.
    """
    store = make_store(variant)
    for event in events:
        store.apply(event)
    probes = {}
    for event in events:
        if event.op in ("insert", "correct"):
            probes[event.op] = event
    for event in probes.values():
        tx = store.history[-1][0] + 1 if store.history else 0
        store.apply(Event(event.op, event.key, event.valid_from, event.value, tx))
        after_first = copy.deepcopy(store.segments)
        store.apply(
            Event(event.op, event.key, event.valid_from, event.value, tx + 1)
        )
        if store.segments != after_first:
            return (
                f"applying {event.label()} twice changed the segments on the "
                f"second application (tx={tx}, tx={tx + 1})"
            )
    return None


class SnapshotStore:
    """A store rebuilt purely from dumped snapshots."""

    def __init__(self, history):
        self.history = history

    def as_of(self, key: str, valid_time: int, tx_time: int):
        snapshot = {k: [] for k in KEYS}
        for tx, snap in self.history:
            if tx <= tx_time:
                snapshot = snap
        return value_at(snapshot[key], valid_time)


def dump_store(store: SegmentStore):
    return {
        "keys": list(KEYS),
        "history": [
            [
                tx,
                {key: [[start, value] for start, value in snap[key]] for key in KEYS},
            ]
            for tx, snap in store.history
        ],
    }


def load_store(payload) -> SnapshotStore:
    history = []
    for tx, snap in payload["history"]:
        history.append(
            (tx, {key: [(start, value) for start, value in snap[key]] for key in KEYS})
        )
    return SnapshotStore(history)


def check_round_trip(events, variant: str) -> str | None:
    store = make_store(variant)
    for event in events:
        store.apply(event)
    restored = load_store(json.loads(json.dumps(dump_store(store))))
    for event in events or [None]:
        tx_times = [event.tx] if event is not None else [0]
        for tx in tx_times:
            for key in KEYS:
                for valid_time in range(0, MAX_VALID + 2):
                    left = store.as_of(key, valid_time, tx)
                    right = restored.as_of(key, valid_time, tx)
                    if left != right:
                        return (
                            f"round-trip as_of(key={key}, valid_time={valid_time}, "
                            f"tx_time={tx}): original={left} restored={right}"
                        )
    return None


CHECKS = {
    "as_of_consistency": check_as_of,
    "no_overlapping_valid_intervals": check_overlap,
    "retroactive_correction_idempotence": check_idempotence,
    "round_trip": check_round_trip,
}


def renumber(events) -> list[Event]:
    return [
        Event(event.op, event.key, event.valid_from, event.value, tx)
        for tx, event in enumerate(events)
    ]


def shrink(events, check, variant: str):
    """Greedy deletion: drop operations while the invariant still fails."""
    current = renumber(events)
    changed = True
    while changed:
        changed = False
        for i in range(len(current)):
            candidate = renumber(current[:i] + current[i + 1:])
            if candidate and check(candidate, variant) is not None:
                current = candidate
                changed = True
                break
    return current


def random_events(seed: int, steps: int) -> list[Event]:
    rng = random.Random(seed)
    events = []
    for tx in range(steps):
        op = rng.choice(["insert", "correct", "retract", "retract"])
        key = rng.choice(KEYS)
        valid_from = rng.randint(0, MAX_VALID)
        value = rng.choice(VALUES) if op != "retract" else None
        events.append(Event(op, key, valid_from, value, tx))
    return events


def run(sequences: int = 500, steps: int = 8, variants=VARIANTS):
    report = {
        "sequences": sequences,
        "steps_per_sequence": steps,
        "keys": len(KEYS),
        "valid_times_checked": MAX_VALID + 2,
        "variants": {},
    }
    for variant in variants:
        variant_report = {}
        generated = [random_events(seed, steps) for seed in range(sequences)]
        for name, check in CHECKS.items():
            failing = 0
            first_events = None
            example = None
            for events in generated:
                failure = check(events, variant)
                if failure is not None:
                    failing += 1
                    if first_events is None:
                        first_events, example = events, failure
            entry = {"failing_sequences": failing}
            if first_events is not None:
                minimal = shrink(first_events, check, variant)
                entry["minimal_len"] = len(minimal)
                entry["minimal"] = [event.label() for event in minimal]
                entry["minimal_failure"] = check(minimal, variant)
                entry["example_failure"] = example
            else:
                entry["minimal_len"] = None
                entry["minimal"] = []
                entry["minimal_failure"] = None
                entry["example_failure"] = None
            variant_report[name] = entry
        report["variants"][variant] = variant_report
    return report


def main() -> int:
    print(json.dumps(run(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
