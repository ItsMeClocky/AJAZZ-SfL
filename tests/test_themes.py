"""Tests for installed GTK theme discovery and desktop theme matching."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ajz_sfl.themes import (
    dark_variant,
    installed_themes,
    kde_color_scheme,
    match_theme,
    resolve_system_theme,
)


class ThemeDiscoveryTest(unittest.TestCase):
    def test_only_lists_themes_with_gtk4_css(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            css = root / "Breeze-Dark" / "gtk-4.0" / "gtk.css"
            css.parent.mkdir(parents=True)
            css.touch()
            old_theme = root / "OldTheme" / "gtk-3.0" / "gtk.css"
            old_theme.parent.mkdir(parents=True)
            old_theme.touch()

            self.assertEqual(installed_themes([root]), ["Adwaita", "Breeze-Dark"])

    def test_kde_color_scheme_matches_gtk_theme_name(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "kdeglobals"
            config.write_text("[General]\nColorScheme=BreezeDark\n", encoding="utf-8")
            scheme = kde_color_scheme(config)

        self.assertEqual(scheme, "BreezeDark")
        self.assertEqual(match_theme(scheme, ["Adwaita", "Breeze-Dark"]), "Breeze-Dark")
        self.assertEqual(
            resolve_system_theme(
                "Materia-dark",
                ["Adwaita", "Breeze-Dark", "Materia-dark"],
                desktop="KDE",
                kde_scheme=scheme,
            ),
            "Breeze-Dark",
        )

    def test_kde_color_scheme_reads_xdg_config_home(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "kdeglobals"
            config.write_text("[General]\nColorScheme=BreezeDark\n", encoding="utf-8")
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}):
                self.assertEqual(kde_color_scheme(), "BreezeDark")

    def test_dark_and_light_variants(self):
        self.assertTrue(dark_variant("Catppuccin-Mocha"))
        self.assertFalse(dark_variant("Catppuccin-Latte"))
        self.assertIsNone(dark_variant("Breeze"))


if __name__ == "__main__":
    unittest.main()
