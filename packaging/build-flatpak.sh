#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
REPO="$ROOT/dist/flatpak-repo"
mkdir -p "$ROOT/dist"
flatpak-builder --force-clean --repo="$REPO" "$WORK/build" \
    "$ROOT/packaging/com.ajzsfl.AJZSfL.yml"
flatpak build-bundle "$REPO" "$ROOT/dist/AJZ-SfL.flatpak" com.ajzsfl.AJZSfL
echo "Creato dist/AJZ-SfL.flatpak"
