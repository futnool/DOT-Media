
#define AppName "DOT Media"
#define AppVersion "1.9.5"
#define AppPublisher "DOT Media"
#define AppExeName "DOT_Media.exe"

[Setup]
AppId={{A87D0B36-EE31-4B6B-A8ED-EBE27C0E14AD}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\DOT Media
DefaultGroupName=DOT Media
OutputDir=..\release
OutputBaseFilename=DOT-Media-Setup-v{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#AppExeName}
SetupIconFile=..\dot-icon.ico
VersionInfoVersion=1.9.5.0

[Files]
Source: "..\dist\DOT_Media\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\DOT Media"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\DOT Media"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Masaüstü kısayolu oluştur"; GroupDescription: "Ek görevler:"
