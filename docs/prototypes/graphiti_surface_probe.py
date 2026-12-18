"""Probe the *installed* Graphiti package and check the two pitch claims.

Follow-up to wo-20261218-7db35089 / wo-20261218-98e97e8d. The earlier
scorecard took Graphiti's surface from the work-order brief because the package
was not installed. This probe is the check that fixes that: when
``graphiti`` (or the more likely ``graphiti_core``) is importable it reports the
real version, the real top-level public namespace, and whether the 3-group
surface (search + nodes + edges) and a semver major actually hold.

It is stdlib-only and never reaches the network. If the package is absent it
returns ``installed: false`` with the reason instead of guessing.

Usage:
    python3 docs/prototypes/graphiti_surface_probe.py
    python3 docs/prototypes/graphiti_surface_probe.py --json
"""

import importlib
import importlib.metadata as metadata
import importlib.util
import json
import pkgutil
import re

# The brief says ``graphiti==1.0.1``. On PyPI the Zep Graphiti project ships as
# ``graphiti-core`` and imports as ``graphiti_core``, so probe both rather than
# accepting an import failure against one guessed name as proof of absence.
IMPORT_CANDIDATES = ("graphiti", "graphiti_core")
DIST_CANDIDATES = ("graphiti", "graphiti-core")

# The three public groups the brief claims 1.0 stabilised.
EXPECTED_GROUPS = ("search", "nodes", "edges")
# Names that would satisfy each expected group at the top level.
GROUP_ALIASES = {
    "search": ("search",),
    "nodes": ("nodes", "node"),
    "edges": ("edges", "edge"),
}

SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


def parse_semver(version):
    """Return (major, minor, patch) for a semver string, else None."""
    if not isinstance(version, str):
        return None
    match = SEMVER_RE.match(version.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def identify_groups(public_names, submodule_names=()):
    """Map the expected group names to the names actually present.

    ``public_names`` are top-level attributes and ``submodule_names`` are the
    package's immediate submodules. Returns ``{group: seen_name_or_None}``.
    """
    present = set(public_names) | set(submodule_names)
    found = {}
    for group in EXPECTED_GROUPS:
        hit = next((name for name in GROUP_ALIASES[group] if name in present), None)
        found[group] = hit
    return found


def count_search_entry_points(public_names, submodule_names=()):
    """Number of search-ish callables/namespaces exposed at the top level."""
    names = set(public_names) | set(submodule_names)
    return sum(1 for name in names if name == "search" or name.startswith("search_"))


def surface_from_names(public_names, submodule_names=(), version=None):
    """Pure check of the two claims against a set of observed names."""
    groups = identify_groups(public_names, submodule_names)
    seen_groups = [group for group, hit in groups.items() if hit]
    semver = parse_semver(version)
    return {
        "version": version,
        "semver": None if semver is None else ".".join(str(p) for p in semver),
        "semver_major": None if semver is None else semver[0],
        "public_groups_seen": seen_groups,
        "public_group_count": len(seen_groups),
        "public_group_map": groups,
        "search_entry_points": count_search_entry_points(public_names, submodule_names),
        "claims": {
            # Literal pitch claim: exactly the three named groups exist.
            "three_group_surface": set(seen_groups) == set(EXPECTED_GROUPS),
            # A version >= 1.0 is what a major-only breaking boundary starts at.
            # None means the version is unknown; False means we saw a version
            # string and it is not semver.
            "semver_major_at_least_1": (
                None if version is None else (semver is not None and semver[0] >= 1)
            ),
        },
    }


def _load_first_importable():
    for name in IMPORT_CANDIDATES:
        if importlib.util.find_spec(name) is None:
            continue
        module = importlib.import_module(name)
        return name, module
    return None, None


def _distribution_for(import_name):
    dists = []
    for dist_name in DIST_CANDIDATES:
        try:
            dist = metadata.distribution(dist_name)
        except metadata.PackageNotFoundError:
            continue
        dists.append(
            {
                "distribution": dist.metadata["Name"],
                "version": dist.version,
                "requires_dist": list(dist.requires or []),
            }
        )
    return dists


def probe():
    """Inspect the installed package; never guesses when it is absent."""
    import_name, module = _load_first_importable()
    if module is None:
        search = {name: importlib.util.find_spec(name) for name in IMPORT_CANDIDATES}
        return {
            "installed": False,
            "import_candidates": list(IMPORT_CANDIDATES),
            "distribution_candidates": list(DIST_CANDIDATES),
            "spec_found": {name: spec is not None for name, spec in search.items()},
            "reason": (
                "none of %s is importable in this environment"
                % ", ".join(IMPORT_CANDIDATES)
            ),
            "claims": {"three_group_surface": None, "semver_major_at_least_1": None},
        }

    public_names = sorted(name for name in dir(module) if not name.startswith("_"))
    package_path = getattr(module, "__path__", None)
    submodule_names = sorted(
        info.name for info in pkgutil.iter_modules(package_path)
    ) if package_path else []

    version = getattr(module, "__version__", None)
    dists = _distribution_for(import_name)
    if version is None and dists:
        version = dists[0]["version"]

    report = surface_from_names(public_names, submodule_names, version)
    report.update(
        {
            "installed": True,
            "import_name": import_name,
            "module_file": getattr(module, "__file__", None),
            "distributions": dists,
            "public_names": public_names,
            "submodule_names": submodule_names,
            "reason": None,
        }
    )
    return report


def _trusted_version(report):
    if report.get("version"):
        return report["version"]
    for dist in report.get("distributions") or []:
        if dist.get("version"):
            return dist["version"]
    return None


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the probe as JSON")
    args = parser.parse_args(argv)

    report = probe()
    if not args.json:
        if not report["installed"]:
            print("Graphiti is NOT installed: %s" % report["reason"])
            print("Cannot confirm the 3-group surface or the semver claim here.")
        else:
            print("Graphiti import: %s (%s)" % (report["import_name"], report["version"]))
            print("public groups: %d (%s)" % (
                report["public_group_count"],
                ", ".join(report["public_groups_seen"]) or "(none)",
            ))
            print("search entry points: %d" % report["search_entry_points"])
            print("3-group surface: %s" % report["claims"]["three_group_surface"])
            print("semver major >= 1: %s" % report["claims"]["semver_major_at_least_1"])
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["installed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
