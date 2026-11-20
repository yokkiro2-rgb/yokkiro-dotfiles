"""Read-only contracts for the Yokkiro Waybar layout."""
import json
from pathlib import Path
import re
import unittest

import bar_backend
from desktop_ui import popup_left

ROOT = Path.home() / '.config/waybar'
BIN = str(Path.home() / '.local/bin') + '/'


def no_duplicate_keys(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('Duplicate config key: ' + key)
        value[key] = item
    return value


def configuration():
    content = '\n'.join(line for line in (ROOT / 'config.jsonc').read_text().splitlines()
                        if not re.match(r'^\s*//', line))
    return json.loads(content, object_pairs_hook=no_duplicate_keys)


def flattened(config, names, parents=()):
    result = []
    for name in names:
        if name.startswith('group/'):
            if name in parents:
                raise ValueError('Recursive module group')
            result.extend(flattened(config, config[name]['modules'], (*parents, name)))
        else:
            result.append(name)
    return result


class WaybarLayoutTests(unittest.TestCase):
    def setUp(self):
        self.config = configuration()

    def test_navigation_and_clock_have_distinct_positions(self):
        for area, canonical in bar_backend.AREAS.items():
            shown = self.config['modules-' + area]
            self.assertEqual([item for item in shown if item in canonical],
                             [item for item in canonical if item in shown])
        right = [item for item in self.config['modules-right']
                 if item in bar_backend.AREAS['right']]
        if 'custom/notification' in right:
            self.assertEqual(right[-1], 'custom/notification')

    def test_module_definitions_are_available_without_duplicates(self):
        modules = flattened(self.config, sum((self.config['modules-' + side]
                                             for side in ['left', 'center', 'right']), []))
        self.assertEqual(len(modules), len(set(modules)))
        original = {
            'hyprland/window', 'hyprland/workspaces', 'clock', 'hyprland/language',
            'network', 'backlight', 'pulseaudio', 'temperature', 'custom/laptop-profile',
            'battery', 'custom/notification', 'tray', 'custom/tray-toggle'}
        # Hidden modules keep their definitions, so they can be restored later.
        self.assertTrue(original.issubset(self.config))
        self.assertTrue(all(module in self.config or module in original for module in modules))
        self.assertNotIn('custom/launcher', modules)

    def test_groups_are_horizontal_and_semantic(self):
        self.assertEqual(self.config['group/controls']['modules'],
                         ['hyprland/language', 'network', 'pulseaudio', 'backlight'])
        self.assertEqual(self.config['group/laptop']['modules'],
                         ['temperature', 'custom/laptop-profile', 'battery'])
        for name in ['group/apps', 'group/controls', 'group/laptop']:
            self.assertEqual(self.config[name]['orientation'], 'horizontal')

    def test_tray_is_reachable_without_hiding_any_app(self):
        group = self.config['group/apps']
        self.assertEqual(group['modules'], ['custom/tray-toggle', 'tray'])
        self.assertTrue(group['drawer']['click-to-reveal'])
        self.assertNotIn('ignored-icons', self.config['tray'])
        self.assertNotIn('exec', self.config['custom/tray-toggle'])

    def test_telemetry_is_started_only_by_clicking_the_static_icon(self):
        module = self.config['custom/system']
        self.assertTrue(module['on-click'].endswith('desktop_ui.py system'))
        self.assertFalse(module['exec-on-event'])
        self.assertTrue({'cpu', 'memory', 'disk', 'user', 'group/system'}.isdisjoint(self.config))
        self.assertNotIn('exec', module)
        self.assertNotIn('interval', module)

    def test_streams_are_not_replaced_with_polling_scripts(self):
        for name in ['custom/laptop-profile', 'custom/notification']:
            module = self.config[name]
            self.assertNotIn('interval', module)
            self.assertFalse(module['exec-on-event'])
        self.assertEqual(self.config['custom/laptop-profile']['exec'],
                         BIN + 'yokkiro-profiles status')
        self.assertEqual(self.config['custom/notification']['exec'],
                         '/usr/bin/python ' + str(Path.home() / '.local/lib/yokkiro/notification_status.py'))

    def test_battery_is_icon_only_except_when_charging_or_low(self):
        battery = self.config['battery']
        for state in ('format', 'format-plugged', 'format-full'):
            self.assertNotIn('{capacity}', battery[state])
        for state in ('charging', 'warning', 'critical', 'plugged-warning', 'plugged-critical'):
            self.assertIn('{capacity}', battery['format-' + state])

    def test_telemetry_popup_is_centered_on_click_and_clamped_to_edges(self):
        self.assertEqual(popup_left(1650, 0, 1920), 1510)
        self.assertEqual(popup_left(1, 0, 1920), 8)
        self.assertEqual(popup_left(1919, 0, 1920), 1632)

    def test_audio_brightness_and_notification_actions_remain_available(self):
        expected = {
            ('pulseaudio', 'on-click'): BIN + 'yokkiro-audio',
            ('pulseaudio', 'on-click-middle'): 'pavucontrol',
            ('pulseaudio', 'on-click-right'): BIN + 'yokkiro-osd volume mute',
            ('pulseaudio', 'on-scroll-up'): BIN + 'yokkiro-osd volume up',
            ('pulseaudio', 'on-scroll-down'): BIN + 'yokkiro-osd volume down',
            ('backlight', 'on-scroll-up'): BIN + 'yokkiro-osd brightness up',
            ('backlight', 'on-scroll-down'): BIN + 'yokkiro-osd brightness down',
            ('network', 'on-click'): BIN + 'yokkiro-settings wifi',
            ('network', 'on-click-right'): 'nm-connection-editor',
            ('clock', 'on-click'): BIN + 'yokkiro-calendar',
            ('custom/notification', 'on-click'): 'swaync-client --toggle-panel',
            ('custom/notification', 'on-click-right'): 'swaync-client --toggle-dnd',
        }
        for (module, event), command in expected.items():
            self.assertEqual(self.config[module][event], command)

    def test_clock_reuses_one_chrono_argument_for_both_fields(self):
        placeholders = re.findall(r'\{([^{}]+)\}', self.config['clock']['format'])
        self.assertTrue(all(item.startswith('0:') for item in placeholders))
        self.assertEqual(len(placeholders), 2)

    def test_panel_reserved_height_and_sensor_rate_are_preserved(self):
        if bar_backend.mode((ROOT / 'style.css').read_text()) == 'compact':
            self.assertEqual((self.config['height'], self.config['margin-top']), (30, 4))
            self.assertGreater(bar_backend.baseline()['height'], self.config['height'])
        else:
            self.assertGreaterEqual(self.config['height'], 24)
        self.assertEqual(self.config['temperature']['interval'], 5)


if __name__ == '__main__':
    unittest.main()
