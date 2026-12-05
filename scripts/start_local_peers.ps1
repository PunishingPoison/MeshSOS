param(
    [string[]]$Peers = @("PEER_A", "PEER_B", "PEER_C")
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
$PidDir = Join-Path $RepoRoot "backend\data\pids"
New-Item -ItemType Directory -Force -Path $PidDir | Out-Null

foreach ($PeerId in $Peers) {
    $PeerLower = $PeerId.ToLower()
    $ConfigRel = "configs/$PeerLower.json"
    $ConfigAbs = Join-Path $RepoRoot $ConfigRel
    if (-not (Test-Path $ConfigAbs)) {
        Write-Error "Config file not found for $PeerId at $ConfigAbs"
        exit 1
    }

    $PidFile = Join-Path $PidDir "$PeerLower.pid"
    if (Test-Path $PidFile) {
        $ExistingPid = (Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
        if ($ExistingPid -match '^\d+$') {
            $ExistingProc = Get-Process -Id ([int]$ExistingPid) -ErrorAction SilentlyContinue
            if ($null -ne $ExistingProc) {
                Write-Output "$PeerId is already running (PID $ExistingPid)."
                continue
            }
        }
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    }

    $Proc = Start-Process `
        -FilePath $PythonExe `
        -ArgumentList "backend/run_peer.py", "--config", $ConfigRel `
        -WorkingDirectory $RepoRoot `
        -WindowStyle Hidden `
        -PassThru

    Write-Output "Started $PeerId (PID $($Proc.Id)) using $ConfigRel"
}
