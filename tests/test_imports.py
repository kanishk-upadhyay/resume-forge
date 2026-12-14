"""Regression tests for import order and module-boundary cycles."""

import subprocess
import sys
import unittest
from pathlib import Path


class TestImportIsolation(unittest.TestCase):
    """Each check runs in a fresh interpreter so import order is deterministic."""

    def _run(self, code: str) -> subprocess.CompletedProcess:
        root = Path(__file__).parent.parent
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_templates_import_first_has_no_cycle(self):
        proc = self._run(
            "from resume_forge.templates import TemplateRegistry; "
            "print(len(TemplateRegistry.list_templates()))"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "7")

    def test_exporter_import_first_has_no_cycle(self):
        proc = self._run(
            "from resume_forge.core.exporter import ResumeExporter; print('ok')"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
