#define AppName "DOT Media"
#define AppVersion "2.1.1"
#define AppExe "DOT_Media.exe"
[Setup]
AppId={{B91A7642-18A2-46E5-BF34-7992A36E3C9A}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName=DOT Media {#AppVersion}
AppPublisher=DOT Media
DefaultDirName={autopf}\DOT Media
DefaultGroupName=DOT Media
DisableProgramGroupPage=yes
OutputDir=..\release
OutputBaseFilename=DOT-Media-Setup-v{#AppVersion}
SetupIconFile=..\dot-icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=2.1.1.0
VersionInfoDescription=DOT Media Windows Installer
[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
[Tasks]
Name: "desktopicon"; Description: "Masaüstü kısayolu oluştur"; GroupDescription: "Ek seçenekler:"; Flags: checkedonce
[Files]
Source: "..\dist\DOT_Media\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\DOT Media"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"
Name: "{autodesktop}\DOT Media"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
[Run]
Filename: "{app}\{#AppExe}"; Description: "DOT Media uygulamasını şimdi başlat"; Flags: nowait postinstall skipifsilent
[UninstallDelete]
; Kullanıcının İndirilenler\DOT içeriğine dokunulmaz.
