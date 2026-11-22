"""Wallpaper choices are tested against temporary files, never the real desktop."""
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import wallpaper_backend as backend


class WallpaperPickerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir='/tmp/opencode')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.folder = self.root / 'wallpapers'
        self.folder.mkdir()
        self.old = self.make_image(self.folder / 'old.png')
        self.new = self.make_image(self.root / 'new.png')
        self.paper = self.root / 'hyprpaper.conf'
        self.lock = self.root / 'hyprlock.conf'
        self.paper.write_text(f'wallpaper {{\n    monitor = eDP-1\n    path = {self.old}\n'
                              f'    fit_mode = cover\n}}\n\n'
                              f'wallpaper {{\n    monitor = DP-1\n    path = /some/other.png\n}}\n'
                              'splash = false\n')
        self.lock.write_text(f'background {{\n    monitor =\n    path = {self.old}\n'
                             '    blur_passes = 3\n}\n\nlabel {\n    text = $TIME\n}\n')
        for name, value in [('FOLDER', self.folder), ('PAPER_CONFIG', self.paper),
                            ('LOCK_CONFIG', self.lock)]:
            setting = patch.object(backend, name, value)
            setting.start()
            self.addCleanup(setting.stop)

    @staticmethod
    def make_image(path):
        Image.new('RGB', (8, 8), (180, 200, 240)).save(path)
        return path

    def test_gallery_and_current_only_read_files(self):
        before = (self.paper.read_bytes(), self.lock.read_bytes())
        self.assertEqual(backend.current(), self.old)
        self.assertEqual(backend.wallpapers(), [self.old])
        self.assertEqual((self.paper.read_bytes(), self.lock.read_bytes()), before)

    def test_apply_changes_only_selected_paths_and_preserves_file_modes(self):
        self.paper.chmod(0o640)
        self.assertTrue(backend.apply(self.new))
        self.assertIn(f'    path = {self.new}\n    fit_mode = cover', self.paper.read_text())
        self.assertIn('monitor = DP-1\n    path = /some/other.png', self.paper.read_text())
        self.assertIn('splash = false', self.paper.read_text())
        self.assertIn(f'    path = {self.new}\n    blur_passes = 3', self.lock.read_text())
        self.assertIn('text = $TIME', self.lock.read_text())
        self.assertEqual(stat.S_IMODE(self.paper.stat().st_mode), 0o640)
        self.assertEqual(backend.current(), self.new)

    def test_unchanged_selection_does_not_rewrite_configs(self):
        with patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply(self.old))
        write.assert_not_called()

    def test_invalid_file_and_missing_lock_path_cannot_partially_apply(self):
        before = self.paper.read_text()
        invalid = self.root / 'bad.png'
        invalid.write_text('not an image')
        with self.assertRaises(Exception):
            backend.apply(invalid)
        self.assertEqual(self.paper.read_text(), before)
        self.lock.write_text('background {\n    monitor =\n}\n')
        with self.assertRaises(ValueError):
            backend.apply(self.new)
        self.assertEqual(self.paper.read_text(), before)

    def test_lock_write_failure_restores_wallpaper(self):
        before = self.paper.read_text()
        original = backend.atomic_write

        def fail_lock(path, contents):
            if path == self.lock:
                raise OSError('lock config is not writable')
            return original(path, contents)

        with patch.object(backend, 'atomic_write', side_effect=fail_lock):
            with self.assertRaises(OSError):
                backend.apply(self.new)
        self.assertEqual(self.paper.read_text(), before)
        self.assertEqual(backend.current(), self.old)

    def test_import_copies_without_overwriting_and_does_not_apply(self):
        before = (self.paper.read_bytes(), self.lock.read_bytes())
        first = backend.import_image(self.new)
        second = backend.import_image(self.new)
        self.assertEqual(first, self.folder / 'new.png')
        self.assertEqual(second, self.folder / 'new-1.png')
        self.assertEqual(first.read_bytes(), self.new.read_bytes())
        self.assertEqual(backend.import_image(first), first)
        self.assertEqual((self.paper.read_bytes(), self.lock.read_bytes()), before)

    def test_control_characters_in_names_are_rejected(self):
        unsafe = self.make_image(self.root / 'bad\nname.png')
        with self.assertRaises(ValueError):
            backend.apply(unsafe)
        self.assertEqual(backend.current(), self.old)


if __name__ == '__main__':
    unittest.main()
