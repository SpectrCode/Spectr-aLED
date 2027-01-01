; Inno Setup script for the Spectr_aLED installer.
; Invoked by build_setup.bat: ISCC build\installer.iss
; Payload: the PyInstaller onedir folder dist\Spectr_aLED (built in step 2).
; Output: dist\Spectr_aLED_Setup.exe

#define MyAppName "Spectr_aLED"
#define MyAppVersion "1.1"
#define MyAppPublisher "Spectr_aLED Team"
#define MyAppExeName "Spectr_aLED.exe"

[Setup]
AppId={{F745C2CC-4B21-4F50-8FBD-B78EF4C218A0}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#MyAppName}
OutputDir=..\dist
OutputBaseFilename=Spectr_aLED_Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\img\ico.ico
Uninstallable=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Spectr_aLED\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; License-compliance bundle: full texts under {app}\LICENSES; the NOTICE file,
; the third-party notices and the Apache license text (renamed LICENSE) at the
; install root (NOTICE and the notices file are excluded from the LICENSES
; copy so nothing ships twice).
Source: "..\LICENSES\*"; DestDir: "{app}\LICENSES"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "NOTICE,THIRD-PARTY-NOTICES.txt"
Source: "..\LICENSES\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSES\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSES\Apache-2.0.txt"; DestName: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
; NOTE: if a EULA/LicenseFile is ever added, it MUST NOT restrict LGPL rights
; over Qt/pystray (see LICENSES\THIRD-PARTY-NOTICES.txt, LGPLv3 s.4).

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
