"""Waybar changes are tested in temporary files; no live signal is sent."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bar_backend as backend
import palette_backend


CONFIG = '''{
  // Keep this user comment.
  "height": 36,
  "margin-top": 8,
  "margin-left": 12,
  "margin-right": 12,
  "spacing": 8,
  "modules-left": ["hyprland/workspaces", "hyprland/window"],
  "modules-center": ["clock"],
  "modules-right": [
    "group/apps",
    "custom/system",
    "group/controls",
    "group/laptop",
    "custom/notification"
  ],
  "group/apps": {"modules": ["custom/tray-toggle", "tray"]},
  "custom/system": {"format": "↗", "on-click": "open-system-panel"},
  "group/controls": {"modules": ["hyprland/language", "network", "pulseaudio", "backlight"]},
  "group/laptop": {"modules": ["temperature", "custom/laptop-profile", "battery"]},
  "clock": {"format": "{0:%H:%M}"}
}
'''
STYLE = '/* User styles */\n#clock { color: #fff; }\n' + \
        palette_backend.START + '\n#clock { color: #50758d; }\n' + palette_backend.END + '\n'


class BarBackendTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir='/tmp/opencode')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.root / 'config.jsonc'
        self.style = self.root / 'style.css'
        self.baseline = self.root / 'baseline.json'
        self.config.write_text(CONFIG)
        self.style.write_text(STYLE)
        for name, path in [('CONFIG', self.config), ('STYLE', self.style),
                           ('BASELINE', self.baseline)]:
            setting = patch.object(backend, name, path)
            setting.start()
            self.addCleanup(setting.stop)
        reloader = patch.object(backend, 'reload_waybar')
        self.reloader = reloader.start()
        self.addCleanup(reloader.stop)

    @staticmethod
    def requested(mode='normal', **hidden):
        return {'mode': mode, 'modules': {name: not hidden.get(name, False)
                                         for name in backend.LABELS}}

    @staticmethod
    def parsed(text):
        return json.loads('\n'.join(line for line in text.splitlines()
                                    if not line.strip().startswith('//')))

    def test_opening_page_and_unchanged_apply_do_not_write(self):
        with patch.object(backend, 'atomic_write') as write:
            self.assertEqual(backend.current(), self.requested())
            self.assertFalse(backend.apply(self.requested()))
        write.assert_not_called()
        self.reloader.assert_not_called()
        self.assertFalse(self.baseline.exists())

    def test_compact_and_hidden_groups_restore_full_original(self):
        desired = self.requested(mode='compact', **{'custom/system': True, 'group/apps': True,
                                                    'group/laptop': True})
        self.assertTrue(backend.apply(desired))
        data = self.parsed(self.config.read_text())
        self.assertEqual(data['height'], 30)
        self.assertEqual(data['margin-top'], 4)
        self.assertNotIn('group/apps', data['modules-right'])
        self.assertNotIn('custom/system', data['modules-right'])
        self.assertNotIn('group/laptop', data['modules-right'])
        self.assertEqual(data['group/apps']['modules'], ['custom/tray-toggle', 'tray'])
        self.assertEqual(data['custom/system']['on-click'], 'open-system-panel')
        self.assertEqual(data['group/laptop']['modules'][-1], 'battery')
        self.assertIn('// Keep this user comment.', self.config.read_text())
        self.assertEqual(backend.current(), desired)
        self.assertEqual(json.loads(self.baseline.read_text())['height'], 36)
        self.assertEqual(self.style.read_text().count(palette_backend.START), 1)
        self.assertEqual(self.style.read_text().count(backend.START), 1)
        with patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply(desired))
        write.assert_not_called()
        self.assertEqual(self.reloader.call_count, 1)

        self.assertTrue(backend.apply(self.requested()))
        self.assertEqual(self.config.read_text(), CONFIG)
        self.assertEqual(self.style.read_text(), STYLE)
        self.assertEqual(self.reloader.call_count, 2)

    def test_custom_module_survives_hiding_and_restoring_neighbors(self):
        custom = self.config.read_text().replace(
            '    "group/controls",', '    "custom/weather",\n    "group/controls",')
        self.config.write_text(custom)
        desired = self.requested(**{'group/controls': True})
        backend.apply(desired)
        self.assertIn('custom/weather', backend.modules(self.config.read_text())['right'])
        backend.apply(self.requested())
        right = backend.modules(self.config.read_text())['right']
        self.assertLess(right.index('custom/weather'), right.index('group/controls'))
        self.assertEqual(self.parsed(self.config.read_text())['group/controls']['modules'],
                         ['hyprland/language', 'network', 'pulseaudio', 'backlight'])

    def test_custom_original_geometry_is_restored_after_compact(self):
        changed = CONFIG.replace('"height": 36', '"height": 39')
        changed = changed.replace('"margin-top": 8', '"margin-top": 6')
        self.config.write_text(changed)
        backend.apply(self.requested(mode='compact'))
        self.assertEqual(json.loads(self.baseline.read_text())['height'], 39)
        backend.apply(self.requested())
        self.assertEqual(self.config.read_text(), changed)

    def test_reload_error_rolls_back_config_css_and_snapshot(self):
        before = (self.config.read_bytes(), self.style.read_bytes())
        self.reloader.side_effect = [RuntimeError('test signal error'), None]
        with self.assertRaises(RuntimeError):
            backend.apply(self.requested(mode='compact'))
        self.assertEqual((self.config.read_bytes(), self.style.read_bytes()), before)
        self.assertFalse(self.baseline.exists())
        self.assertEqual(self.reloader.call_count, 2)

    def test_missing_restore_snapshot_refuses_to_change_anything(self):
        backend.apply(self.requested(mode='compact'))
        self.baseline.unlink()
        before = (self.config.read_bytes(), self.style.read_bytes())
        with patch.object(backend, 'atomic_write') as write:
            with self.assertRaises(ValueError):
                backend.apply(self.requested())
        write.assert_not_called()
        self.assertEqual((self.config.read_bytes(), self.style.read_bytes()), before)

    def test_invalid_and_all_hidden_are_rejected(self):
        with self.assertRaises(ValueError):
            backend.apply({'mode': 'compact', 'modules': {name: False
                           for name in backend.LABELS}})
        value = self.requested()
        value['modules']['extra'] = True
        with self.assertRaises(ValueError):
            backend.apply(value)
        self.assertEqual(self.config.read_text(), CONFIG)
        self.reloader.assert_not_called()

    def test_comments_inside_arrays_and_moved_modules_are_not_overwritten(self):
        self.config.write_text(CONFIG.replace('    "group/apps",',
                                               '    // Tray first\n    "group/apps",'))
        with self.assertRaises(ValueError):
            backend.apply(self.requested(mode='compact'))
        self.config.write_text(CONFIG.replace(
            '"modules-left": ["hyprland/workspaces", "hyprland/window"]',
            '"modules-left": ["hyprland/workspaces", "hyprland/window", "clock"]'))
        with self.assertRaises(ValueError):
            backend.apply(self.requested(mode='compact'))
        self.reloader.assert_not_called()

    def test_palette_reapply_does_not_remove_compact_css(self):
        backend.apply(self.requested(mode='compact'))
        updated = palette_backend.css_block(self.style.read_text(), '#clock { color: #975f72; }')
        self.style.write_text(updated)
        self.assertEqual(backend.current()['mode'], 'compact')
        self.assertIn(backend.START, updated)
        backend.apply(self.requested())
        self.assertIn(palette_backend.START, self.style.read_text())
        self.assertNotIn(backend.START, self.style.read_text())


if __name__ == '__main__':
    unittest.main()
