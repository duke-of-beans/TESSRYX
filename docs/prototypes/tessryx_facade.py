"""TESSRYX facade shape prototype: flat v1 vs unified-search + namespaces v2.

Prototype for wo-20261218-c89cb95a. It is a surface-only change: both shapes
read and write the same in-memory node/edge store, so the four surface steals
(one unified search, a node namespace, an edge namespace, a written-down public
group set) can be compared without touching storage.

The repo does not enumerate the real v1 facade methods, so the flat names below
are representative: put/get/remove/all for nodes and edges. They stay available
in v2 as aliases, which is what a v1-compatible flag has to prove.

Enable v2 with ``Facade(v2=True)`` or the ``TESSRYX_FACADE_V2`` environment
flag (``facade_from_env``). Default is v1 so today's callers are unchanged.

Run: python3 docs/prototypes/tessryx_facade.py
Stdlib only, no visuals.
"""

import os

TRUTHY = ("1", "true", "yes", "on")

FLAT_NODE_NAMES = ("put_node", "get_node", "remove_node", "all_nodes")
FLAT_EDGE_NAMES = ("put_edge", "get_edge", "remove_edge", "all_edges")
V2_GROUPS = ("search", "nodes", "edges")


def _haystack(record_id, fields):
    parts = [str(record_id)]
    for key, value in fields.items():
        parts.append(str(key))
        parts.append(str(value))
    return " ".join(parts).lower()


def _score(query, haystack):
    tokens = [t for t in query.lower().split() if t]
    if not tokens:
        return 0
    return sum(1 for t in tokens if t in haystack)


def _rank(query, kind, records):
    found = []
    for record_id, record in records.items():
        score = _score(query, _haystack(record_id, record))
        if score:
            found.append((score, kind, str(record_id), record))
    return found


class _Lookup:
    """Shared ``search``/``all`` helpers for a node or edge collection."""

    def __init__(self, facade):
        self._facade = facade

    def _records(self):
        raise NotImplementedError

    def all(self):
        return self._records()

    def search(self, query, limit=10):
        return self._facade._search(query, kinds=(self._kind,), limit=limit)


class NodeNamespace(_Lookup):
    _kind = "node"

    def _records(self):
        return self._facade._nodes

    def put(self, node_id, **attrs):
        return self._facade.put_node(node_id, **attrs)

    def get(self, node_id):
        return self._facade.get_node(node_id)

    def remove(self, node_id):
        return self._facade.remove_node(node_id)

    def all(self):
        return self._facade.all_nodes()


class EdgeNamespace(_Lookup):
    _kind = "edge"

    def _records(self):
        return self._facade._edges

    def put(self, edge_id, source, target, **attrs):
        return self._facade.put_edge(edge_id, source, target, **attrs)

    def get(self, edge_id):
        return self._facade.get_edge(edge_id)

    def remove(self, edge_id):
        return self._facade.remove_edge(edge_id)

    def all(self):
        return self._facade.all_edges()


class Facade:
    """One store, two public shapes.

    v1: flat ``put_node`` / ``get_node`` / ... methods only.
    v2: ``search()`` plus ``nodes`` and ``edges`` namespaces; the flat names
    stay as aliases over the same methods.
    """

    def __init__(self, nodes=None, edges=None, v2=False):
        self._nodes = dict(nodes or {})
        self._edges = dict(edges or {})
        self.v2 = bool(v2)
        if self.v2:
            self.nodes = NodeNamespace(self)
            self.edges = EdgeNamespace(self)
            self.search = self._search

    def put_node(self, node_id, **attrs):
        self._nodes[node_id] = dict(attrs)
        return self._nodes[node_id]

    def get_node(self, node_id):
        return self._nodes.get(node_id)

    def remove_node(self, node_id):
        return self._nodes.pop(node_id, None)

    def all_nodes(self):
        return self._nodes

    def put_edge(self, edge_id, source, target, **attrs):
        record = dict(attrs)
        record["source"] = source
        record["target"] = target
        self._edges[edge_id] = record
        return record

    def get_edge(self, edge_id):
        return self._edges.get(edge_id)

    def remove_edge(self, edge_id):
        return self._edges.pop(edge_id, None)

    def all_edges(self):
        return self._edges

    def _search(self, query, kinds=("node", "edge"), limit=10):
        found = []
        if "node" in kinds:
            found.extend(_rank(query, "node", self._nodes))
        if "edge" in kinds:
            found.extend(_rank(query, "edge", self._edges))
        found.sort(key=lambda item: (-item[0], item[1], item[2]))
        results = []
        for score, kind, record_id, record in found[:limit]:
            results.append(
                {"kind": kind, "id": record_id, "score": score, "data": record}
            )
        return results

    def surface(self):
        """The public group set this shape advertises."""
        return V2_GROUPS if self.v2 else ("tessryx",)


def facade_from_env(environ=None, **kwargs):
    """Build a facade whose shape follows ``TESSRYX_FACADE_V2``."""
    env = os.environ if environ is None else environ
    v2 = str(env.get("TESSRYX_FACADE_V2", "")).strip().lower() in TRUTHY
    return Facade(v2=v2, **kwargs)


def demo():
    flat = Facade()
    flat.put_node("alice", role="engineer", team="graph")
    flat.put_node("bob", role="analyst", team="search")
    flat.put_node("carol", role="engineer", team="search")
    flat.put_edge("alice-uses-schema", "alice", "carol", relation="uses")
    flat.put_edge("bob-reviews-schema", "bob", "carol", relation="reviews")
    flat.put_edge("carol-owns-index", "carol", "index", relation="owns")

    v2 = Facade(nodes=flat.all_nodes(), edges=flat.all_edges(), v2=True)
    result = v2.search("search")
    print("v1 surface:", ", ".join(flat.surface()))
    print("v2 surface:", ", ".join(v2.surface()))
    print("alias parity: put_node ->", v2.get_node("alice") == flat.get_node("alice"))
    print("unified search 'search':", len(result), "hit(s)")
    for hit in result:
        print("  [%s] %s score=%d" % (hit["kind"], hit["id"], hit["score"]))
    print("nodes namespace:", len(v2.nodes.all()), "nodes")
    print("edges namespace:", len(v2.edges.all()), "edges")
    assert set(flat.all_nodes()) <= set(v2.nodes.all())


if __name__ == "__main__":
    demo()
