import os
import unittest
from unittest.mock import patch

import app_theme


class AppThemeTests(unittest.TestCase):
    def test_gtk_ini_preserves_other_sections_and_preferences(self):
        original = ('# gtk\n[Settings]\ngtk-theme-name = Original\n'
                    'gtk-font-name=Custom Font 12\ngtk-cursor-theme-name=CustomCursor\n'
                    '[Other]\ngtk-theme-name=LeaveMe\n')
        dark = app_theme.gtk_ini(original, True)
        self.assertIn('gtk-theme-name = adw-gtk3-dark\n', dark)
        self.assertIn('gtk-font-name=Custom Font 12\n', dark)
        self.assertIn('gtk-cursor-theme-name=CustomCursor\n', dark)
        self.assertIn('gtk-application-prefer-dark-theme=1\n[Other]\n', dark)
        self.assertTrue(dark.endswith('[Other]\ngtk-theme-name=LeaveMe\n'))
        self.assertEqual(app_theme.gtk_ini(dark, True), dark)
        self.assertIn('gtk-application-prefer-dark-theme=0\n', app_theme.gtk_ini(dark, False))

    def test_xsettings_does_not_alter_the_icon_theme(self):
        text = 'Net/ThemeName "Old"\nNet/IconThemeName "Keep"\n'
        self.assertEqual(app_theme.xsettings_conf(text, True),
                         'Net/ThemeName "adw-gtk3-dark"\nNet/IconThemeName "Keep"\n')

    def test_session_values_can_be_applied_and_restored_without_touching_dconf(self):
        Gio = app_theme.Gio
        schema = Gio.SettingsSchemaSource.get_default().lookup(app_theme.SCHEMA, True)
        isolated = Gio.Settings.new_full(schema, Gio.memory_settings_backend_new(), None)
        self.assertIsNone(isolated.get_user_value('color-scheme'))
        isolated.set_string('gtk-theme', 'Previous')
        with patch.dict(os.environ, {'DBUS_SESSION_BUS_ADDRESS': 'isolated'}), \
                patch.object(Gio.Settings, 'new_full', return_value=isolated):
            plan = app_theme.SessionSettings(True)
            plan.apply()
            self.assertEqual(isolated.get_string('gtk-theme'), 'adw-gtk3-dark')
            self.assertEqual(isolated.get_string('color-scheme'), 'prefer-dark')
            plan.rollback()
            self.assertEqual(isolated.get_string('gtk-theme'), 'Previous')
            self.assertIsNone(isolated.get_user_value('color-scheme'))
