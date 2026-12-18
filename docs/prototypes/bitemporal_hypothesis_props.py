"""Real Hypothesis property tests for the four bitemporal invariants.

Run where ``hypothesis`` is installed:

    python3 -m unittest docs/prototypes/bitemporal_hypothesis_props.py -v

This environment has no hypothesis and no network, so the tests skip here; the
dependency-free equivalent runner (with the same invariants and a shrinker)
lives in ``bitemporal_properties.py`` and is what produced the reported numbers.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bitemporal_stateful import KEYS, MAX_VALID, VALUES, Event  # noqa: E402
from bitemporal_properties import (  # noqa: E402
    CHECKS,
    check_as_of,
    check_idempotence,
    check_overlap,
)

try:
    import hypothesis.strategies as st
    from hypothesis import given, settings
except ImportError:  # pragma: no cover - this environment
    st = None


if st is not None:

    @st.composite
    def event_logs(draw, max_size=8):
        raw = draw(
            st.lists(
                st.tuples(
                    st.sampled_from(["insert", "correct", "retract"]),
                    st.sampled_from(KEYS),
                    st.integers(0, MAX_VALID),
                    st.sampled_from(VALUES),
                ),
                max_size=max_size,
            )
        )
        return [
            Event(op, key, valid_from, None if op == "retract" else value, tx)
            for tx, (op, key, valid_from, value) in enumerate(raw)
        ]


@unittest.skipIf(st is None, "hypothesis not installed")
class TestBitemporalProperties(unittest.TestCase):
    @settings(max_examples=200, deadline=None)
    @given(event_logs())
    def test_correct_store_satisfies_all_four(self, events):
        for name, check in CHECKS.items():
            self.assertIsNone(check(events, "correct"), name)

    @settings(max_examples=100, deadline=None)
    @given(event_logs())
    def test_retract_bug_is_never_reported_on_correct_store(self, events):
        self.assertIsNone(check_as_of(events, "correct"))
        self.assertIsNone(check_overlap(events, "correct"))
        self.assertIsNone(check_idempotence(events, "correct"))

    def test_known_two_operation_retract_counterexample(self):
        events = [
            Event("correct", "a", 2, 0, 0),
            Event("retract", "a", 6, None, 1),
        ]
        self.assertIsNone(check_as_of(events, "correct"))
        self.assertIn(
            "valid_time=6",
            check_as_of(events, "retract_bug") or "",
        )

    def test_known_one_operation_append_counterexample(self):
        events = [Event("insert", "b", 3, 1, 0)]
        self.assertIsNotNone(check_idempotence(events, "append_bug"))
        self.assertIsNone(check_idempotence(events, "correct"))


if __name__ == "__main__":
    unittest.main()
