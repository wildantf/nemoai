# Uninstall Nemo Agent (Windows). -Purge ikut menghapus key, sesi, memori, skill.
param([switch]$Purge)
$ErrorActionPreference = "Stop"
$D = "$HOME\.nemo-agent"

foreach ($item in "venv", "nemo.py", "nemo.cmd", "__pycache__") {
    if (Test-Path "$D\$item") { Remove-Item "$D\$item" -Recurse -Force }
}
$p = [Environment]::GetEnvironmentVariable("Path", "User")
$new = ($p -split ";" | Where-Object { $_ -and $_ -ne $D }) -join ";"
[Environment]::SetEnvironmentVariable("Path", $new, "User")

if ($Purge) {
    if (Test-Path $D) { Remove-Item $D -Recurse -Force }
    Write-Host "Nemo Agent dan semua datanya sudah dihapus."
} else {
    Write-Host "Nemo Agent dihapus. Data tetap di $D (hapus total: -Purge)"
}
