#!/usr/bin/env bash
# Uninstall Nemo Agent. Pakai --purge untuk ikut menghapus key, sesi, memori, skill.
set -eu
D="$HOME/.nemo-agent"
case "${1:-}" in
  ""|--purge) ;;
  *) echo "Pemakaian: ./uninstall.sh [--purge]"; exit 1 ;;
esac
rm -f "$HOME/.local/bin/nemo"
for RC in "$HOME/.zshrc" "$HOME/.bashrc" "$HOME/.bash_profile"; do
  if grep -qs '# nemo-agent$' "$RC"; then
    T="$(mktemp)"; grep -v '# nemo-agent$' "$RC" > "$T" || true
    cat "$T" > "$RC"; rm -f "$T"
  fi
done
rm -rf "$D/venv" "$D/nemo.py" "$D/__pycache__"
if [ "${1:-}" = "--purge" ]; then
  rm -rf "$D"
  echo "Nemo Agent dan semua datanya sudah dihapus."
else
  echo "Nemo Agent dihapus. Data (key, sesi, memori) tetap di $D"
  echo "Hapus total: ./uninstall.sh --purge"
fi
