"""GTK theme selection and automatic desktop-theme following."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk

from ajz_sfl.themes import (
    AUTO_THEME,
    DEFAULT_THEME,
    dark_variant,
    installed_themes,
    kde_color_scheme,
    resolve_system_theme,
)


class Appearance:
    def __init__(self):
        self._settings = Gtk.Settings.get_default()
        self._style_manager = Adw.StyleManager.get_default()
        self._available = installed_themes()
        self._gtk_system_theme = self._settings.get_property("gtk-theme-name") or DEFAULT_THEME
        interface_scheme = self._settings.get_property("gtk-interface-color-scheme")
        self._gtk_system_dark = (
            True
            if interface_scheme == Gtk.InterfaceColorScheme.DARK
            else False
            if interface_scheme == Gtk.InterfaceColorScheme.LIGHT
            else bool(self._style_manager.get_dark())
        )
        self._applying = False
        self._gnome_settings = self._get_gnome_settings()
        self.preference = self._load_preference()
        self.active_theme = DEFAULT_THEME
        self.active_dark: bool | None = None

        self._settings.connect("notify::gtk-theme-name", self._gtk_theme_changed)
        self._settings.connect("notify::gtk-interface-color-scheme", self._gtk_dark_changed)
        if self._gnome_settings is not None:
            self._gnome_settings.connect("changed", self._gnome_setting_changed)

        self.apply()
        GLib.timeout_add_seconds(4, self._poll_system_theme)

    @property
    def available_themes(self) -> list[str]:
        return list(self._available)

    def refresh_available_themes(self) -> list[str]:
        self._available = installed_themes()
        if self.preference not in (AUTO_THEME, *self._available):
            self.preference = AUTO_THEME
            self._save_preference()
            self.apply()
        return self.available_themes

    def set_preference(self, theme: str) -> None:
        if theme != AUTO_THEME and theme not in self._available:
            raise ValueError(f"Il tema GTK4 «{theme}» non è installato")
        self.preference = theme
        self._save_preference()
        self.apply()

    def _config_path(self) -> Path:
        return Path(GLib.get_user_config_dir()) / "ajz-sfl" / "settings.json"

    def _load_preference(self) -> str:
        try:
            data = json.loads(self._config_path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return AUTO_THEME
        except (OSError, ValueError) as exc:
            logging.warning("Impossibile leggere le preferenze di AJZ SfL: %s", exc)
            return AUTO_THEME
        theme = data.get("theme", AUTO_THEME) if isinstance(data, dict) else AUTO_THEME
        return theme if theme == AUTO_THEME or theme in self._available else AUTO_THEME

    def _save_preference(self) -> None:
        path = self._config_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"theme": self.preference}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            logging.warning("Impossibile salvare le preferenze di AJZ SfL: %s", exc)

    @staticmethod
    def _get_gnome_settings():
        source = Gio.SettingsSchemaSource.get_default()
        if source is None or source.lookup("org.gnome.desktop.interface", True) is None:
            return None
        return Gio.Settings.new("org.gnome.desktop.interface")

    def _gnome_values(self) -> tuple[str | None, bool | None]:
        if self._gnome_settings is None:
            return None, None
        schema = self._gnome_settings.props.settings_schema
        theme = self._gnome_settings.get_string("gtk-theme") if schema.has_key("gtk-theme") else None
        color_scheme = (
            self._gnome_settings.get_string("color-scheme")
            if schema.has_key("color-scheme")
            else ""
        )
        dark = True if color_scheme == "prefer-dark" else False if color_scheme == "prefer-light" else None
        return theme, dark

    def _system_appearance(self) -> tuple[str, bool | None]:
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
        gnome_theme, gnome_dark = self._gnome_values()
        kde_scheme = kde_color_scheme()
        gtk_theme = gnome_theme or self._gtk_system_theme
        theme = resolve_system_theme(
            gtk_theme,
            self._available,
            desktop=desktop,
            kde_scheme=kde_scheme,
        )
        if "kde" in desktop.casefold() and kde_scheme:
            dark = dark_variant(kde_scheme)
        else:
            dark = dark_variant(gnome_theme or "")
        if dark is None:
            dark = gnome_dark
        if dark is None:
            dark = self._gtk_system_dark
        return theme, dark

    def apply(self) -> None:
        if self.preference == AUTO_THEME:
            theme, dark = self._system_appearance()
        else:
            theme = self.preference
            dark = dark_variant(theme)
        if theme not in self._available:
            theme = DEFAULT_THEME

        self._applying = True
        try:
            self._settings.set_property("gtk-theme-name", theme)
            scheme = (
                Gtk.InterfaceColorScheme.DARK
                if dark is True
                else Gtk.InterfaceColorScheme.LIGHT
                if dark is False
                else Gtk.InterfaceColorScheme.DEFAULT
            )
            self._settings.set_property("gtk-interface-color-scheme", scheme)
            if dark is not None:
                self._style_manager.set_color_scheme(
                    Adw.ColorScheme.FORCE_DARK if dark else Adw.ColorScheme.FORCE_LIGHT
                )
            else:
                self._style_manager.set_color_scheme(Adw.ColorScheme.DEFAULT)
        finally:
            self._applying = False
        self.active_theme = theme
        self.active_dark = dark

    def _gtk_theme_changed(self, settings, _param) -> None:
        if self._applying:
            return
        self._gtk_system_theme = settings.get_property("gtk-theme-name") or DEFAULT_THEME
        if self.preference == AUTO_THEME:
            self.apply()

    def _gtk_dark_changed(self, settings, _param) -> None:
        if self._applying:
            return
        scheme = settings.get_property("gtk-interface-color-scheme")
        if scheme == Gtk.InterfaceColorScheme.DARK:
            self._gtk_system_dark = True
        elif scheme == Gtk.InterfaceColorScheme.LIGHT:
            self._gtk_system_dark = False
        if self.preference == AUTO_THEME:
            self.apply()

    def _gnome_setting_changed(self, *_args) -> None:
        if self.preference == AUTO_THEME:
            self.apply()

    def _poll_system_theme(self) -> bool:
        if self.preference == AUTO_THEME:
            theme, dark = self._system_appearance()
            if theme != self.active_theme or dark != self.active_dark:
                self.apply()
        return GLib.SOURCE_CONTINUE
