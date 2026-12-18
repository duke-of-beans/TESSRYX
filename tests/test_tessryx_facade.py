"""Tests for the TESSRYX facade-shape prototype."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from tessryx_facade import (  # noqa: E402
    FLAT_EDGE_NAMES,
    FLAT_NODE_NAMES,
    V2_GROUPS,
    Facade,
    facade_from_env,
)


def build(v2=False):
    facade = Facade(v2=v2)
    facade.put_node("alice", role="engineer", team="graph")
    facade.put_node("bob", role="analyst", team="search")
    facade.put_node("carol", role="engineer", team="search")
    facade.put_edge("alice-uses-carol", "alice", "carol", relation="uses")
    facade.put_edge("bob-reviews-carol", "bob", "carol", relation="reviews")
    return facade


class FlatShapeTest(unittest.TestCase):
    def test_v1_is_flat_only(self):
        facade = build()
        self.assertEqual(facade.surface(), ("tessryx",))
        self.assertFalse(facade.v2)
        for name in FLAT_NODE_NAMES + FLAT_EDGE_NAMES:
            self.assertTrue(callable(getattr(facade, name)))
        self.assertFalse(hasattr(facade, "nodes"))
        self.assertFalse(hasattr(facade, "edges"))
        self.assertFalse(hasattr(facade, "search"))

    def test_flat_crud(self):
        facade = build()
        self.assertEqual(facade.get_node("alice")["team"], "graph")
        self.assertEqual(facade.get_edge("alice-uses-carol")["target"], "carol")
        self.assertEqual(facade.remove_node("alice")["team"], "graph")
        self.assertEqual(facade.remove_edge("alice-uses-carol")["target"], "carol")
        self.assertIsNone(facade.remove_node("alice"))
        self.assertIsNone(facade.remove_edge("alice-uses-carol"))
        self.assertNotIn("alice", facade.all_nodes())
        self.assertNotIn("alice-uses-carol", facade.all_edges())


class NamespacedShapeTest(unittest.TestCase):
    def test_v2_advertises_three_groups(self):
        facade = build(v2=True)
        self.assertEqual(facade.surface(), V2_GROUPS)
        for name in V2_GROUPS:
            self.assertTrue(hasattr(facade, name))
        self.assertTrue(callable(facade.search))

    def test_old_names_survive_as_aliases(self):
        facade = build(v2=True)
        for name in FLAT_NODE_NAMES + FLAT_EDGE_NAMES:
            self.assertTrue(callable(getattr(facade, name)))

    def test_alias_and_namespace_share_one_store(self):
        facade = build(v2=True)
        facade.nodes.put("dave", role="writer")
        self.assertEqual(facade.get_node("dave")["role"], "writer")
        facade.put_node("erin", role="reviewer")
        self.assertEqual(facade.nodes.get("erin")["role"], "reviewer")
        facade.edges.put("carol-owns-index", "carol", "index", relation="owns")
        self.assertEqual(facade.get_edge("carol-owns-index")["source"], "carol")
        facade.put_edge("dave-reads-index", "dave", "index", relation="reads")
        self.assertEqual(facade.edges.get("dave-reads-index")["target"], "index")
        self.assertEqual(len(facade.nodes.all()), 5)
        self.assertEqual(len(facade.edges.all()), 4)

    def test_namespace_remove_matches_flat_remove(self):
        facade = build(v2=True)
        self.assertEqual(facade.nodes.remove("alice")["team"], "graph")
        self.assertNotIn("alice", facade.all_nodes())
        facade.edges.remove("bob-reviews-carol")
        self.assertNotIn("bob-reviews-carol", facade.all_edges())


class UnifiedSearchTest(unittest.TestCase):
    def test_search_spans_nodes_and_edges(self):
        facade = build(v2=True)
        results = facade.search("search")
        self.assertEqual(
            [(r["kind"], r["id"]) for r in results],
            [("node", "bob"), ("node", "carol")],
        )

    def test_search_hits_edge_fields(self):
        facade = build(v2=True)
        results = facade.search("reviews")
        self.assertEqual([(r["kind"], r["id"]) for r in results], [("edge", "bob-reviews-carol")])
        self.assertEqual(results[0]["data"]["target"], "carol")

    def test_search_ranks_more_matching_tokens_first(self):
        facade = build(v2=True)
        facade.put_node("graph-search", team="search", role="search")
        results = facade.search("search graph")
        self.assertEqual((results[0]["kind"], results[0]["id"]), ("node", "graph-search"))
        self.assertEqual(results[0]["score"], 2)

    def test_search_limit_and_empty_query(self):
        facade = build(v2=True)
        self.assertEqual(len(facade.search("engineer", limit=1)), 1)
        self.assertEqual(facade.search(""), [])
        self.assertEqual(facade.search("nothing-matches"), [])

    def test_namespace_search_is_scoped(self):
        facade = build(v2=True)
        self.assertEqual([r["kind"] for r in facade.nodes.search("search")], ["node", "node"])
        self.assertEqual([r["kind"] for r in facade.edges.search("carol")], ["edge", "edge"])


class FlagTest(unittest.TestCase):
    def test_default_is_v1(self):
        self.assertFalse(Facade().v2)

    def test_env_flag_values(self):
        self.assertTrue(facade_from_env({"TESSRYX_FACADE_V2": "1"}).v2)
        self.assertTrue(facade_from_env({"TESSRYX_FACADE_V2": " TRUE "}).v2)
        self.assertFalse(facade_from_env({"TESSRYX_FACADE_V2": "0"}).v2)
        self.assertFalse(facade_from_env({}).v2)


if __name__ == "__main__":
    unittest.main()
