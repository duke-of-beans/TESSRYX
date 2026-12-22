"""Zone 2 release contract for the pip-installable TESSRYX package.

The Zone 2 policy in ``docs/zone-tiers/README.md`` says a production consumer
depends on the published package with an exact pin and imports only the public
facade. This module makes that policy executable:

* ``release_manifest()`` reports the package name, version, exact Zone 2 pin,
  Python requirement and the full public surface.
* ``release_errors()`` refuses a release whose ``pyproject.toml`` version,
  ``tessryx.version.__version__`` and the Zone 2 baseline disagree, or whose
  resolved surface lacks a frozen v1 name.

CLI: ``python3 -m tessryx.release [--json]`` (exit 1 when the contract fails).
Stdlib only, no network, no build step.
"""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path

from . import facade as facade_module
from .version import __version__

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = PROJECT_ROOT / "pyproject.toml"

#: The Zone 2 baseline the roster and audit validate against.
BASELINE = "1.0.0"

FLAT_V1_NAMES = tuple(facade_module.FLAT_NODE_NAMES + facade_module.FLAT_EDGE_NAMES)
REQUIRED_PUBLIC = frozenset(facade_module.__all__)


def read_project_metadata(path: str | Path = PYPROJECT) -> dict:
    """Return ``[project]`` from ``pyproject.toml``."""
    with Path(path).open("rb") as handle:
        data = tomllib.load(handle)
    return data.get("project", {})


def public_surface() -> list[str]:
    """Names the package exports from its facade, sorted."""
    return sorted(set(facade_module.__all__))


def release_manifest(pyproject: str | Path = PYPROJECT) -> dict:
    """The machine-readable release contract for one build."""
    project = read_project_metadata(pyproject)
    version = project.get("version", "")
    return {
        "name": project.get("name", ""),
        "version": version,
        "module_version": __version__,
        "zone2_pin": "tessryx==" + version,
        "requires_python": project.get("requires-python", ""),
        "baseline": BASELINE,
        "public_surface": public_surface(),
        "flat_v1_names": list(FLAT_V1_NAMES),
    }


def release_errors(
    pyproject: str | Path = PYPROJECT,
    baseline: str = BASELINE,
) -> list[str]:
    """Every reason this checkout is not a valid Zone 2 release; empty if it is."""
    project = read_project_metadata(pyproject)
    errors: list[str] = []

    if project.get("name") != "tessryx":
        errors.append("package name must be tessryx, got %r" % project.get("name"))
    version = str(project.get("version", ""))
    if not version:
        errors.append("pyproject.toml has no [project] version")
    if version != __version__:
        errors.append(
            "pyproject.toml version %r does not match tessryx.version.__version__ %r"
            % (version, __version__)
        )
    if version != baseline:
        errors.append(
            "release version %r does not match the Zone 2 baseline %r"
            % (version, baseline)
        )

    surface = set(facade_module.__all__)
    missing = sorted(REQUIRED_PUBLIC - surface)
    if missing:
        errors.append("public surface lost frozen names: " + ", ".join(missing))
    missing_flat = sorted(
        name for name in FLAT_V1_NAMES if not hasattr(facade_module.Facade, name)
    )
    if missing_flat:
        errors.append("v1 flat methods missing from Facade: " + ", ".join(missing_flat))
    if not project.get("requires-python"):
        errors.append("pyproject.toml must declare requires-python")
    return errors


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the manifest as JSON")
    parser.add_argument("--pyproject", default=str(PYPROJECT))
    args = parser.parse_args(argv)
    errors = release_errors(args.pyproject)
    manifest = release_manifest(args.pyproject)
    if args.json:
        print(json.dumps({"manifest": manifest, "errors": errors}, indent=2, sort_keys=True))
    else:
        print("tessryx Zone 2 release contract")
        print("  name: %s" % manifest["name"])
        print("  version: %s" % manifest["version"])
        print("  zone2 pin: %s" % manifest["zone2_pin"])
        print("  requires-python: %s" % manifest["requires_python"])
        print("  public surface: %s" % ", ".join(manifest["public_surface"]))
        for error in errors:
            print("  ERROR: " + error)
        print("  ok: %s" % (not errors))
    return 0 if not errors else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
