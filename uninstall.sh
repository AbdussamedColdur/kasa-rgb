#!/usr/bin/env bash
# Kasa RGB servislerini kaldırır. OpenRGB paketine dokunmaz.
# --purge verilirse donanım eşlemeniz (rgb-map.json) de silinir.
set -euo pipefail

APP="$HOME/.local/share/kasa-rgb"
UNITS="$HOME/.config/systemd/user"

systemctl --user disable --now kasa-rgb.service openrgb-server.service 2>/dev/null || true
rm -f "$UNITS/kasa-rgb.service" "$UNITS/openrgb-server.service"
systemctl --user daemon-reload

rm -f "$HOME/.local/share/applications/kasa-rgb.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/kasa-rgb.svg"
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

rm -f "$APP/bridge.py" "$APP/index.html"
if [ "${1:-}" = "--purge" ]; then
  rm -f "$APP/rgb-map.json" "$APP/rgb-map.json.tmp"
  rmdir "$APP" 2>/dev/null || true
  echo "Kasa RGB ve donanım eşlemesi kaldırıldı."
else
  echo "Kasa RGB kaldırıldı. Donanım eşlemeniz $APP/rgb-map.json içinde duruyor (silmek için: ./uninstall.sh --purge)."
fi
