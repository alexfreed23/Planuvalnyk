; Інсталятор OHoLex (Inno Setup 6/7). Збирається через build.py (передає /DAppVersion).
#ifndef AppVersion
  #define AppVersion "2.2.2"
#endif
#define AppName "OHoLex"
#define AppExe "OHoLex.exe"
#define AppPublisher "Oleksii Horbachevskyi"

[Setup]
AppId={{45DDA3D0-DDB3-4594-94E3-45A9ED509045}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\OHoLex
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; без прав адміністратора: ставиться в %LOCALAPPDATA%\Programs
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\installer_output
OutputBaseFilename=OHoLex_Setup_{#AppVersion}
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
Source: "..\dist\OHoLex\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; при оновленні прибрати файли попередньої збірки, яких у новій немає
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; той самий ключ, що й перемикач «Запускати з Windows» у меню трею
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "OHoLex"; ValueData: """{app}\{#AppExe}"" --tray"; Tasks: autostart
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "OHoLex"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; зупинити OHoLex у треї перед видаленням файлів
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "StopOHoLex"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    if MsgBox('Видалити також УСІ ваші завдання, нотатки й вкладення OHoLex?' + #13#10 + #13#10 +
              'Оберіть «Ні», якщо плануєте встановити програму знову — дані залишаться в' + #13#10 +
              ExpandConstant('{userappdata}\OHoLex'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\OHoLex'), True, True, True);
end;
