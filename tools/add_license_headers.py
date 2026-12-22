"""管理対象の .py と .sh の先頭に、ライセンスと著作権の表示を付ける（何度実行しても同じ結果）。

使い方:  python tools/add_license_headers.py "著作権者のお名前"
"""
import re
import subprocess
import sys
from pathlib import Path

if len(sys.argv) != 2 or not sys.argv[1].strip():
    sys.exit('使い方: python tools/add_license_headers.py "著作権者のお名前"')
HOLDER = sys.argv[1].strip()
YEAR = 2026
SPDX = "# SPDX-License-Identifier: GPL-3.0-or-later"
HEADER = [SPDX, f"# Copyright (C) {YEAR} {HOLDER}"]
CODING = re.compile(r"^#.*coding[:=]")

files = subprocess.run(["git", "ls-files", "*.py", "*.sh"], capture_output=True, text=True,
                       check=True).stdout.split("\n")
changed = skipped = 0
for name in filter(None, files):
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    if not text.strip() or SPDX in "\n".join(text.split("\n")[:6]):
        skipped += 1
        continue
    lines = text.split("\n")
    at = 0
    if lines[0].startswith("#!"):
        at = 1
    if len(lines) > at and CODING.match(lines[at]):
        at += 1
    lines[at:at] = HEADER
    path.write_text("\n".join(lines), encoding="utf-8")
    changed += 1
print(f"付けました：{changed} ファイル（すでにある／空：{skipped}）")
