"""Self-contained tests: write only to temporary directories, never to real HOME."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp_root = '/tmp/opencode' if Path('/tmp/opencode').is_dir() else None
        self.temp = tempfile.TemporaryDirectory(prefix='dotfiles-', dir=temp_root)
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / 'home'
        self.home.mkdir()

    def run_script(self, script='install.py', *args, success=True):
        env = os.environ.copy()
        env.pop('XDG_CONFIG_HOME', None)
        result = subprocess.run(
            [sys.executable, str(ROOT / script), '--target', str(self.home), *args],
            env=env, capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def test_preview_makes_no_changes(self):
        self.run_script()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_parent_symlink_rejected_without_writes(self):
        outside = Path(self.temp.name) / 'outside'
        outside.mkdir()
        (self.home / '.config').symlink_to(outside)
        self.run_script(success=False)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.home / '.bashrc').exists())

    def test_invalid_target_rejected(self):
        bad = Path(self.temp.name) / 'unsafe target'
        bad.mkdir()
        result = subprocess.run(
            [sys.executable, str(ROOT / 'install.py'), '--target', str(bad)],
            capture_output=True)
        self.assertNotEqual(result.returncode, 0)

    @unittest.skipIf(os.geteuid() == 0, 'Installer intentionally refuses root')
    def test_install_backup_render_and_restore(self):
        bashrc = self.home / '.bashrc'
        bashrc.write_text('original bashrc\n')
        unrelated = self.home / 'keep.txt'
        unrelated.write_text('keep\n')
        self.run_script('install.py', '--apply')
        config = self.home / '.config/hypr/hyprland.lua'
        self.assertIn(str(self.home), config.read_text())
        self.assertNotIn('@HOME@', config.read_text())
        self.assertTrue(os.access(self.home / '.local/bin/yokkiro-settings', os.X_OK))
        css = self.home / '.config/gtk-4.0/gtk.css'
        self.assertTrue(css.is_symlink())
        backups = list((self.home / '.dotfiles-backups').iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / 'files/.bashrc').read_text(), 'original bashrc\n')
        self.run_script('restore.py', str(backups[0]))
        self.assertTrue(config.exists())
        self.run_script('restore.py', str(backups[0]), '--apply')
        self.assertEqual(bashrc.read_text(), 'original bashrc\n')
        self.assertFalse(config.exists())
        self.assertFalse(css.is_symlink())
        self.assertEqual(unrelated.read_text(), 'keep\n')

    @unittest.skipIf(os.geteuid() == 0, 'Installer intentionally refuses root')
    def test_second_install_backs_up_existing_symlinks(self):
        self.run_script('install.py', '--apply')
        self.run_script('install.py', '--apply')
        backups = sorted((self.home / '.dotfiles-backups').iterdir())
        self.assertEqual(len(backups), 2)
        self.assertTrue((backups[1] / 'files/.config/gtk-4.0/assets').is_symlink())
        self.run_script('restore.py', str(backups[1]), '--apply')
        self.assertTrue((self.home / '.config/gtk-4.0/assets').is_symlink())


if __name__ == '__main__':
    unittest.main()
