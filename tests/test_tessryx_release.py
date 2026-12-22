"""Tests for the Zone 2 pip release contract."""

import contextlib
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import tessryx
from tessryx import facade
from tessryx import release
from tessryx.version import ZONE2_PIN, __version__

sys.path.insert(0, str(ROOT / "docs" / "zone-tiers"))
import zone_audit  # noqa: E402


def write_pyproject(directory, body):
    path = Path(directory) / "pyproject.toml"
    path.write_text(body, encoding="utf-8")
    return path


GOOD = """\
[project]
name = "tessryx"
version = "1.0.0"
description = "test"
requires-python = ">=3.11"
"""


class MetadataTest(unittest.TestCase):
    def tearDown(self):
        for tmp in getattr(self, "_tmps", []):
            tmp.cleanup()

    def temp_pyproject(self, body):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self._tmps = getattr(self, "_tmps", []) + [tmp]
        return write_pyproject(tmp.name, body)

    def test_pyproject_is_parsable(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(data["project"]["name"], "tessryx")
        self.assertEqual(data["project"]["version"], "1.0.0")
        self.assertIn("build-system", data)
        self.assertEqual(data["build-system"]["build-backend"], "setuptools.build_meta")

    def test_release_passes_on_this_checkout(self):
        self.assertEqual(release.release_errors(), [])

    def test_manifest_shape(self):
        manifest = release.release_manifest()
        self.assertEqual(manifest["name"], "tessryx")
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertEqual(manifest["zone2_pin"], "tessryx==1.0.0")
        self.assertEqual(manifest["baseline"], "1.0.0")
        self.assertTrue(manifest["requires_python"])
        self.assertEqual(manifest["public_surface"], sorted(set(facade.__all__)))
        self.assertIn("Facade", manifest["public_surface"])
        self.assertEqual(
            manifest["flat_v1_names"], list(release.FLAT_V1_NAMES)
        )
        for name in release.FLAT_V1_NAMES:
            self.assertTrue(hasattr(facade.Facade, name))

    def test_versions_agree_across_release_roster_and_audit(self):
        roster = json.loads(
            (ROOT / "docs" / "zone-tiers" / "roster.template.json").read_text(
                encoding="utf-8"
            )
        )
        project = release.read_project_metadata()
        self.assertEqual(__version__, "1.0.0")
        self.assertEqual(project["version"], __version__)
        self.assertEqual(roster["tessryx_baseline"], __version__)
        self.assertEqual(zone_audit.BASELINE, __version__)
        self.assertEqual(ZONE2_PIN, "tessryx==" + __version__)
        self.assertEqual(release.BASELINE, __version__)

    def test_version_is_public(self):
        self.assertIn("__version__", tessryx.__all__)
        self.assertIn("ZONE2_PIN", tessryx.__all__)
        self.assertEqual(tessryx.__version__, "1.0.0")
        self.assertEqual(tessryx.ZONE2_PIN, "tessryx==1.0.0")


class ErrorDetectionTest(unittest.TestCase):
    def tearDown(self):
        for tmp in getattr(self, "_tmps", []):
            tmp.cleanup()

    def temp_pyproject(self, body):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self._tmps = getattr(self, "_tmps", []) + [tmp]
        return write_pyproject(tmp.name, body)

    def test_version_drift_from_module_is_caught(self):
        path = self.temp_pyproject(
            GOOD.replace('version = "1.0.0"', 'version = "1.0.1"')
        )
        errors = release.release_errors(path)
        self.assertTrue(any("does not match tessryx.version" in e for e in errors))
        self.assertTrue(any("Zone 2 baseline" in e for e in errors))

    def test_baseline_drift_is_caught(self):
        path = self.temp_pyproject(GOOD)
        errors = release.release_errors(path, baseline="1.0.1")
        self.assertTrue(any("Zone 2 baseline" in e for e in errors))

    def test_wrong_package_name_is_caught(self):
        path = self.temp_pyproject(GOOD.replace('name = "tessryx"', 'name = "other"'))
        self.assertTrue(any("package name" in e for e in release.release_errors(path)))

    def test_missing_requires_python_is_caught(self):
        path = self.temp_pyproject(
            GOOD.replace('requires-python = ">=3.11"\n', "")
        )
        self.assertTrue(
            any("requires-python" in e for e in release.release_errors(path))
        )


class CliTest(unittest.TestCase):
    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = release._main(argv)
        return code, out.getvalue()

    def test_cli_passes_on_this_checkout(self):
        code, text = self.run_main([])
        self.assertEqual(code, 0, text)
        self.assertIn("tessryx==1.0.0", text)
        self.assertIn("ok: True", text)

    def test_cli_json(self):
        code, text = self.run_main(["--json"])
        report = json.loads(text)
        self.assertEqual(code, 0)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["manifest"]["zone2_pin"], "tessryx==1.0.0")


if __name__ == "__main__":
    unittest.main()
