"""TESSRYX facade shape demo: flat v1 vs unified-search + namespaces v2.

The implementation lives in the importable ``tessryx.facade`` module so the
flag, the aliases and the byte-for-byte gate all test the package surface
rather than a copy. This file re-exports that surface and keeps the runnable
demo from the original prototype (wo-20261218-c89cb95a).

Enable v2 with ``Facade(v2=True)`` or the ``TESSRYX_FACADE_V2`` environment
flag (``facade_from_env``). Default is v1 so today's callers are unchanged.

Run: python3 docs/prototypes/tessryx_facade.py
Stdlib only, no visuals.
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tessryx.facade import (  # noqa: E402,F401
    FLAT_EDGE_NAMES,
    FLAT_NODE_NAMES,
    TRUTHY,
    V2_GROUPS,
    EdgeNamespace,
    Facade,
    NodeNamespace,
    facade_from_env,
)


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
