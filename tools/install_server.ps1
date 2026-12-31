# Gyoseki（MariaDB 版）の導入・更新の入口。本体は tools/install_server.py。
Set-Location (Join-Path $PSScriptRoot "..")
python tools/install_server.py @args
