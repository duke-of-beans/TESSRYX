"""Graphiti 1.0 vs TESSRYX v1.0.0 public-API scorecard.

Small, stdlib-only research artifact for wo-20261218-7db35089.

It does not import either package: neither Graphiti 1.0.1 nor TESSRYX v1.0.0
is installed in this worktree (it is docs only and the run has no network).
What it does is put the *documented* public surface of each side into data,
then compute the comparison mechanically so the note's counts and the Zone 2
pin verdict are reproducible instead of hand-waved.

Sources:
  GRAPHITI -- the work-order brief (one search method, node and edge
              operations in their own namespaces, a semver policy) plus the
              well-known temporal-edge model (valid_at / invalid_at).
  TESSRYX  -- docs/zone-tiers/README.md and docs/next-steps/*.md in this
              repo: a public `tessryx` facade, bitemporal storage only
              through the public API, provenance + blast radius, Zone 2
              exact pins and the Zone 3 SHA-pinned fork with the YUMA gate.
"""

GRAPHITI = {
    "name": "Graphiti",
    "version": "1.0.1",
    "source": "work-order brief wo-20261218-7db35089; package not inspected here",
    # The surface the brief says 1.0 stabilised: one search entry point, and
    # node / edge operations in their own namespaces.
    "public_groups": ["search", "nodes", "edges"],
    "search_entry_points": 1,
    "capabilities": {
        "temporal_graph": "facts carry valid_at/invalid_at plus ingest time",
        "single_search": "one search entry point across the whole graph",
        "node_namespace": "node operations live in their own namespace",
        "edge_namespace": "edge operations live in their own namespace",
        "semver_policy": "SemVer with the major number as the breaking boundary",
    },
    "versioning": {
        "scheme": "semver",
        "breaking_boundary": "major",
        "public_api_documented": True,
    },
}

TESSRYX = {
    "name": "TESSRYX",
    "version": "1.0.0",
    "source": "docs/zone-tiers/README.md + docs/next-steps/*.md in this repo",
    # The repo documents a single flat facade; it does not enumerate facade
    # methods or sub-namespaces, so the count is 1 documented public group.
    "public_groups": ["tessryx"],
    "search_entry_points": None,  # not enumerated in this worktree
    "capabilities": {
        "temporal_graph": "bitemporal store: valid time + transaction time, as-of queries",
        "public_facade": "flat `tessryx` facade; storage only through the public API",
        "provenance": "provenance chain traceable back to source",
        "blast_radius": "dependency graph answers what downstream is affected",
        "zone_pinning": "Zone 2 exact ==1.0.0 production pin, dev float <1.1",
        "sha_fork_gate": "Zone 3 SHA-pinned private fork gated by YUMA",
    },
    "versioning": {
        "scheme": "exact-pin + bounded-float",
        "zone2_production": "exact",
        "zone2_dev_float": ">=1.0.0,<1.1",
        "zone3": "sha_pin_fork_yuma",
        "facade_compat": "byte-for-byte",
    },
}


def _cap_names(surface):
    return set(surface["capabilities"])


def compare(graphiti=GRAPHITI, tessryx=TESSRYX):
    """Return the reproducible scorecard for the two documented surfaces."""
    g_caps = _cap_names(graphiti)
    t_caps = _cap_names(tessryx)
    shared = g_caps & t_caps
    # Graphiti capability tags absent from TESSRYX's documented surface.
    steals = sorted(g_caps - t_caps)
    # TESSRYX capability tags absent from Graphiti's documented surface.
    ahead = sorted(t_caps - g_caps)
    return {
        "graphiti": {
            "name": graphiti["name"],
            "version": graphiti["version"],
            "public_groups": list(graphiti["public_groups"]),
            "public_group_count": len(graphiti["public_groups"]),
            "search_entry_points": graphiti["search_entry_points"],
        },
        "tessryx": {
            "name": tessryx["name"],
            "version": tessryx["version"],
            "public_groups": list(tessryx["public_groups"]),
            "public_group_count": len(tessryx["public_groups"]),
            "search_entry_points": tessryx["search_entry_points"],
        },
        "shared": sorted(shared),
        "steals": steals,
        "ahead": ahead,
        "n_steals": len(steals),
        "n_ahead": len(ahead),
        "zone2_pin": zone2_pin_verdict(tessryx["versioning"], graphiti["versioning"]),
    }


