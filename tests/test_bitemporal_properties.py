"""Tests for the four-invariant bitemporal property runner."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from bitemporal_properties import (  # noqa: E402
    CHECKS,
    check_as_of,
    check_idempotence,
    check_overlap,
    check_round_trip,
    dump_store,
    intervals,
    load_store,
    make_store,
    overlap_failure,
    random_events,
    shrink,
)
from bitemporal_stateful import Event  # noqa: E402


class TestInvariantChecks(unittest.TestCase):
    def test_correct_store_passes_all_four_invariants(self):
        for seed in range(50):
            events = random_events(seed, 8)
            for name, check in CHECKS.items():
                self.assertIsNone(check(events, "correct"), f"seed={seed} {name}")

    def test_retract_bug_is_caught_only_by_as_of_consistency(self):
        events = [
            Event("correct", "a", 2, 0, 0),
            Event("retract", "a", 6, None, 1),
        ]
        self.assertIsNone(check_as_of(events, "correct"))
        self.assertIn("valid_time=6", check_as_of(events, "retract_bug"))
        self.assertIsNone(check_overlap(events, "retract_bug"))
        self.assertIsNone(check_idempotence(events, "retract_bug"))
        self.assertIsNone(check_round_trip(events, "retract_bug"))

    def test_shrinker_reduces_retract_bug_to_two_operations(self):
        failing = None
        for seed in range(200):
            events = random_events(seed, 8)
            if check_as_of(events, "retract_bug") is not None:
                failing = events
                break
        self.assertIsNotNone(failing)
        minimal = shrink(failing, check_as_of, "retract_bug")
        self.assertEqual(len(minimal), 2)
        self.assertIsNotNone(check_as_of(minimal, "retract_bug"))

    def test_append_bug_breaks_overlap_and_idempotence(self):
        events = [
            Event("insert", "b", 3, 2, 0),
            Event("insert", "b", 3, 1, 1),
        ]
        self.assertIsNotNone(check_overlap(events, "append_bug"))
        self.assertIsNotNone(check_idempotence(events, "append_bug"))
        self.assertIsNone(check_overlap(events, "correct"))

    def test_intervals_are_half_open_and_non_overlapping(self):
        self.assertEqual(intervals([(0, 1), (3, 2)]), [(0, 3, 1), (3, None, 2)])
        self.assertIsNone(overlap_failure("a", [(0, 1), (3, 2)]))
        self.assertIsNotNone(overlap_failure("a", [(0, 1), (0, 2)]))
        self.assertIsNotNone(overlap_failure("a", [(3, 1), (1, 2)]))


class TestRoundTrip(unittest.TestCase):
    def test_dump_load_preserves_as_of_even_for_a_buggy_store(self):
        events = [
            Event("correct", "a", 2, 0, 0),
            Event("retract", "a", 6, None, 1),
            Event("insert", "b", 4, 2, 2),
        ]
        store = make_store("retract_bug")
        for event in events:
            store.apply(event)
        restored = load_store(dump_store(store))
        for tx in (0, 1, 2):
            for key in ("a", "b"):
                for valid in range(9):
                    self.assertEqual(
                        store.as_of(key, valid, tx),
                        restored.as_of(key, valid, tx),
                    )


if __name__ == "__main__":
    unittest.main()
