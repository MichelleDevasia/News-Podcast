param([string]$BackendPython = 'python')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Write-Host 'Audio Studio loads its local .env automatically; otherwise a hidden key prompt is shown.'
Push-Location -LiteralPath $projectRoot
try {
 $listener = Get-NetTCPConnection -State Listen -LocalPort 8001 -ErrorAction SilentlyContinue | Select-Object -First 1
 if ($listener) {
  $backendProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
  if ($backendProcess.Name -ne 'python.exe' -or $backendProcess.CommandLine -notlike '*backend.app.main:app*') { throw 'Port 8001 belongs to another application; it was left running.' }
  Stop-Process -Id $backendProcess.ProcessId
 }
 Write-Host 'Starting Dispatch backend at http://127.0.0.1:8001. Keep this terminal open; Ctrl+C stops it.'
 & $BackendPython -m audio_studio.start_backend
}
finally { Pop-Location }
