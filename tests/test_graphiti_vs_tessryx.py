"""Tests for the Graphiti 1.0 vs TESSRYX v1.0.0 API scorecard."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from graphiti_vs_tessryx import (  # noqa: E402
    GRAPHITI,
    TESSRYX,
    compare,
    format_scorecard,
    main,
    zone2_pin_verdict,
)


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.card = compare()

    def test_public_group_counts(self):
        self.assertEqual(self.card["graphiti"]["public_group_count"], 3)
        self.assertEqual(self.card["tessryx"]["public_group_count"], 1)
        self.assertEqual(self.card["graphiti"]["search_entry_points"], 1)

    def test_shared_only_temporal(self):
        self.assertEqual(self.card["shared"], ["temporal_graph"])

    def test_steals_are_the_four_surface_ideas(self):
        self.assertEqual(
            self.card["steals"],
            [
                "edge_namespace",
                "node_namespace",
                "semver_policy",
                "single_search",
            ],
        )
        self.assertEqual(self.card["n_steals"], 4)

    def test_ahead_is_the_deep_guarantees(self):
        self.assertEqual(
            self.card["ahead"],
            [
                "blast_radius",
                "provenance",
                "public_facade",
                "sha_fork_gate",
                "zone_pinning",
            ],
        )
        self.assertEqual(self.card["n_ahead"], 5)


class Zone2PinTest(unittest.TestCase):
    def test_semver_suits_exact_pin(self):
        verdict = zone2_pin_verdict(TESSRYX["versioning"], GRAPHITI["versioning"])
        self.assertTrue(verdict["suits"])
        self.assertEqual(verdict["production_pin"], "tessryx==1.0.0")
        self.assertEqual(verdict["dev_float"], ">=1.0.0,<1.1")
        self.assertIn("public-API promise", verdict["caveat"])

    def test_non_semver_does_not_suit(self):
        verdict = zone2_pin_verdict(
            TESSRYX["versioning"], {"scheme": "calver", "breaking_boundary": "major"}
        )
        self.assertFalse(verdict["suits"])

    def test_non_major_breaking_does_not_suit(self):
        verdict = zone2_pin_verdict(
            TESSRYX["versioning"], {"scheme": "semver", "breaking_boundary": "minor"}
        )
        self.assertFalse(verdict["suits"])

    def test_non_exact_production_does_not_suit(self):
        verdict = zone2_pin_verdict(
            {"zone2_production": "range"}, GRAPHITI["versioning"]
        )
        self.assertFalse(verdict["suits"])


class CliTest(unittest.TestCase):
    def test_text_render_mentions_both_sides(self):
        text = format_scorecard(compare())
        self.assertIn("Graphiti 1.0.1", text)
        self.assertIn("TESSRYX 1.0.0", text)
        self.assertIn("Zone 2 pin verdict: suits", text)

    def test_json_flag_emits_parseable_card(self):
        import io
        from contextlib import redirect_stdout

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--json"])
        self.assertEqual(rc, 0)
        card = json.loads(buf.getvalue())
        self.assertEqual(card["n_steals"], 4)
        self.assertTrue(card["zone2_pin"]["suits"])


if __name__ == "__main__":
    unittest.main()
