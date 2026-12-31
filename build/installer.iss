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

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
