"""Run with GDK_BACKEND=broadway to test UI lifecycles without desktop changes."""
import hashlib
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

import settings_ui


@unittest.skipUnless(os.environ.get('GDK_BACKEND') == 'broadway',
                     'GUI checks use an isolated GTK Broadway display')
class SettingsUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = settings_ui.Settings()
        cls.app.set_application_id('local.yokkiro.settings.uitest')
        cls.app.register(None)

    @classmethod
    def tearDownClass(cls):
        cls.app.window.destroy()

    def drain(self, duration=300):
        loop = GLib.MainLoop()
        GLib.timeout_add(duration, lambda: (loop.quit(), GLib.SOURCE_REMOVE)[1])
        loop.run()

    def test_all_pages_open_without_writing_settings_or_toggling_radios(self):
        paths = [settings_ui.backend.OVERRIDES, settings_ui.backend.NOTIFICATIONS,
                 Path.home() / '.config/hypr/hyprland.lua']
        before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
        with patch.object(settings_ui.backend, 'set_radio') as toggle, \
                patch.object(settings_ui.backend, 'apply_preferences') as apply:
            for key, title, icon in settings_ui.PAGES:
                self.app.sidebar.select_row(self.app.nav[key])
                self.app.window.show_all()
                self.drain()
                self.assertEqual(self.app.stack.get_visible_child_name(), key)
            self.drain(600)
            self.assertTrue(self.app.wifi.client)
            self.assertEqual(self.app.pending, {})
            toggle.assert_not_called()
            apply.assert_not_called()
        self.assertEqual(before, {path: hashlib.sha256(path.read_bytes()).hexdigest()
                                  for path in paths})

    def test_second_invocation_selects_page_instead_of_starting_another_window(self):
        from types import SimpleNamespace
        result = self.app.do_command_line(
            SimpleNamespace(get_arguments=lambda: ['yokkiro-settings', 'notifications']))
        self.assertEqual(result, 0)
        self.assertEqual(self.app.stack.get_visible_child_name(), 'notifications')

    def test_old_appearance_entrypoint_opens_merged_desktop_page(self):
        from types import SimpleNamespace
        result = self.app.do_command_line(
            SimpleNamespace(get_arguments=lambda: ['yokkiro-settings', 'appearance']))
        self.assertEqual(result, 0)
        self.assertEqual(self.app.stack.get_visible_child_name(), 'desktop')
        self.assertNotIn('appearance', self.app.pages)

    def test_unchanged_ui_values_do_not_queue_a_save(self):
        self.app.saved['desktop'] = self.app.desktop_value.copy()
        with patch.object(self.app.writer, 'busy', return_value=False):
            self.app.queue_save('desktop')
        self.assertNotIn('desktop', self.app.pending)

    def test_failed_save_restores_widgets_without_queuing_another_save(self):
        original = self.app.desktop_value.copy()
        changed = {**original, 'rounding': 8 if original['rounding'] != 8 else 9}
        self.app.set_desktop_widgets(changed)
        with patch.object(settings_ui.backend, 'preferences', return_value=original), \
                patch.object(self.app.writer, 'busy', return_value=False):
            self.app.write_result('desktop', changed, RuntimeError('mock error'))
        self.assertEqual(self.app.desktop_value, original)
        self.assertEqual(round(self.app.desktop_widgets['rounding'].get_value()), original['rounding'])
        self.assertNotIn('desktop', self.app.pending)

    def test_unchanged_wifi_state_keeps_existing_rows(self):
        wifi = self.app.wifi
        wifi.render()
        children = wifi.networks.get_children()
        wifi.render()
        self.assertEqual(wifi.networks.get_children(), children)

    def test_wifi_password_dialog_never_sends_secrets_on_cancel(self):
        if 'wifi' not in self.app.pages:
            self.app.show_page('wifi')
        wifi = self.app.wifi
        wifi.ask_password({'ssid': b'UI-test-only', 'security': 'psk'})
        with patch.object(wifi, 'activate_new') as activate:
            wifi.dialog.response(Gtk.ResponseType.CANCEL)
        activate.assert_not_called()
        self.assertIsNone(wifi.dialog)


if __name__ == '__main__':
    unittest.main()
