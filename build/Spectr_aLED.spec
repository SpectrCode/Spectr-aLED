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
        # NOTE: the license-compliance bundle (the LICENSES\ folder: license
        # texts, NOTICE, THIRD-PARTY-NOTICES.txt) is intentionally NOT a data
        # here: in onedir mode all datas land under _internal. The install-root
        # placement is done by build\installer.iss [Files] instead.
    ],
    hiddenimports=[
        # pystray picks its backend at runtime
        'pystray._win32',
    ],
    hookspath=[],
    # PyInstaller 6.15 has no hooksconfig excludes for the PySide6 hook
    # (collect_qtqml_files() unconditionally collects every qmldir it finds) -
    # the Qt trimming is done deterministically by the post-filters below.
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Qt modules with no import and no runtime load (see audit; do NOT
        # add PySide6.QtNetwork / PySide6.QtOpenGL here)
        "PySide6.QtTest", "PySide6.QtSql", "PySide6.QtXml", "PySide6.QtDBus",
        "PySide6.QtPrintSupport", "PySide6.QtDesigner", "PySide6.QtHelp",
        "PySide6.QtUiTools", "PySide6.QtAxContainer", "PySide6.QtBluetooth",
        "PySide6.QtNfc", "PySide6.QtNetworkAuth", "PySide6.QtSerialBus",
        "PySide6.QtSerialPort", "PySide6.QtStateMachine", "PySide6.QtScxml",
        "PySide6.QtSensors", "PySide6.QtPositioning", "PySide6.QtLocation",
        "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs",
        "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
        "PySide6.QtQuick3D", "PySide6.QtSpatialAudio",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
        "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras", "PySide6.Qt3DLogic",
        "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtQuickWidgets",
        "PySide6.QtQuickControls2", "PySide6.QtRemoteObjects",
        "PySide6.QtTextToSpeech", "PySide6.QtWebChannel", "PySide6.QtWebSockets",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineQuick",
        "PySide6.QtWebEngineWidgets", "PySide6.QtWebView", "PySide6.QtCanvasPainter",
        # Pillow: codecs/extensions unused by the app (lazy try/except imports)
        "PIL._webp", "PIL._imagingcms",
        # sqlite is never used by the code
        "sqlite3", "_sqlite3",
    ],
    noarchive=False,
)


# --------------------------------------------------------------- trimming
# Native-module audit (pefile import closure + EnumProcessModules runs over
# the venv + qmldir dependency walk) verified exactly what the app loads.
# The PySide6 hook of PyInstaller 6.15 collects ALL Qt modules/QML plugins,
# so trim the collected lists down to the audited manifest. LGPL note: all
# Qt DLLs stay separate replaceable files (onedir) - requirement of LGPLv3.

# Qt6 C++ libs: transitive closure (pefile) of the 8 PySide6 .pyd actually
# imported + the 11 QML plugins. QtNetwork/QtOpenGL load at runtime via
# PySide6.QtQml/QtQuick even though the code never imports them.
_QT6_KEEP = {
    'qt6core.dll', 'qt6gui.dll', 'qt6widgets.dll', 'qt6qml.dll', 'qt6quick.dll',
    'qt6svg.dll', 'qt6network.dll', 'qt6opengl.dll', 'qt6qmlmeta.dll',
    'qt6qmlmodels.dll', 'qt6qmlworkerscript.dll', 'qt6quickcontrols2.dll',
    'qt6quickcontrols2basic.dll', 'qt6quickcontrols2basicstyleimpl.dll',
    'qt6quickcontrols2impl.dll', 'qt6quickeffects.dll', 'qt6quicklayouts.dll',
    'qt6quickshapes.dll', 'qt6quicktemplates2.dll',
}

# PySide6 package root: binding .pyd, abi3 helpers, VC runtime, software GL
# fallback (kept for machines with broken GL drivers - the UI is shader-heavy).
_PYSIDE_ROOT_KEEP = {
    'qtcore.pyd', 'qtgui.pyd', 'qtwidgets.pyd', 'qtqml.pyd', 'qtquick.pyd',
    'qtsvg.pyd', 'qtnetwork.pyd', 'qtopengl.pyd',
    'pyside6.abi3.dll', 'pyside6qml.abi3.dll',
    'msvcp140.dll', 'msvcp140_1.dll', 'msvcp140_2.dll',
    'vcruntime140.dll', 'vcruntime140_1.dll',
    'opengl32sw.dll',
} | _QT6_KEEP

# Qt plugins: only the platform, the Windows style and the image codecs the
# app's PNG/ICO/SVG assets need.
_QT_PLUGINS_KEEP = {
    'platforms/qwindows.dll', 'styles/qmodernwindowsstyle.dll',
    'imageformats/qsvg.dll', 'imageformats/qico.dll',
    'iconengines/qsvgicon.dll',
}

# QML plugin directories: QML imports (QtQuick, QtQuick.Window,
# QtQuick.Controls.Basic, QtQuick.Effects, QtQuick.Layouts, QtQml) plus the
# qmldir 'depends' closure (QtQuick.Templates, QtQuick.Controls.impl,
# QtQuick.Controls.Basic.impl, QtQuick.Shapes). Only the exact directories,
# not their unlisted siblings (Dialogs/Fusion/Material/Particles/... are out).
_QML_DIRS_KEEP = {
    'pyside6/qml/qtqml',
    'pyside6/qml/qtquick',
    'pyside6/qml/qtquick/window',
    'pyside6/qml/qtquick/templates',
    'pyside6/qml/qtquick/controls',
    'pyside6/qml/qtquick/controls/basic',
    'pyside6/qml/qtquick/controls/basic/impl',
    'pyside6/qml/qtquick/controls/impl',
    'pyside6/qml/qtquick/effects',
    'pyside6/qml/qtquick/layouts',
    'pyside6/qml/qtquick/shapes',
}

# non-PySide junk found in the collected graph (see audit):
# - cv2 ffmpeg videoio: VideoCapture/VideoWriter unused, DLL never loaded
# - Qt-tls hook openssl-3 pair: this interpreter bundles OpenSSL 1.1
#   (libssl-1_1) which urllib.request needs; the 3-x pair is dead weight
# - Pillow codecs/extensions not imported by the app
_DROP_SUBSTR = ('opencv_videoio_ffmpeg',)
_DROP_BASENAMES = {
    'libssl-3-x64.dll', 'libcrypto-3-x64.dll',
    '_webp.cp310-win_amd64.pyd', '_imagingcms.cp310-win_amd64.pyd',
}


def _drop(entry):
    dest = entry[0].lower().replace('\\', '/')
    base = dest.rpartition('/')[2]
    dirname = dest.rpartition('/')[0]
    if any(s in dest for s in _DROP_SUBSTR) or base in _DROP_BASENAMES:
        return True
    if dest.startswith('pyside6/'):
        if '/plugins/' in dest:
            return dest.partition('plugins/')[2] not in _QT_PLUGINS_KEEP
        if '/qml/' in dest:
            return dirname not in _QML_DIRS_KEEP
        if '/translations/' in dest:
            return True  # own JSON i18n; Qt translations would only EN-ify dialogs
        if dest.count('/') > 1:
            return True  # any other PySide6 subdirectory (metatypes, qsb, ...)
        return base not in _PYSIDE_ROOT_KEEP
    return False


a.binaries = [b for b in a.binaries if not _drop(b)]
a.datas = [d for d in a.datas if not _drop(d)]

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
