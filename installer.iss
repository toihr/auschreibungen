; Inno-Setup-Skript für „Ausschreibungen“
; Wird vom GitHub-Workflow gebaut:  ISCC.exe /DMyAppVersion=1.4 installer.iss

#define MyAppName "Ausschreibungen"
#define MyAppExe  "Ausschreibungen.exe"
#ifndef MyAppVersion
  #define MyAppVersion "0.0"
#endif

[Setup]
AppId={{8E1B6E2A-5A4C-4C7B-9C51-3F0B2A7D9E11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Ausschreibungen
DefaultDirName={localappdata}\Programs\{#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Ausschreibungen-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExe}
SetupIconFile=assets\icon.ico
UninstallDisplayName={#MyAppName}
CloseApplications=force
ShowLanguageDialog=no
VersionInfoVersion={#MyAppVersion}

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
de.WelcomeLabel2=Dieser Assistent installiert [name/ver] auf Ihrem Computer.%n%nDie App läuft lokal und öffnet sich in Ihrem Browser. Es werden keine Daten ins Internet übertragen – nur beim Start wird geprüft, ob es eine neuere Version gibt.%n%nIm nächsten Schritt wählen Sie, wo das Programm und wo Ihre Daten gespeichert werden.

[Tasks]
Name: "desktopicon"; Description: "Verknüpfung auf dem Desktop anlegen"; GroupDescription: "Zusätzliche Verknüpfungen:"

[Files]
Source: "dist\Ausschreibungen\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{code:GetDataDir}"; Flags: uninsneveruninstall
Name: "{code:GetDataDir}\dateien"; Flags: uninsneveruninstall

[INI]
Filename: "{app}\ausschreibungen.ini"; Section: "pfade"; Key: "daten"; String: "{code:GetDataDir}"

[Registry]
Root: HKCU; Subkey: "Software\Ausschreibungen"; ValueType: string; ValueName: "InstallDir"; ValueData: "{app}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Ausschreibungen"; ValueType: string; ValueName: "DataDir"; ValueData: "{code:GetDataDir}"

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autoprograms}\{#MyAppName} – Datenordner"; Filename: "{code:GetDataDir}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Ausschreibungen jetzt starten"; Flags: nowait postinstall

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM {#MyAppExe} /F"; Flags: runhidden; RunOnceId: "StopApp"

[Code]
var
  DataPage: TInputDirWizardPage;

procedure InitializeWizard;
begin
  DataPage := CreateInputDirPage(wpSelectDir,
    'Speicherort für Ihre Daten',
    'Wo sollen Datenbank und Dokumente gespeichert werden?',
    'Die App legt in diesem Ordner an:' + #13#10 +
    '  • ausschreibungen.db – alle Vorgänge, Anbieter und Angebote' + #13#10 +
    '  • dateien\ – hochgeladene Angebote, Spezifikationen usw.' + #13#10#13#10 +
    'Tipp: Wählen Sie einen Ordner, der gesichert wird (z. B. Dokumente, OneDrive oder ein Netzlaufwerk). ' +
    'Bei Updates und bei einer Deinstallation bleiben diese Daten erhalten.',
    False, '');
  DataPage.Add('Datenordner:');
  DataPage.Values[0] := GetPreviousData('DataDir', ExpandConstant('{userdocs}\Ausschreibungen'));
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  { Bei Updates den bereits gewählten Datenordner beibehalten }
  Result := (PageID = DataPage.ID) and (GetPreviousData('DataDir', '') <> '');
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'DataDir', DataPage.Values[0]);
end;

function GetDataDir(Param: String): String;
begin
  Result := DataPage.Values[0];
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result :=
    'Programm wird installiert nach:' + NewLine + Space + ExpandConstant('{app}') + NewLine + NewLine +
    'Ihre Daten werden gespeichert in:' + NewLine + Space + DataPage.Values[0] + NewLine +
    Space + '(Datenbank und Unterordner „dateien“ – bleiben bei Updates/Deinstallation erhalten)' + NewLine + NewLine +
    'Verknüpfungen:' + NewLine + Space + 'Startmenü: Ausschreibungen, Ausschreibungen – Datenordner' + NewLine;
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + MemoTasksInfo;
end;
