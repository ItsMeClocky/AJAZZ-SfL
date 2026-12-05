#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
VERSION=$(sed -n 's/^__version__ = "\([^"]*\)"/\1/p' "$ROOT/ajz_sfl/__init__.py")
[ -n "$VERSION" ] || { echo "Versione non trovata." >&2; exit 1; }
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
PKG="$WORK/ajz-sfl"

mkdir -p \
    "$PKG/DEBIAN" \
    "$PKG/usr/bin" \
    "$PKG/usr/lib/ajz-sfl" \
    "$PKG/usr/share/applications" \
    "$PKG/usr/share/icons/hicolor/scalable/apps" \
    "$PKG/usr/share/metainfo" \
    "$PKG/usr/lib/udev/rules.d"
cp -a "$ROOT/ajz_sfl" "$PKG/usr/lib/ajz-sfl/ajz_sfl"
install -m 0755 "$ROOT/data/ajz-sfl" "$PKG/usr/bin/ajz-sfl"
install -m 0644 "$ROOT/data/com.ajzsfl.AJZSfL.desktop" "$PKG/usr/share/applications/"
install -m 0644 "$ROOT/data/com.ajzsfl.AJZSfL.svg" "$PKG/usr/share/icons/hicolor/scalable/apps/"
install -m 0644 "$ROOT/data/com.ajzsfl.AJZSfL.metainfo.xml" "$PKG/usr/share/metainfo/"
install -m 0644 "$ROOT/data/60-ajz-sfl.rules" "$PKG/usr/lib/udev/rules.d/"

cat > "$PKG/DEBIAN/control" <<EOF
Package: ajz-sfl
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3, python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1
Maintainer: AJZ SfL contributors
Description: AJAZZ peripheral configurator for Linux
 GTK4/libadwaita application for supported AJAZZ HID devices.
EOF
cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules || true
    udevadm trigger --subsystem-match=hidraw || true
fi
exit 0
EOF
chmod 0755 "$PKG/DEBIAN/postinst"

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/ajz-sfl_${VERSION}_all.deb"
echo "Creato dist/ajz-sfl_${VERSION}_all.deb"
