"""Regression tests for profile policy and live audio routing."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import comfort_backend as b


def stream(index, name='Browser', level=50, **properties):
    return {'index': index, 'sink': 1, 'mute': False,
            'volume': {'left': {'value': round(level * 65536 / 100)}},
            'properties': {'application.name': name, **properties}}


class PowerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = patch.object(b, 'CONFIG', Path(self.temp.name) / 'profiles.json')
        self.config.start()
        self.addCleanup(self.config.stop)

    def test_default_policy_does_not_change_power(self):
        with patch.object(b, 'set_profile') as setter, patch.object(b, 'power_properties') as props:
            b.apply_policy()
            props.assert_not_called()
            setter.assert_not_called()

    def test_policy_persists_and_bad_config_recovers(self):
        value = {'automatic': True, 'ac': 'performance', 'battery': 'power-saver'}
        b.save_policy(value)
        self.assertEqual(b.policy(), value)
        self.assertEqual(b.CONFIG.stat().st_mode & 0o777, 0o600)
        b.CONFIG.write_text('not json')
        self.assertEqual(b.policy(), b.DEFAULT_POLICY)

    def test_invalid_policy_cannot_overwrite_valid_config(self):
        b.save_policy(b.DEFAULT_POLICY)
        with self.assertRaises(ValueError):
            b.save_policy({'automatic': True, 'ac': 'turbo', 'battery': 'balanced'})
        self.assertEqual(b.policy(), b.DEFAULT_POLICY)

    def test_ac_and_battery_select_distinct_profiles(self):
        b.save_policy({'automatic': True, 'ac': 'balanced', 'battery': 'power-saver'})
        props = {'ActiveProfile': 'performance', 'Profiles': [{'Profile': p} for p in b.PROFILE_NAMES]}
        with patch.object(b, 'power_properties', return_value=props), patch.object(b, 'set_profile') as setter:
            with patch.object(b, 'on_battery', return_value=False):
                b.apply_policy()
                setter.assert_called_with('balanced')
            with patch.object(b, 'on_battery', return_value=True):
                b.apply_policy()
                setter.assert_called_with('power-saver')

    def test_unavailable_performance_falls_back_and_active_profile_is_not_rewritten(self):
        b.save_policy({'automatic': True, 'ac': 'performance', 'battery': 'power-saver'})
        props = {'ActiveProfile': 'balanced', 'Profiles': [{'Profile': 'balanced'}, {'Profile': 'power-saver'}]}
        with patch.object(b, 'power_properties', return_value=props), patch.object(b, 'on_battery', return_value=False), patch.object(b, 'set_profile') as setter:
            b.apply_policy()
            setter.assert_not_called()

    def test_manual_selection_disables_auto_only_after_success(self):
        value = {'automatic': True, 'ac': 'balanced', 'battery': 'power-saver'}
        b.save_policy(value)
        with patch.object(b, 'set_profile', side_effect=RuntimeError('unsupported')):
            with self.assertRaises(RuntimeError):
                b.select_profile('performance')
        self.assertTrue(b.policy()['automatic'])
        with patch.object(b, 'set_profile'):
            b.select_profile('power-saver')
        self.assertFalse(b.policy()['automatic'])

    def test_unsupported_profile_is_rejected_before_dbus_write(self):
        with patch.object(b, 'power_properties', return_value={'Profiles': [{'Profile': 'balanced'}]}), patch.object(b, 'dbus_call') as call:
            with self.assertRaises(ValueError):
                b.set_profile('performance')
            call.assert_not_called()


class AudioTests(unittest.TestCase):
    def test_same_app_streams_group_and_dsp_is_hidden(self):
        items = [stream(1, level=30), stream(2, level=70), stream(3, name='EasyEffects'),
                 stream(4, name='Filter', **{'media.role': 'DSP'})]
        result = b.group_streams(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['ids'], [1, 2])
        self.assertEqual(result[0]['volume'], 50)
        self.assertFalse(result[0]['muted'])

    def test_switch_moves_existing_apps_but_never_dsp(self):
        for kind, stream_kind in [('sink', 'sink-input'), ('source', 'source-output')]:
            calls = []
            def run(*args):
                calls.append(args)
                if args[:4] == ('pactl', '-f', 'json', 'list'):
                    return json.dumps([{'index': 8, 'name': 'new-device'}] if args[4] == kind+'s'
                                      else [stream(1), stream(2, name='EasyEffects')])
                return ''
            with patch.object(b, 'command', side_effect=run):
                b.switch_device(kind, 'new-device')
            self.assertIn(('pactl', 'set-default-'+kind, 'new-device'), calls)
            self.assertIn(('pactl', 'move-'+stream_kind, '1', 'new-device'), calls)
            self.assertNotIn(('pactl', 'move-'+stream_kind, '2', 'new-device'), calls)

    def test_disconnected_device_does_not_change_default(self):
        with patch.object(b, 'command', return_value='[]') as command:
            with self.assertRaises(ValueError):
                b.switch_device('sink', 'missing')
            self.assertEqual(command.call_count, 1)

    def test_stream_finishing_during_switch_is_allowed(self):
        steps = [json.dumps([{'index': 8, 'name': 'new'}]), json.dumps([stream(1)]), '', RuntimeError('gone'), '[]']
        with patch.object(b, 'command', side_effect=steps):
            b.switch_device('sink', 'new')

    def test_surviving_unmoved_stream_reports_failure(self):
        steps = [json.dumps([{'index': 8, 'name': 'new'}]), json.dumps([stream(1)]), '', RuntimeError('failed'), json.dumps([stream(1)])]
        with patch.object(b, 'command', side_effect=steps):
            with self.assertRaises(RuntimeError):
                b.switch_device('sink', 'new')

    def test_monitor_sources_are_excluded(self):
        sources = [{'name': 'mic', 'monitor_source': None}, {'name': 'test.monitor'},
                   {'name': 'loopback', 'monitor_source': 'alsa_output'},
                   {'name': 'legacy-monitor', 'monitor_of_sink': 1}]
        results = [json.dumps({'sinks': [], 'sources': sources, 'sink_inputs': [], 'source_outputs': []}),
                   json.dumps({'default_sink_name': 'speaker', 'default_source_name': 'mic'})]
        with patch.object(b, 'command', side_effect=results):
            state = b.audio_state()
        self.assertEqual([s['name'] for s in state['sources']], ['mic'])

    def test_audio_snapshot_uses_two_queries_and_keeps_active_apps(self):
        snapshot = {'sinks': [{'name': 'speaker'}], 'sources': [{'name': 'mic'}],
                    'sink_inputs': [stream(1), stream(2, name='EasyEffects')],
                    'source_outputs': [stream(3, name='Recorder')]}
        info = {'default_sink_name': 'speaker', 'default_source_name': 'mic'}
        with patch.object(b, 'command', side_effect=[json.dumps(snapshot), json.dumps(info)]) as command:
            state = b.audio_state()
        self.assertEqual(command.call_count, 2)
        self.assertEqual(state['sink'], 'speaker')
        self.assertEqual(state['source'], 'mic')
        self.assertEqual([a['name'] for a in state['apps']], ['Browser'])
        self.assertEqual(state['recording'], ['Recorder'])

    def test_audio_snapshot_without_devices_is_valid(self):
        with patch.object(b, 'command', side_effect=['{}', '{}']):
            state = b.audio_state()
        self.assertEqual(state['sinks'], [])
        self.assertEqual(state['sources'], [])
        self.assertEqual(state['apps'], [])
        self.assertEqual(state['sink'], '')

    def test_volume_caps_at_100_and_applies_to_all_app_streams(self):
        with patch.object(b, 'command') as command:
            b.set_level('sink-input', [1, 2], 130)
            self.assertEqual([c.args for c in command.call_args_list],
                             [('pactl', 'set-sink-input-volume', '1', '100%'),
                              ('pactl', 'set-sink-input-volume', '2', '100%')])

    def test_port_validated_before_switch(self):
        device = {'index': 1, 'ports': [{'name': 'headphones'}]}
        with patch.object(b, 'command', return_value=json.dumps([device])) as command:
            b.switch_port('sink', 1, 'headphones')
            command.assert_called_with('pactl', 'set-sink-port', '1', 'headphones')
        with patch.object(b, 'command', return_value=json.dumps([device])) as command:
            with self.assertRaises(ValueError):
                b.switch_port('sink', 1, 'missing')
            self.assertEqual(command.call_count, 1)


if __name__ == '__main__':
    unittest.main()
