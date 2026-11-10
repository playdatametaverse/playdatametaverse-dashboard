[CmdletBinding()]
param(
 [string]$PythonPath=$env:DASHBOARD_PYTHON,
 [ValidateRange(1,65535)][int]$Port=14045,
 [string]$BindAddress='0.0.0.0'
)
$ErrorActionPreference='Stop'
$dashboardRoot=$PSScriptRoot
$python=if($PythonPath){$PythonPath}else{Join-Path $dashboardRoot '.venv/Scripts/python.exe'}
if(!(Test-Path -LiteralPath $python -PathType Leaf)){throw '프로젝트 .venv에 requirements.txt를 설치하거나 -PythonPath 또는 DASHBOARD_PYTHON으로 Python 실행 파일을 지정하세요.'}
if(!(Test-Path -LiteralPath (Join-Path $dashboardRoot '.env'))){throw '.env.example을 복사해 .env를 설정하세요.'}
$privateDirectory=Join-Path $dashboardRoot 'private'
New-Item -ItemType Directory -Path $privateDirectory -Force | Out-Null
$dashboardServer=Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
foreach($dashboardPid in ($dashboardServer|Select-Object -ExpandProperty OwningProcess -Unique)){
 $process=Get-CimInstance Win32_Process -Filter "ProcessId=$dashboardPid"
 if($process.CommandLine -notmatch [regex]::Escape($dashboardRoot)){throw "$Port 포트를 다른 프로그램이 사용하고 있습니다."}
 Stop-Process -Id $dashboardPid -Force
}
$env:PYTHONUTF8='1';$env:PYTHONDONTWRITEBYTECODE='1'
$scriptArgument='"'+(Join-Path $dashboardRoot 'serve.py')+'"'
$p=Start-Process -FilePath $python -ArgumentList @($scriptArgument,'--port',"$Port",'--bind',$BindAddress) -WorkingDirectory $dashboardRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $dashboardRoot 'private/server.out.log') -RedirectStandardError (Join-Path $dashboardRoot 'private/server.err.log') -PassThru
$p.Id|Set-Content -LiteralPath (Join-Path $dashboardRoot 'private/server.pid')
Write-Output ('Dashboard process: '+$p.Id)
