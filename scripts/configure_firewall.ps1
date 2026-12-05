# Run in an elevated (Administrator) PowerShell prompt to allow mobile phone access
# to the MeshSOS dashboard over the Private Wi-Fi profile without exposing peer ports.

param(
    [int]$DashboardPort = 8000
)

$RuleName = "MeshSOS Dashboard HTTP ($DashboardPort)"
$existing = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
if ($null -ne $existing) {
    Write-Output "Firewall rule '$RuleName' already exists."
} else {
    New-NetFirewallRule `
        -DisplayName $RuleName `
        -Direction Inbound `
        -Protocol TCP `
        -LocalPort $DashboardPort `
        -Profile Private `
        -Action Allow | Out-Null
    Write-Output "Created Private-network inbound firewall rule for TCP port $DashboardPort."
}
