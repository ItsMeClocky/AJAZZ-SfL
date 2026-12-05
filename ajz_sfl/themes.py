"""Discovery and matching of GTK 4 themes installed on the system."""

from __future__ import annotations

import configparser
import os
import re
import shutil
import subprocess
from pathlib import Path

DEFAULT_THEME = "Adwaita"
AUTO_THEME = "auto"


def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def theme_directories() -> list[Path]:
    roots: list[Path] = []
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    roots.append(data_home / "themes")
    roots.append(Path.home() / ".local/share/themes")
    roots.append(Path.home() / ".themes")
    for data_dir in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
        if data_dir:
            roots.append(Path(data_dir) / "themes")
    roots.extend((Path("/usr/local/share/themes"), Path("/usr/share/themes")))
    return list(dict.fromkeys(roots))


def installed_themes(search_roots: list[Path] | None = None) -> list[str]:
    names = {DEFAULT_THEME}
    for root in search_roots if search_roots is not None else theme_directories():
        if not root.is_dir():
            continue
        try:
            children = list(root.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            gtk4 = child / "gtk-4.0"
            if (gtk4 / "gtk.css").is_file() or (gtk4 / "gtk-dark.css").is_file():
                names.add(child.name)
    return sorted(names, key=lambda name: (name != DEFAULT_THEME, name.casefold()))


def match_theme(requested: str, available: list[str]) -> str | None:
    key = _normalise(requested)
    if not key:
        return None
    for theme in available:
        if _normalise(theme) == key:
            return theme
    matches = [
        theme
        for theme in available
        if key in _normalise(theme) or _normalise(theme) in key
    ]
    if matches:
        return min(matches, key=lambda theme: abs(len(_normalise(theme)) - len(key)))
    return None


def kde_color_scheme(path: Path | None = None) -> str | None:
    if path is None:
        config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        candidates = [config_home / "kdeglobals", Path.home() / ".config/kdeglobals"]
    else:
        candidates = [path]
    for candidate in dict.fromkeys(candidates):
        config = configparser.ConfigParser(interpolation=None)
        try:
            config.read(candidate, encoding="utf-8")
        except (OSError, configparser.Error):
            continue
        configured = config.get("General", "ColorScheme", fallback=None)
        if configured:
            return configured
    for command in ("kreadconfig6", "kreadconfig5"):
        if shutil.which(command) is None:
            continue
        try:
            result = subprocess.run(
                [command, "--file", "kdeglobals", "--group", "General", "--key", "ColorScheme"],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    return None


def resolve_system_theme(
    gtk_theme: str,
    available: list[str],
    *,
    desktop: str | None = None,
    kde_scheme: str | None = None,
) -> str:
    desktop = (desktop if desktop is not None else os.environ.get("XDG_CURRENT_DESKTOP", "")).casefold()
    if "kde" in desktop and kde_scheme:
        match = match_theme(kde_scheme, available)
        if match:
            return match
    return match_theme(gtk_theme, available) or DEFAULT_THEME


def dark_variant(theme_name: str) -> bool | None:
    name = _normalise(theme_name)
    if any(token in name for token in ("dark", "mocha", "macchiato", "frappe", "dracula", "midnight", "night")):
        return True
    if any(token in name for token in ("light", "latte", "daylight")):
        return False
    return None
