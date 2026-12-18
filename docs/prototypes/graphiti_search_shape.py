"""Read Graphiti's real unified-search signature and return shape.

Follow-up to wo-20261218-4b8ce772 (after wo-20261218-7db35089). The earlier
scorecard and surface probe took "one unified search" from the work-order brief
because ``graphiti`` was not installed. This module is the targeted check: when
``graphiti_core`` (the import name of the PyPI ``graphiti-core`` distribution)
or ``graphiti`` is importable it finds the unified search entry point, prints
the real ``inspect.signature`` of it, and describes the annotated return type
(including the fields of a dataclass/``SearchResults``-like class).

It is stdlib-only and never reaches the network. If the package is absent it
returns ``installed: false`` with the reason instead of guessing a signature.

Usage:
    python3 docs/prototypes/graphiti_search_shape.py
    python3 docs/prototypes/graphiti_search_shape.py --json
"""

import dataclasses
import importlib
import importlib.util
import inspect
import json
import typing

# The brief says ``graphiti==1.0.1``; on PyPI the Zep Graphiti project ships as
# ``graphiti-core`` and imports as ``graphiti_core``. Probe both so an import
# failure against one guessed name is not mistaken for absence.
IMPORT_CANDIDATES = ("graphiti_core", "graphiti")

# A unified search is expected either as ``Graphiti.search``, a module-level
# ``search``, or a ``.search`` submodule exposing ``search``.
SEARCH_NAMES = ("search",)


def _annotation_text(annotation):
    """Best-effort readable text for an annotation or return value."""
    if annotation is inspect.Signature.empty:
        return None
    if isinstance(annotation, str):
        return annotation
    text = getattr(annotation, "__name__", None)
    if text:
        return text
    return repr(annotation)


def _value_text(value):
    """Short, stable text for a parameter default."""
    if value is inspect.Signature.empty:
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return repr(value)
    return "<%s>" % type(value).__name__


def describe_parameter(param):
    """One parameter as JSON-safe data."""
    return {
        "name": param.name,
        "kind": param.kind.name,
        "annotation": _annotation_text(param.annotation),
        "default": _value_text(param.default),
        "required": (
            param.default is inspect.Signature.empty
            and param.kind
            not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        ),
    }


def describe_callable(fn):
    """Signature of a callable plus async/await information."""
    signature = inspect.signature(fn)
    return {
        "qualname": "%s.%s" % (
            getattr(fn, "__module__", None),
            getattr(fn, "__qualname__", getattr(fn, "__name__", None)),
        ),
        "signature": str(signature),
        "is_async": inspect.iscoroutinefunction(fn),
        "parameters": [describe_parameter(p) for p in signature.parameters.values()],
        "return_annotation": _annotation_text(signature.return_annotation),
    }


def _resolve_return_type(fn):
    """Resolve string/forward annotations where possible; never fail hard."""
    raw = inspect.signature(fn).return_annotation
    try:
        hints = typing.get_type_hints(fn)
    except Exception:
        return raw
    return hints.get("return", raw)


def describe_type(type_obj, depth=0):
    """Describe a class or typing construct so a return shape is checkable."""
    if type_obj is None or type_obj is type(None):
        return {"kind": "none"}

    origin = typing.get_origin(type_obj)
    args = typing.get_args(type_obj)
    if origin is not None:
        described = {
            "kind": "generic",
            "origin": getattr(origin, "__name__", repr(origin)),
            "text": _annotation_text(type_obj),
        }
        if depth < 2 and args:
            described["args"] = [describe_type(arg, depth + 1) for arg in args]
        return described

    if not inspect.isclass(type_obj):
        return {"kind": "annotation", "text": _annotation_text(type_obj)}

    fields = []
    if dataclasses.is_dataclass(type_obj):
        for field in dataclasses.fields(type_obj):
            fields.append(
                {
                    "name": field.name,
                    "type": _annotation_text(field.type),
                    "has_default": (
                        field.default is not dataclasses.MISSING
                        or field.default_factory is not dataclasses.MISSING
                    ),
                }
            )
    else:
        for name, annotation in getattr(type_obj, "__annotations__", {}).items():
            fields.append(
                {"name": name, "type": _annotation_text(annotation), "has_default": False}
            )

    return {
        "kind": "class",
        "name": getattr(type_obj, "__name__", repr(type_obj)),
        "module": getattr(type_obj, "__module__", None),
        "is_dataclass": dataclasses.is_dataclass(type_obj),
        "fields": fields,
    }


