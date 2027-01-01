# Spectr aLED 1.1 — source release

Application source code and build configuration for the Spectr aLED 1.1 release.
Distributed under the Apache License 2.0 (see `LICENSE`); bundled third-party
components remain under their own licenses (see `LICENSES\` and
`LICENSES\THIRD-PARTY-NOTICES.txt`).

## Layout

| Path              | Contents                                                        |
|-------------------|-----------------------------------------------------------------|
| `script\`         | Python application code, QML UI, shaders, styles, resources     |
| `dll\`            | Native C++ sources (capture bridge, processor) + CMake config   |
| `img\`            | Application images and icons                                    |
| `build\`          | PyInstaller specs + Inno Setup installer script                 |
| `LICENSES\`       | License texts, NOTICE, third-party notices, source-access terms |
| `requirements\`   | Pinned Python dependencies                                      |
| `tests\`, `tools\`| Test suite and asset/code generators                            |

## Prerequisites

- Windows x64, Python 3.10
- MSVC toolchain (Visual Studio Build Tools) with CMake >= 3.15 — native DLLs
- Inno Setup 6 or 7 — installer packaging
- Python dependencies from `requirements\requirements.txt`
  (the Qt build requires PySide6 6.11.2; see `LICENSES\SOURCE_ACCESS.md`)

## Build

1. Create the environment: `run_venv.bat` (manages the local venv via
   `venv_manager.py`) or manually:
   `python -m venv venv && venv\Scripts\pip install -r requirements\requirements.txt`
2. Full release chain: `build_setup.bat` — it runs, in order:
   - `build_dlls_cmake.bat` — builds `dll\capture_bridge.dll` and
     `dll\spectr_proc.dll` via CMake (per-target `dll\build_*_dll.bat` cl
     scripts are also provided),
   - PyInstaller `build\Spectr_aLED.spec` (onedir) -> `dist\Spectr_aLED\`,
   - Inno Setup `build\installer.iss` -> `dist\Spectr_aLED_Setup.exe`
     (copied next to the script),
   - `SHA256SUMS.txt` checksums next to each installer EXE.

## License / source access

LGPL/GPL component sources and the source-access offer:
`LICENSES\SOURCE_ACCESS.md`.
