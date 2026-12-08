#define MyAppName "Gestion Institucional - Control Documental"
#define MyAppVersion "1.0.0"

[Setup]
AppId={{A9152A46-6499-4BE8-A8EE-35A7EF03B94F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\GestionInstitucional
DefaultGroupName={#MyAppName}
UninstallDisplayIcon={app}\GestionInstitucional.exe
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputDir=.
OutputBaseFilename=Instalador_GestionInstitucional
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "dist\GestionInstitucional\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "database\local_auth.sql"; DestDir: "{app}\database"; Flags: ignoreversion
Source: "SFTP_SETUP.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "GMAIL_SETUP.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\GestionInstitucional.exe"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\GestionInstitucional.exe"

[Run]
Filename: "{app}\GestionInstitucional.exe"; Description: "Iniciar Gestion Institucional"; Flags: postinstall nowait skipifsilent
