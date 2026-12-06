; ClipVault installer (Inno Setup 6). build.bat compiles this after PyInstaller.
#define AppVersion "1.0.0"

[Setup]
AppId={{6F1C2A57-3D7B-4C1E-9E1A-C11B7A0C11B7}
AppName=ClipVault
AppVersion={#AppVersion}
AppPublisher=Orhan Doğan Kaplan
AppPublisherURL=https://github.com/orhandogankaplan
DefaultDirName={localappdata}\Programs\ClipVault
DefaultGroupName=ClipVault
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ClipVault-Setup
SetupIconFile=..\build\ClipVault.ico
UninstallDisplayIcon={app}\ClipVault.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "autostart"; Description: "Start ClipVault when Windows starts"

[Files]
Source: "..\dist\ClipVault\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ClipVault"; Filename: "{app}\ClipVault.exe"
Name: "{autodesktop}\ClipVault"; Filename: "{app}\ClipVault.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ClipVault"; ValueData: """{app}\ClipVault.exe"" --background"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\ClipVault.exe"; Description: "Open ClipVault now"; Flags: nowait postinstall skipifsilent
