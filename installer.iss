#ifexist "app_meta.iss"
  #include "app_meta.iss"
#else
  #define AppName "Cheating Mommy"
  #define AppVersion "1.2.1"
#endif

[Setup]
AppId={{B9D7A4E2-6C51-4F8B-9A3E-2D4E1F8C7A01}}
AppName={#AppName}
AppVersion={#AppVersion}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputBaseFilename={#AppName}_{#AppVersion}_installer
WizardStyle=modern
ShowLanguageDialog=yes
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
CloseApplicationsFilter=*.exe
Uninstallable=IsUninstallable

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
english.DesktopShortcutsGroup=Desktop shortcuts:
russian.DesktopShortcutsGroup=Ярлыки на рабочем столе:
english.AdditionalToolsGroup=Additional tools (Desktop shortcuts):
russian.AdditionalToolsGroup=Дополнительные утилиты (ярлыки на рабочем столе):
english.TaskUpdateCreds=Update Credentials (CLI login)
russian.TaskUpdateCreds=Update Credentials (вход через консоль)
english.TaskHotkeys=Hotkey Configuration (CLI)
russian.TaskHotkeys=Настройка горячих клавиш (CLI)
english.TaskCrop=Crop Region (CLI)
russian.TaskCrop=Область захвата экрана (CLI)
english.TaskFixConfig=Fix Configuration (CLI)
russian.TaskFixConfig=Исправление конфигурации (CLI)
english.TaskMommyTool=Mommy Tool (Device Server)
russian.TaskMommyTool=Mommy Tool (сервер устройства)
english.LaunchLauncher=Launch {#AppName} Launcher
russian.LaunchLauncher=Запустить {#AppName} Launcher
english.ModePageTitle=Install Mode
russian.ModePageTitle=Режим установки
english.ModePageDesc=Choose how you want to install {#AppName}.
russian.ModePageDesc=Выберите способ установки {#AppName}.
english.ModeDefault=Default (Recommended)
russian.ModeDefault=Стандартная (рекомендуется)
english.ModePortable=Portable (USB Flash Drive)
russian.ModePortable=Портативная (USB-флешка)
english.ModeAdvanced=Advanced
russian.ModeAdvanced=Расширенная
english.ModeInfoDefault=Default: installs into standard Windows folders.
russian.ModeInfoDefault=Стандартная: установка в обычные папки Windows.
english.ModeInfoPortable=Portable (USB): keeps all data self-contained for plug-and-play use across PCs.
russian.ModeInfoPortable=Портативная (USB): все данные хранятся рядом с программой для запуска с флешки на любом ПК.
english.ModeInfoAdvanced=Advanced: lets you choose installation and data directories manually.
russian.ModeInfoAdvanced=Расширенная: позволяет вручную выбрать папки для программы и данных.
english.DataDirTitle=Data Location
russian.DataDirTitle=Папка данных
english.DataDirDesc=Choose where app data will be stored
russian.DataDirDesc=Выберите, где будут храниться данные приложения
english.DataDirSubDesc=Select the directory for credentials and bundled tesseract files.
russian.DataDirSubDesc=Укажите папку для учётных данных и встроенных файлов Tesseract.

[Dirs]
Name: "{app}"; Permissions: users-modify; Check: IsAdminInstallMode

[Files]
; Main app folder
Source: "dist\{#AppName}.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\{#AppName}_console.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\Mommy Tool.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\{#AppName} Launcher.exe"; DestDir: "{app}"; Flags: ignoreversion
#ifexist "dist\config_default.json"
Source: "dist\config_default.json"; DestDir: "{app}"; DestName: "config.json"; Flags: ignoreversion onlyifdoesntexist
#else
Source: "config.json"; DestDir: "{app}"; DestName: "config.json"; Flags: ignoreversion onlyifdoesntexist
#endif
Source: "config_guide.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "tools\crop_region.exe"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "tools\update_credentials.exe"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "tools\hotkey_configuration.exe"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "tools\fix_config.exe"; DestDir: "{app}\tools"; Flags: ignoreversion

; Tesseract to AppData
Source: "tesseract\*"; DestDir: "{code:GetDataDir}\tesseract"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "credentials_template.txt"; DestDir: "{code:GetDataDir}"; DestName: "credentials.mommyfile"; Flags: ignoreversion onlyifdoesntexist uninsneveruninstall

[Tasks]
Name: "desktop_launcher"; Description: "{#AppName} Launcher"; GroupDescription: "{cm:DesktopShortcutsGroup}"; Check: IsNotPortableInstall
Name: "desktop_main"; Description: "{#AppName}"; GroupDescription: "{cm:DesktopShortcutsGroup}"; Check: IsNotPortableInstall
Name: "desktop_update"; Description: "{cm:TaskUpdateCreds}"; GroupDescription: "{cm:AdditionalToolsGroup}"; Flags: unchecked; Check: IsNotPortableInstall
Name: "desktop_hotkeys"; Description: "{cm:TaskHotkeys}"; GroupDescription: "{cm:AdditionalToolsGroup}"; Flags: unchecked; Check: IsNotPortableInstall
Name: "desktop_crop"; Description: "{cm:TaskCrop}"; GroupDescription: "{cm:AdditionalToolsGroup}"; Flags: unchecked; Check: IsNotPortableInstall
Name: "desktop_fix"; Description: "{cm:TaskFixConfig}"; GroupDescription: "{cm:AdditionalToolsGroup}"; Flags: unchecked; Check: IsNotPortableInstall
Name: "desktop_mommy_tool"; Description: "{cm:TaskMommyTool}"; GroupDescription: "{cm:AdditionalToolsGroup}"; Flags: unchecked; Check: IsNotPortableInstall

[Icons]
Name: "{group}\{#AppName} Launcher"; Filename: "{app}\{#AppName} Launcher.exe"; Check: IsNotPortableInstall
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Check: IsNotPortableInstall
Name: "{group}\{#AppName} Console"; Filename: "{app}\{#AppName}_console.exe"; Check: IsNotPortableInstall
Name: "{group}\Mommy Tool"; Filename: "{app}\Mommy Tool.exe"; Check: IsNotPortableInstall
Name: "{group}\Additional Tools\Update Credentials"; Filename: "{app}\tools\update_credentials.exe"; Check: IsNotPortableInstall
Name: "{group}\Additional Tools\Hotkey Configuration"; Filename: "{app}\tools\hotkey_configuration.exe"; Check: IsNotPortableInstall
Name: "{group}\Additional Tools\Crop Region"; Filename: "{app}\tools\crop_region.exe"; Check: IsNotPortableInstall
Name: "{group}\Additional Tools\Fix Configuration"; Filename: "{app}\tools\fix_config.exe"; Check: IsNotPortableInstall
Name: "{autodesktop}\{#AppName} Launcher"; Filename: "{app}\{#AppName} Launcher.exe"; Tasks: desktop_launcher; Check: IsNotPortableInstall
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktop_main; Check: IsNotPortableInstall
Name: "{autodesktop}\Update Credentials"; Filename: "{app}\tools\update_credentials.exe"; Tasks: desktop_update; Check: IsNotPortableInstall
Name: "{autodesktop}\Hotkey Configuration"; Filename: "{app}\tools\hotkey_configuration.exe"; Tasks: desktop_hotkeys; Check: IsNotPortableInstall
Name: "{autodesktop}\Crop Region"; Filename: "{app}\tools\crop_region.exe"; Tasks: desktop_crop; Check: IsNotPortableInstall
Name: "{autodesktop}\Fix Configuration"; Filename: "{app}\tools\fix_config.exe"; Tasks: desktop_fix; Check: IsNotPortableInstall
Name: "{autodesktop}\Mommy Tool"; Filename: "{app}\Mommy Tool.exe"; Tasks: desktop_mommy_tool; Check: IsNotPortableInstall

[Run]
Filename: "{app}\{#AppName} Launcher.exe"; Description: "{cm:LaunchLauncher}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\data_dir.txt"
Type: files; Name: "{app}\launcher_config.json"
Type: files; Name: "{app}\portable.flag"

[Code]
var
  ModePage: TWizardPage;
  DefaultRadio: TRadioButton;
  PortableRadio: TRadioButton;
  AdvancedRadio: TRadioButton;
  ModeInfoLabel: TLabel;
  DataDirPage: TInputDirWizardPage;
  ChosenDataDir: string;

function GetDriveTypeW(lpRootPathName: string): Cardinal;
  external 'GetDriveTypeW@kernel32.dll stdcall';

function FindFirstRemovableDrive(): string;
var
  I: Integer;
  Root: string;
begin
  Result := '';
  for I := Ord('D') to Ord('Z') do
  begin
    Root := Chr(I) + ':\';
    if GetDriveTypeW(Root) = 2 then
    begin
      Result := Chr(I) + ':';
      Exit;
    end;
  end;
end;

function IsAdvancedInstall: Boolean;
begin
  Result := Assigned(AdvancedRadio) and AdvancedRadio.Checked;
end;

function IsPortableInstall: Boolean;
begin
  Result := Assigned(PortableRadio) and PortableRadio.Checked;
end;

function IsNotPortableInstall: Boolean;
begin
  Result := not IsPortableInstall;
end;

function IsUninstallable: Boolean;
begin
  Result := not IsPortableInstall;
end;

function GetDataDir(Param: string): string;
begin
  if IsPortableInstall then
    Result := ExpandConstant('{app}\data')
  else if ChosenDataDir = '' then
    Result := ExpandConstant('{userappdata}\{#AppName}')
  else
    Result := ChosenDataDir;
end;

procedure InitializeWizard;
begin
  ModePage := CreateCustomPage(
    wpWelcome,
    CustomMessage('ModePageTitle'),
    CustomMessage('ModePageDesc')
  );

  DefaultRadio := TRadioButton.Create(ModePage);
  DefaultRadio.Parent := ModePage.Surface;
  DefaultRadio.Left := ScaleX(0);
  DefaultRadio.Top := ScaleY(8);
  DefaultRadio.Width := ModePage.SurfaceWidth;
  DefaultRadio.Caption := CustomMessage('ModeDefault');
  DefaultRadio.Checked := True;

  PortableRadio := TRadioButton.Create(ModePage);
  PortableRadio.Parent := ModePage.Surface;
  PortableRadio.Left := ScaleX(0);
  PortableRadio.Top := ScaleY(32);
  PortableRadio.Width := ModePage.SurfaceWidth;
  PortableRadio.Caption := CustomMessage('ModePortable');

  AdvancedRadio := TRadioButton.Create(ModePage);
  AdvancedRadio.Parent := ModePage.Surface;
  AdvancedRadio.Left := ScaleX(0);
  AdvancedRadio.Top := ScaleY(56);
  AdvancedRadio.Width := ModePage.SurfaceWidth;
  AdvancedRadio.Caption := CustomMessage('ModeAdvanced');

  ModeInfoLabel := TLabel.Create(ModePage);
  ModeInfoLabel.Parent := ModePage.Surface;
  ModeInfoLabel.AutoSize := False;
  ModeInfoLabel.WordWrap := True;
  ModeInfoLabel.Left := ScaleX(0);
  ModeInfoLabel.Top := ScaleY(92);
  ModeInfoLabel.Width := ModePage.SurfaceWidth;
  ModeInfoLabel.Height := ScaleY(130);
  ModeInfoLabel.Anchors := [akLeft, akTop, akRight];
  ModeInfoLabel.Caption :=
    CustomMessage('ModeInfoDefault') + #13#10 + #13#10 +
    CustomMessage('ModeInfoPortable') + #13#10 + #13#10 +
    CustomMessage('ModeInfoAdvanced');

  DataDirPage := CreateInputDirPage(
    wpSelectDir,
    CustomMessage('DataDirTitle'),
    CustomMessage('DataDirDesc'),
    CustomMessage('DataDirSubDesc'),
    False,
    ''
  );
  DataDirPage.Add('');
  DataDirPage.Values[0] := ExpandConstant('{userappdata}\{#AppName}');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if PageID = wpSelectDir then
    Result := (not IsAdvancedInstall) and (not IsPortableInstall)
  else if Assigned(DataDirPage) and (PageID = DataDirPage.ID) then
    Result := not IsAdvancedInstall
  else if (PageID = wpSelectProgramGroup) or (PageID = wpSelectTasks) then
    Result := IsPortableInstall;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  UsbDrive: string;
begin
  Result := True;
  if CurPageID = ModePage.ID then
  begin
    if IsPortableInstall then
    begin
      UsbDrive := FindFirstRemovableDrive();
      if UsbDrive <> '' then
        WizardForm.DirEdit.Text := UsbDrive + '\{#AppName}'
      else
        WizardForm.DirEdit.Text := ExpandConstant('{userdesktop}\{#AppName} Portable');
      ChosenDataDir := '';
    end
    else if not IsAdvancedInstall then
    begin
      WizardForm.DirEdit.Text := ExpandConstant('{autopf}\{#AppName}');
      ChosenDataDir := ExpandConstant('{userappdata}\{#AppName}');
    end;
  end
  else if Assigned(DataDirPage) and (CurPageID = DataDirPage.ID) then
  begin
    ChosenDataDir := DataDirPage.Values[0];
  end;
end;

procedure MigrateLegacyInstallIfPresent();
var
  LegacySubKey: string;
  RootKeys: array[0..2] of Integer;
  NeedRunAs: array[0..2] of Boolean;
  I: Integer;
  MatchedRoot: Integer;
  RunAsAdmin: Boolean;
  UninsPath: string;
  OldAppDir: string;
  NewAppDir: string;
  OldDataDir: string;
  NewDataDir: string;
  RawHint: AnsiString;
  HintText: string;
  BakCreds, BakCfg, BakLauncher: string;
  HasCredsBak, HasCfgBak, HasLauncherBak: Boolean;
  ErrCode: Integer;
begin
  LegacySubKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppName}_is1';
  RootKeys[0] := HKLM32;
  NeedRunAs[0] := True;
  RootKeys[1] := HKLM64;
  NeedRunAs[1] := True;
  RootKeys[2] := HKCU;
  NeedRunAs[2] := False;

  MatchedRoot := 0;
  RunAsAdmin := False;
  UninsPath := '';
  OldAppDir := '';

  for I := 0 to 2 do
  begin
    if RegQueryStringValue(RootKeys[I], LegacySubKey, 'UninstallString', UninsPath) then
    begin
      MatchedRoot := RootKeys[I];
      RunAsAdmin := NeedRunAs[I];
      RegQueryStringValue(MatchedRoot, LegacySubKey, 'InstallLocation', OldAppDir);
      Break;
    end;
  end;

  UninsPath := Trim(RemoveQuotes(UninsPath));
  if (UninsPath = '') or (not FileExists(UninsPath)) then
    Exit;

  OldAppDir := RemoveBackslashUnlessRoot(Trim(RemoveQuotes(OldAppDir)));
  if OldAppDir = '' then
    OldAppDir := RemoveBackslashUnlessRoot(ExtractFileDir(UninsPath));

  NewAppDir := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  if CompareText(OldAppDir, NewAppDir) = 0 then
    Exit;

  OldDataDir := ExpandConstant('{userappdata}\{#AppName}');
  if FileExists(AddBackslash(OldAppDir) + 'data_dir.txt') and
     LoadStringFromFile(AddBackslash(OldAppDir) + 'data_dir.txt', RawHint) then
  begin
    HintText := Trim(string(RawHint));
    if HintText <> '' then
    begin
      if Pos(':', HintText) > 0 then
        OldDataDir := RemoveBackslashUnlessRoot(HintText)
      else
        OldDataDir := RemoveBackslashUnlessRoot(AddBackslash(OldAppDir) + HintText);
    end;
  end;

  HasCredsBak := False;
  HasCfgBak := False;
  HasLauncherBak := False;
  BakCreds := ExpandConstant('{tmp}\legacy_creds.bak');
  BakCfg := ExpandConstant('{tmp}\legacy_config.bak');
  BakLauncher := ExpandConstant('{tmp}\legacy_launcher_cfg.bak');

  if FileExists(AddBackslash(OldDataDir) + 'credentials.mommyfile') then
    HasCredsBak := CopyFile(AddBackslash(OldDataDir) + 'credentials.mommyfile', BakCreds, False);
  if FileExists(AddBackslash(OldAppDir) + 'config.json') then
    HasCfgBak := CopyFile(AddBackslash(OldAppDir) + 'config.json', BakCfg, False);
  if FileExists(AddBackslash(OldAppDir) + 'launcher_config.json') then
    HasLauncherBak := CopyFile(AddBackslash(OldAppDir) + 'launcher_config.json', BakLauncher, False);

  if RunAsAdmin then
    ShellExec('runas', UninsPath, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_SHOWNORMAL, ewWaitUntilTerminated, ErrCode)
  else
    ShellExec('', UninsPath, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_SHOWNORMAL, ewWaitUntilTerminated, ErrCode);

  NewDataDir := RemoveBackslashUnlessRoot(GetDataDir(''));
  if HasCredsBak then
  begin
    ForceDirectories(NewDataDir);
    if not FileExists(AddBackslash(NewDataDir) + 'credentials.mommyfile') then
      CopyFile(BakCreds, AddBackslash(NewDataDir) + 'credentials.mommyfile', False);
  end;
  if HasCfgBak then
  begin
    ForceDirectories(NewAppDir);
    if not FileExists(AddBackslash(NewAppDir) + 'config.json') then
      CopyFile(BakCfg, AddBackslash(NewAppDir) + 'config.json', False);
  end;
  if HasLauncherBak then
  begin
    ForceDirectories(NewAppDir);
    if not FileExists(AddBackslash(NewAppDir) + 'launcher_config.json') then
      CopyFile(BakLauncher, AddBackslash(NewAppDir) + 'launcher_config.json', False);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  AppDir: string;
  DataDir: string;
  HintValue: string;
  DataDirFile: string;
  DriveRoot: string;
begin
  // Auto-uninstall legacy pre-AppId installs while preserving credentials and configs
  if (CurStep = ssInstall) and (not IsPortableInstall) then
    MigrateLegacyInstallIfPresent();

  if CurStep = ssPostInstall then
  begin
    AppDir := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
    DataDir := RemoveBackslashUnlessRoot(GetDataDir(''));
    DataDirFile := ExpandConstant('{app}\data_dir.txt');

    if IsPortableInstall then
    begin
      HintValue := 'data';
      SaveStringToFile(ExpandConstant('{app}\portable.flag'), 'portable' + #13#10, False);
    end
    else
    begin
      if (Length(DataDir) > Length(AppDir) + 1) and
         (CompareText(Copy(DataDir, 1, Length(AppDir) + 1), AppDir + '\') = 0) then
        HintValue := Copy(DataDir, Length(AppDir) + 2, MaxInt)
      else
        HintValue := DataDir;

      DriveRoot := ExtractFileDrive(AppDir) + '\';
      if (Length(DriveRoot) = 3) and (GetDriveTypeW(DriveRoot) = 2) then
        SaveStringToFile(ExpandConstant('{app}\portable.flag'), 'portable' + #13#10, False);
    end;

    SaveStringToFile(DataDirFile, HintValue + #13#10, False);
  end;
end;
