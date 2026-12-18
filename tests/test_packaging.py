"""Packaging and launcher checks that do not need a GPU."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Launcher(unittest.TestCase):
    def test_run_py_is_executable(self):
        self.assertTrue(os.access(ROOT / "run.py", os.X_OK))

    def test_installer_marks_run_py_executable(self):
        text = (ROOT / "packaging" / "install-linux.sh").read_text(encoding="utf-8")
        self.assertIn('"$DEST/run.py"', text)

    def test_desktop_template_quotes_exec_and_has_one_main_category(self):
        text = (ROOT / "packaging" / "universe-workbench.desktop").read_text(encoding="utf-8")
        self.assertIn('Exec="@DEST@/run.sh"', text)
        self.assertIn("Categories=Science;Astronomy;", text)

    def test_no_display_is_reported_without_a_traceback(self):
        env = os.environ.copy()
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [str(ROOT / "run.py"), "--smoke", "--screenshot",
                 str(Path(tmp) / "shot.png"), "--delay", "0.1"],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=20,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue("display" in result.stderr.lower()
                        or "could not start" in result.stderr.lower())

    def test_invalid_gpu_index_is_rejected_before_opening_a_window(self):
        result = subprocess.run(
            [str(ROOT / "run.py"), "--gpu", "2"], cwd=ROOT,
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("device index", result.stderr)

    def test_setup_rejects_python_older_than_3_10(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "python3"
            fake.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            fake.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{tmp}:/usr/bin:/bin"
            result = subprocess.run(
                ["sh", str(ROOT / "setup.sh")], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=20,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Python 3.10", result.stderr)


if __name__ == "__main__":
    unittest.main()
