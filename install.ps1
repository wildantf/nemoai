# Installer Nemo Agent untuk Windows
$ErrorActionPreference = "Stop"
$D = "$HOME\.nemo-agent"

$py = $null
foreach ($c in @(@("py", "-3"), @("python"), @("python3"))) {
    if (Get-Command $c[0] -ErrorAction SilentlyContinue) {
        $extra = @($c | Select-Object -Skip 1)
        try { & $c[0] @extra -c "import sys; sys.exit(sys.version_info < (3,10))" 2>$null } catch { continue }
        if ($LASTEXITCODE -eq 0) { $py = $c[0]; break }
    }
}
if (-not $py) { throw "Butuh Python 3.10+. Jalankan: winget install Python.Python.3.13" }

New-Item -ItemType Directory -Force $D | Out-Null
& $py @extra -m venv "$D\venv"
if ($LASTEXITCODE -ne 0) { throw "Gagal membuat venv" }
& "$D\venv\Scripts\python.exe" -m pip install -q openai ddgs rich prompt_toolkit
if ($LASTEXITCODE -ne 0) { throw "pip install gagal" }
Copy-Item "$PSScriptRoot\nemo.py" $D -Force
Set-Content "$D\nemo.cmd" '@"%~dp0venv\Scripts\python.exe" "%~dp0nemo.py" %*' -Encoding Ascii

$p = [Environment]::GetEnvironmentVariable("Path", "User")
if (($p -split ";") -notcontains $D) {
    [Environment]::SetEnvironmentVariable("Path", (@($p, $D) | Where-Object { $_ }) -join ";", "User")
}
Write-Host "Selesai. Buka terminal baru lalu ketik: nemo"
