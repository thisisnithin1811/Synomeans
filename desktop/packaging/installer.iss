; Synomeans installer (Inno Setup 6). Built by packaging\build.ps1.
; Per-user install: no admin rights needed, like Grammarly / Discord / VS Code (user setup).
#define AppName "Synomeans"
#define AppVersion "1.0.0"
#ifndef DistDir
  #define DistDir "..\dist"
#endif

[Setup]
AppId={{8B2E6C1A-5F3D-4C7B-9E21-53594E4F4D45}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
AppComments=Meanings & synonyms for any word, in any app
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#DistDir}
OutputBaseFilename=SynomeansSetup
SetupIconFile=..\synomeans\assets\icon.ico
UninstallDisplayIcon={app}\Synomeans.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startup"; Description: "Start {#AppName} when Windows starts (recommended)"; GroupDescription: "Startup:"

[Files]
Source: "{#DistDir}\Synomeans\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Synomeans.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Synomeans.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; \
  ValueData: """{app}\Synomeans.exe"" --background"; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\Synomeans.exe"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Synomeans.exe"; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\{#AppName}"