def zone2_pin_verdict(tessryx_versioning, graphiti_versioning):
    """Does Graphiti's versioning policy suit TESSRYX's Zone 2 pinning?

    Zone 2 wants an exact production pin plus a bounded dev/CI float. SemVer
    with a major-only breaking boundary is exactly that guarantee: inside one
    major, the public API does not break, so an exact production pin is safe
    and a dev float bounded by the next major is safe too.
    """
    if graphiti_versioning.get("scheme") != "semver":
        return {
            "suits": False,
            "reason": "Graphiti does not document a semver breaking boundary here.",
        }
    if graphiti_versioning.get("breaking_boundary") != "major":
        return {
            "suits": False,
            "reason": "A non-major breaking boundary would make exact pinning fragile.",
        }
    if tessryx_versioning.get("zone2_production") != "exact":
        return {
            "suits": False,
            "reason": "Zone 2 policy is no longer an exact production pin.",
        }
    return {
        "suits": True,
        "production_pin": "tessryx==%s" % TESSRYX["version"],
        "dev_float": tessryx_versioning.get("zone2_dev_float"),
        "reason": (
            "major = breaking means no breaking change inside 1.x, so an exact "
            "production pin is safe and a dev float bounded by the next major is "
            "safe; TESSRYX's <1.1 float is stricter than semver requires."
        ),
        "caveat": (
            "SemVer is a public-API promise, not a storage/schema or behaviour "
            "promise; keep the byte-for-byte facade check and the migration/round-"
            "trip gates for the bitemporal store."
        ),
    }


def format_scorecard(card):
    """Plain-text rendering for the CLI."""
    g, t = card["graphiti"], card["tessryx"]
    lines = [
        "Graphiti %s vs TESSRYX %s" % (g["version"], t["version"]),
        "",
        "Graphiti public groups: %d (%s)"
        % (g["public_group_count"], ", ".join(g["public_groups"])),
        "TESSRYX documented public groups: %d (%s)"
        % (t["public_group_count"], ", ".join(t["public_groups"])),
        "Shared capabilities: %s" % (", ".join(card["shared"]) or "(none)"),
        "",
        "Steals from Graphiti (%d):" % card["n_steals"],
    ]
    lines.extend("  - %s" % s for s in card["steals"])
    lines.append("")
    lines.append("Where TESSRYX is ahead (%d):" % card["n_ahead"])
    lines.extend("  - %s" % s for s in card["ahead"])
    pin = card["zone2_pin"]
    lines.append("")
    lines.append("Zone 2 pin verdict: %s" % ("suits" if pin.get("suits") else "does not suit"))
    if pin.get("suits"):
        lines.append("  production: %s" % pin["production_pin"])
        lines.append("  dev/CI float: %s" % pin["dev_float"])
        lines.append("  reason: %s" % pin["reason"])
        lines.append("  caveat: %s" % pin["caveat"])
    else:
        lines.append("  reason: %s" % pin.get("reason"))
    return "\n".join(lines)


def main(argv=None):
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--compare",
        action="store_true",
        help="print the comparison scorecard (default if no flag is given)",
    )
    parser.add_argument("--json", action="store_true", help="emit the scorecard as JSON")
    args = parser.parse_args(argv)

    card = compare()
    if args.json:
        print(json.dumps(card, indent=2, sort_keys=True))
    else:
        print(format_scorecard(card))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
