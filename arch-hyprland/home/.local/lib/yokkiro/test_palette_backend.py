"""Preset application never touches the live CSS, lock screen or services."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bar_backend
import palette_backend as backend


class PaletteTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir='/tmp/opencode')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        app_config = patch.object(backend, 'APP_CONFIG', self.root / 'app-config')
        self.app_config = app_config.start()
        self.addCleanup(app_config.stop)
        session = patch.object(backend.app_theme, 'SessionSettings')
        self.session = session.start()
        self.session.return_value.changes = {}
        self.addCleanup(session.stop)
        originals = {
            'WAYBAR': '/* Custom header */\n#clock { color: #abc; }\n',
            'SWAYNC': ':root { --cc-bg: #eee; }\n/* custom */\n',
            'SETTINGS': '#settings-panel { color: #123; }\n',
            'DESKTOP': '#osd-panel { background: #eee; }\n',
            'BORDER': backend.BORDER_HEADER,
            'KITTY': '# Personal colors\nselection_background #454545\nbackground_opacity 0.86\n',
            'FUZZEL': '[main]\nfont=Custom Font\n[colors]\n' +
                      ''.join(f'{key}={value}\n' for key, value in backend.fuzzel_colors('cold').items()) +
                      '[border]\nwidth=3\n',
            'LOCK': 'background {\n    path = /user/wallpaper.png\n}\n'
                    'shape {\n    color = rgba(252, 247, 239, 0.28)\n    rounding = 0\n}\n'
                    'label {\n    text = <span line_height="97280" foreground="#334455">%M</span>\n'
                    '    color = rgba(72, 67, 63, 0.96)\n}\n'
                    'input-field {\n' +
                    ''.join(f'    {key} = {value}\n'
                            for key, value in backend.lock_colors('cold')['input-field'].items()) +
                    '    dots_size = 0.16\n}\n',
        }
        self.paths = {}
        for name, content in originals.items():
            path = self.root / name.lower()
            path.write_text(content)
            self.paths[name] = path
            setting = patch.object(backend, name, path)
            setting.start()
            self.addCleanup(setting.stop)
        self.originals = originals
        state = patch.object(backend, 'STATE', self.root / 'palette.json')
        state.start()
        self.addCleanup(state.stop)
        reload_service = patch.object(backend, 'reload_swaync')
        self.reload_service = reload_service.start()
        self.addCleanup(reload_service.stop)
        waybar = patch.object(bar_backend, 'reload_waybar')
        self.reload_waybar = waybar.start()
        self.addCleanup(waybar.stop)
        for name in ('reload_border', 'reload_kitty'):
            setting = patch.object(backend, name)
            setattr(self, name, setting.start())
            self.addCleanup(setting.stop)

    def test_reading_and_previewing_palette_does_not_write_anything(self):
        with patch.object(backend, 'atomic_write') as write:
            self.assertEqual(backend.active(), 'cold')
            self.assertIn('sky-wheat', backend.PALETTES)
            self.assertEqual(backend.rgb(backend.PALETTES['sage'].accent), (86, 118, 95))
        write.assert_not_called()
        self.reload_service.assert_not_called()
        self.assertFalse(backend.STATE.exists())

    def test_apply_reapply_and_switch_only_managed_colors(self):
        self.assertTrue(backend.apply('sage'))
        self.assertEqual(backend.active(), 'sage')
        for name in ('WAYBAR', 'SWAYNC', 'SETTINGS', 'DESKTOP'):
            value = self.paths[name].read_text()
            self.assertTrue(value.startswith(self.originals[name]))
            self.assertEqual(value.count(backend.START), 1)
            self.assertEqual(value.count(backend.END), 1)
        self.assertIn('font=Custom Font', self.paths['FUZZEL'].read_text())
        self.assertIn('[border]\nwidth=3', self.paths['FUZZEL'].read_text())
        self.assertIn('path = /user/wallpaper.png', self.paths['LOCK'].read_text())
        self.assertIn('dots_size = 0.16', self.paths['LOCK'].read_text())
        self.assertIn('rgba(86, 118, 95, 0.95)', self.paths['LOCK'].read_text())
        with patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply('sage'))
        write.assert_not_called()
        self.assertEqual(self.reload_service.call_count, 1)

        self.assertTrue(backend.apply('rose'))
        self.assertIn('#975f72', self.paths['WAYBAR'].read_text())
        self.assertEqual(self.paths['WAYBAR'].read_text().count(backend.START), 1)
        self.assertTrue(backend.apply('graphite'))
        self.assertEqual(backend.active(), 'graphite')
        for name in ('WAYBAR', 'SWAYNC', 'SETTINGS', 'DESKTOP'):
            value = self.paths[name].read_text()
            self.assertTrue(value.startswith(self.originals[name]))
            self.assertNotIn('#975f72', value)
        self.assertIn('#414141', self.paths['WAYBAR'].read_text())

    def test_wheat_focus_lock_clock_and_terminal_selection_follow_palette(self):
        backend.apply('sky-wheat')
        self.assertIn('@define-color yk_accent #875511;', backend.WAYBAR.read_text())
        self.assertIn('active_border = "rgb(875511)"', backend.BORDER.read_text())
        self.assertIn('foreground="##dfb675">%M', backend.LOCK.read_text())
        self.assertTrue(backend.KITTY.read_text().startswith(self.originals['KITTY']))
        self.assertIn('selection_background #875511\nselection_foreground #ffffff',
                      backend.KITTY.read_text())
        self.assertFalse(backend.apply('sky-wheat'))
        self.reload_border.assert_called_once()
        self.reload_kitty.assert_called_once()
        self.reload_waybar.assert_called_once()
        backend.apply('graphite')
        self.assertIn('foreground="##414141">%M', backend.LOCK.read_text())
        self.assertIn('active_border = "rgb(414141)"', backend.BORDER.read_text())
        self.assertNotIn('#875511', backend.KITTY.read_text())

    def test_rejected_border_restores_preceding_palette_and_kitty(self):
        backend.apply('sky')
        before = {path: path.read_bytes() for path in (*self.paths.values(), backend.STATE)}
        self.reload_border.side_effect = [RuntimeError('rejected'), None]
        with self.assertRaisesRegex(RuntimeError, 'rejected'):
            backend.apply('sky-wheat')
        for path, expected in before.items():
            self.assertEqual(path.read_bytes(), expected)

    def test_reload_failure_rolls_back_all_files_and_state(self):
        self.assertTrue(backend.apply('sky'))
        before = {name: path.read_bytes() for name, path in self.paths.items()}
        old_state = backend.STATE.read_bytes()
        self.reload_service.reset_mock()
        self.reload_service.side_effect = [RuntimeError('reload error'), None]
        with self.assertRaises(RuntimeError):
            backend.apply('sand')
        for name, path in self.paths.items():
            self.assertEqual(path.read_bytes(), before[name], name)
        self.assertEqual(backend.STATE.read_bytes(), old_state)
        self.assertEqual(self.reload_service.call_count, 2)

    def test_app_theme_tracks_palette_and_rollback_restores_gtk_settings(self):
        gtk3 = self.app_config / 'gtk-3.0/settings.ini'
        gtk4 = self.app_config / 'gtk-4.0/gtk.css'
        gtk3.parent.mkdir(parents=True)
        gtk3.write_text('[Settings]\ngtk-icon-theme-name=custom-icons\n')
        backend.apply('cold')
        self.session.assert_called_with(True)
        self.assertIn('gtk-theme-name=adw-gtk3-dark', gtk3.read_text())
        self.assertIn('--accent-bg-color: #4fc3f7;', gtk4.read_text())
        backend.apply('sky-wheat')
        self.session.assert_called_with(False)
        self.assertIn('gtk-icon-theme-name=custom-icons', gtk3.read_text())
        self.assertIn('gtk-theme-name=adw-gtk3\n', gtk3.read_text())
        self.assertIn('--accent-bg-color: #875511;', gtk4.read_text())
        before = gtk3.read_bytes(), gtk4.read_bytes()
        self.reload_service.side_effect = [RuntimeError('reload error'), None]
        with self.assertRaises(RuntimeError):
            backend.apply('cold')
        self.session.return_value.rollback.assert_called_once()
        self.assertEqual((gtk3.read_bytes(), gtk4.read_bytes()), before)

    def test_file_write_failure_restores_user_css(self):
        original = backend.atomic_write
        before = {name: path.read_bytes() for name, path in self.paths.items()}

        def fail_on_fuzzel(path, value):
            if path == self.paths['FUZZEL']:
                raise OSError('test write error')
            return original(path, value)

        with patch.object(backend, 'atomic_write', side_effect=fail_on_fuzzel):
            with self.assertRaises(OSError):
                backend.apply('lavender')
        for name, path in self.paths.items():
            self.assertEqual(path.read_bytes(), before[name], name)
        self.assertFalse(backend.STATE.exists())

    def test_custom_css_outside_generated_block_survives_switching(self):
        backend.apply('sage')
        with self.paths['WAYBAR'].open('a') as stream:
            stream.write('#my-custom-module { padding: 12px; }\n')
        backend.apply('sky')
        self.assertIn('#my-custom-module { padding: 12px; }', self.paths['WAYBAR'].read_text())
        backend.apply('graphite')
        self.assertEqual(backend.css_block(self.paths['WAYBAR'].read_text(), ''),
                          self.originals['WAYBAR'] + '#my-custom-module { padding: 12px; }\n')

    def test_invalid_input_and_corrupted_css_are_rejected_before_write(self):
        with patch.object(backend, 'atomic_write') as write:
            with self.assertRaises(ValueError):
                backend.apply('other\n:root {}')
        write.assert_not_called()
        self.paths['WAYBAR'].write_text(backend.START + '\n/* missing closing marker */\n')
        with patch.object(backend, 'atomic_write') as write:
            with self.assertRaises(ValueError):
                backend.apply('lavender')
        write.assert_not_called()
        self.reload_service.assert_not_called()

    def test_all_palettes_have_readable_text_and_active_states(self):
        for name, palette in backend.PALETTES.items():
            colors = backend.roles(palette)
            for role in ('ink', 'muted', 'accent', 'warning', 'danger', 'good'):
                self.assertGreaterEqual(backend.contrast(colors[role], palette.surface), 4.5,
                                        (name, role))
            self.assertGreaterEqual(backend.contrast(colors['on_accent'], palette.accent), 4.5, name)
            for dark, surface in ((False, '#ebebed'), (True, '#36363a')):
                foreground = backend.app_accent_text(palette.accent, dark)
                self.assertGreaterEqual(backend.contrast(foreground, surface), 4.5, (name, dark))


if __name__ == '__main__':
    unittest.main()
