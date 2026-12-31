# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DROP = ("DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DATABASE_URL",
        "FLASK_SECRET_KEY", "SESSION_COOKIE_SECURE")


class StandaloneTest(unittest.TestCase):
    def test_first_run_flow(self):
        with tempfile.TemporaryDirectory() as home:
            env = {k: v for k, v in os.environ.items() if k not in DROP}
            env.update(GYOSEKI_HOME=home, PYTHON_DOTENV_DISABLED="1", PYTHONPATH=str(ROOT))
            r = subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "tests" / "standalone_check.py")],
                               env=env, capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("OK", r.stdout)
            self.assertTrue((Path(home) / "data.sqlite").exists())
            if sys.platform != "win32":
                # WindowsではUnixの権限ビットがなく、保存先フォルダのACLで守られる
                self.assertEqual(oct((Path(home) / "secret_key").stat().st_mode & 0o777), "0o600")


if __name__ == "__main__":
    unittest.main()
