#define MyAppName "Clinostat Controller"
#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif
#define MyAppPublisher "Seunghun Lee"
#define MyAppURL "https://github.com/SeunghunLee0725/kims_clinostat"
#define MyAppExeName "ClinostatController.exe"
#ifndef MyDistDir
  #define MyDistDir "..\\dist\\ClinostatController"
#endif

[Setup]
AppId={{7A573C62-62D3-4D25-9E22-8A7C32A4B641}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\Clinostat Controller
DefaultGroupName=Clinostat Controller
DisableProgramGroupPage=yes
LicenseFile=
PrivilegesRequired=admin
OutputDir=..\installer_output
OutputBaseFilename=ClinostatController-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#MyDistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Clinostat Controller"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Clinostat Controller"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Clinostat Controller"; Flags: nowait postinstall skipifsilent
