# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""保存先フォルダの移行（旧 ResearchProfile → Gyoseki）と、環境変数の互換のテスト。"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DROP = ("GYOSEKI_HOME", "RESEARCH_PROFILE_HOME", "XDG_DATA_HOME", "LOCALAPPDATA",
        "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DATABASE_URL")
SCRIPT = "from app.config import _home_dir; print(_home_dir())"


def resolve_home(home_root, extra=None):
    env = {k: v for k, v in os.environ.items() if k not in DROP}
    env.update(HOME=str(home_root), USERPROFILE=str(home_root),
               LOCALAPPDATA=str(home_root / "AppData" / "Local"),
               FLASK_SECRET_KEY="test",
               PYTHON_DOTENV_DISABLED="1", PYTHONPATH=str(ROOT))
    if extra:
        env.update(extra)
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", SCRIPT],
                       env=env, capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise AssertionError(r.stdout + r.stderr)
    return Path(r.stdout.strip().splitlines()[-1])


def expected_home(home):
    """OS別の既定の保存先。移行（旧 ResearchProfile）はmacOSだけの仕組み。"""
    if sys.platform == "win32":
        return home / "AppData" / "Local" / "Gyoseki"
    if sys.platform.startswith("linux"):
        return home / ".local" / "share" / "Gyoseki"
    return home / "Documents" / "Gyoseki"


class HomeDirMigrationTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin", "旧フォルダ移行はmacOSだけ")
    def test_migrates_old_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            old = home / "Documents" / "ResearchProfile"
            (old / "backups").mkdir(parents=True)
            (old / "data.sqlite").write_bytes(b"db")
            (old / "secret_key").write_text("key")
            (old / "port.json").write_text("{}")
            (old / "backups" / "b.zip").write_bytes(b"zip")

            result = resolve_home(home)

            new = home / "Documents" / "Gyoseki"
            self.assertEqual(result, new)
            self.assertEqual((new / "data.sqlite").read_bytes(), b"db")
            self.assertEqual((new / "secret_key").read_text(), "key")
            self.assertTrue((new / "backups" / "b.zip").exists())
            self.assertFalse((new / "port.json").exists())   # 旧プロセスの記録は持ち込まない
            self.assertTrue((old / "data.sqlite").exists())  # 元のフォルダは残る

    @unittest.skipUnless(sys.platform == "darwin", "旧フォルダ移行はmacOSだけ")
    def test_no_migration_when_new_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            old = home / "Documents" / "ResearchProfile"
            new = home / "Documents" / "Gyoseki"
            old.mkdir(parents=True)
            new.mkdir(parents=True)
            (old / "data.sqlite").write_bytes(b"old")
            (new / "data.sqlite").write_bytes(b"new")

            result = resolve_home(home)

            self.assertEqual(result, new)
            self.assertEqual((new / "data.sqlite").read_bytes(), b"new")

    def test_fresh_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = resolve_home(home)
            self.assertEqual(result, expected_home(home))
            self.assertFalse(result.exists())   # フォルダ作成は、秘密鍵の生成など後段に任せる

    def test_env_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            custom = home / "custom"
            result = resolve_home(home, {"GYOSEKI_HOME": str(custom)})
            self.assertEqual(result, custom)

    def test_legacy_env_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            legacy = home / "legacy"
            result = resolve_home(home, {"RESEARCH_PROFILE_HOME": str(legacy)})
            self.assertEqual(result, legacy)


if __name__ == "__main__":
    unittest.main()
