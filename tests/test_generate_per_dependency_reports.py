# SPDX-License-Identifier: GPL-2.0-only
"""Tests for scripts/generate_per_dependency_reports.py.

Run with: python -m unittest discover -s tests
"""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "generate_per_dependency_reports.py"
_spec = importlib.util.spec_from_file_location("generate_per_dependency_reports", SCRIPT)
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


class PerDependencyReportTest(unittest.TestCase):
    def _run(self, packages):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        report = Path(tmp.name) / "sbom_spdx.json"
        report.write_text(json.dumps({"spdxVersion": "SPDX-2.3", "packages": packages}))
        out_dir = Path(tmp.name) / "out"
        env = {"REPORT_PATH": str(report), "REPORT_DIR": str(out_dir)}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gen.main(), 0)
        return sorted(p.name for p in out_dir.iterdir())

    def test_plain_versions_keep_their_filenames(self):
        files = self._run([
            {"SPDXID": "SPDXRef-a", "name": "requests", "versionInfo": "2.32.3"},
            {"SPDXID": "SPDXRef-b", "name": "libc6", "versionInfo": "2.36-9+deb12u4"},
            {"SPDXID": "SPDXRef-c", "name": "noversion"},
        ])
        self.assertEqual(files, [
            "libc6@2.36-9+deb12u4.spdx.json",
            "noversion.spdx.json",
            "requests@2.32.3.spdx.json",
        ])

    def test_version_with_slash_does_not_crash(self):
        files = self._run([
            {"SPDXID": "SPDXRef-a", "name": "left-pad",
             "versionInfo": "github:stevemao/left-pad#1.3.0"},
        ])
        self.assertEqual(files, ["left-pad@github_stevemao_left-pad#1.3.0.spdx.json"])

    def test_epoch_colon_is_replaced(self):
        # ':' is rejected by actions/upload-artifact.
        files = self._run([
            {"SPDXID": "SPDXRef-a", "name": "tzdata", "versionInfo": "1:2024a-0+deb12u1"},
        ])
        self.assertEqual(files, ["tzdata@1_2024a-0+deb12u1.spdx.json"])


if __name__ == "__main__":
    unittest.main()
