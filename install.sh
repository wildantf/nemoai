#!/usr/bin/env bash
# Installer Nemo Agent untuk Ubuntu dan macOS
set -eu
cd "$(dirname "$0")"
D="$HOME/.nemo-agent"
OS="$(uname -s)"

if [ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ]; then
  echo "Jalankan tanpa sudo."; exit 1
fi

PY=""
for c in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
hint() {
  if [ "$OS" = Darwin ]; then echo "  brew install python"
  else echo "  sudo apt update && sudo apt install -y python3 python3-venv"; fi
}
if [ -z "$PY" ]; then echo "Butuh Python 3.10 atau lebih baru:"; hint; exit 1; fi

mkdir -p "$D" "$HOME/.local/bin"
if ! "$PY" -m venv "$D/venv"; then
  rm -rf "$D/venv"; echo "Gagal membuat venv. Pasang dulu:"; hint; exit 1
fi
"$D/venv/bin/python" -m pip install -q openai ddgs rich prompt_toolkit
cp nemo.py "$D/"
printf '#!/bin/sh\nexec "%s/venv/bin/python" "%s/nemo.py" "$@"\n' "$D" "$D" > "$HOME/.local/bin/nemo"
chmod +x "$HOME/.local/bin/nemo"

case ":$PATH:" in
  *":$HOME/.local/bin:"*) echo "Selesai. Ketik: nemo" ;;
  *)
    case "${SHELL:-}" in
      */zsh) RC="$HOME/.zshrc" ;;
      *) if [ "$OS" = Darwin ]; then RC="$HOME/.bash_profile"; else RC="$HOME/.bashrc"; fi ;;
    esac
    grep -qs '# nemo-agent$' "$RC" || printf '\nexport PATH="$HOME/.local/bin:$PATH" # nemo-agent\n' >> "$RC"
    echo "Selesai. Buka terminal baru, lalu ketik: nemo" ;;
esac
