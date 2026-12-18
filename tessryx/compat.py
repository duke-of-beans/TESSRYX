"""Byte-for-byte facade compatibility check.

Runs one fixed operation script through a fresh v1 facade and through a facade
whose shape is selected by the flag, then compares the canonical JSON bytes of
every v1 method's return value. The same check is run twice: with the flag off
(v1 vs v1 control) and with the flag on (v1 vs v2 aliases). A shape swap is
compatible only when every compared call matches byte for byte.

Run: python3 -m tessryx.compat
"""

import argparse
import json

from .facade import FLAT_EDGE_NAMES, FLAT_NODE_NAMES, Facade

SCRIPT = (
    ("put_node", ("alice",), {"role": "engineer", "team": "graph"}),
    ("put_node", ("bob",), {"role": "analyst", "team": "search"}),
    ("put_node", ("carol",), {"role": "engineer", "team": "search"}),
    ("put_edge", ("alice-uses-carol", "alice", "carol"), {"relation": "uses"}),
    ("put_edge", ("bob-reviews-carol", "bob", "carol"), {"relation": "reviews"}),
    ("get_node", ("alice",), {}),
    ("get_edge", ("alice-uses-carol",), {}),
    ("all_nodes", (), {}),
    ("all_edges", (), {}),
    ("remove_node", ("bob",), {}),
    ("remove_edge", ("bob-reviews-carol",), {}),
    ("get_node", ("bob",), {}),
    ("get_edge", ("bob-reviews-carol",), {}),
    ("all_nodes", (), {}),
    ("all_edges", (), {}),
    ("put_node", ("alice",), {"role": "lead", "team": "graph"}),
    ("get_node", ("alice",), {}),
    ("all_nodes", (), {}),
)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def trace(facade, script=SCRIPT):
    """Apply ``script`` to ``facade`` and return canonical return bytes per call."""
    calls = []
    for name, args, kwargs in script:
        payload = _canonical(getattr(facade, name)(*args, **kwargs))
        calls.append({"method": name, "args": list(args), "bytes": payload})
    return calls


def compare_traces(left, right):
    """Compare two canonical traces and report every byte-level disagreement."""
    mismatches = []
    bytes_compared = 0
    for offset, (a, b) in enumerate(zip(left, right)):
        bytes_compared += len(a["bytes"])
        if a["bytes"] != b["bytes"]:
            mismatches.append(
                {
                    "call": offset,
                    "method": a["method"],
                    "args": a["args"],
                    "v1": a["bytes"].decode("utf-8"),
                    "other": b["bytes"].decode("utf-8"),
                }
            )
    if len(left) != len(right):
        mismatches.append(
            {
                "call": min(len(left), len(right)),
                "method": None,
                "args": [],
                "v1": "%d calls" % len(left),
                "other": "%d calls" % len(right),
            }
        )
    return {
        "calls": len(left),
        "methods": len(set(a["method"] for a in left)),
        "bytes_compared": bytes_compared,
        "mismatches": mismatches,
    }


def compare_shapes(v2=False, script=SCRIPT):
    """Compare a v1 facade against a facade of the requested shape."""
    left = trace(Facade(v2=False), script)
    right = trace(Facade(v2=v2), script)
    report = compare_traces(left, right)
    report["shape"] = "v2" if v2 else "v1"
    return report


def byte_for_byte_check(script=SCRIPT):
    """Run the compatibility check on both facade shapes."""
    off = compare_shapes(v2=False, script=script)
    on = compare_shapes(v2=True, script=script)
    v1 = Facade()
    v2 = Facade(v2=True)
    return {
        "script_calls": len(script),
        "script_methods": len(set(name for name, _, _ in script)),
        "flat_names": list(FLAT_NODE_NAMES + FLAT_EDGE_NAMES),
        "off": off,
        "on": on,
        "surface": {"v1": list(v1.surface()), "v2": list(v2.surface())},
        "v2_only": [
            name for name in ("search", "nodes", "edges") if hasattr(v2, name) and not hasattr(v1, name)
        ],
        "compatible": not off["mismatches"] and not on["mismatches"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args(argv)
    report = byte_for_byte_check()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("facade byte-for-byte check")
        print("  script: %d calls over %d v1 methods" % (report["script_calls"], report["script_methods"]))
        for key in ("off", "on"):
            part = report[key]
            print(
                "  %-3s vs %-3s: %d calls, %d bytes compared, %d mismatches"
                % ("v1", part["shape"], part["calls"], part["bytes_compared"], len(part["mismatches"]))
            )
        print("  v1 surface: %s" % ", ".join(report["surface"]["v1"]))
        print("  v2 surface: %s" % ", ".join(report["surface"]["v2"]))
        print("  v2 only: %s" % ", ".join(report["v2_only"]))
        print("  compatible: %s" % report["compatible"])
    return 0 if report["compatible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
