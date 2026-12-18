"""Tests for the importable tessryx facade and its byte-for-byte gate."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tessryx import (
    FLAT_EDGE_NAMES,
    FLAT_NODE_NAMES,
    V2_GROUPS,
    Facade,
    facade_from_env,
)
from tessryx.compat import (
    SCRIPT,
    byte_for_byte_check,
    compare_shapes,
    compare_traces,
    trace,
)


def build(v2=False):
    facade = Facade(v2=v2)
    facade.put_node("alice", role="engineer", team="graph")
    facade.put_node("bob", role="analyst", team="search")
    facade.put_node("carol", role="engineer", team="search")
    facade.put_edge("alice-uses-carol", "alice", "carol", relation="uses")
    facade.put_edge("bob-reviews-carol", "bob", "carol", relation="reviews")
    return facade


class FlagTest(unittest.TestCase):
    def test_default_is_v1(self):
        self.assertFalse(Facade().v2)

    def test_env_flag_values(self):
        self.assertTrue(facade_from_env({"TESSRYX_FACADE_V2": "1"}).v2)
        self.assertTrue(facade_from_env({"TESSRYX_FACADE_V2": " TRUE "}).v2)
        self.assertTrue(facade_from_env({"TESSRYX_FACADE_V2": "yes"}).v2)
        self.assertFalse(facade_from_env({"TESSRYX_FACADE_V2": "0"}).v2)
        self.assertFalse(facade_from_env({}).v2)


class ShapeTest(unittest.TestCase):
    def test_v1_is_flat_only(self):
        facade = build()
        self.assertEqual(facade.surface(), ("tessryx",))
        for name in FLAT_NODE_NAMES + FLAT_EDGE_NAMES:
            self.assertTrue(callable(getattr(facade, name)))
        for name in V2_GROUPS:
            self.assertFalse(hasattr(facade, name))

    def test_v2_keeps_v1_aliases(self):
        facade = build(v2=True)
        self.assertEqual(facade.surface(), V2_GROUPS)
        for name in FLAT_NODE_NAMES + FLAT_EDGE_NAMES:
            self.assertTrue(callable(getattr(facade, name)))
        for name in V2_GROUPS:
            self.assertTrue(hasattr(facade, name))

    def test_aliases_and_namespaces_share_the_store(self):
        facade = build(v2=True)
        facade.nodes.put("dave", role="writer")
        self.assertEqual(facade.get_node("dave")["role"], "writer")
        facade.put_node("erin", role="reviewer")
        self.assertEqual(facade.nodes.get("erin")["role"], "reviewer")
        facade.edges.put("carol-owns-index", "carol", "index", relation="owns")
        self.assertEqual(facade.get_edge("carol-owns-index")["source"], "carol")
        self.assertEqual(len(facade.nodes.all()), 5)
        self.assertEqual(len(facade.edges.all()), 3)

    def test_unified_and_scoped_search(self):
        facade = build(v2=True)
        self.assertEqual(
            [(r["kind"], r["id"]) for r in facade.search("search")],
            [("node", "bob"), ("node", "carol")],
        )
        self.assertEqual([r["kind"] for r in facade.nodes.search("search")], ["node", "node"])
        self.assertEqual([r["kind"] for r in facade.edges.search("carol")], ["edge", "edge"])


class ByteForByteTest(unittest.TestCase):
    def test_both_shapes_match_byte_for_byte(self):
        report = byte_for_byte_check()
        self.assertTrue(report["compatible"])
        self.assertEqual(report["script_calls"], len(SCRIPT))
        self.assertEqual(report["script_methods"], 8)
        self.assertEqual(set(report["flat_names"]), set(FLAT_NODE_NAMES + FLAT_EDGE_NAMES))
        self.assertEqual(report["off"]["mismatches"], [])
        self.assertEqual(report["on"]["mismatches"], [])
        self.assertEqual(
            report["off"]["bytes_compared"], report["on"]["bytes_compared"]
        )
        self.assertEqual(report["surface"], {"v1": ["tessryx"], "v2": list(V2_GROUPS)})
        self.assertEqual(set(report["v2_only"]), set(V2_GROUPS))

    def test_control_and_flag_on_compare_the_same_calls(self):
        off = compare_shapes(v2=False)
        on = compare_shapes(v2=True)
        self.assertEqual(off["calls"], on["calls"])
        self.assertEqual(off["methods"], on["methods"])
        self.assertEqual(off["bytes_compared"], on["bytes_compared"])

    def test_mismatch_bytes_are_detected(self):
        left = trace(Facade())
        right = trace(Facade())
        right[0]["bytes"] = b'{"diverged":true}'
        report = compare_traces(left, right)
        self.assertEqual(len(report["mismatches"]), 1)
        self.assertEqual(report["mismatches"][0]["call"], 0)

    def test_different_lengths_are_detected(self):
        left = trace(Facade())
        report = compare_traces(left, left[:-1])
        self.assertEqual(len(report["mismatches"]), 1)
        self.assertIsNone(report["mismatches"][0]["method"])


if __name__ == "__main__":
    unittest.main()
