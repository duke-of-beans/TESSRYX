"""Tests for the live Graphiti-vs-TESSRYX comparison runner."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "docs" / "prototypes"))
sys.path.insert(0, str(ROOT))

from graphiti_vs_tessryx_live import (  # noqa: E402
    GRAPHITI_DOC_GROUPS,
    compare_live,
    format_report,
    introspect_tessryx,
    main,
)


class TessryxSurfaceTest(unittest.TestCase):
    def setUp(self):
        self.tess = introspect_tessryx()

    def test_v1_is_one_flat_group(self):
        self.assertEqual(self.tess["v1_groups"], ["tessryx"])

    def test_v2_is_the_three_graphiti_groups(self):
        self.assertEqual(
            sorted(self.tess["v2_groups"]), ["edges", "nodes", "search"]
        )
        self.assertTrue(self.tess["v2_has_search"])
        self.assertTrue(self.tess["v2_has_nodes"])
        self.assertTrue(self.tess["v2_has_edges"])

    def test_eight_flat_methods_survive_in_both_shapes(self):
        self.assertEqual(self.tess["flat_method_count"], 8)
        self.assertEqual(self.tess["v2_flat_method_count"], 8)


class CompareLiveTest(unittest.TestCase):
    def setUp(self):
        self.card = compare_live()

    def test_v2_covers_all_three_documented_groups(self):
        self.assertEqual(
            set(self.card["graphiti_groups"]), set(GRAPHITI_DOC_GROUPS)
        )
        self.assertEqual(self.card["tessryx_v2_coverage"], "3/3")
        self.assertTrue(self.card["v2_shape_matches_graphiti"])

    def test_v1_flat_shape_covers_only_its_own_group(self):
        self.assertEqual(self.card["tessryx_v1_coverage"], "0/3")
        self.assertEqual(self.card["tessryx_v1_covered_groups"], [])

    def test_flat_methods_preserved(self):
        self.assertTrue(self.card["v1_flat_methods_preserved_in_v2"])

    def test_graphiti_presence_is_a_bool_and_reason_matches(self):
        g = self.card["graphiti"]
        self.assertIsInstance(g["installed"], bool)
        if not g["installed"]:
            self.assertTrue(g["reason"])
            self.assertEqual(g["source"], "work-order brief (package not installed)")


class CliTest(unittest.TestCase):
    def test_text_mentions_both_sides(self):
        text = format_report(compare_live())
        self.assertIn("Graphiti", text)
        self.assertIn("live TESSRYX", text)

    def test_json_flag_is_parseable(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--json"])
        self.assertEqual(rc, 0)
        card = json.loads(buf.getvalue())
        self.assertEqual(card["tessryx_v2_coverage"], "3/3")
        self.assertIn("graphiti", card)


if __name__ == "__main__":
    unittest.main()
