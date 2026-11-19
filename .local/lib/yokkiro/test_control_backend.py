"""No radio toggles or desktop changes: all mutations use isolated files/mocks."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import control_backend as backend
import network_ui


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir='/tmp/opencode')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.json = self.root / 'desktop.json'
        self.lua = self.root / 'desktop.lua'
        self.lua.write_text('-- original\n')
        self.notifications = self.root / 'notifications.json'
        for name, value in [('PREFERENCES', self.json), ('OVERRIDES', self.lua),
                            ('NOTIFICATIONS', self.notifications)]:
            current = patch.object(backend, name, value)
            current.start()
            self.addCleanup(current.stop)

    def test_reading_defaults_never_writes_files(self):
        self.assertEqual(backend.preferences(), backend.DEFAULTS)
        self.assertFalse(self.json.exists())
        self.assertEqual(self.lua.read_text(), '-- original\n')

    def test_rejects_lua_injection_and_bool_in_integer_fields(self):
        for value in [{'rounding': '); os.execute("false")'},
                      {'gaps_in': True}, {'blur': 1}, {'unknown': 5}, {'gaps_out': 99}]:
            with self.assertRaises(ValueError):
                backend.validate_preferences(value)

    def test_generated_lua_contains_only_supported_preferences(self):
        text = backend.lua_preferences({**backend.DEFAULTS, 'blur': False})
        self.assertIn('blur = { enabled = false }', text)
        self.assertNotIn('sensitivity', text)
        self.assertNotIn('input', text)
        self.assertNotIn('exec', text)

    def test_successful_apply_uses_config_only_reload(self):
        with patch.object(backend, 'command', return_value='') as command:
            backend.apply_preferences({**backend.DEFAULTS, 'rounding': 8})
        self.assertEqual(json.loads(self.json.read_text())['rounding'], 8)
        self.assertIn('rounding = 8', self.lua.read_text())
        self.assertEqual(command.call_args_list[0].args, ('hyprctl', 'reload', 'config-only'))

    def test_unchanged_preferences_do_not_write_or_reload(self):
        self.json.write_text(json.dumps(backend.DEFAULTS))
        self.lua.write_text(backend.lua_preferences(backend.DEFAULTS))
        with patch.object(backend, 'command') as command, \
                patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply_preferences(backend.DEFAULTS))
        command.assert_not_called()
        write.assert_not_called()

    def test_invalid_json_is_repaired_instead_of_being_treated_as_unchanged(self):
        self.json.write_text('bad json')
        self.lua.write_text(backend.lua_preferences(backend.DEFAULTS))
        with patch.object(backend, 'command', return_value='') as command:
            backend.apply_preferences(backend.DEFAULTS)
        self.assertTrue(command.called)
        self.assertEqual(json.loads(self.json.read_text()), backend.DEFAULTS)

    def test_config_error_rolls_back_both_files(self):
        original = json.dumps(backend.DEFAULTS)
        self.json.write_text(original)
        with patch.object(backend, 'command', side_effect=['', 'parse error', '']):
            with self.assertRaises(RuntimeError):
                backend.apply_preferences({**backend.DEFAULTS, 'blur': False})
        self.assertEqual(self.json.read_text(), original)
        self.assertEqual(self.lua.read_text(), '-- original\n')

    def test_failed_first_apply_removes_only_new_preferences(self):
        with patch.object(backend, 'command', side_effect=RuntimeError('offline')):
            with self.assertRaises(RuntimeError):
                backend.apply_preferences(backend.DEFAULTS)
        self.assertFalse(self.json.exists())
        self.assertEqual(self.lua.read_text(), '-- original\n')

    def test_notification_edit_keeps_widgets_scripts_and_critical_timeout(self):
        original = {'widgets': ['title'], 'timeout-critical': 0,
                    'scripts': {'user': {'exec': 'true'}}}
        self.notifications.write_text(json.dumps(original))
        with patch.object(backend, 'command', return_value=''):
            backend.apply_notifications({'timeout': 8, 'notification-grouping': True})
        value = json.loads(self.notifications.read_text())
        for key in original:
            self.assertEqual(value[key], original[key])
        self.assertEqual(value['timeout'], 8)

    def test_notification_failure_restores_original(self):
        self.notifications.write_text('{"timeout":10}\n')
        with patch.object(backend, 'command', side_effect=RuntimeError('offline')):
            with self.assertRaises(RuntimeError):
                backend.apply_notifications({'timeout': 8, 'notification-grouping': False})
        self.assertEqual(self.notifications.read_text(), '{"timeout":10}\n')

    def test_unchanged_notifications_do_not_write_or_reload(self):
        value = {'timeout': 10, 'notification-grouping': True}
        self.notifications.write_text(json.dumps(value))
        with patch.object(backend, 'command') as command, \
                patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply_notifications(value))
        command.assert_not_called()
        write.assert_not_called()


class MediaControlsTests(unittest.TestCase):
    def test_buttons_are_on_demand_and_never_use_native_remote_art(self):
        config = json.loads((Path.home() / '.config/swaync/config.json').read_text())
        self.assertNotIn('mpris', config['widgets'])
        self.assertIn('buttons-grid#media', config['widgets'])
        buttons = config['widget-config']['buttons-grid#media']['actions']
        self.assertEqual(len(buttons), 3)
        self.assertEqual([button['label'] for button in buttons], ['⏮', '⏯', '⏭'])
        for button, action in zip(buttons, ('previous', 'toggle', 'next')):
            self.assertEqual(button['command'],
                             '/home/yokkiro/.local/bin/yokkiro-control media ' + action)
            self.assertNotIn('update-command', button)
            self.assertNotEqual(button.get('type'), 'toggle')
        css = (Path.home() / '.config/swaync/style.css').read_text()
        self.assertIn('.widget-buttons-grid.media flowboxchild { padding: 0 2px; }', css)
        self.assertIn('min-height: 0;\n  padding: 2px 4px;', css)

    def test_on_click_prefers_playing_player_without_artwork_reads(self):
        bus = Mock()
        calls = []

        def call(_bus, name, _path, _interface, method, _signature=None, args=()):
            calls.append((name, method, args))
            if method == 'ListNames':
                return (['org.mpris.MediaPlayer2.paused', 'org.mpris.MediaPlayer2.playing',
                         'org.other.service'],)
            if method == 'Get':
                if args[1] == 'PlaybackStatus':
                    return ('Playing' if name.endswith('.playing') else 'Paused',)
                return (True,)
            return ()

        with patch.object(backend, 'session_bus', return_value=bus), \
                patch.object(backend, 'bus_call', side_effect=call):
            self.assertTrue(backend.media_action('toggle'))
        self.assertEqual([item for item in calls if item[1] == 'PlayPause'],
                         [('org.mpris.MediaPlayer2.playing', 'PlayPause', ())])
        self.assertFalse(any('artUrl' in repr(item) or 'Metadata' in repr(item)
                             for item in calls))

    def test_missing_player_and_invalid_action_never_change_playback(self):
        with patch.object(backend, 'session_bus', return_value=Mock()), \
                patch.object(backend, 'bus_call', return_value=([],)) as call:
            self.assertFalse(backend.media_action('previous'))
        call.assert_called_once()
        with patch.object(backend, 'session_bus') as session:
            self.assertEqual(backend.main(['media', 'invalid']), 2)
        session.assert_not_called()

    def test_unavailable_next_does_not_target_a_different_paused_player(self):
        calls = []

        def call(_bus, name, _path, _interface, method, _signature=None, args=()):
            calls.append((name, method, args))
            if method == 'ListNames':
                return (['org.mpris.MediaPlayer2.playing', 'org.mpris.MediaPlayer2.paused'],)
            if args and args[1] == 'PlaybackStatus':
                return ('Playing' if name.endswith('.playing') else 'Paused',)
            if args and args[1] == 'CanGoNext':
                return (not name.endswith('.playing'),)
            return (True,)

        with patch.object(backend, 'session_bus', return_value=Mock()), \
                patch.object(backend, 'bus_call', side_effect=call):
            self.assertFalse(backend.media_action('next'))
        self.assertFalse(any(name.endswith('.paused') and method == 'Next'
                             for name, method, _args in calls))


class WriterTests(unittest.TestCase):
    def test_only_latest_queued_snapshot_is_saved(self):
        executor, action, completed = Mock(), Mock(), Mock()
        writer = backend.LatestWriter(executor, {'desktop': action}, completed)
        for value in range(4):
            writer.submit('desktop', {'value': value})
        executor.submit.assert_called_once()
        self.assertTrue(writer.busy('desktop'))
        writer.drain()
        action.assert_called_once_with({'value': 3})
        completed.assert_called_once_with('desktop', {'value': 3}, None)
        self.assertFalse(writer.busy('desktop'))
        self.assertFalse(writer.running)

    def test_inflight_save_keeps_latest_followup_and_drains_before_exit(self):
        applied = []
        writer = None

        def action(value):
            applied.append(value)
            self.assertTrue(writer.busy('desktop'))
            if value['value'] == 1:
                writer.submit('desktop', {'value': 2})
                writer.submit('desktop', {'value': 3})
        writer = backend.LatestWriter(Mock(), {'desktop': action}, Mock())
        writer.submit('desktop', {'value': 1})
        writer.drain()
        self.assertEqual(applied, [{'value': 1}, {'value': 3}])

    def test_failure_does_not_block_another_section(self):
        failed = Mock(side_effect=RuntimeError('test failure'))
        success, completed = Mock(), Mock()
        writer = backend.LatestWriter(Mock(), {'desktop': failed, 'notifications': success}, completed)
        writer.submit('desktop', {'value': 1})
        writer.submit('notifications', {'value': 2})
        writer.drain()
        success.assert_called_once_with({'value': 2})
        self.assertIsInstance(completed.call_args_list[0].args[2], RuntimeError)
        self.assertFalse(writer.running)

    def test_skip_check_uses_committed_value_before_ui_callback_runs(self):
        writer = backend.LatestWriter(Mock(), {'desktop': Mock()}, Mock())
        old, new = {'value': 1}, {'value': 2}
        self.assertTrue(writer.settled('desktop', old, old))
        writer.submit('desktop', new)
        self.assertFalse(writer.settled('desktop', old, old))
        writer.drain()
        self.assertFalse(writer.settled('desktop', old, old))
        self.assertTrue(writer.settled('desktop', new, old))


class DiagnosticTests(unittest.TestCase):
    def test_binding_conflicts_respect_modifiers_submaps_and_release(self):
        first = {'modmask': 64, 'description': 'First [SUPER + Q]'}
        independent = [first, {**first, 'release': True}, {**first, 'submap': 'resize'},
                       {**first, 'modmask': 65}, {'modmask': 64, 'key': 'W'}]
        self.assertEqual(backend.duplicate_bindings(independent), [])
        duplicates = backend.duplicate_bindings([*independent,
                                                {'modmask': 64, 'description': 'Second [SUPER+Q]'}])
        self.assertEqual(len(duplicates), 1)

    def test_diagnostic_report_is_plain_text(self):
        report = backend.diagnostic_report([{'title': 'Wi-Fi', 'state': 'ok', 'detail': 'Включён'}])
        self.assertIn('Wi-Fi — Включён', report)

    def test_test_notification_respects_dnd_and_is_not_critical(self):
        with patch.object(backend, 'command') as command:
            backend.test_notification()
        command.assert_called_once()
        self.assertEqual(command.call_args.args[0], 'notify-send')
        self.assertIn('normal', command.call_args.args)
        self.assertFalse(any('dnd' in item for item in command.call_args.args))

    def test_clipboard_text_is_stdin_not_shell_arguments(self):
        value = 'IP / report; $not-a-command'
        with patch.object(backend.subprocess, 'run') as run:
            backend.copy_text(value)
        self.assertEqual(run.call_args.kwargs['input'], value)
        self.assertNotIn(value, run.call_args.args[0])
        self.assertNotIn('shell', run.call_args.kwargs)


class NetworkTests(unittest.TestCase):
    def test_security_flags(self):
        for flags, privacy, expected in [(0, False, 'open'), (0, True, 'wep'),
                                          (256, True, 'psk'), (1280, True, 'sae'),
                                          (512, True, 'enterprise'), (2048, False, 'owe')]:
            self.assertEqual(backend.security_kind(privacy, 0, flags), expected)

    def test_deduplication_retains_active_ap_and_separate_security(self):
        items = [{'ssid': b'network', 'security': 'psk', 'strength': 90, 'active': False},
                 {'ssid': b'network', 'security': 'psk', 'strength': 30, 'active': True},
                 {'ssid': b'network', 'security': 'open', 'strength': 60, 'active': False},
                 {'ssid': b'', 'security': 'open', 'strength': 100, 'active': False}]
        value = backend.strongest_networks(items)
        self.assertEqual(len(value), 2)
        self.assertTrue(value[0]['active'])
        self.assertEqual(value[0]['strength'], 30)

    def test_password_rules_include_utf8_byte_length_and_hex_psk(self):
        self.assertFalse(network_ui.password_valid('psk', 'short'))
        self.assertTrue(network_ui.password_valid('psk', 'not-a-real-password'))
        self.assertTrue(network_ui.password_valid('psk', 'a' * 64))
        self.assertFalse(network_ui.password_valid('psk', 'z' * 64))
        self.assertFalse(network_ui.password_valid('psk', 'я' * 32))
        self.assertTrue(network_ui.password_valid('sae', 'a'))
        self.assertFalse(network_ui.password_valid('sae', ''))

    def test_new_connections_validate_without_touching_networkmanager(self):
        for security, password in [('open', None), ('psk', 'test-password-only'),
                                   ('sae', 'test-password-only'), ('owe', None)]:
            connection = network_ui.new_connection(b'unit-test-only', security, password)
            self.assertTrue(connection.verify())
            self.assertEqual(connection.get_setting_wireless().get_ssid().get_data(), b'unit-test-only')

    def test_enterprise_is_not_silently_downgraded(self):
        with self.assertRaises(ValueError):
            network_ui.new_connection(b'test', 'enterprise')

    def test_state_query_does_not_toggle_a_radio(self):
        with patch.object(backend, 'radio_state', return_value=True), \
                patch.object(backend, 'set_radio') as setter, patch('builtins.print'):
            self.assertEqual(backend.main(['state', 'wifi']), 0)
        setter.assert_not_called()

    def test_missing_toggle_environment_is_rejected(self):
        with patch.dict('os.environ', {}, clear=True), patch.object(backend, 'set_radio') as setter:
            self.assertEqual(backend.main(['set', 'wifi']), 2)
        setter.assert_not_called()


if __name__ == '__main__':
    unittest.main()
