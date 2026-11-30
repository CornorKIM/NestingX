@echo off
rem NestKit - 라이선스 요청 코드를 만들어 같은 폴더의 PC_Info.txt 로 저장합니다.
rem NestKit을 사용할 PC에서 더블클릭으로 실행하세요. (설치나 관리자 권한이 필요 없습니다)
setlocal
chcp 65001 >nul
set "NK_SELF=%~f0"
set "NK_OUT=%~dp0PC_Info.txt"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:NK_SELF,[Text.Encoding]::UTF8); Invoke-Expression $t.Substring($t.LastIndexOf('#NESTKIT_PS'))"
set "NK_RC=%ERRORLEVEL%"
echo.
if "%NK_RC%"=="0" goto :ok
echo PC 정보를 읽지 못했습니다.
goto :done
:ok
echo 저장했습니다: %NK_OUT%
echo 이 파일을 판매처에 보내 주세요.
:done
if /i not "%~1"=="nopause" pause
exit /b %NK_RC%
#NESTKIT_PS
$ErrorActionPreference = 'Stop'
# 해시·코드 규칙은 nestlicense/pcinfo.py 와 같아야 한다 (tests/test_license.py 가 비교한다).
$generic = @('', 'DEFAULT STRING', 'TO BE FILLED BY O.E.M.', 'NONE', 'N/A', 'NOT SPECIFIED', 'NOT APPLICABLE',
             'SYSTEM SERIAL NUMBER', 'BASE BOARD SERIAL NUMBER', '0',
             'FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF', '00000000-0000-0000-0000-000000000000')
function NkBytes([string]$key, [string]$value) {
  $v = ([string]$value).Trim().ToUpperInvariant()
  if ($generic -ccontains $v) { return ,(New-Object byte[] 6) }
  $sha = [Security.Cryptography.SHA256]::Create()
  $h = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes('NestKit|' + $key + '|' + $v))
  return ,([byte[]]$h[0..5])
}
function NkRead([scriptblock]$block) {
  try { $r = & $block; if ($null -eq $r) { return '' } else { return [string]$r } } catch { return '' }
}
$guid   = NkRead { (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid }
$uuid   = NkRead { (Get-CimInstance Win32_ComputerSystemProduct | Select-Object -First 1).UUID }
$serial = NkRead { (Get-CimInstance Win32_BaseBoard | Select-Object -First 1).SerialNumber }
$cpu    = NkRead { (Get-CimInstance Win32_Processor | Select-Object -First 1).ProcessorId }

# 코드 = 버전(1) + 항목 4개 x 6바이트 + 검사값 2바이트 → 36자
$body = New-Object System.Collections.Generic.List[byte]
$body.Add(1)
$body.AddRange([byte[]](NkBytes 'guid' $guid))
$body.AddRange([byte[]](NkBytes 'uuid' $uuid))
$body.AddRange([byte[]](NkBytes 'serial' $serial))
$body.AddRange([byte[]](NkBytes 'cpu' $cpu))
$sum = [Security.Cryptography.SHA256]::Create().ComputeHash($body.ToArray())
$body.Add($sum[0]); $body.Add($sum[1])
$code = [Convert]::ToBase64String($body.ToArray())

$lines = @(
  '아래 라이선스 요청 코드를 판매처에 보내 주세요. (이 파일을 그대로 보내시면 됩니다)',
  '',
  ($code + ' : ' + $env:COMPUTERNAME)
)
[IO.File]::WriteAllLines($env:NK_OUT, $lines, (New-Object Text.UTF8Encoding $true))
$lines | ForEach-Object { Write-Host $_ }
