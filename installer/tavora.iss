; TAVORA-Setup.exe -- Inno Setup 6 script. Built by installer\build.ps1,
; which passes AppVersion and Payload (the staged files).
;
; Install, upgrade and repair are the same run: the files are copied, then
; installer\install.ps1 configures whatever is missing. Restaurant data
; (.env, instance\, logs\, the database, backups) is never in [Files], so
; neither an upgrade nor an uninstall can overwrite or delete it.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef AppNumVersion
  #define AppNumVersion "0.0.0.0"
#endif
#ifndef Payload
  #define Payload "..\build\installer\payload"
#endif

[Setup]
; Never change AppId: it is how an upgrade finds the existing installation.
AppId={{6F2B8C1E-4A7D-4E59-9B3C-2D8E5F1A7C40}
AppName=TAVORA Restaurant Management
AppVersion={#AppVersion}
VersionInfoVersion={#AppNumVersion}
AppPublisher=TAVORA
DefaultDirName={autopf}\TAVORA
DefaultGroupName=TAVORA
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename=TAVORA-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes
UninstallDisplayName=TAVORA Restaurant Management
CloseApplications=no

[Messages]
WelcomeLabel2=This installs TAVORA on this computer, which becomes the restaurant's server.%n%nOther tills, phones and the kitchen screen connect to it over the restaurant network; no internet is needed to trade.%n%nUpgrading? Your data and settings are kept, and a backup is taken first.

[InstallDelete]
; Old code goes before new code is copied, so a module deleted upstream
; cannot linger. Data folders are never listed here.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\migrations"
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\scripts"

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{app}\instance"; Flags: uninsneveruninstall
Name: "{app}\logs"; Flags: uninsneveruninstall

[INI]
Filename: "{app}\TAVORA.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:5000"
Filename: "{app}\Connect a device.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost/device-setup"

[Icons]
Name: "{autodesktop}\TAVORA"; Filename: "{app}\TAVORA.url"
Name: "{group}\TAVORA"; Filename: "{app}\TAVORA.url"
Name: "{group}\Connect a device (certificate)"; Filename: "{app}\Connect a device.url"
Name: "{group}\Repair or reconfigure TAVORA"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-ExecutionPolicy Bypass -File ""{app}\installer\install.ps1"""; WorkingDir: "{app}"
Name: "{group}\Logs folder"; Filename: "{app}\logs"
Name: "{group}\Guides"; Filename: "{app}\docs\guides"

[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-ExecutionPolicy Bypass -File ""{app}\installer\install.ps1"""; WorkingDir: "{app}"; StatusMsg: "Configuring TAVORA (a console window will ask a few questions)..."; Flags: waituntilterminated

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-ExecutionPolicy Bypass -File ""{app}\installer\uninstall.ps1"""; RunOnceId: "TavoraUninstall"; Flags: runhidden waituntilterminated

[UninstallDelete]
; Program code only (Python adds cache files the installer does not know of).
; Data folders are never listed here.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\migrations"
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\scripts"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: files; Name: "{app}\TAVORA.url"
Type: files; Name: "{app}\Connect a device.url"

[Code]
// An upgrade must stop the running service first: Windows will not let a
// running python.exe be replaced.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
  Wrapper: String;
begin
  Result := '';
  Wrapper := ExpandConstant('{app}\TavoraService.exe');
  if FileExists(Wrapper) then
    Exec(Wrapper, 'stop', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function InitializeUninstall(): Boolean;
begin
  // Suppressible, so an unattended uninstall (/VERYSILENT /SUPPRESSMSGBOXES) does not wait forever.
  Result := SuppressibleMsgBox('This removes the TAVORA program and its Windows service.' + #13#10#13#10 +
    'Your restaurant data is KEPT: the database, settings (.env), certificates, logs and backups. ' +
    'To remove those too, follow "Removing all data" in the Update and uninstall guide.' + #13#10#13#10 +
    'Continue?', mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;
