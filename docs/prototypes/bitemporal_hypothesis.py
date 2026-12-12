"""Real hypothesis RuleBasedStateMachine port of bitemporal_stateful.py.

Needs `pip install hypothesis`. Run: python3 -m unittest discover -s docs/prototypes -p "bitemporal_hypothesis.py"
Reuses ReplayModel / SegmentStore / check_all from the stdlib prototype.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bitemporal_stateful import KEYS, MAX_VALID, VALUES, Event, ReplayModel, SegmentStore, check_all

try:
    import hypothesis.strategies as st
    from hypothesis import settings
    from hypothesis.stateful import RuleBasedStateMachine, rule
except ImportError:  # hypothesis absent: tests below skip
    st = None


def make_machine(buggy: bool):
    class BitemporalStateMachine(RuleBasedStateMachine):
        def __init__(self):
            super().__init__()
            self.model, self.store, self.tx = ReplayModel(), SegmentStore(buggy=buggy), 0

        def _do(self, op, key, valid_from, value):
            event = Event(op, key, valid_from, value, self.tx)
            self.model.apply(event)
            self.store.apply(event)
            assert check_all(self.model, self.store, self.tx) is None, event.label()
            self.tx += 1

        @rule(key=st.sampled_from(KEYS), vf=st.integers(0, MAX_VALID), v=st.sampled_from(VALUES))
        def insert(self, key, vf, v):
            self._do("insert", key, vf, v)

        @rule(key=st.sampled_from(KEYS), vf=st.integers(0, MAX_VALID), v=st.sampled_from(VALUES))
        def correct(self, key, vf, v):
            self._do("correct", key, vf, v)

        @rule(key=st.sampled_from(KEYS), vf=st.integers(0, MAX_VALID))
        def retract(self, key, vf):
            self._do("retract", key, vf, None)

    return BitemporalStateMachine


@unittest.skipIf(st is None, "hypothesis not installed")
class TestBitemporal(unittest.TestCase):
    def test_correct_store_passes(self):
        make_machine(False).TestCase.settings = settings(max_examples=200, deadline=None)
        make_machine(False).TestCase("runTest").runTest()

    def test_buggy_store_is_caught(self):
        case = make_machine(True).TestCase
        case.settings = settings(max_examples=200, deadline=None)
        with self.assertRaises(AssertionError):
            case("runTest").runTest()


if __name__ == "__main__":
    unittest.main()
