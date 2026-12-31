# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import update_check
from app.update_check import UpdateChecker, is_newer, load_settings


class UpdateCheckTest(unittest.TestCase):
    def test_is_newer(self):
        self.assertTrue(is_newer("0.4.1", "0.4.0"))
        self.assertTrue(is_newer("v0.5.0", "0.4.9"))
        self.assertTrue(is_newer("1.0.0", "0.9.9"))
        self.assertFalse(is_newer("0.4.0", "0.4.0"))
        self.assertFalse(is_newer("0.3.9", "0.4.0"))

    def test_status_and_settings(self):
        with tempfile.TemporaryDirectory() as home:
            checker = UpdateChecker(home)
            with patch.object(update_check, "fetch_latest",
                              return_value=("99.0.0", "https://example.invalid/")):
                status = checker.check_now()
            self.assertTrue(status["update_available"])
            self.assertEqual(status["latest"], "99.0.0")

            # この版は知らせない
            self.assertTrue(checker.apply_action("skip", "99.0.0"))
            self.assertFalse(checker.status()["update_available"])
            # 手動確認では、知らせない版でも表示する
            self.assertTrue(checker.status(manual=True)["update_available"])

            # 起動時の確認を止める／戻す
            self.assertTrue(checker.apply_action("disable"))
            self.assertFalse(checker.status()["enabled"])
            self.assertFalse(update_check.check_enabled(home))
            self.assertTrue(checker.apply_action("enable"))
            self.assertTrue(update_check.check_enabled(home))
            self.assertEqual(load_settings(home)["skipped_version"], "99.0.0")
            self.assertTrue((Path(home) / "update-settings.json").exists())

    def test_fetch_failure_is_quiet(self):
        with tempfile.TemporaryDirectory() as home:
            checker = UpdateChecker(home)
            with patch.object(update_check, "fetch_latest", return_value=None):
                status = checker.check_now()
            self.assertFalse(status["update_available"])
            self.assertIsNone(status["latest"])


if __name__ == "__main__":
    unittest.main()
