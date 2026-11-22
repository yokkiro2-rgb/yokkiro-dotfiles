"""Run with GDK_BACKEND=broadway to test UI lifecycles without desktop changes."""
import hashlib
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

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
        widgets_path = Path.home() / '.config/yokkiro/widgets.json'
        old_widgets = widgets_path.read_bytes() if widgets_path.exists() else None
        paths = [settings_ui.backend.OVERRIDES, settings_ui.backend.NOTIFICATIONS,
                 Path.home() / '.config/hypr/hyprland.lua',
                 Path.home() / '.config/hypr/hyprpaper.conf',
                 Path.home() / '.config/hypr/hyprlock.conf',
                 Path.home() / '.config/waybar/config.jsonc',
                 Path.home() / '.config/waybar/style.css',
                 Path.home() / '.config/swaync/style.css',
                 Path.home() / '.config/fuzzel/fuzzel.ini',
                 Path.home() / '.config/yokkiro/settings.css',
                 Path.home() / '.config/yokkiro/desktop-ui.css']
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
        self.assertEqual(widgets_path.read_bytes() if widgets_path.exists() else None,
                         old_widgets)

    def test_desktop_widget_switches_only_save_when_toggled(self):
        self.app.sidebar.select_row(self.app.nav['desktop'])
        original = self.app.widget_value.copy()
        with patch.object(self.app, 'queue_save') as queue:
            for key in ('enabled', 'system', 'music'):
                self.app.widget_switches[key].set_active(not original[key])
                self.assertEqual(queue.call_args.args, ('widgets',))
                self.app.set_widget_switches(original)
            self.assertEqual(queue.call_count, 3)
        self.assertEqual(self.app.widget_value, original)

    def test_failed_widget_save_restores_both_switches(self):
        self.app.sidebar.select_row(self.app.nav['desktop'])
        original = self.app.widget_value.copy()
        changed = {**original, 'enabled': not original['enabled']}
        self.app.set_widget_switches(changed)
        with patch.object(settings_ui.widgets_backend, 'preferences', return_value=original), \
                patch.object(self.app.writer, 'busy', return_value=False):
            self.app.write_result('widgets', changed, RuntimeError('test save failure'))
        self.assertEqual(self.app.widget_value, original)
        self.assertEqual(self.app.widget_switches['enabled'].get_active(), original['enabled'])
        self.assertNotIn('widgets', self.app.pending)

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

    def test_wallpaper_thumbnails_are_released_when_page_is_hidden(self):
        self.app.sidebar.select_row(self.app.nav['wallpaper'])
        page = self.app.wallpaper_page
        self.drain()
        self.assertTrue(page.gallery.get_children())
        self.assertIsNotNone(page.selected)
        self.app.sidebar.select_row(self.app.nav['desktop'])
        self.assertEqual(page.gallery.get_children(), [])
        self.assertIsNone(page.selected)
        self.assertIsNone(page.thumbnail_source)

    def test_palette_preview_does_not_apply_or_start_processes(self):
        self.app.sidebar.select_row(self.app.nav['palette'])
        page = self.app.palette_page
        with patch.object(self.app, 'work') as work:
            page.select('rose')
            self.assertEqual(page.selected, 'rose')
            self.assertTrue(page.apply_button.get_sensitive())
            page.select(page.current)
            self.assertFalse(page.apply_button.get_sensitive())
        work.assert_not_called()

    def test_bar_preview_does_not_apply_or_start_processes(self):
        self.app.sidebar.select_row(self.app.nav['bar'])
        page = self.app.bar_page
        selected = page.current['mode']
        alternate = 'compact' if selected == 'normal' else 'normal'
        with patch.object(self.app, 'work') as work:
            getattr(page, alternate).set_active(True)
            self.assertEqual(page.selected['mode'], alternate)
            self.assertTrue(page.apply_button.get_sensitive())
            getattr(page, selected).set_active(True)
            self.assertFalse(page.apply_button.get_sensitive())
        work.assert_not_called()

    def test_bar_apply_uses_existing_worker_only_after_click(self):
        import bar_page
        self.app.sidebar.select_row(self.app.nav['bar'])
        page = self.app.bar_page
        original = {'mode': page.current['mode'], 'modules': page.current['modules'].copy()}
        alternate = 'compact' if original['mode'] == 'normal' else 'normal'
        getattr(page, alternate).set_active(True)
        with patch.object(bar_page.backend, 'apply', return_value=True) as apply:
            page.apply(None)
            self.drain()
        apply.assert_called_once()
        self.assertEqual(page.current['mode'], alternate)
        page.current = original
        getattr(page, original['mode']).set_active(True)
        page.update_preview()

    def test_palette_apply_refreshes_existing_settings_style(self):
        import palette_page
        self.app.sidebar.select_row(self.app.nav['palette'])
        page = self.app.palette_page
        page.select('sage' if page.current != 'sage' else 'rose')
        selected = page.selected
        fake_provider = Mock()
        with patch.object(palette_page.backend, 'apply', return_value=True) as apply, \
                patch.object(self.app, 'style_provider', fake_provider):
            page.apply(None)
            self.drain()
        apply.assert_called_once_with(selected)
        fake_provider.load_from_path.assert_called_once()
        self.assertEqual(page.current, selected)


if __name__ == '__main__':
    unittest.main()
