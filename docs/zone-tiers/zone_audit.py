"""Executable form of the TESSRYX Zone 2/3 consumer audit.

`docs/zone-tiers/audit-procedure.md` is a seven-step checklist a human runs
against a consumer checkout. This module runs the mechanical parts of that
checklist and emits a candidate record shaped like
`docs/zone-tiers/roster.template.json`. It also validates a finished roster
and enforces the Zone 2 pinning policy from `docs/zone-tiers/README.md`.

Stdlib only. The scan is deliberately conservative: every finding carries
file:line evidence and anything a static scan cannot decide (regulatory
status, storage mode behind internal imports) is emitted as a review flag
instead of being guessed.

CLI:
    python3 docs/zone-tiers/zone_audit.py <consumer-root> \
        --project name --repo org/name --owner David --commercial
    python3 docs/zone-tiers/zone_audit.py --validate docs/zone-tiers/roster.json
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

COUPLING_LEVELS = ("L0", "L1", "L2", "L3", "L4")
ZONES = ("zone2", "zone3", "none")
BASELINE = "1.0.0"

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".eggs",
    "build",
    "dist",
    "site-packages",
}

# Enumerated from the live facade run (tessryx/facade.py): v2 groups + 8 flat v1 names.
# Tests pin this to the package so it cannot drift.
V2_GROUPS = ("search", "nodes", "edges")
FLAT_V1_NAMES = (
    "put_node", "get_node", "remove_node", "all_nodes",
    "put_edge", "get_edge", "remove_edge", "all_edges",
)
FACADE_PUBLIC = frozenset(
    V2_GROUPS
    + FLAT_V1_NAMES
    + ("Facade", "NodeNamespace", "EdgeNamespace", "facade_from_env",
       "TRUTHY", "FLAT_NODE_NAMES", "FLAT_EDGE_NAMES", "V2_GROUPS")
)

REQUIREMENT_PREFIX = "requirements"
MANIFEST_NAMES = (
    "pyproject.toml",
    "Pipfile",
    "poetry.lock",
    "setup.cfg",
    "setup.py",
    "package.json",
)

_MOCK_PATCH = re.compile(r"""(?:mock\.)?patch(?:\.object)?\(\s*['"]tessryx""")
_IMPORTLIB = re.compile(r"""import_module\(\s*['"](tessryx(?:\.\w+)*)""")
_DUNDER_IMPORT = re.compile(r"""__import__\(\s*['"](tessryx(?:\.\w+)*)""")
_SQL_TABLE = re.compile(
    r"\b(?:select|insert\s+into|update|delete\s+from|from|join)\b[^;\n]{0,120}"
    r"\btessryx_[a-z0-9_]+\b",
    re.IGNORECASE,
)
_DB_URL = re.compile(r"\bTESSRYX_DATABASE_URL\b")
_TESSRYX_REQ = re.compile(r"^tessryx(?:\[[^\]]+\])?\s*(.*)$")
_EXACT = re.compile(r"^==\s*([0-9][\w.+\-]*)$")
_SHA = re.compile(r"^[0-9a-f]{40}$")


@dataclass
class Finding:
    file: str
    line: int
    kind: str
    detail: str


@dataclass
class Pin:
    source: str
    raw: str
    kind: str
    version: str = ""


@dataclass
class ConsumerAudit:
    project: str
    repo: str
    zone: str
    coupling_depth: str
    imported_surface: str
    storage_mode: str
    current_version: str
    migration_needed: str
    blocked_on_migration: bool
    owner: str
    notes: str
    evidence: list[str] = field(default_factory=list)
    review_flags: list[str] = field(default_factory=list)

    def to_record(self) -> dict:
        """The subset that matches roster.template.json."""
        data = asdict(self)
        data.pop("evidence")
        data.pop("review_flags")
        return data


def _iter_files(root: Path, suffix: str | None = None):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if suffix is None or name.endswith(suffix):
                yield Path(dirpath) / name


def _rel(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _module_level(module: str, public_domain_packs: frozenset[str]):
    if module in ("tessryx", "tessryx.facade"):
        return "facade", None
    for pack in public_domain_packs:
        if module == pack or module.startswith(pack + "."):
            return "domain_pack", pack
    return "internal", None


def _scan_python(root: Path, public_domain_packs: frozenset[str]):
    findings: list[Finding] = []
    parse_errors: list[str] = []
    for path in _iter_files(root, ".py"):
        rel = _rel(root, path)
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:  # pragma: no cover - unreadable file
            parse_errors.append(f"{rel}: {exc}")
            continue
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError as exc:
            parse_errors.append(f"{rel}:{exc.lineno}: {exc.msg}")
            continue

        aliases = {"tessryx"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "tessryx" or alias.name.startswith("tessryx."):
                        if alias.asname:
                            aliases.add(alias.asname)
                        level, pack = _module_level(alias.name, public_domain_packs)
                        findings.append(
                            Finding(rel, node.lineno, f"{level}_import", alias.name)
                        )
                        if pack:
                            findings[-1].detail = pack
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module == "tessryx" or module.startswith("tessryx."):
                    level, pack = _module_level(module, public_domain_packs)
                    findings.append(
                        Finding(rel, node.lineno, f"{level}_import", module)
                    )
                    if pack:
                        findings[-1].detail = pack
                    if module == "tessryx.facade":
                        for alias in node.names:
                            if alias.name not in FACADE_PUBLIC:
                                findings.append(
                                    Finding(rel, node.lineno, "internal_import",
                                            f"tessryx.facade.{alias.name}")
                                )
                    for alias in node.names:
                        if alias.asname:
                            aliases.add(alias.asname)

        alias_alt = "|".join(re.escape(a) for a in sorted(aliases))
        setattr_re = re.compile(rf"setattr\(\s*(?:{alias_alt})\b")
        assign_re = re.compile(rf"(?<![\w.])(?:{alias_alt})\.\w+\s*=(?!=)")
        for lineno, line in enumerate(source.splitlines(), start=1):
            if _MOCK_PATCH.search(line):
                findings.append(
                    Finding(rel, lineno, "monkeypatch", "patches a tessryx module")
                )
            elif setattr_re.search(line):
                findings.append(
                    Finding(rel, lineno, "monkeypatch", "setattr on a tessryx module")
                )
            elif assign_re.search(line):
                findings.append(
                    Finding(rel, lineno, "monkeypatch", "assigns a tessryx attribute")
                )
            for regex in (_IMPORTLIB, _DUNDER_IMPORT):
                match = regex.search(line)
                if match:
                    level, pack = _module_level(
                        match.group(1), public_domain_packs
                    )
                    findings.append(
                        Finding(rel, lineno, f"{level}_import", match.group(1))
                    )
                    if pack:
                        findings[-1].detail = pack
            if _SQL_TABLE.search(line) or _DB_URL.search(line):
                findings.append(
                    Finding(rel, lineno, "storage", line.strip()[:160])
                )
    return findings, parse_errors


def classify_spec(spec: str) -> tuple[str, str]:
    """Return (kind, version) for one tessryx requirement spec."""
    spec = spec.strip()
    extras = re.match(r"^(?:\[[^\]]*\])?\s*(.*)$", spec)
    rest = extras.group(1) if extras else spec
    if not rest:
        return "unpinned", ""
    if "@" in rest and ("git+" in rest or re.search(r"@\s*[0-9a-f]{7,40}", rest)):
        return "vcs", rest.split("@", 1)[-1].strip()
    if rest.startswith("file:") or rest.startswith("-e "):
        return "path", rest
    exact = _EXACT.match(rest)
    if exact:
        version = exact.group(1)
        if "*" in version:
            return "range", version
        return "exact", version
    if any(op in rest for op in ("<", ">", "~=", "!=", "^")):
        return "range", rest
    return "unpinned", rest


def _pin_from_requirement(source: str, line: str) -> Pin | None:
    text = line.split("#", 1)[0].strip()
    if not text:
        return None
    match = _TESSRYX_REQ.match(text)
    if not match:
        return None
    kind, version = classify_spec(match.group(1))
    return Pin(source, text, kind, version)


def _walk_toml_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_toml_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_toml_strings(item)


def _pins_from_toml(source: str, data: dict) -> list[Pin]:
    pins = []
    for text in _walk_toml_strings(data):
        pin = _pin_from_requirement(source, text)
        if pin:
            pins.append(pin)
    poetry = data.get("tool", {}).get("poetry", {})
    for table in ("dependencies",):
        for name, value in poetry.get(table, {}).items():
            if name.lower() != "tessryx":
                continue
            if isinstance(value, str):
                kind, version = classify_spec(value)
            elif isinstance(value, dict):
                kind, version = classify_spec(str(value.get("version", "")))
            else:  # pragma: no cover - unexpected poetry shape
                kind, version = "unpinned", ""
            pins.append(Pin(source, f"tessryx = {value!r}", kind, version))
    if "package" in data and isinstance(data["package"], list):
        for package in data["package"]:
            if str(package.get("name", "")).lower() == "tessryx":
                version = str(package.get("version", ""))
                pins.append(Pin(source, f"tessryx {version}", "exact", version))
    return pins


def scan_manifests(root: Path) -> list[Pin]:
    pins: list[Pin] = []
    for path in _iter_files(root):
        rel = _rel(root, path)
        name = path.name
        is_req = name.startswith(REQUIREMENT_PREFIX) and name.endswith(".txt")
        if not is_req and name not in MANIFEST_NAMES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:  # pragma: no cover - unreadable manifest
            continue
        if is_req or name == "setup.cfg":
            for line in text.splitlines():
                pin = _pin_from_requirement(rel, line)
                if pin:
                    pins.append(pin)
            continue
        if name in ("pyproject.toml", "Pipfile", "poetry.lock"):
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                for line in text.splitlines():
                    pin = _pin_from_requirement(rel, line)
                    if pin:
                        pins.append(pin)
                continue
            pins.extend(_pins_from_toml(rel, data))
            continue
        if name == "package.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                for dep, spec in data.get(section, {}).items():
                    if "tessryx" in dep.lower():
                        kind, version = classify_spec(str(spec))
                        pins.append(Pin(rel, f"{dep}@{spec}", kind, version))
            continue
        for line in text.splitlines():
            pin = _pin_from_requirement(rel, line)
            if pin:
                pins.append(pin)
    return pins


def scan_vendored(root: Path) -> list[str]:
    hits = []
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in list(dirnames):
            if name != "tessryx":
                continue
            path = Path(dirpath) / name
            if (path / "__init__.py").exists():
                hits.append(_rel(root, path))
    return sorted(set(hits))


def _import_levels(findings: list[Finding]) -> set[str]:
    levels = set()
    for finding in findings:
        if finding.kind == "facade_import":
            levels.add("facade")
        elif finding.kind == "domain_pack_import":
            levels.add("domain_pack")
        elif finding.kind == "internal_import":
            levels.add("internal")
    return levels


def _coupling(findings: list[Finding], vendored: list[str]) -> str:
    if vendored:
        return "L4"
    levels = _import_levels(findings)
    if "internal" in levels or any(f.kind == "monkeypatch" for f in findings):
        return "L3"
    if "domain_pack" in levels:
        return "L2"
    if "facade" in levels:
        return "L1"
    return "L0"


def _surface(level: str, findings: list[Finding]) -> str:
    if level == "L0":
        return "none"
    if level == "L1":
        return "public facade"
    if level == "L2":
        packs = sorted({f.detail for f in findings if f.kind == "domain_pack_import"})
        return "facade + domain pack " + ", ".join(packs)
    if level == "L3":
        modules = sorted({f.detail for f in findings if f.kind == "internal_import"})
        return "internal modules: " + ", ".join(modules)
    return "vendored"


def _storage(level: str, findings: list[Finding]) -> str:
    if any(f.kind == "storage" for f in findings):
        return "direct schema access"
    if level == "L0":
        return "none"
    if level == "L3":
        return "unknown"
    return "bitemporal API"


def _migration(level: str) -> str:
    return {
        "L0": "none",
        "L1": "add exact tessryx==%s pin, confirm facade-only" % BASELINE,
        "L2": "add exact tessryx==%s pin, confirm domain pack is published" % BASELINE,
        "L3": "replace internal imports with the public facade before pinning a Zone 2 release; file upstream facade gaps",
        "L4": "fold the patch upstream or move it to the Zone 3 fork, then pin",
    }[level]


def place_zone(level: str, regulated: bool | None) -> str:
    if level == "L0":
        return "none"
    if regulated is True:
        return "zone3"
    if regulated is False:
        return "zone2"
    return "unclassified"


def audit_repo(
    root: str | Path,
    project: str,
    repo: str = "",
    owner: str = "",
    regulated: bool | None = None,
    is_engine: bool = False,
    public_domain_packs: tuple[str, ...] = ("tessryx.packs",),
) -> ConsumerAudit:
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(root)
    packs = frozenset(public_domain_packs)
    findings, parse_errors = _scan_python(root, packs)
    pins = scan_manifests(root)
    vendored = scan_vendored(root)
    level = _coupling(findings, vendored)
    zone = "zone1" if is_engine else place_zone(level, regulated)
    blocked = zone == "zone2" and level in ("L3", "L4")

    evidence = [f"{f.file}:{f.line}: {f.kind}: {f.detail}" for f in findings]
    evidence += [f"{p.source}: pinned {p.raw} ({p.kind})" for p in pins]
    evidence += [f"vendored tessryx at {path}" for path in vendored]
    review_flags = []
    if is_engine:
        review_flags.append("engine checkout, Zone 1, out of consumer scope")
    if parse_errors:
        review_flags.append("unparsed python: " + "; ".join(parse_errors))
    if regulated is None and not is_engine:
        review_flags.append(
            "regulatory status unconfirmed: pass regulated=True/False before committing this record"
        )
    if pins and level == "L0":
        review_flags.append(
            "manifest declares tessryx but no static import was found; confirm dynamic use"
        )
    if level == "L3":
        review_flags.append("internal coupling: confirm storage_mode by hand")
    if vendored:
        review_flags.append("vendored copy: confirm this is not the Zone 1 engine checkout")

    exact = [p for p in pins if p.kind == "exact"]
    if exact:
        current_version = "==" + exact[0].version
    elif pins:
        current_version = pins[0].raw
    else:
        current_version = "none"

    notes = "scan of %d python files; %d manifest pin(s)" % (
        sum(1 for _ in _iter_files(root, ".py")),
        len(pins),
    )
    if regulated is False:
        notes += "; treated as commercial"
    if is_engine:
        notes = "TESSRYX engine checkout (Zone 1), not a consumer"

    return ConsumerAudit(
        project=project,
        repo=repo,
        zone=zone,
        coupling_depth=level,
        imported_surface=_surface(level, findings),
        storage_mode=_storage(level, findings),
        current_version=current_version,
        migration_needed="none" if is_engine else _migration(level),
        blocked_on_migration=blocked,
        owner=owner,
        notes=notes,
        evidence=evidence,
        review_flags=review_flags,
    )


ROSTER_REQUIRED = (
    "project",
    "repo",
    "zone",
    "coupling_depth",
    "imported_surface",
    "storage_mode",
    "current_version",
    "migration_needed",
    "blocked_on_migration",
    "owner",
    "notes",
)


def validate_roster(doc: dict, enforce_zone3_sha: bool = False) -> list[str]:
    """Structural and placement-rule checks for a committed roster."""
    errors: list[str] = []
    if doc.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if doc.get("tessryx_baseline") != BASELINE:
        errors.append("tessryx_baseline must be %s" % BASELINE)
    consumers = doc.get("consumers")
    if not isinstance(consumers, list) or not consumers:
        errors.append("consumers must be a non-empty list")
        return errors
    for index, consumer in enumerate(consumers):
        label = consumer.get("project") or "#%d" % index
        for key in ROSTER_REQUIRED:
            if key not in consumer:
                errors.append("%s: missing %s" % (label, key))
        if errors and any(key not in consumer for key in ROSTER_REQUIRED):
            continue
        zone = consumer["zone"]
        level = consumer["coupling_depth"]
        blocked = consumer["blocked_on_migration"]
        if zone not in ZONES:
            errors.append("%s: zone %r not in %s" % (label, zone, ZONES))
        if level not in COUPLING_LEVELS:
            errors.append("%s: coupling_depth %r not in %s" % (label, level, COUPLING_LEVELS))
            continue
        if level == "L0" and zone != "none":
            errors.append("%s: L0 consumer must be zone none, got %s" % (label, zone))
        if level != "L0" and zone == "none":
            errors.append("%s: zone none requires L0, got %s" % (label, level))
        if zone == "zone2" and level in ("L3", "L4") and not blocked:
            errors.append(
                "%s: zone2 %s consumer must set blocked_on_migration" % (label, level)
            )
        if blocked and not (zone == "zone2" and level in ("L3", "L4")):
            errors.append(
                "%s: blocked_on_migration only applies to zone2 L3/L4" % label
            )
        if zone == "zone3" and not consumer["migration_needed"]:
            errors.append("%s: zone3 record needs migration_needed (fork + YUMA gate)" % label)
        if zone == "zone3" and enforce_zone3_sha:
            version = str(consumer["current_version"])
            if not _SHA.match(version):
                errors.append("%s: zone3 must pin a 40-hex commit SHA, got %r" % (label, version))
    return errors


def _version_tuple(text: str, width: int = 3) -> tuple[int, ...]:
    parts = []
    for piece in text.strip().lstrip("v").split("."):
        match = re.match(r"^(\d+)", piece)
        if not match:
            break
        parts.append(int(match.group(1)))
    while len(parts) < width:
        parts.append(0)
    return tuple(parts[:width])


def _range_allows_dev_float(spec: str, baseline: str = BASELINE) -> bool:
    base = _version_tuple(baseline)
    upper_limit = (base[0], base[1] + 1, 0)
    lower = re.search(r">=\s*([0-9][\w.+\-]*)", spec)
    upper = re.search(r"<\s*([0-9][\w.+\-]*)", spec)
    tilde = re.search(r"~=\s*([0-9][\w.+\-]*)", spec)
    if tilde:
        tilde_version = _version_tuple(tilde.group(1))
        return tilde_version[:2] == base[:2]
    if not lower or not upper:
        return False
    return (
        _version_tuple(lower.group(1)) == base
        and _version_tuple(upper.group(1)) <= upper_limit
    )


def manifest_policy_errors(
    root: str | Path,
    baseline: str = BASELINE,
    allow_dev_float: bool = False,
) -> list[str]:
    """Check every discovered tessryx manifest entry against the Zone 2 policy."""
    errors = []
    for pin in scan_manifests(Path(root)):
        if pin.kind == "exact":
            if pin.version != baseline:
                errors.append(
                    "%s: production pin must be ==%s, got ==%s"
                    % (pin.source, baseline, pin.version)
                )
        elif pin.kind == "range":
            if not (allow_dev_float and _range_allows_dev_float(pin.version or pin.raw, baseline)):
                errors.append(
                    "%s: bare range %r not allowed; production pins ==%s, dev may float >=%s,<%d.%d"
                    % (
                        pin.source,
                        pin.raw,
                        baseline,
                        baseline,
                        _version_tuple(baseline)[0],
                        _version_tuple(baseline)[1] + 1,
                    )
                )
        else:
            errors.append(
                "%s: %s tessryx requirement %r; production needs ==%s"
                % (pin.source, pin.kind, pin.raw, baseline)
            )
    return errors


def roster_policy_warnings(doc: dict, baseline: str = BASELINE) -> list[str]:
    """Pins that are valid records but not yet Zone 2 production-compliant."""
    warnings = []
    for consumer in doc.get("consumers", []):
        if consumer.get("zone") != "zone2" or consumer.get("blocked_on_migration"):
            continue
        if consumer.get("coupling_depth") not in ("L1", "L2"):
            continue
        version = str(consumer.get("current_version", ""))
        match = _EXACT.match(version)
        if not match or match.group(1) != baseline:
            warnings.append(
                "%s: zone2 pin %r is not ==%s" % (consumer.get("project"), version, baseline)
            )
    return warnings


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", help="consumer checkout to scan")
    parser.add_argument("--project", default="")
    parser.add_argument("--repo", default="")
    parser.add_argument("--owner", default="")
    parser.add_argument("--regulated", action="store_true")
    parser.add_argument("--commercial", action="store_true")
    parser.add_argument("--engine", action="store_true")
    parser.add_argument("--pack", action="append", default=[], help="public domain pack module")
    parser.add_argument("--validate", metavar="ROSTER_JSON")
    parser.add_argument("--allow-dev-float", action="store_true")
    args = parser.parse_args(argv)

    if args.validate:
        path = Path(args.validate)
        doc = json.loads(path.read_text(encoding="utf-8"))
        errors = validate_roster(doc)
        warnings = roster_policy_warnings(doc)
        if args.root:
            errors.extend(manifest_policy_errors(args.root, allow_dev_float=args.allow_dev_float))
        for message in errors:
            print("ERROR: " + message, file=sys.stderr)
        for message in warnings:
            print("WARN: " + message, file=sys.stderr)
        return 0 if not errors else 1

    if not args.root:
        parser.error("either ROOT or --validate is required")
    if args.regulated and args.commercial:
        parser.error("--regulated and --commercial are mutually exclusive")
    regulated = True if args.regulated else False if args.commercial else None
    packs = tuple(args.pack) if args.pack else ("tessryx.packs",)
    audit = audit_repo(
        args.root,
        project=args.project or Path(args.root).name,
        repo=args.repo,
        owner=args.owner,
        regulated=regulated,
        is_engine=args.engine,
        public_domain_packs=packs,
    )
    print(json.dumps(asdict(audit), indent=2, sort_keys=True))
    if audit.review_flags:
        print("review flags:", file=sys.stderr)
        for flag in audit.review_flags:
            print("  - " + flag, file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
