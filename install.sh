#!/usr/bin/env bash
# Kasa RGB'yi kullanıcı servisi olarak kurar veya günceller.
# Yönetici (sudo) izni gerekmez. Donanım eşlemeniz (rgb-map.json) korunur.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HOME/.local/share/kasa-rgb"
UNITS="$HOME/.config/systemd/user"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
PORT=8765

say()  { printf '%s\n' "$*"; }
fail() { printf 'Hata: %s\n' "$*" >&2; exit 1; }

# 1. Gereksinimler
command -v python3 >/dev/null || fail "python3 bulunamadı. Kurun: sudo apt install python3"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' || fail "Python 3.8 veya üstü gerekiyor."
[ -x /usr/bin/openrgb ] || fail "OpenRGB bulunamadı (/usr/bin/openrgb). Önce README'deki 1. adımı yapın."
command -v systemctl >/dev/null && systemctl --user show-environment >/dev/null 2>&1 \
  || fail "systemd kullanıcı oturumu bulunamadı. Bu betiği masaüstü oturumunuzdaki bir terminalden çalıştırın."

# 2. Elle açılmış bir OpenRGB, servisle aynı portu kullanır
svc_pid="$(systemctl --user show -p MainPID --value openrgb-server.service 2>/dev/null || echo 0)"
for pid in $(pgrep -x openrgb || true); do
  if [ "$pid" != "$svc_pid" ]; then
    fail "Elle açılmış bir OpenRGB çalışıyor (PID $pid). Onu kapatıp betiği yeniden çalıştırın; OpenRGB bundan sonra servis olarak açılacak."
  fi
done

# 3. Dosyaları kopyala
mkdir -p "$APP" "$UNITS"
install -m 644 "$SRC/bridge.py" "$SRC/index.html" "$APP/"
install -m 644 "$SRC/systemd/openrgb-server.service" "$SRC/systemd/kasa-rgb.service" "$UNITS/"
say "Uygulama kopyalandı: $APP"

# Uygulamalar menüsü kısayolu
mkdir -p "$APPS" "$ICONS"
install -m 644 "$SRC/icon.svg" "$ICONS/kasa-rgb.svg"
install -m 644 "$SRC/kasa-rgb.desktop" "$APPS/kasa-rgb.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
say "Uygulamalar menüsüne \"Kasa RGB\" kısayolu eklendi."

# 4. Servisleri etkinleştir ve (yeniden) başlat
systemctl --user daemon-reload
systemctl --user enable --now openrgb-server.service >/dev/null
systemctl --user enable kasa-rgb.service >/dev/null
systemctl --user restart kasa-rgb.service
say "Servisler etkinleştirildi; oturum açtığınızda kendiliğinden başlayacaklar."

# 5. Bağlantıyı bekle
say "OpenRGB'ye bağlanılıyor..."
for _ in $(seq 1 30); do
  status="$(python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:$PORT/api/status',timeout=2).read().decode())" 2>/dev/null || true)"
  if printf '%s' "$status" | grep -q '"connected": true'; then
    say "Hazır. Tarayıcıda açın: http://127.0.0.1:$PORT/"
    exit 0
  fi
  sleep 1
done

say "Köprü çalışıyor ama OpenRGB'ye henüz bağlanamadı. Sayfa yine de açılır: http://127.0.0.1:$PORT/"
say "Ayrıntı için: journalctl --user -u openrgb-server -u kasa-rgb -n 50"
exit 1
