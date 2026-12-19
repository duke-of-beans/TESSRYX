"""Exhaustive, not sampled, run of the four bitemporal invariants.

The earlier campaign (``bitemporal_properties.py``) drew 500 random histories
per variant. This module enumerates the *entire* finite operation space instead,
so a pass is a proof over the enumerated depth rather than a sample.

The operation alphabet for the store in ``bitemporal_stateful`` is finite:

* insert / correct: key (2) x value (3) x valid_from (7) = 42 each
* retract: key (2) x valid_from (7) = 14
* total = 98 distinct operations per step

It checks every sequence of length 1..2 for all three store variants and all
four invariants, and every sequence of length 3 for the correct store on the two
cheap invariants (as-of consistency and no-overlap). ``hypothesis`` is still not
installed here, so this uses the same deterministic checks the merged property
runner uses, not a Hypothesis strategy.

Run: python3 docs/prototypes/bitemporal_exhaustive.py
"""

from __future__ import annotations

import itertools
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bitemporal_stateful import KEYS, MAX_VALID, VALUES, Event  # noqa: E402
from bitemporal_properties import (  # noqa: E402
    CHECKS,
    check_as_of,
    check_overlap,
    renumber,
)


def alphabet():
    ops = []
    for key in KEYS:
        for valid_from in range(MAX_VALID + 1):
            for value in VALUES:
                ops.append(("insert", key, valid_from, value))
                ops.append(("correct", key, valid_from, value))
            ops.append(("retract", key, valid_from, None))
    return ops


def as_events(raw):
    return [Event(op, key, vf, value, tx) for tx, (op, key, vf, value) in enumerate(raw)]


def exhaust(sequences, variant, names):
    failing = {name: 0 for name in names}
    examples = {name: None for name in names}
    for raw in sequences:
        events = as_events(raw)
        for name in names:
            failure = CHECKS[name](events, variant)
            if failure is not None:
                failing[name] += 1
                if examples[name] is None:
                    examples[name] = failure
    return failing, examples


def run():
    ops = alphabet()
    report = {
        "alphabet_size": len(ops),
        "sequences_length_1": len(ops),
        "sequences_length_2": len(ops) ** 2,
        "sequences_length_3": len(ops) ** 3,
        "variants": {},
    }

    depth1 = [(op,) for op in ops]
    for variant in ("correct", "retract_bug", "append_bug"):
        all_names = list(CHECKS)
        f1, e1 = exhaust(depth1, variant, all_names)
        f2, e2 = exhaust(
            itertools.product(ops, repeat=2), variant, all_names
        )
        entry = {}
        for name in all_names:
            entry[name] = {
                "failing_length_1": f1[name],
                "failing_length_2": f2[name],
                "example_failure": e1[name] or e2[name],
            }
        report["variants"][variant] = entry

    correct_names = ["as_of_consistency", "no_overlapping_valid_intervals"]
    depth3 = itertools.product(ops, repeat=3)
    f3_asof = 0
    f3_overlap = 0
    f3_example = None
    for raw in depth3:
        events = as_events(raw)
        failure = CHECKS["as_of_consistency"](events, "correct")
        if failure is not None:
            f3_asof += 1
            if f3_example is None:
                f3_example = failure
        if check_overlap(events, "correct") is not None:
            f3_overlap += 1
    report["correct_length_3"] = {
        "sequences": len(ops) ** 3,
        "as_of_consistency": {
            "failing": f3_asof,
            "example_failure": f3_example,
        },
        "no_overlapping_valid_intervals": {"failing": f3_overlap},
    }
    return report


def main() -> int:
    print(json.dumps(run(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
