"""Hardware-independent checks for cached OSD and thumbnail updates."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import desktop_ui
import picker_ui

NATIVE_STUB = '''#!/usr/bin/python
import json, os, sys
name=os.path.basename(sys.argv[0])
with open(os.environ['NATIVE_LOG'],'a') as f:
    f.write(json.dumps([name,*sys.argv[1:]])+'\\n')
if name=='wpctl':
    if os.environ.get('FAIL_WPCTL')=='1': sys.exit(1)
    if sys.argv[1]=='get-volume': print(os.environ.get('VOLUME_RESULT','Volume: 0.65'))
elif name=='brightnessctl':
    print('display,backlight,300,'+os.environ.get('BRIGHTNESS_PERCENT','50%')+',600')
'''


class NativeOSDTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        binary = self.root/'bin'
        binary.mkdir()
        stub = binary/'stub'
        stub.write_text(NATIVE_STUB)
        stub.chmod(0o755)
        for name in ('wpctl','gapplication','brightnessctl','pkill','flock'):
            (binary/name).symlink_to(stub)
        self.log = self.root/'commands.jsonl'
        (self.root/'yokkiro-osd-version').touch()
        self.env = {**os.environ, 'PATH': str(binary)+':'+os.environ['PATH'],
                    'XDG_RUNTIME_DIR': str(self.root), 'NATIVE_LOG': str(self.log)}

    def run_osd(self, *args, **env):
        result = subprocess.run([str(Path.home()/'.local/bin/yokkiro-osd'),*args],
                                env={**self.env,**env}, capture_output=True,text=True)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, calls

    def test_volume_hot_path_applies_once_and_sends_native_update(self):
        result, calls = self.run_osd('volume','up')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(calls,[['wpctl','set-volume','-l','1','@DEFAULT_AUDIO_SINK@','5%+'],
                                ['wpctl','get-volume','@DEFAULT_AUDIO_SINK@'],
                                ['gapplication','action','local.yokkiro.osd','level',"'volume:65:0'"]])

    def test_brightness_uses_csv_result_without_reading_again(self):
        result,calls=self.run_osd('brightness','down',BRIGHTNESS_PERCENT='0%')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(calls,[['brightnessctl','-m','set','5%-'],
                                ['gapplication','action','local.yokkiro.osd','level',"'brightness:0:0'"]])

    def test_microphone_mute_preserves_target_and_mute_state(self):
        result,calls=self.run_osd('microphone','mute',VOLUME_RESULT='Volume: 1.25 [MUTED]')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(calls[0],['wpctl','set-mute','@DEFAULT_AUDIO_SOURCE@','toggle'])
        self.assertEqual(calls[-1][-1],"'microphone:125:1'")

    def test_decimal_parsing_handles_leading_zero_without_octal_math(self):
        result,calls=self.run_osd('volume','down',VOLUME_RESULT='Volume: 0.08')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(calls[-1][-1],"'volume:8:0'")

    def test_bad_arguments_and_failed_hardware_do_not_show_stale_osd(self):
        result,calls=self.run_osd('brightness','mute')
        self.assertEqual(result.returncode,2)
        self.assertEqual(calls,[])
        result,calls=self.run_osd('volume','up',FAIL_WPCTL='1')
        self.assertEqual(result.returncode,1)
        self.assertEqual(len(calls),1)

    def test_unparseable_volume_does_not_update_indicator(self):
        result,calls=self.run_osd('volume','up',VOLUME_RESULT='invalid')
        self.assertEqual(result.returncode,1)
        self.assertFalse(any(c[0]=='gapplication' for c in calls))


class CachedUITests(unittest.TestCase):
    def test_hidden_osd_exits_after_brief_reuse_and_repeats_cancel_exit(self):
        target = SimpleNamespace(window=Mock(), close_timer=0, hide_timer=15,
                                 close_osd=Mock(), hide_osd=Mock(),
                                 caption=Mock(), level=Mock())
        with patch.object(desktop_ui.GLib, 'timeout_add_seconds', side_effect=[101, 102]) as timer, \
                patch.object(desktop_ui.GLib, 'timeout_add', return_value=103), \
                patch.object(desktop_ui.GLib, 'source_remove') as remove:
            self.assertEqual(desktop_ui.DesktopUI.hide_osd(target),
                             desktop_ui.GLib.SOURCE_REMOVE)
            self.assertEqual(target.close_timer, 101)
            self.assertEqual(timer.call_args.args[0], 8)
            target.hide_timer = 0
            desktop_ui.DesktopUI.show_level(target, 'volume', 65, False)
            remove.assert_called_once_with(101)
            self.assertEqual(target.close_timer, 0)
            target.window.show_all.assert_called_once()
            self.assertEqual(desktop_ui.DesktopUI.hide_osd(target),
                             desktop_ui.GLib.SOURCE_REMOVE)
            self.assertEqual(target.close_timer, 102)
        self.assertEqual(desktop_ui.DesktopUI.close_osd(target),
                         desktop_ui.GLib.SOURCE_REMOVE)
        target.window.destroy.assert_called_once()
        self.assertEqual(target.close_timer, 0)

    def test_cold_osd_display_never_changes_hardware_twice(self):
        with patch.object(sys,'argv',['desktop_ui.py','osd-show','volume','65','0']), \
             patch.object(desktop_ui,'DesktopUI') as app, \
             patch.object(desktop_ui,'change_level') as change:
            desktop_ui.main()
        change.assert_not_called()
        app.assert_called_once_with('osd')
        app.return_value.run.assert_called_once_with(['yokkiro-desktop-ui','volume','65','0'])

    def test_native_action_checks_payload_before_display(self):
        target=SimpleNamespace(show_level=Mock())
        desktop_ui.DesktopUI.update_osd(target,None,desktop_ui.GLib.Variant('s','brightness:40:0'))
        target.show_level.assert_called_once_with('brightness',40,False)
        target.show_level.reset_mock()
        for payload in ('bad:40:0','volume:not-a-number:0','volume:40:2'):
            desktop_ui.DesktopUI.update_osd(target,None,desktop_ui.GLib.Variant('s',payload))
        target.show_level.assert_not_called()

    def test_dismiss_cancels_queued_captures_but_keeps_running_results(self):
        queued=Mock();queued.cancel.return_value=True
        running=Mock();running.cancel.return_value=False
        target=SimpleNamespace(mode='switcher',window=Mock(),
                               capture_jobs={'queued':queued,'running':running},
                               capture_pending={'queued','running'})
        picker_ui.Picker.dismiss(target)
        target.window.hide.assert_called_once()
        self.assertEqual(target.capture_pending,{'running'})
        self.assertEqual(set(target.capture_jobs),{'running'})

    def test_closed_window_capture_is_not_retained_in_cache(self):
        target=SimpleNamespace(closing=False,capture_pending={'gone'},capture_jobs={'gone':Mock()},
                               preview_images={},preview_cache={},preview_times={})
        picker_ui.Picker.apply_capture(target,'gone',Mock())
        self.assertEqual(target.preview_cache,{})
        self.assertEqual(target.capture_jobs,{})

    def test_completed_thumbnail_updates_cache_and_freshness_time(self):
        image,pixbuf=Mock(),Mock()
        target=SimpleNamespace(closing=False,capture_pending={'live'},capture_jobs={'live':Mock()},
                               preview_images={'live':image},preview_cache={},preview_times={})
        with patch.object(picker_ui.time,'monotonic',return_value=12.5):
            picker_ui.Picker.apply_capture(target,'live',pixbuf)
        self.assertIs(target.preview_cache['live'],pixbuf)
        self.assertEqual(target.preview_times['live'],12.5)
        image.set_from_pixbuf.assert_called_once_with(pixbuf)


if __name__=='__main__':
    unittest.main()
