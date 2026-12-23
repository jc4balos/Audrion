[Setup]
AppId={{8C1F6E2A-5B0D-4C7E-9A53-2D7B1E6F4A90}
AppName=Audrion
UsePreviousGroup=no
AppVersion=1.0.0
; Per-user install: the app saves its data beside the .exe, so the folder must be writable.
DefaultDirName={localappdata}\Programs\Audrion
PrivilegesRequired=lowest
DefaultGroupName=Audrion
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\Audrion.exe
OutputDir=..\dist\installer
OutputBaseFilename=Audrion-Setup
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[InstallDelete]
Type: files; Name: "{app}\CueForge.exe"
Type: files; Name: "{userdesktop}\CueForge.lnk"
Type: filesandordirs; Name: "{userprograms}\CueForge"
Type: files; Name: "{app}\DJSoundConsole.exe"
Type: files; Name: "{userdesktop}\DJ Sound Console.lnk"
Type: filesandordirs; Name: "{userprograms}\DJ Sound Console"

[Files]
Source: "..\dist\Audrion\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Dirs]
Name: "{app}\music"
Name: "{app}\sounds"

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"

[Icons]
Name: "{group}\Audrion"; Filename: "{app}\Audrion.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Audrion"; Filename: "{app}\Audrion.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Audrion.exe"; Description: "Start Audrion"; Flags: nowait postinstall skipifsilent
