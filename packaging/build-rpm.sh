#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
VERSION=$(sed -n 's/^__version__ = "\([^"]*\)"/\1/p' "$ROOT/ajz_sfl/__init__.py")
[ -n "$VERSION" ] || { echo "Versione non trovata." >&2; exit 1; }
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
TOP="$WORK/rpmbuild"
mkdir -p "$TOP/BUILD" "$TOP/BUILDROOT" "$TOP/RPMS" "$TOP/SOURCES" \
    "$TOP/SPECS" "$TOP/SRPMS" "$ROOT/dist"
mkdir -p "$WORK/source/ajz-sfl-$VERSION"
cp -a "$ROOT/ajz_sfl" "$ROOT/data" "$WORK/source/ajz-sfl-$VERSION/"
tar -C "$WORK/source" -czf "$TOP/SOURCES/ajz-sfl-$VERSION.tar.gz" "ajz-sfl-$VERSION"
rpmbuild -bb "$ROOT/packaging/ajz-sfl.spec" \
    --define "_topdir $TOP" \
    --define "_rpmdir $TOP/RPMS"
find "$TOP/RPMS" -type f -name '*.rpm' -exec cp {} "$ROOT/dist/" \;
echo "Creato pacchetto RPM in dist/"
