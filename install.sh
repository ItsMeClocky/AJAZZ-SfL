#!/bin/sh
# Installa AJZ SfL sul sistema. Solo Linux.
# Uso:
#   ./install.sh                  # in ~/.local, senza permessi di root
#   sudo ./install.sh             # in /usr/local, con regola udev
#   PREFIX=/usr sudo ./install.sh
set -eu

if [ "$(uname -s)" != "Linux" ]; then
    echo "AJZ SfL funziona solo su Linux." >&2
    exit 1
fi

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
if [ "$(id -u)" -eq 0 ]; then
    PREFIX=${PREFIX:-/usr/local}
else
    PREFIX=${PREFIX:-"$HOME/.local"}
fi

LIB="$PREFIX/lib/ajz-sfl"
BIN="$PREFIX/bin"
APP="$PREFIX/share/applications"
ICON="$PREFIX/share/icons/hicolor/scalable/apps"
META="$PREFIX/share/metainfo"

mkdir -p "$LIB" "$BIN" "$APP" "$ICON" "$META"
rm -rf "$LIB/ajz_sfl"
cp -a "$ROOT/ajz_sfl" "$LIB/ajz_sfl"
awk -v executable="$BIN/ajz-sfl" '
    $0 == "Exec=ajz-sfl" {
        print "Exec=\"" executable "\""
        next
    }
    { print }
' "$ROOT/data/com.ajzsfl.AJZSfL.desktop" > "$APP/com.ajzsfl.AJZSfL.desktop"
chmod 0644 "$APP/com.ajzsfl.AJZSfL.desktop"
install -m 0644 "$ROOT/data/com.ajzsfl.AJZSfL.svg" "$ICON/com.ajzsfl.AJZSfL.svg"
install -m 0644 "$ROOT/data/com.ajzsfl.AJZSfL.metainfo.xml" "$META/com.ajzsfl.AJZSfL.metainfo.xml"

cat > "$BIN/ajz-sfl" << EOF
#!/bin/sh
export PYTHONPATH="$LIB\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m ajz_sfl "\$@"
EOF
chmod 0755 "$BIN/ajz-sfl"

if [ "$(id -u)" -eq 0 ]; then
    install -m 0644 "$ROOT/data/60-ajz-sfl.rules" /etc/udev/rules.d/60-ajz-sfl.rules
    udevadm control --reload-rules
    udevadm trigger --subsystem-match=hidraw || true
    echo "Installato in $PREFIX. Regola udev aggiornata: scollega e ricollega la periferica."
else
    echo "Installato in $PREFIX."
    echo "Per scrivere le impostazioni serve la regola udev:"
    echo "  sudo install -m 0644 $ROOT/data/60-ajz-sfl.rules /etc/udev/rules.d/60-ajz-sfl.rules"
    echo "  sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw"
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "Manca python3." >&2
    exit 1
fi
echo "Avvio: ajz-sfl"
echo "Serve Python con GTK4 e libadwaita (su Arch: gtk4 libadwaita python-gobject)."
