"""Tests for the Graphiti unified-search signature/return-shape probe."""

import dataclasses
import json
import sys
import types
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from graphiti_search_shape import (  # noqa: E402
    describe_callable,
    describe_parameter,
    describe_type,
    find_unified_search,
    format_report,
    main,
    probe,
    shape_from_module,
)


@dataclasses.dataclass
class DemoResults:
    edges: list
    nodes: list
    episodes: list
    communities: list


class DemoGraphiti:
    async def search(
        self,
        query: str,
        *,
        group_ids: list | None = None,
        num_results: int = 10,
    ) -> DemoResults:
        return DemoResults([], [], [], [])


def make_fake_module():
    module = types.ModuleType("fake_graphiti")
    module.__version__ = "1.0.1"
    module.Graphiti = DemoGraphiti
    return module


class FindSearchTest(unittest.TestCase):
    def test_finds_graphiti_class_search(self):
        name, fn = find_unified_search(make_fake_module())
        self.assertEqual(name, "Graphiti.search")
        self.assertIs(fn, DemoGraphiti.search)

    def test_prefers_module_level_search(self):
        module = types.ModuleType("fake_graphiti")

        def search(query):
            return query

        module.search = search
        module.Graphiti = DemoGraphiti
        name, fn = find_unified_search(module)
        self.assertEqual(name, "fake_graphiti.search")
        self.assertIs(fn, search)

    def test_reports_absent_search(self):
        name, fn = find_unified_search(types.ModuleType("fake_graphiti"))
        self.assertIsNone(name)
        self.assertIsNone(fn)


class DescribeTest(unittest.TestCase):
    def test_parameters_keep_order_and_required_flags(self):
        described = describe_callable(DemoGraphiti.search)
        params = {p["name"]: p for p in described["parameters"]}
        self.assertEqual(list(params), ["self", "query", "group_ids", "num_results"])
        self.assertTrue(params["query"]["required"])
        self.assertFalse(params["group_ids"]["required"])
        self.assertEqual(params["num_results"]["default"], "10")
        self.assertTrue(described["is_async"])

    def test_annotation_text_handles_empty(self):
        param = describe_callable(DemoGraphiti.search)["parameters"][0]
        self.assertIsNone(param["annotation"])

    def test_class_return_shape_lists_dataclass_fields(self):
        shape = describe_type(DemoResults)
        self.assertEqual(shape["kind"], "class")
        self.assertTrue(shape["is_dataclass"])
        self.assertEqual(
            [f["name"] for f in shape["fields"]],
            ["edges", "nodes", "episodes", "communities"],
        )

    def test_generic_return_shape(self):
        shape = describe_type(list[str])
        self.assertEqual(shape["kind"], "generic")
        self.assertEqual(shape["origin"], "list")
        self.assertEqual(shape["args"][0]["kind"], "class")


class ShapeFromModuleTest(unittest.TestCase):
    def test_shape_reports_signature_and_return(self):
        report = shape_from_module(make_fake_module())
        self.assertTrue(report["installed"])
        self.assertEqual(report["version"], "1.0.1")
        search = report["unified_search"]
        self.assertEqual(search["found_at"], "Graphiti.search")
        self.assertTrue(search["is_async"])
        self.assertIn("query", search["signature"])
        self.assertEqual(search["return_shape"]["name"], "DemoResults")

    def test_shape_without_search_is_reported_not_guessed(self):
        module = types.ModuleType("fake_graphiti")
        report = shape_from_module(module)
        self.assertTrue(report["installed"])
        self.assertIsNone(report["unified_search"])
        self.assertIn("no package-level search", report["reason"])


class ProbeTest(unittest.TestCase):
    def test_probe_returns_stable_keys(self):
        report = probe()
        for key in ("installed", "unified_search", "reason"):
            self.assertIn(key, report)
        self.assertIsInstance(report["installed"], bool)

    def test_text_report_does_not_crash(self):
        text = format_report(probe())
        self.assertIsInstance(text, str)
        self.assertTrue(text)

    def test_json_cli_is_parseable(self):
        buf = StringIO()
        with redirect_stdout(buf):
            rc = main(["--json"])
        report = json.loads(buf.getvalue())
        self.assertIn("installed", report)
        self.assertIn(rc, (0, 2))


if __name__ == "__main__":
    unittest.main()
