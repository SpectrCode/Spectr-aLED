# Source Code Access — LGPLv3 / GPLv3 Section 6(d)

This document describes how to obtain the corresponding source code for the LGPL-licensed components distributed with Spectr aLED.

## 1. Distribution Method

Spectr aLED is distributed exclusively through network downloads via GitHub Releases.

The distribution method described here follows:

- GNU LGPL v3, Section 4(d)(0).
- GNU GPL v3, Section 6(d) — Internet distribution.

The corresponding source code is offered through the same GitHub Release as the binary installer, free of charge.

## 2. Designated Distribution Location

**Spectr aLED v1.1:**

https://github.com/SpectrCode/Spectr-aLED/releases/tag/1.1

The binary installer and corresponding source archives are provided as downloadable assets of this release.

## 3. Corresponding Source

The corresponding source code for LGPL-licensed
components distributed with Spectr aLED is available
through the official upstream Git repositories. The
distributed binaries correspond to the unmodified
upstream sources pinned to the release tags below.

Qt — qtbase (Qt6Core, Qt6Gui, Qt6Widgets, Qt6Network, Qt6OpenGL, Qt6Svg) — 6.11.2:

- [Browse source](https://github.com/qt/qtbase/tree/v6.11.2)
- [Download ZIP](https://github.com/qt/qtbase/archive/refs/tags/v6.11.2.zip)

Qt — qtdeclarative (Qt6Qml, Qt6QmlMeta, Qt6QmlModels, Qt6QmlWorkerScript, Qt6Quick, Qt6QuickTemplates2, Qt6QuickControls2, Qt6QuickEffects, Qt6QuickLayouts, Qt6QuickShapes and QML modules) — 6.11.2:

- [Browse source](https://github.com/qt/qtdeclarative/tree/v6.11.2)
- [Download ZIP](https://github.com/qt/qtdeclarative/archive/refs/tags/v6.11.2.zip)

PySide6 / Shiboken6 (Qt for Python) — 6.11.2:

- [Release tag](https://github.com/pyside/pyside-setup/releases/tag/v6.11.2)
- [PySide6 sources](https://github.com/pyside/pyside-setup/tree/v6.11.2/sources/pyside6)
- [Shiboken6 sources](https://github.com/pyside/pyside-setup/tree/v6.11.2/sources/shiboken6)
- [Download ZIP (superproject)](https://github.com/pyside/pyside-setup/archive/refs/tags/v6.11.2.zip)

pystray — 0.19.5:

- [Browse source](https://github.com/moses-palmer/pystray/tree/v0.19.5)
- [Download ZIP](https://github.com/moses-palmer/pystray/archive/refs/tags/v0.19.5.zip)

Each repository/tag above contains the corresponding
source code for the exact distributed version. No
modifications or patches were applied to the LGPL
components; the distributed binaries were built from
these unmodified upstream sources.

The repositories are official upstream/mirror
repositories of the respective projects (github.com/qt
and github.com/pyside are the official read-only
mirrors of code.qt.io). They are publicly accessible
and support Git cloning and source downloading without
registration or additional payment.

Note: pyside-setup is a Git superproject; its PySide6
and Shiboken6 sources are pinned as submodules under
`sources/pyside6` and `sources/shiboken6` at the
v6.11.2 tag shown above. To obtain the complete
sources, clone with `git clone --recurse-submodules
https://github.com/pyside/pyside-setup and check out
tag `v6.11.2`.

The source repository links are provided alongside
the binary installer:

https://github.com/SpectrCode/Spectr-aLED/releases

## 4. Corresponding Application Code

In accordance with LGPLv3 Section 4(d)(0), the corresponding application code is provided in a form suitable for recombining or relinking the application with a modified version of the LGPL-covered libraries.

The complete Spectr aLED application source code is available under Apache License 2.0:

https://github.com/SpectrCode/Spectr-aLED

The source repository includes the application code and relevant build configuration, including Python, QML, C++ components, CMake configuration and PyInstaller build specifications.

Build instructions and the necessary dependency configuration are available in the repository.

## 5. Availability and Cost

All corresponding source archives are provided free of charge.

The corresponding source code is made available through the official upstream repositories linked in Section 3

The project maintainers will keep the corresponding source archives available for as long as the corresponding binary version is distributed, as required by GNU GPL v3 Section 6(d).

If a source archive is moved to another server, clear download instructions and equivalent access must be maintained alongside the binary distribution.

## 6. License Notices

The application installation includes the applicable license texts and third-party notices:

- `LICENSES\LGPL-3.0-only.txt`
- `LICENSES\GPL-3.0-only.txt`
- `THIRD-PARTY-NOTICES.txt`

The application also identifies the use of LGPL-licensed components and provides directions to the applicable license texts.

Third-party components remain subject to their respective licenses.

## 7. Written Offer

A separate written offer under GNU GPL v3 Section 6(b) is not used for this distribution method.

Instead, Spectr aLED provides network access to the corresponding source code under GNU GPL v3 Section 6(d), as referenced by LGPLv3 Section 4(d)(0).

The corresponding source code is offered through the designated distribution location at no additional charge.

## 8. License References

GNU Lesser General Public License v3:

https://www.gnu.org/licenses/lgpl-3.0.html

GNU General Public License v3:

https://www.gnu.org/licenses/gpl-3.0.html

Qt for Python — Licensing Information:

https://doc.qt.io/qtforpython-6/licenses.html

---

Spectr aLED application code is distributed under the Apache License 2.0. The licenses of bundled third-party components remain applicable to those components.