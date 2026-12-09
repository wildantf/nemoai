# Nemo Agent

Ekstrak zip, buka terminal di folder hasil ekstrak. Butuh Python 3.10+ dan internet.

## Ubuntu
    sudo apt update && sudo apt install -y python3 python3-venv
    bash install.sh

## macOS
    brew install python
    bash install.sh

## Windows (PowerShell)
    winget install Python.Python.3.13
    powershell -ExecutionPolicy Bypass -File .\install.ps1

Setelah itu buka terminal baru, ketik `nemo`, lalu `/key`.

## Build EXE Windows lewat GitHub Actions

1. Push repository ke branch `main` atau `master`; workflow akan berjalan otomatis.
2. Atau buka tab **Actions** di GitHub, pilih **Build Windows EXE**, lalu klik **Run workflow**.
3. Setelah workflow selesai, buka run tersebut dan unduh artifact `nemo-windows-exe`. Di dalamnya ada `nemo.exe`.

EXE dibuat di runner Windows GitHub Actions dan tidak memerlukan Python terpasang di komputer Windows untuk menjalankannya.

## Uninstall
    bash uninstall.sh              # Ubuntu/macOS, tambah --purge untuk hapus data
    powershell -ExecutionPolicy Bypass -File .\uninstall.ps1    # tambah -Purge
