"""Tests for the bitemporal stateful property-test prototype."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from bitemporal_stateful import (  # noqa: E402
    BitemporalStateMachine,
    Event,
    ReplayModel,
    SegmentStore,
    check_all,
    replay,
    shrink,
    value_at,
)


class TestReferenceModel(unittest.TestCase):
    def test_value_at_picks_last_segment(self):
        segs = [(0, "x"), (3, "y")]
        self.assertEqual(value_at(segs, 0), "x")
        self.assertEqual(value_at(segs, 2), "x")
        self.assertEqual(value_at(segs, 3), "y")
        self.assertEqual(value_at(segs, 99), "y")
        self.assertIsNone(value_at([], 5))

    def test_correct_overrides_and_retract_tombstones(self):
        model = ReplayModel()
        model.apply(Event("insert", "a", 0, 1, 0))
        model.apply(Event("correct", "a", 4, 2, 1))
        model.apply(Event("retract", "a", 2, None, 2))
        store = SegmentStore(buggy=False)
        for e in model.events:
            store.apply(e)
        for valid in range(8):
            self.assertEqual(
                model.as_of("a", valid, 2),
                store.as_of("a", valid, 2),
                f"valid={valid}",
            )

    def test_transaction_time_hides_later_writes(self):
        model = ReplayModel()
        model.apply(Event("insert", "a", 0, 1, 0))
        model.apply(Event("correct", "a", 0, 2, 1))
        self.assertEqual(model.as_of("a", 0, 0), 1)
        self.assertEqual(model.as_of("a", 0, 1), 2)


class TestStateMachine(unittest.TestCase):
    def test_correct_store_never_diverges(self):
        for seed in range(200):
            machine = BitemporalStateMachine(buggy=False, seed=seed)
            failure = machine.run(6)
            self.assertIsNone(failure, f"seed={seed}: {failure}")

    def test_naive_retract_bug_is_detected(self):
        for seed in range(200):
            machine = BitemporalStateMachine(buggy=True, seed=seed)
            if machine.run(6) is not None:
                break
        else:  # pragma: no cover
            self.fail("naive store never diverged in 200 sequences")
        self.assertIsNotNone(replay(machine.log, buggy=True))

    def test_shrinker_finds_two_op_counterexample(self):
        events = [
            Event("correct", "a", 2, 0, 0),
            Event("insert", "b", 1, 1, 1),
            Event("retract", "a", 0, None, 2),
        ]
        self.assertIsNotNone(replay(events, buggy=True))
        minimal = shrink(events, buggy=True)
        self.assertLessEqual(len(minimal), 2)
        self.assertIsNotNone(replay(minimal, buggy=True))


class TestInvariantHelper(unittest.TestCase):
    def test_check_all_reports_none_when_agreeing(self):
        model = ReplayModel()
        store = SegmentStore(buggy=False)
        self.assertIsNone(check_all(model, store, tx_time=0))


if __name__ == "__main__":
    unittest.main()