def find_unified_search(module):
    """Locate the unified search entry point in an imported package.

    Checks, in order: a package-level ``search`` callable, ``Graphiti.search``,
    and a ``<package>.search`` submodule with a ``search`` callable. Returns
    ``(qualified_name, callable)`` or ``(None, None)``.
    """
    for name in SEARCH_NAMES:
        candidate = getattr(module, name, None)
        if callable(candidate):
            return "%s.%s" % (getattr(module, "__name__", "?"), name), candidate

    graphiti_cls = getattr(module, "Graphiti", None)
    if graphiti_cls is not None:
        for name in SEARCH_NAMES:
            candidate = getattr(graphiti_cls, name, None)
            if callable(candidate):
                return "Graphiti.%s" % name, candidate

    module_name = getattr(module, "__name__", None)
    if module_name:
        try:
            search_module = importlib.import_module("%s.search" % module_name)
        except Exception:
            search_module = None
        if search_module is not None:
            for name in SEARCH_NAMES:
                candidate = getattr(search_module, name, None)
                if callable(candidate):
                    return "%s.search.%s" % (module_name, name), candidate

    return None, None


def shape_from_module(module):
    """Pure extraction from an already-imported package."""
    report = {
        "installed": True,
        "import_name": getattr(module, "__name__", None),
        "version": getattr(module, "__version__", None),
        "module_file": getattr(module, "__file__", None),
        "unified_search": None,
        "reason": None,
    }
    qualified_name, fn = find_unified_search(module)
    if fn is None:
        report["reason"] = (
            "package imported but no package-level search, Graphiti.search, or "
            "search submodule callable was found"
        )
        return report

    described = describe_callable(fn)
    described["found_at"] = qualified_name
    described["return_shape"] = describe_type(_resolve_return_type(fn))
    report["unified_search"] = described
    return report


def _load_first_importable():
    for name in IMPORT_CANDIDATES:
        if importlib.util.find_spec(name) is None:
            continue
        return name, importlib.import_module(name)
    return None, None


def probe():
    """Inspect the installed package; report absence instead of guessing."""
    import_name, module = _load_first_importable()
    if module is None:
        specs = {
            name: importlib.util.find_spec(name) is not None
            for name in IMPORT_CANDIDATES
        }
        return {
            "installed": False,
            "import_candidates": list(IMPORT_CANDIDATES),
            "spec_found": specs,
            "unified_search": None,
            "reason": (
                "none of %s is importable in this environment"
                % ", ".join(IMPORT_CANDIDATES)
            ),
        }
    return shape_from_module(module)


def format_report(report):
    """Plain-text rendering for the CLI."""
    if not report["installed"]:
        return (
            "Graphiti is NOT installed: %s\n"
            "Cannot read the real unified-search signature here." % report["reason"]
        )
    lines = [
        "Graphiti import: %s (%s)" % (report["import_name"], report["version"]),
    ]
    search = report["unified_search"]
    if search is None:
        lines.append("unified search: NOT FOUND (%s)" % report["reason"])
        return "\n".join(lines)
    lines.append("unified search: %s" % search["qualname"])
    lines.append("  signature: %s" % search["signature"])
    lines.append("  async: %s" % search["is_async"])
    lines.append("  returns: %s" % search["return_annotation"])
    shape = search["return_shape"]
    if shape.get("kind") == "class":
        lines.append(
            "  return class: %s (%d fields: %s)"
            % (
                shape["name"],
                len(shape["fields"]),
                ", ".join(f["name"] for f in shape["fields"]) or "(none)",
            )
        )
    return "\n".join(lines)


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args(argv)

    report = probe()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
    else:
        print(format_report(report))
    return 0 if report["installed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
