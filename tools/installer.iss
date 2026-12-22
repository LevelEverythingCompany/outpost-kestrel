; Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
; SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
; Inno Setup script. Built by tools/build_release.py, which passes /DSRC (the release folder) and /DOUT.
; Installs for the current user only (no admin prompt), into %LocalAppData%\Programs, so the game can
; write its saves and download its AI model next to itself.

#define AppName "Outpost Kestrel"
#define AppVersion "1.0.0"

[Setup]
AppId={{6F1C2B7E-4A0D-4C55-9C2E-0B7A9E1D3F42}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=The Level Everything Company
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
LicenseFile={#SRC}\LICENSE
OutputDir={#OUT}
OutputBaseFilename=Outpost Kestrel Setup {#AppVersion}
SetupIconFile={#SRC}\icon.ico
UninstallDisplayIcon={app}\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Make a Desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SRC}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\Outpost Kestrel.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\Outpost Kestrel.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\Outpost Kestrel.pyw"""; WorkingDir: "{app}"; Description: "Play Outpost Kestrel now"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; the AI model the game downloaded (2.7 GB) and its logs go too; saves stay unless the player deletes the folder
Type: filesandordirs; Name: "{app}\ai\models"
Type: files; Name: "{app}\*.log"
Type: filesandordirs; Name: "{app}\__pycache__"
