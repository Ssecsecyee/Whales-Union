; Built from the tested portable package via build_setup.py.
#define Product "Whales Union"
#define AppExe "Whales Union.exe"
#if GetVersionNumbersString(Bundle + "\" + AppExe) != Version + ".0"
  #error Portable application version does not match VERSION
#endif

[Setup]
AppId=WhalesUnion.Notebook
AppName={#Product}
AppVersion={#Version}
AppPublisher={#Product}
VersionInfoVersion={#Version}.0
VersionInfoProductVersion={#Version}
VersionInfoDescription={#Product} Setup
DefaultDirName={localappdata}\Programs\{#Product}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile=..\ui\assets\icons\whales-union.ico
UninstallDisplayIcon={app}\{#AppExe}
OutputDir={#Destination}
OutputBaseFilename=Whales-Union-v{#Version}-windows-x64-Setup
Compression=lzma2/normal
SolidCompression=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Bundle}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#Product}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{userdesktop}\{#Product}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#StringChange(Product, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
