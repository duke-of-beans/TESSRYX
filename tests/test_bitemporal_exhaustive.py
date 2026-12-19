"""Tests for the exhaustive (not sampled) bitemporal invariant runner."""

import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from bitemporal_exhaustive import alphabet, as_events, exhaust  # noqa: E402
from bitemporal_properties import CHECKS  # noqa: E402


class TestAlphabet(unittest.TestCase):
    def test_alphabet_is_the_full_finite_operation_space(self):
        ops = alphabet()
        self.assertEqual(len(ops), 98)
        self.assertEqual(sum(1 for op in ops if op[0] == "retract"), 14)
        self.assertEqual(sum(1 for op in ops if op[0] == "insert"), 42)
        self.assertEqual(sum(1 for op in ops if op[0] == "correct"), 42)

    def test_events_are_numbered_in_transaction_order(self):
        events = as_events([("insert", "a", 0, 0), ("retract", "a", 1, None)])
        self.assertEqual([event.tx for event in events], [0, 1])


class TestExhaustiveCounts(unittest.TestCase):
    def test_correct_store_passes_all_invariants_at_length_one(self):
        failing, _ = exhaust([(op,) for op in alphabet()], "correct", list(CHECKS))
        self.assertEqual(set(failing.values()), {0})

    def test_retract_bug_fails_as_of_on_exactly_504_two_op_sequences(self):
        failing, example = exhaust(
            itertools.product(alphabet(), repeat=2),
            "retract_bug",
            ["as_of_consistency", "no_overlapping_valid_intervals", "round_trip"],
        )
        self.assertEqual(failing["as_of_consistency"], 504)
        self.assertEqual(failing["no_overlapping_valid_intervals"], 0)
        self.assertEqual(failing["round_trip"], 0)
        self.assertIn("model=None store=0", example["as_of_consistency"])

    def test_append_bug_idempotence_fails_on_every_non_retract_length_one_op(self):
        failing, _ = exhaust(
            [(op,) for op in alphabet()], "append_bug", ["retroactive_correction_idempotence"]
        )
        self.assertEqual(failing["retroactive_correction_idempotence"], 84)


if __name__ == "__main__":
    unittest.main()
