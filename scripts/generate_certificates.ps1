$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$CertDir = Join-Path $RepoRoot "backend\certificates"
New-Item -ItemType Directory -Force -Path $CertDir | Out-Null

$OpenSslCmd = Get-Command openssl -ErrorAction SilentlyContinue
if ($null -ne $OpenSslCmd) {
    $OpenSsl = $OpenSslCmd.Source
} elseif (Test-Path "C:\Program Files\Git\usr\bin\openssl.exe") {
    $OpenSsl = "C:\Program Files\Git\usr\bin\openssl.exe"
} else {
    Write-Error "OpenSSL not found on PATH or at C:\Program Files\Git\usr\bin\openssl.exe"
    exit 1
}

function Invoke-OpenSsl {
    param([string[]]$Arguments)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $OpenSsl @Arguments 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "OpenSSL failed ($($Arguments -join ' ')): $output"
        }
    } finally {
        $ErrorActionPreference = $prev
    }
}

Write-Output "Using OpenSSL: $OpenSsl"

$CaKey = Join-Path $CertDir "ca.key"
$CaCrt = Join-Path $CertDir "ca.crt"

Invoke-OpenSsl @("genrsa", "-out", $CaKey, "2048")
Invoke-OpenSsl @("req", "-x509", "-new", "-nodes", "-key", $CaKey, "-sha256", "-days", "365", "-subj", "/CN=MeshSOS-Root-CA/O=MeshSOS", "-out", $CaCrt)
Write-Output "Generated CA certificate: $CaCrt"

foreach ($PeerId in @("PEER_A", "PEER_B", "PEER_C")) {
    $Prefix = $PeerId.ToLower()
    $KeyPath = Join-Path $CertDir "$Prefix.key"
    $CsrPath = Join-Path $CertDir "$Prefix.csr"
    $CrtPath = Join-Path $CertDir "$Prefix.crt"
    $ExtPath = Join-Path $CertDir "$Prefix.ext"

    @(
        "basicConstraints=CA:FALSE"
        "keyUsage=digitalSignature,keyEncipherment"
        "extendedKeyUsage=serverAuth,clientAuth"
        "subjectAltName=DNS:$PeerId,DNS:localhost,IP:127.0.0.1"
    ) | Set-Content -Path $ExtPath -Encoding ASCII

    Invoke-OpenSsl @("genrsa", "-out", $KeyPath, "2048")
    Invoke-OpenSsl @("req", "-new", "-key", $KeyPath, "-subj", "/CN=$PeerId/O=MeshSOS", "-out", $CsrPath)
    Invoke-OpenSsl @("x509", "-req", "-in", $CsrPath, "-CA", $CaCrt, "-CAkey", $CaKey, "-CAcreateserial", "-out", $CrtPath, "-days", "365", "-sha256", "-extfile", $ExtPath)

    Remove-Item $CsrPath, $ExtPath -Force -ErrorAction SilentlyContinue
    Write-Output "Generated certificate for $PeerId -> $CrtPath"
}

Write-Output "All MeshSOS TLS 1.3 certificates generated successfully."
