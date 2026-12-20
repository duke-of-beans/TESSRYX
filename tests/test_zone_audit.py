"""Tests for the executable Zone 2/3 consumer audit."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "docs" / "zone-tiers"))

from zone_audit import (  # noqa: E402
    audit_repo,
    manifest_policy_errors,
    roster_policy_warnings,
    validate_roster,
)

HERE = Path(__file__).resolve().parent


def make_repo(files):
    tmp = tempfile.TemporaryDirectory(dir=HERE)
    root = Path(tmp.name)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return tmp, root


class AuditTest(unittest.TestCase):
    def tearDown(self):
        for tmp in getattr(self, "_tmps", []):
            tmp.cleanup()

    def audit(self, files, **kwargs):
        tmp, root = make_repo(files)
        self._tmps = getattr(self, "_tmps", []) + [tmp]
        return audit_repo(root, project="p", regulated=False, **kwargs)

    def test_facade_consumer_is_l1_zone2(self):
        record = self.audit(
            {
                "requirements.txt": "tessryx==1.0.0\n",
                "app.py": "import tessryx\n\nprint(tessryx.provenance('x'))\n",
            }
        )
        self.assertEqual(record.coupling_depth, "L1")
        self.assertEqual(record.zone, "zone2")
        self.assertEqual(record.storage_mode, "bitemporal API")
        self.assertEqual(record.current_version, "==1.0.0")
        self.assertFalse(record.blocked_on_migration)

    def test_facade_public_set_matches_package(self):
        from tessryx import facade
        import zone_audit

        self.assertEqual(zone_audit.V2_GROUPS, facade.V2_GROUPS)
        self.assertEqual(
            zone_audit.FLAT_V1_NAMES, facade.FLAT_NODE_NAMES + facade.FLAT_EDGE_NAMES
        )
        self.assertLessEqual(set(facade.__all__), zone_audit.FACADE_PUBLIC)

    def test_facade_public_import_is_l1_private_is_l3(self):
        ok = self.audit({"a.py": "from tessryx.facade import Facade, put_node\n"})
        self.assertEqual(ok.coupling_depth, "L1")
        bad = self.audit({"a.py": "from tessryx.facade import _haystack\n"})
        self.assertEqual(bad.coupling_depth, "L3")
        self.assertIn("tessryx.facade._haystack", bad.imported_surface)

    def test_domain_pack_consumer_is_l2(self):
        record = self.audit(
            {
                "pyproject.toml": (
                    "[project]\nname='p'\ndependencies=['tessryx==1.0.0']\n"
                ),
                "app.py": "from tessryx.packs.vehicle import check\n",
            }
        )
        self.assertEqual(record.coupling_depth, "L2")
        self.assertEqual(record.zone, "zone2")
        self.assertIn("tessryx.packs", record.imported_surface)

    def test_internal_import_is_l3_blocked(self):
        record = self.audit(
            {
                "requirements.txt": "tessryx==1.0.0\n",
                "app.py": "from tessryx.storage import SegmentStore\n",
            }
        )
        self.assertEqual(record.coupling_depth, "L3")
        self.assertEqual(record.zone, "zone2")
        self.assertTrue(record.blocked_on_migration)
        self.assertEqual(record.storage_mode, "unknown")
        self.assertIn("internal coupling", " ".join(record.review_flags))

    def test_monkeypatch_is_l3(self):
        record = self.audit(
            {
                "tests/test_x.py": (
                    "from unittest import mock\n"
                    "mock.patch('tessryx.storage.SegmentStore')\n"
                )
            }
        )
        self.assertEqual(record.coupling_depth, "L3")
        self.assertIn("monkeypatch", " ".join(record.evidence))

    def test_vendored_copy_is_l4(self):
        record = self.audit({"_vendor/tessryx/__init__.py": ""})
        self.assertEqual(record.coupling_depth, "L4")
        self.assertEqual(record.imported_surface, "vendored")
        self.assertTrue(record.blocked_on_migration)

    def test_raw_sql_is_direct_schema_access(self):
        record = self.audit(
            {
                "db.py": "SQL = 'select * from tessryx_events where id=1'\n",
                "app.py": "import tessryx\n",
            }
        )
        self.assertEqual(record.storage_mode, "direct schema access")

    def test_unused_dependency_is_l0_with_flag(self):
        record = self.audit({"requirements.txt": "tessryx==1.0.0\n"})
        self.assertEqual(record.coupling_depth, "L0")
        self.assertEqual(record.zone, "none")
        self.assertIn("no static import", " ".join(record.review_flags))

    def test_regulated_forces_zone3(self):
        tmp, root = make_repo(
            {"requirements.txt": "tessryx==1.0.0\n", "app.py": "import tessryx\n"}
        )
        self._tmps = [tmp]
        record = audit_repo(root, project="p", regulated=True)
        self.assertEqual(record.coupling_depth, "L1")
        self.assertEqual(record.zone, "zone3")

    def test_unknown_regulatory_status_is_not_silently_zone2(self):
        tmp, root = make_repo({"app.py": "import tessryx\n"})
        self._tmps = [tmp]
        record = audit_repo(root, project="p")
        self.assertEqual(record.zone, "unclassified")
        self.assertIn("regulatory status unconfirmed", " ".join(record.review_flags))

    def test_engine_checkout_is_zone1(self):
        tmp, root = make_repo({"src/tessryx/__init__.py": ""})
        self._tmps = [tmp]
        record = audit_repo(root, project="TESSRYX", is_engine=True)
        self.assertEqual(record.zone, "zone1")
        self.assertEqual(record.migration_needed, "none")


class ManifestPolicyTest(unittest.TestCase):
    def tearDown(self):
        for tmp in getattr(self, "_tmps", []):
            tmp.cleanup()

    def errors(self, files, **kwargs):
        tmp, root = make_repo(files)
        self._tmps = getattr(self, "_tmps", []) + [tmp]
        return manifest_policy_errors(root, **kwargs)

    def test_exact_baseline_passes(self):
        self.assertEqual(self.errors({"requirements.txt": "tessryx==1.0.0\n"}), [])

    def test_production_range_fails(self):
        errors = self.errors({"requirements.txt": "tessryx>=1.0.0,<1.1\n"})
        self.assertTrue(any("bare range" in e for e in errors), errors)

    def test_dev_float_to_next_minor_passes(self):
        self.assertEqual(
            self.errors(
                {"requirements-dev.txt": "tessryx>=1.0.0,<1.1\n"},
                allow_dev_float=True,
            ),
            [],
        )

    def test_dev_float_past_next_minor_fails(self):
        errors = self.errors(
            {"requirements-dev.txt": "tessryx>=1.0.0,<2.0\n"}, allow_dev_float=True
        )
        self.assertTrue(errors, "floating past the next minor must be rejected")

    def test_unpinned_fails(self):
        errors = self.errors({"pyproject.toml": "[project]\ndependencies=['tessryx']\n"})
        self.assertTrue(any("unpinned" in e for e in errors), errors)

    def test_wrong_exact_pin_fails(self):
        errors = self.errors({"requirements.txt": "tessryx==0.9.0\n"})
        self.assertTrue(any("must be ==1.0.0" in e for e in errors), errors)


class RosterValidationTest(unittest.TestCase):
    def base(self, **overrides):
        consumer = {
            "project": "p",
            "repo": "org/p",
            "zone": "zone2",
            "coupling_depth": "L1",
            "imported_surface": "public facade",
            "storage_mode": "bitemporal API",
            "current_version": "==1.0.0",
            "migration_needed": "none",
            "blocked_on_migration": False,
            "owner": "David",
            "notes": "",
        }
        consumer.update(overrides)
        return {
            "schema_version": 1,
            "generated_for": "test",
            "tessryx_baseline": "1.0.0",
            "coupling_levels": ["L0", "L1", "L2", "L3", "L4"],
            "consumers": [consumer],
        }

    def test_clean_roster_passes(self):
        self.assertEqual(validate_roster(self.base()), [])

    def test_l0_must_be_zone_none(self):
        errors = validate_roster(self.base(coupling_depth="L0"))
        self.assertTrue(any("L0 consumer must be zone none" in e for e in errors), errors)

    def test_zone2_l3_must_be_blocked(self):
        errors = validate_roster(self.base(coupling_depth="L3", storage_mode="unknown"))
        self.assertTrue(any("must set blocked_on_migration" in e for e in errors), errors)

    def test_zone3_needs_fork_migration_text(self):
        errors = validate_roster(
            self.base(zone="zone3", migration_needed="", current_version="v1.0.0")
        )
        self.assertTrue(any("fork + YUMA gate" in e for e in errors), errors)

    def test_zone3_sha_enforced_when_strict(self):
        doc = self.base(zone="zone3", migration_needed="fork")
        errors = validate_roster(doc, enforce_zone3_sha=True)
        self.assertTrue(any("40-hex commit SHA" in e for e in errors), errors)
        doc["consumers"][0]["current_version"] = "a" * 40
        self.assertEqual(validate_roster(doc, enforce_zone3_sha=True), [])

    def test_roster_policy_warning_for_loose_pin(self):
        warnings = roster_policy_warnings(self.base(current_version=">=0.9.0"))
        self.assertTrue(warnings)
        self.assertEqual(roster_policy_warnings(self.base()), [])

    def test_scan_and_validate_round_trip(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "requirements.txt").write_text("tessryx==1.0.0\n", encoding="utf-8")
        (root / "app.py").write_text("import tessryx\n", encoding="utf-8")
        audit = audit_repo(root, project="p", repo="org/p", owner="David", regulated=False)
        doc = self.base(**audit.to_record())
        self.assertEqual(validate_roster(doc), [])


if __name__ == "__main__":
    unittest.main()
