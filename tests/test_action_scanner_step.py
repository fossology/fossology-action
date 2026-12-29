# SPDX-License-Identifier: GPL-2.0-only
"""Tests for the "Run FOSSology Scanner" step in action.yaml.

The step's bash script is taken from action.yaml and run with a stub
`docker` on PATH that writes the files fossologyscanner.py writes for the
requested --report format, so no Docker daemon is needed.

Run with: python -m unittest discover -s tests
"""

import os
import re
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ACTION = Path(__file__).resolve().parent.parent / "action.yaml"

# Mirrors the files written by fossology/utils/automation/fossologyscanner.py.
STUB_DOCKER = textwrap.dedent("""\
    #!/usr/bin/env bash
    [ "$1" = "info" ] && exit 0
    report=TEXT
    while [ $# -gt 0 ]; do
      [ "$1" = "--report" ] && report="$2"
      shift
    done
    mkdir -p results
    [ "${STUB_WRITE:-1}" = "1" ] && case "$report" in
      TEXT)           echo "No license violation found" > results/licenses.txt ;;
      SPDX_JSON)      echo '{}' > results/sbom_spdx.json ;;
      SPDX_YAML)      : > results/sbom_spdx.yaml ;;
      SPDX_RDF)       : > results/sbom_spdx.rdf ;;
      SPDX_TAG_VALUE) : > results/sbom_spdx.spdx ;;
      SPDX3_JSON)     echo '{}' > results/sbom_spdx3.jsonld ;;
      SPDX3_TTL)      : > results/sbom_spdx3.ttl ;;
      SPDX3_RDF)      : > results/sbom_spdx3.rdf ;;
    esac
    
    exit "${STUB_EXIT:-0}"
    """)


def _scanner_step_script():
    """Return the bash script of the "Run FOSSology Scanner" step."""
    lines = ACTION.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == "- name: Run FOSSology Scanner")
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run]) - len(lines[run].lstrip())
    body = []
    for line in lines[run + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line)
    return textwrap.dedent("\n".join(body)) + "\n"


class ScannerStepTest(unittest.TestCase):
    def _run_step(self, report_format, scanner_exit=0, writes_report=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        bin_dir = Path(tmp.name) / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(STUB_DOCKER)
        docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
        work = Path(tmp.name) / "work"
        work.mkdir()

        inputs = {
            "scan_mode": "repo",
            "scanners": "nomos ojo copyright keyword",
            "report_format": report_format,
            "sbom_path": "sbom.json",
        }
        script = re.sub(
            r"\$\{\{\s*inputs\.(\w+)\s*\}\}",
            lambda m: inputs.get(m.group(1), ""),
            _scanner_step_script(),
        )
        env = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "STUB_EXIT": str(scanner_exit),
            "STUB_WRITE": "1" if writes_report else "0",
        }
        # Same invocation GitHub Actions uses for `shell: bash`.
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
            cwd=work, env=env, capture_output=True, text=True,
        )

    def test_spdx_json_report_passes(self):
        result = self._run_step("SPDX_JSON")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_spdx_json_policy_violation_still_passes(self):
        result = self._run_step("SPDX_JSON", scanner_exit=2)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_default_text_report_passes(self):
        result = self._run_step("TEXT")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_text_report_keeps_scanner_exit_code(self):
        result = self._run_step("TEXT", scanner_exit=2)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_other_report_formats_pass(self):
        for fmt in ("SPDX_YAML", "SPDX_RDF", "SPDX_TAG_VALUE",
                    "SPDX3_JSON", "SPDX3_TTL", "SPDX3_RDF"):
            with self.subTest(report_format=fmt):
                result = self._run_step(fmt)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_report_fails(self):
        for fmt in ("SPDX_JSON", "SPDX3_JSON"):
            with self.subTest(report_format=fmt):
                # The scanner crashed before writing its report.
                result = self._run_step(fmt, scanner_exit=1, writes_report=False)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

if __name__ == "__main__":
    unittest.main()
