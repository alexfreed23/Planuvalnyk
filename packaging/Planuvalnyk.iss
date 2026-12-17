; Інсталятор Planuvalnyk (Inno Setup 6/7). Збирається через build.py (передає /DAppVersion).
#ifndef AppVersion
  #define AppVersion "2.2.9"
#endif
#define AppName "Planuvalnyk"
#define AppExe "Planuvalnyk.exe"
#define AppPublisher "Oleksii Horbachevskyi"

[Setup]
; AppId — той самий, що в OHoLex: нова версія оновлює стару, а не встановлюється поруч
AppId={{45DDA3D0-DDB3-4594-94E3-45A9ED509045}
UsePreviousAppDir=no
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\Planuvalnyk
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; без прав адміністратора: ставиться в %LOCALAPPDATA%\Programs
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\installer_output
OutputBaseFilename=Planuvalnyk_Setup_{#AppVersion}
SetupIconFile=..\static\favicon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no
VersionInfoVersion={#AppVersion}

[Languages]
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Запускати разом з Windows (у треї, без вікна)"; GroupDescription: "Додатково:"

[Files]
Source: "..\dist\Planuvalnyk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; при оновленні прибрати файли попередньої збірки, яких у новій немає
Type: filesandordirs; Name: "{app}\_internal"
; стара назва програми (OHoLex, до 2.2.5): тека програми й ярлики. Дані в %APPDATA%\OHoLex не чіпаємо —
; програма сама копіює їх у %APPDATA%\Planuvalnyk під час першого запуску
Type: filesandordirs; Name: "{autopf}\OHoLex"
Type: files; Name: "{autoprograms}\OHoLex.lnk"
Type: files; Name: "{autodesktop}\OHoLex.lnk"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; той самий ключ, що й перемикач «Запускати з Windows» у меню трею
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Planuvalnyk"; ValueData: """{app}\{#AppExe}"" --tray"; Tasks: autostart
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Planuvalnyk"; Flags: uninsdeletevalue
; автозапуск старої назви
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "OHoLex"; Flags: deletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; зупинити Planuvalnyk у треї перед видаленням файлів
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "StopPlanuvalnyk"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { стара версія (OHoLex.exe) могла працювати в треї — зупинити, щоб замінити файли }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM OHoLex.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    if MsgBox('Видалити також УСІ ваші завдання, нотатки й вкладення Planuvalnyk?' + #13#10 + #13#10 +
              'Оберіть «Ні», якщо плануєте встановити програму знову — дані залишаться в' + #13#10 +
              ExpandConstant('{userappdata}\Planuvalnyk'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\Planuvalnyk'), True, True, True);
end;
