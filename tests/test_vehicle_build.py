"""Tests for the vehicle-build domain pack prototype."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from vehicle_build import BAD, GOOD, check  # noqa: E402


class VehicleBuildTest(unittest.TestCase):
    def test_good_bom_clean(self):
        self.assertEqual(check(GOOD), [])

    def test_bad_bom_flags_each_kind(self):
        kinds = {(k, a, b) for k, a, b, _ in check(BAD)}
        self.assertEqual(
            kinds,
            {
                ("voltage match", "battery", "motor"),
                ("voltage match", "battery", "charger"),
                ("voltage match", "controller", "throttle"),
                ("current limit", "controller", "battery"),
                ("current limit", "controller", "motor"),
                ("power rating", "controller", "motor"),
            },
        )

    def test_missing_part_and_attr(self):
        bom = copy.deepcopy(GOOD)
        del bom["charger"]
        del bom["motor"]["max_w"]
        msgs = [m for _, _, _, m in check(bom)]
        self.assertEqual(msgs, ["motor.max_w not set", "no charger in BOM"])


if __name__ == "__main__":
    unittest.main()
