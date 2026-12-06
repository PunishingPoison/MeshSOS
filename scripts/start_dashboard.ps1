param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { "python" }

# Stop any previous dashboard instance listening on $Port so only one clean server binds
$existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($null -ne $existing) {
    foreach ($conn in $existing) {
        if ($conn.OwningProcess -gt 0) {
            Write-Output "Stopping existing dashboard listener on port $Port (PID $($conn.OwningProcess))..."
            & taskkill /F /T /PID $conn.OwningProcess 2>$null | Out-Null
        }
    }
    Start-Sleep -Milliseconds 400
}

Set-Location $RepoRoot
& $PythonExe backend/run_dashboard.py --host 0.0.0.0 --port $Port
