# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""研究者情報の入力検証（DBに触れない部分）のテスト。"""
import datetime
import unittest

from app.services.profile_edit import BASIC_FIELDS, PRIVATE_FIELDS, validate

TODAY = datetime.date(2026, 11, 27)


def form(**over):
    data = {f.name: "" for f in BASIC_FIELDS + PRIVATE_FIELDS}
    data["name_ja"] = "山田 太郎"
    data.update(over)
    return data


class TestValidate(unittest.TestCase):
    def test_valid_and_empty_becomes_none(self):
        clean, errors = validate(form(name_en="YAMADA Taro", birth_date="1960-05-16"), TODAY)
        self.assertEqual(errors, {})
        self.assertEqual(clean["name_en"], "YAMADA Taro")
        self.assertEqual(clean["birth_date"], datetime.date(1960, 5, 16))
        self.assertIsNone(clean["address"])
        self.assertEqual(clean["is_public"], 0)

    def test_is_public_checkbox(self):
        clean, _ = validate(form(is_public="1"), TODAY)
        self.assertEqual(clean["is_public"], 1)

    def test_name_is_required(self):
        _, errors = validate(form(name_ja="  "), TODAY)
        self.assertIn("name_ja", errors)

    def test_email_and_url(self):
        _, errors = validate(form(email_private="abc", website_url="example.com"), TODAY)
        self.assertIn("email_private", errors)
        self.assertIn("website_url", errors)
        _, errors = validate(form(email_private="a@example.jp", website_url="https://example.com/x"), TODAY)
        self.assertEqual(errors, {})

    def test_birth_date(self):
        _, errors = validate(form(birth_date="1960/05/16"), TODAY)
        self.assertIn("birth_date", errors)
        _, errors = validate(form(birth_date="2030-01-01"), TODAY)
        self.assertIn("birth_date", errors)

    def test_length_limit(self):
        _, errors = validate(form(gender="あ" * 21), TODAY)
        self.assertIn("gender", errors)


if __name__ == "__main__":
    unittest.main()
