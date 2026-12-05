#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
REPO="$ROOT/dist/flatpak-repo"
mkdir -p "$ROOT/dist"
flatpak-builder --force-clean --repo="$REPO" "$ROOT/.flatpak-builder/build" \
    "$ROOT/packaging/com.ajzsfl.AJZSfL.yml"
flatpak build-bundle "$REPO" "$ROOT/dist/AJZ-SfL.flatpak" com.ajzsfl.AJZSfL
echo "Creato dist/AJZ-SfL.flatpak"
