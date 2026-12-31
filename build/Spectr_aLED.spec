# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Spectr_aLED (onedir).  Invoked by build_setup.bat as
#   pyinstaller --clean --noconfirm build\Spectr_aLED.spec
# Output: dist\Spectr_aLED\ (Spectr_aLED.exe + _internal).

import os

PROJ = os.path.abspath(os.path.join(SPECPATH, os.pardir))
SCRIPT = os.path.join(PROJ, 'script')
QT_DIR = os.path.join(SCRIPT, 'backends', 'qt')

a = Analysis(
    [os.path.join(SCRIPT, 'main.py')],
    pathex=[SCRIPT],
    binaries=[
        # native DLLs built by build_dlls_cmake.bat; the app loads them
        # from _MEIPASS/dll (see script/path_utils.resolve_dll_path).
        (os.path.join(PROJ, 'dll', '*.dll'), 'dll'),
    ],
    datas=[
        # images: resolve_resource_path() looks them up under _MEIPASS/img
        (os.path.join(PROJ, 'img'), 'img'),
        # theme.json / icon_colors.json / textures / fonts:
        # Theme.qml resourcesUrl resolves to _internal/resources,
        # bridge.py _apply_widget_qss() reads backends/qt/qss next to __file__.
        (os.path.join(SCRIPT, 'resources'), 'resources'),
        (os.path.join(QT_DIR, 'qml'), os.path.join('backends', 'qt', 'qml')),
        (os.path.join(QT_DIR, 'qss'), os.path.join('backends', 'qt', 'qss')),
    ],
    hiddenimports=[
        # pystray picks its backend at runtime
        'pystray._win32',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Spectr_aLED',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(PROJ, 'img', 'ico.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='Spectr_aLED',
)
