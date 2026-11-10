[CmdletBinding()]
param(
 [string]$PythonPath=$env:DASHBOARD_PYTHON,
 [ValidateRange(1,65535)][int]$Port=14045,
 [string]$BindAddress='127.0.0.1'
)
$ErrorActionPreference='Stop'
function Test-DashboardProcessFamily {
 param([int]$CandidateId,[int]$RootProcessId)
 $seen=@{}
 while($CandidateId -gt 0 -and !$seen.ContainsKey($CandidateId)){
  if($CandidateId -eq $RootProcessId){return $true}
  $seen[$CandidateId]=$true
  $candidate=Get-CimInstance Win32_Process -Filter "ProcessId=$CandidateId" -ErrorAction SilentlyContinue
  if(!$candidate){return $false}
  $CandidateId=[int]$candidate.ParentProcessId
 }
 return $false
}
$dashboardRoot=$PSScriptRoot
$python=if($PythonPath){$PythonPath}else{Join-Path $dashboardRoot '.venv/Scripts/python.exe'}
if(!(Test-Path -LiteralPath $python -PathType Leaf)){throw 'Install requirements.txt in .venv or pass -PythonPath.'}
if(!(Test-Path -LiteralPath (Join-Path $dashboardRoot '.env'))){throw 'Copy .env.example to .env and configure both secret keys.'}
$env:PYTHONUTF8='1';$env:PYTHONDONTWRITEBYTECODE='1'
& $python (Join-Path $dashboardRoot 'manage.py') check
if($LASTEXITCODE -ne 0){throw 'Dashboard settings check failed. See the error above.'}
$privateDirectory=Join-Path $dashboardRoot 'private'
New-Item -ItemType Directory -Path $privateDirectory -Force | Out-Null
$dashboardServer=Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
foreach($dashboardPid in ($dashboardServer|Select-Object -ExpandProperty OwningProcess -Unique)){
 $process=Get-CimInstance Win32_Process -Filter "ProcessId=$dashboardPid"
 if($process.CommandLine -notmatch [regex]::Escape($dashboardRoot)){throw "Port $Port is used by another application."}
 Stop-Process -Id $dashboardPid -Force
}
$env:PYTHONUTF8='1';$env:PYTHONDONTWRITEBYTECODE='1'
$scriptArgument='"'+(Join-Path $dashboardRoot 'serve.py')+'"'
$env:PYTHONUNBUFFERED='1'
$p=Start-Process -FilePath $python -ArgumentList @($scriptArgument,'--port',"$Port",'--bind',$BindAddress) -WorkingDirectory $dashboardRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $dashboardRoot 'private/server.out.log') -RedirectStandardError (Join-Path $dashboardRoot 'private/server.err.log') -PassThru
$p.Id|Set-Content -LiteralPath (Join-Path $dashboardRoot 'private/server.pid')
$ready=$false
for($attempt=0;$attempt -lt 40;$attempt++){
 Start-Sleep -Milliseconds 250
 $p.Refresh()
 if($p.HasExited){Get-Content -LiteralPath (Join-Path $dashboardRoot 'private/server.err.log') -Tail 30;throw 'Dashboard exited before becoming ready.'}
 $listener=Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Where-Object {Test-DashboardProcessFamily -CandidateId $_.OwningProcess -RootProcessId $p.Id} | Select-Object -First 1
 if($listener){$ready=$true;break}
}
if(!$ready){throw 'Dashboard is not ready. Check private/server.err.log.'}
$listener.OwningProcess|Set-Content -LiteralPath (Join-Path $dashboardRoot 'private/server.pid')
Write-Output ('Dashboard process: '+$listener.OwningProcess)
Write-Output ('Open http://127.0.0.1:'+ $Port + '/')
