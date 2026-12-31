# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""THIRD_PARTY_NOTICES.txt を作る。使い方: .venv-build/bin/python tools/make_notices.py

・Pythonライブラリ：実行用の .venv に入っているものを、.venv-build の pip-licenses で調べる
・Python本体と、.app に同梱される共有ライブラリ：下の COMPONENTS に、固定の表示を持つ
"""
import json
import subprocess
from pathlib import Path

COMPONENTS = [
    ("Python", "PSF-2.0", "https://docs.python.org/3/license.html"),
    ("OpenSSL（libssl、libcrypto）", "Apache-2.0", "https://www.openssl.org/source/license.html"),
    ("SQLite", "パブリックドメイン", "https://sqlite.org/copyright.html"),
    ("zlib / zlib-ng", "zlib License", "https://github.com/zlib-ng/zlib-ng/blob/develop/LICENSE.md"),
    ("XZ Utils（liblzma）", "パブリックドメイン / 0BSD", "https://tukaani.org/xz/"),
    ("mpdecimal（libmpdec）", "BSD-2-Clause", "https://www.bytereef.org/mpdecimal/"),
    ("Zstandard（libzstd）", "BSD-3-Clause（または GPL-2.0）", "https://github.com/facebook/zstd/blob/dev/LICENSE"),
    ("PyInstaller（起動部分）", "GPL-2.0以降（実行ファイルへの組み込みを許す例外つき）", "https://pyinstaller.org/en/stable/license.html"),
]

freeze = subprocess.run([".venv/bin/pip", "list", "--format=freeze"],
                        capture_output=True, text=True, check=True).stdout.splitlines()
names = [l.split("==")[0] for l in freeze if "==" in l]
names = [n for n in names if n.lower() not in {"pip", "setuptools", "wheel"}]

raw = subprocess.run(
    [".venv-build/bin/pip-licenses", "--packages", *names, "--from=mixed", "--with-license-file",
     "--no-license-path", "--with-authors", "--with-urls", "--format=json"],
    capture_output=True, text=True, check=True).stdout
packages = sorted(json.loads(raw), key=lambda p: p["Name"].lower())

out = ["第三者のソフトウェアについて", "=" * 60, "",
       "本アプリ（業績管理ツール）  Copyright (C) 2026 久米ひろし",
       "本アプリ（業績管理ツール）は GPL-3.0 以降 で提供されます（LICENSE を参照）。",
       "本アプリには、次のソフトウェアが含まれています。それぞれのライセンスに従います。", "",
       "【Python本体と同梱の部品】", ""]
for name, lic, url in COMPONENTS:
    out += [f"  {name}", f"    ライセンス：{lic}", f"    {url}", ""]

out += ["", "【Pythonライブラリ】", ""]
for p in packages:
    out += ["-" * 60, f"{p['Name']} {p['Version']}", f"ライセンス：{p['License']}"]
    if p.get("Author") and p["Author"] != "UNKNOWN":
        out.append(f"作者：{p['Author']}")
    if p.get("URL") and p["URL"] != "UNKNOWN":
        out.append(f"URL：{p['URL']}")
    text = (p.get("LicenseText") or "").strip()
    out += ["", text if text and text != "UNKNOWN" else "（ライセンス文は、上のURLを参照してください）", ""]

Path("THIRD_PARTY_NOTICES.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"作成しました：ライブラリ {len(packages)} 件、部品 {len(COMPONENTS)} 件")
