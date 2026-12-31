# -*- mode: python ; coding: utf-8 -*-
import sys

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

a = Analysis(
    ['launcher.py'],
    pathex=[],
    binaries=[],
    datas=[('app/templates', 'app/templates'), ('app/seed', 'app/seed'), ('LICENSE', 'legal'), ('THIRD_PARTY_NOTICES.txt', 'legal')]
    # macOSでは日本語ローカライズを同梱し、ダイアログ等を日本語表示にする
    + ([('assets/ja.lproj', 'ja.lproj')] if IS_MACOS else []),
    hiddenimports=['sqlalchemy.dialects.sqlite', 'sqlalchemy.dialects.mysql'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PIL'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Gyoseki',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # WindowsではUPX圧縮がDefenderの誤検出を招きやすいため切る
    upx=IS_MACOS,
    # Windows／Linuxでは終了方法が見えるようコンソールを表示する
    console=IS_WINDOWS or IS_LINUX,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/Gyoseki.ico' if IS_WINDOWS else 'assets/Gyoseki.png' if IS_LINUX else 'assets/Gyoseki.icns'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=IS_MACOS,
    upx_exclude=[],
    name='Gyoseki',
)
if IS_MACOS:
    app = BUNDLE(
        coll,
        name='Gyoseki.app',
        icon='assets/Gyoseki.icns',
        bundle_identifier='net.kumecchi.gyoseki',
        info_plist={
            'CFBundleDevelopmentRegion': 'ja',
            'CFBundleLocalizations': ['ja'],
            'CFBundleDisplayName': 'Gyoseki',
        },
    )
