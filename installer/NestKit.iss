; NestKit Fusion 애드인 설치 프로그램 (Inno Setup 6)
; 직접 컴파일하지 말고 tools\build_installer.py 를 쓰세요 — 버전과 원본 폴더를 넘겨줍니다.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\NestKit"
#endif

[Setup]
; AppId는 절대 바꾸지 말 것 — 업그레이드 설치와 제거가 이 값으로 같은 앱을 찾는다.
AppId={{8B3E2F1A-6C4D-4E7B-9A21-5D0F3C8E7B42}
AppName=NestKit
AppVersion={#AppVersion}
AppVerName=NestKit {#AppVersion}
AppPublisher=NestKit
DefaultDirName={userappdata}\Autodesk\Autodesk Fusion 360\API\AddIns\NestKit
DisableDirPage=yes
DisableProgramGroupPage=yes
Uninstallable=yes
UninstallDisplayName=NestKit (Fusion 네스팅 애드인)
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=NestKit_Setup_{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
SetupLogging=yes
; .nkey(라이선스 활성화 파일) 더블클릭 연결을 탐색기에 바로 알린다
ChangesAssociations=yes

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Messages]
korean.WelcomeLabel2=[name/ver]을(를) 설치합니다.%n%nNestKit은 Autodesk Fusion에서 판재 파트를 촘촘히 배치(네스팅)하는 추가 기능입니다. 설치가 끝나면 Fusion을 켤 때 자동으로 시작됩니다.

[InstallDelete]
; 이전 버전의 코드 폴더를 지워 남은 파일이 섞이지 않게 한다 (로그는 보존)
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\lib"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
; .nkey 더블클릭 → register_license.cmd (pending.nkey 로 넣으면 NestKit이 확인 후 등록)
Root: HKCU; Subkey: "Software\Classes\.nkey"; ValueType: string; ValueName: ""; ValueData: "NestKit.License"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\NestKit.License"; ValueType: string; ValueName: ""; ValueData: "NestKit 라이선스 활성화 파일"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\NestKit.License\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\register_license.cmd"" ""%1"""

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
function IsFusionRunning(): Boolean;
var
  Locator, Service, Procs: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\cimv2');
    Procs := Service.ExecQuery('SELECT Name FROM Win32_Process WHERE Name = ''Fusion360.exe''');
    Result := Procs.Count > 0;
  except
    Result := False;
  end;
end;

function FusionInstalled(): Boolean;
begin
  Result := DirExists(ExpandConstant('{localappdata}\Autodesk\webdeploy\production'));
end;

function WaitForFusionToClose(Action: String): Boolean;
begin
  Result := True;
  while IsFusionRunning() do
  begin
    if SuppressibleMsgBox('Autodesk Fusion이 실행 중입니다.' + #13#10 + #13#10 +
        'Fusion을 저장 후 종료한 다음 [다시 시도]를 누르세요.' + #13#10 +
        '(실행 중에는 NestKit 파일이 사용 중이라 ' + Action + '할 수 없습니다.)',
        mbError, MB_RETRYCANCEL, IDCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not FusionInstalled() then
    Result := SuppressibleMsgBox('이 컴퓨터에서 Autodesk Fusion을 찾지 못했습니다.' + #13#10 +
      'NestKit은 Fusion 추가 기능이라 Fusion이 있어야 동작합니다.' + #13#10 + #13#10 +
      '그래도 설치할까요?', mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;

{ 파일 잠김은 Fusion이 '이미 설치된' NestKit을 불러온 경우에만 생긴다.
  처음 설치(폴더 없음)라면 Fusion이 켜져 있어도 설치해도 된다. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if DirExists(ExpandConstant('{app}\lib')) and not WaitForFusionToClose('업데이트') then
    Result := 'Fusion을 종료한 뒤 다시 설치하세요.';
end;

{ 제거도 Fusion이 읽는 기본 위치에 설치된 경우에만 잠김을 걱정하면 된다. }
function InitializeUninstall(): Boolean;
begin
  Result := True;
  if CompareText(ExpandConstant('{app}'),
       ExpandConstant('{userappdata}\Autodesk\Autodesk Fusion 360\API\AddIns\NestKit')) = 0 then
    Result := WaitForFusionToClose('제거');
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption :=
      'NestKit 설치가 끝났습니다.' + #13#10 + #13#10 +
      'Fusion을 켜면 유틸리티 탭 > 추가 기능 패널에 [NestKit 네스팅] 버튼이 생깁니다.' + #13#10 +
      '버튼이 보이지 않으면: 유틸리티 탭 > 추가 기능(Shift+S) > 추가 기능 탭 > NestKit > 실행';
end;
