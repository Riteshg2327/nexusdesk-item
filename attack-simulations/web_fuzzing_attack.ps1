param (
    [string]$TargetIP = "192.168.2.86",
    [int]$Port = 8080
)

$paths = @("admin", ".env", "config.php", "backup.zip", "wp-admin", "phpmyadmin", "api/v1/users", "secret", "dashboard", "login", ".git/config", "server-status")

foreach ($p in $paths) {
    try {
        Invoke-WebRequest -Uri "http://${TargetIP}:${Port}/$p" -UseBasicParsing -TimeoutSec 2 | Out-Null
    } catch {
        Write-Host "[-] Probed /$p -> 404 Not Found"
    }
}
