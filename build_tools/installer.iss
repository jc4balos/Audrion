[Setup]
AppId={{8C1F6E2A-5B0D-4C7E-9A53-2D7B1E6F4A90}
AppName=CueForge
UsePreviousGroup=no
AppVersion=1.0.0
; Per-user install: the app saves its data beside the .exe, so the folder must be writable.
DefaultDirName={localappdata}\Programs\CueForge
PrivilegesRequired=lowest
DefaultGroupName=CueForge
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\CueForge.exe
OutputDir=..\dist\installer
OutputBaseFilename=CueForge-Setup
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[InstallDelete]
Type: files; Name: "{app}\DJSoundConsole.exe"
Type: files; Name: "{userdesktop}\DJ Sound Console.lnk"
Type: filesandordirs; Name: "{userprograms}\DJ Sound Console"

[Files]
Source: "..\dist\CueForge\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Dirs]
Name: "{app}\music"
Name: "{app}\sounds"

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"

[Icons]
Name: "{group}\CueForge"; Filename: "{app}\CueForge.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\CueForge"; Filename: "{app}\CueForge.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\CueForge.exe"; Description: "Start CueForge"; Flags: nowait postinstall skipifsilent
