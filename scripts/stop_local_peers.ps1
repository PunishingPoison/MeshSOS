param(
    [string[]]$Peers = @("PEER_A", "PEER_B", "PEER_C")
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PidDir = Join-Path $RepoRoot "backend\data\pids"

foreach ($PeerId in $Peers) {
    $PeerLower = $PeerId.ToLower()
    $PidFile = Join-Path $PidDir "$PeerLower.pid"

    if (-not (Test-Path $PidFile)) {
        Write-Output "$PeerId is not running (no PID file)."
        continue
    }

    $RawPid = (Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($null -eq $RawPid -or -not ($RawPid.Trim() -match '^\d+$')) {
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
        Write-Output "Removed invalid PID file for $PeerId."
        continue
    }

    $PeerPid = [int]$RawPid.Trim()
    $Proc = Get-Process -Id $PeerPid -ErrorAction SilentlyContinue
    if ($null -ne $Proc) {
        & taskkill /F /T /PID $PeerPid 2>$null | Out-Null
        Write-Output "Stopped $PeerId process tree (PID $PeerPid)."
    } else {
        Write-Output "$PeerId process (PID $PeerPid) was not active."
    }

    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}
