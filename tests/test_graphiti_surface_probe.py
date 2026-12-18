"""Tests for the live Graphiti surface probe."""

import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "prototypes"))

from graphiti_surface_probe import (  # noqa: E402
    EXPECTED_GROUPS,
    count_search_entry_points,
    identify_groups,
    main,
    parse_semver,
    probe,
    surface_from_names,
)


class ParseSemverTest(unittest.TestCase):
    def test_plain_semver(self):
        self.assertEqual(parse_semver("1.0.1"), (1, 0, 1))

    def test_prerelease_and_build_are_ignored(self):
        self.assertEqual(parse_semver("1.0.0-rc1"), (1, 0, 0))
        self.assertEqual(parse_semver("1.2.3+build.7"), (1, 2, 3))

    def test_not_semver(self):
        for value in ("1.0", "v1.0.0", "2026.12", None):
            self.assertIsNone(parse_semver(value))


class GroupTest(unittest.TestCase):
    def test_three_named_groups_are_recognised(self):
        self.assertEqual(
            identify_groups(["search", "nodes", "edges"]),
            {"search": "search", "nodes": "nodes", "edges": "edges"},
        )

    def test_singular_aliases_count(self):
        seen = identify_groups([], submodule_names=["search", "node", "edge"])
        self.assertEqual(
            seen, {"search": "search", "nodes": "node", "edges": "edge"}
        )

    def test_missing_group_is_none(self):
        self.assertIsNone(identify_groups(["search", "nodes"])["edges"])

    def test_search_entry_points_counted(self):
        self.assertEqual(
            count_search_entry_points(["search", "search_episodes", "nodes"]), 2
        )


class SurfaceClaimTest(unittest.TestCase):
    def test_full_three_group_surface_and_major_one(self):
        report = surface_from_names(
            ["search", "nodes", "edges", "add_episode"], version="1.0.1"
        )
        self.assertEqual(report["public_group_count"], 3)
        self.assertEqual(report["public_groups_seen"], list(EXPECTED_GROUPS))
        self.assertTrue(report["claims"]["three_group_surface"])
        self.assertTrue(report["claims"]["semver_major_at_least_1"])
        self.assertEqual(report["semver_major"], 1)

    def test_extra_names_do_not_break_three_group_claim(self):
        report = surface_from_names(
            ["search", "nodes", "edges", "client"], submodule_names=["models"]
        )
        self.assertTrue(report["claims"]["three_group_surface"])

    def test_flat_surface_refutes_claim(self):
        report = surface_from_names(["Graphiti", "search"], version="0.9.0")
        self.assertFalse(report["claims"]["three_group_surface"])
        self.assertFalse(report["claims"]["semver_major_at_least_1"])

    def test_non_semver_version_cannot_confirm(self):
        report = surface_from_names(["search", "nodes", "edges"], version="2026.12")
        self.assertFalse(report["claims"]["semver_major_at_least_1"])

    def test_unknown_version_is_none_not_false(self):
        report = surface_from_names(["search", "nodes", "edges"], version=None)
        self.assertIsNone(report["claims"]["semver_major_at_least_1"])


class ProbeShapeTest(unittest.TestCase):
    def test_probe_always_returns_a_report(self):
        report = probe()
        for key in ("installed", "claims", "reason"):
            self.assertIn(key, report)
        self.assertIn("three_group_surface", report["claims"])
        self.assertIn("semver_major_at_least_1", report["claims"])

    def test_json_cli_is_parseable(self):
        buf = StringIO()
        with redirect_stdout(buf):
            rc = main(["--json"])
        report = json.loads(buf.getvalue())
        self.assertIsInstance(report["installed"], bool)
        self.assertIn(rc, (0, 2))


if __name__ == "__main__":
    unittest.main()
