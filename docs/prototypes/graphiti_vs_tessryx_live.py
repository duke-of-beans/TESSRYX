"""Run the Graphiti-vs-TESSRYX comparison against a real, importable surface.

Follow-up to wo-20261218-7db35089 / wo-20261218-98e97e8d. The earlier scorecard
(``graphiti_vs_tessryx.py``) compared two *documented* fact tables because
neither package was installed. This runner executes the same comparison against
whatever is real here:

* TESSRYX -- the importable ``tessryx`` facade in this worktree, both the flat
  v1 shape and the ``TESSRYX_FACADE_V2`` shape (search + nodes + edges). It
  introspects the live objects instead of trusting the note.
* Graphiti -- the installed package if ``graphiti`` / ``graphiti_core`` is
  importable; otherwise it falls back to the brief's documented 3 groups and
  says so. It never invents a surface.

Usage:
    python3 docs/prototypes/graphiti_vs_tessryx_live.py
    python3 docs/prototypes/graphiti_vs_tessryx_live.py --json
"""

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

GRAPHITI_DOC_VERSION = "1.0.1"
GRAPHITI_DOC_GROUPS = ("search", "nodes", "edges")
TESSRYX_DOC_VERSION = "1.0.0"


def _probe_graphiti():
    """Reuse the surface probe; report absence instead of guessing."""
    try:
        from graphiti_surface_probe import probe
    except Exception:  # pragma: no cover - only if the sibling module is absent
        return {
            "installed": False,
            "version": GRAPHITI_DOC_VERSION,
            "groups": list(GRAPHITI_DOC_GROUPS),
            "source": "work-order brief (probe module unavailable)",
            "reason": "graphiti_surface_probe could not be imported",
        }
    report = probe()
    if report.get("installed"):
        return {
            "installed": True,
            "version": report.get("version"),
            "groups": list(report.get("public_groups_seen") or []),
            "source": "installed %s" % report.get("import_name"),
            "reason": None,
            "search_entry_points": report.get("search_entry_points"),
        }
    return {
        "installed": False,
        "version": GRAPHITI_DOC_VERSION,
        "groups": list(GRAPHITI_DOC_GROUPS),
        "source": "work-order brief (package not installed)",
        "reason": report.get("reason"),
    }


def introspect_tessryx():
    """Read the real facade shapes and flat method set from the package."""
    import tessryx
    from tessryx.facade import FLAT_EDGE_NAMES, FLAT_NODE_NAMES

    v1 = tessryx.Facade(v2=False)
    v2 = tessryx.Facade(v2=True)

    flat_methods = [
        name
        for name in FLAT_NODE_NAMES + FLAT_EDGE_NAMES
        if callable(getattr(v1, name, None))
    ]
    v2_flat_methods = [
        name
        for name in FLAT_NODE_NAMES + FLAT_EDGE_NAMES
        if callable(getattr(v2, name, None))
    ]

    return {
        "version": getattr(tessryx, "__version__", None) or TESSRYX_DOC_VERSION,
        "module_file": getattr(tessryx, "__file__", None),
        "public_names": sorted(getattr(tessryx, "__all__", []) or []),
        "v1_groups": list(v1.surface()),
        "v2_groups": list(v2.surface()),
        "flat_methods": flat_methods,
        "flat_method_count": len(flat_methods),
        "v2_flat_method_count": len(v2_flat_methods),
        "v2_has_search": callable(getattr(v2, "search", None)),
        "v2_has_nodes": hasattr(v2, "nodes"),
        "v2_has_edges": hasattr(v2, "edges"),
    }


def compare_live():
    """Compare the live TESSRYX surface to the Graphiti surface we can see."""
    tess = introspect_tessryx()
    graphiti = _probe_graphiti()

    target = set(graphiti["groups"])
    v1_groups = set(tess["v1_groups"])
    v2_groups = set(tess["v2_groups"])

    v1_covered = sorted(target & v1_groups)
    v2_covered = sorted(target & v2_groups)

    return {
        "graphiti": graphiti,
        "tessryx": tess,
        "graphiti_groups": sorted(target),
        "tessryx_v1_coverage": "%d/%d" % (len(v1_covered), len(target)),
        "tessryx_v2_coverage": "%d/%d" % (len(v2_covered), len(target)),
        "tessryx_v1_covered_groups": v1_covered,
        "tessryx_v2_covered_groups": v2_covered,
        "v2_shape_matches_graphiti": v2_groups == target,
        "v1_flat_methods_preserved_in_v2": (
            tess["flat_method_count"] == tess["v2_flat_method_count"] == 8
        ),
    }


def format_report(card):
    g, t = card["graphiti"], card["tessryx"]
    lines = [
        "Graphiti %s (%s) vs live TESSRYX %s" % (g["version"], g["source"], t["version"]),
        "",
        "Graphiti groups (%d): %s" % (len(g["groups"]), ", ".join(g["groups"])),
        "TESSRYX v1 groups (%d): %s"
        % (len(t["v1_groups"]), ", ".join(t["v1_groups"])),
        "TESSRYX v2 groups (%d): %s"
        % (len(t["v2_groups"]), ", ".join(t["v2_groups"])),
        "",
        "TESSRYX v1 covers Graphiti groups: %s (%s)"
        % (card["tessryx_v1_coverage"], ", ".join(card["tessryx_v1_covered_groups"]) or "(none)"),
        "TESSRYX v2 covers Graphiti groups: %s (%s)"
        % (card["tessryx_v2_coverage"], ", ".join(card["tessryx_v2_covered_groups"]) or "(none)"),
        "v2 shape matches Graphiti's 3 groups: %s"
        % card["v2_shape_matches_graphiti"],
        "flat v1 methods preserved in v2: %d (v1 %d)"
        % (t["v2_flat_method_count"], t["flat_method_count"]),
    ]
    if not g["installed"]:
        lines.append("")
        lines.append("Graphiti not installed: %s" % g["reason"])
        lines.append("Its side is the work-order brief, not the live package.")
    return "\n".join(lines)


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args(argv)

    card = compare_live()
    if args.json:
        print(json.dumps(card, indent=2, sort_keys=True, default=str))
    else:
        print(format_report(card))
    return 0


if __name__ == "__main__":
    sys.exit(main())
