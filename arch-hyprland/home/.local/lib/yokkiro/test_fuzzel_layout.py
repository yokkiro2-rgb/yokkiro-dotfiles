"""Fuzzel's compact layout is valid and palette changes leave it in place."""
from configparser import ConfigParser
import json
from pathlib import Path
import subprocess
import unittest

import palette_backend

CONFIG = Path.home() / '.config/fuzzel/fuzzel.ini'
WAYBAR = Path.home() / '.config/waybar/config.jsonc'
BASELINE = Path.home() / '.config/yokkiro/bar-baseline.json'


def parse(text):
    settings = ConfigParser(interpolation=None)
    settings.read_string(text)
    return settings


class FuzzelLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = CONFIG.read_text(encoding='utf-8')
        cls.settings = parse(cls.text)

    def test_top_left_is_clear_of_both_panel_sizes(self):
        main = self.settings['main']
        self.assertEqual(main['anchor'], 'top-left')
        self.assertLessEqual(int(main['x-margin']), 24)
        normal = (json.loads(BASELINE.read_text(encoding='utf-8'))
                  if BASELINE.exists() else None)
        if normal:
            self.assertGreater(int(main['y-margin']),
                               normal['height'] + normal['margin-top'])
        config = WAYBAR.read_text(encoding='utf-8')
        import bar_backend
        current = bar_backend.geometry(config)
        self.assertGreater(int(main['y-margin']),
                           current['height'] + current['margin-top'])

    def test_smaller_menu_preserves_icons_and_keyboard_search(self):
        main = self.settings['main']
        self.assertLessEqual(int(main['lines']), 6)
        self.assertLessEqual(int(main['width']), 30)
        self.assertLessEqual(int(main['line-height']), 23)
        self.assertEqual(main['icons-enabled'], 'yes')
        self.assertEqual(main['terminal'], 'kitty')
        result = subprocess.run(['fuzzel', '--check-config'], capture_output=True,
                                text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_palette_switch_changes_only_colors(self):
        changed = parse(palette_backend.replace_fuzzel(
            self.text, palette_backend.fuzzel_colors('rose')))
        self.assertEqual(dict(changed['main']), dict(self.settings['main']))
        self.assertEqual(dict(changed['border']), dict(self.settings['border']))
        self.assertEqual(dict(self.settings['colors']),
                         palette_backend.fuzzel_colors(palette_backend.active()))


if __name__ == '__main__':
    unittest.main()
