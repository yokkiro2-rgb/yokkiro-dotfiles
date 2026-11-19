"""No live wallpaper, power service or desktop config is changed by these tests."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cairo
from gi.repository import Gio, GLib

import desktop_widgets as draw
import desktop_widgets_backend as backend
import palette_backend
import wallpaper_ui


class WidgetBackendTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir='/tmp/opencode')
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.settings = root / 'widgets.json'
        self.cpu = root / 'stat'
        self.mem = root / 'meminfo'
        self.power = root / 'power'
        self.power.mkdir()
        for name, value in [('CONFIG', self.settings), ('CPU_STAT', self.cpu),
                            ('MEMINFO', self.mem), ('POWER', self.power)]:
            setting = patch.object(backend, name, value)
            setting.start()
            self.addCleanup(setting.stop)

    def test_defaults_are_read_only_and_identical_values_do_not_rewrite(self):
        self.assertEqual(backend.preferences(), backend.DEFAULTS)
        with patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply(backend.DEFAULTS))
        write.assert_not_called()
        self.assertFalse(self.settings.exists())
        self.assertTrue(backend.apply({'enabled': False, 'system': True}))
        self.assertEqual(json.loads(self.settings.read_text())['enabled'], False)
        self.assertTrue(json.loads(self.settings.read_text())['music'])
        with patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply({'enabled': False, 'system': True}))
        write.assert_not_called()

    def test_invalid_preferences_never_overwrite_good_values(self):
        backend.apply({'enabled': False, 'system': False})
        previous = self.settings.read_bytes()
        for value in ({'enabled': 1, 'system': True},
                      {'enabled': True}, {'enabled': True, 'system': True, 'other': False}):
            with self.assertRaises(ValueError):
                backend.apply(value)
        self.assertEqual(self.settings.read_bytes(), previous)

    def test_older_widget_settings_keep_clock_and_system_choices(self):
        self.settings.write_text('{"enabled": false, "system": true}\n')
        self.assertEqual(backend.preferences(),
                         {'enabled': False, 'system': True, 'music': True})
        with patch.object(backend, 'atomic_write') as write:
            self.assertFalse(backend.apply(backend.preferences()))
        write.assert_not_called()
        self.assertTrue(backend.apply({'enabled': False, 'system': True, 'music': False}))
        self.assertFalse(json.loads(self.settings.read_text())['music'])

    def test_missing_preference_file_monitor_sees_atomic_creation(self):
        # GLib's file monitor must also work before the first toggle creates JSON.
        watcher = Gio.File.new_for_path(str(self.settings)).monitor_file(
            Gio.FileMonitorFlags.NONE, None)
        seen = []
        loop = GLib.MainLoop()

        def changed(_monitor, file, _other, event):
            if file.get_path() == str(self.settings) and event == Gio.FileMonitorEvent.CREATED:
                seen.append(event)
                loop.quit()

        watcher.connect('changed', changed)
        backend.apply({'enabled': False, 'system': True})
        timed_out = []
        source = GLib.timeout_add(1500, lambda: (timed_out.append(True), loop.quit(),
                                                  GLib.SOURCE_REMOVE)[-1])
        try:
            loop.run()
        finally:
            watcher.cancel()
            if not timed_out:
                GLib.source_remove(source)
        self.assertFalse(timed_out, 'Не пришло событие создания widgets.json')
        self.assertEqual(seen, [Gio.FileMonitorEvent.CREATED])

    def test_cpu_ram_battery_read_without_processes(self):
        self.cpu.write_text('cpu  100 0 100 600 100 0 0 0 0 0\n')
        self.mem.write_text('MemTotal: 8000000 kB\nMemAvailable: 3000000 kB\n')
        battery = self.power / 'BAT0'
        battery.mkdir()
        (battery / 'capacity').write_text('81\n')
        (battery / 'status').write_text('Discharging\n')
        sample, first = backend.system_snapshot()
        self.assertIsNone(first['cpu'])
        self.assertEqual(first['used'], 5000000)
        self.assertEqual(first['battery'], 81)
        self.cpu.write_text('cpu  200 0 200 650 150 0 0 0 0 0\n')
        _, second = backend.system_snapshot(sample)
        self.assertEqual(second['cpu'], 67)
        self.assertEqual(second['battery_state'], 'Discharging')

    def test_missing_sensors_show_placeholders_instead_of_crashing(self):
        sample, snapshot = backend.system_snapshot()
        self.assertIsNone(sample)
        self.assertIsNone(snapshot['battery'])
        self.assertEqual(snapshot['total'], 0)
        self.assertEqual(draw.columns(snapshot)[0][1], '—')


class WidgetDrawingTests(unittest.TestCase):
    def test_date_and_bounds_fit_small_screens(self):
        self.assertEqual(draw.formatted_date(datetime(2026, 11, 18)), 'Среда · 18 ноября')
        for width, height in ((1920, 1200), (900, 620), (640, 480)):
            for clock, system in ((True, True), (True, False), (False, True)):
                x, y, w, h, _scale = draw.bounds(width, height, system, clock)
                self.assertGreaterEqual(x, 0)
                self.assertGreaterEqual(y, 0)
                self.assertLessEqual(x + w, width)
                self.assertLessEqual(y + h, height)

    def test_clock_and_date_ink_do_not_overlap(self):
        def ink_rows(text, y, font):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, draw.WIDTH, draw.HERO_HEIGHT)
            draw.label(cairo.Context(surface), text, 24, y, font, '#293a49')
            surface.flush()
            pixels = bytes(surface.get_data())
            stride = surface.get_stride()
            return [row for row in range(draw.HERO_HEIGHT)
                    if any(pixels[row * stride + 3:row * stride + draw.WIDTH * 4:4])]

        time = ink_rows('23:59', draw.TIME_TOP, 'Montserrat Bold 73')
        date = ink_rows('Понедельник · 18 ноября', draw.DATE_TOP, 'Noto Sans SemiBold 17')
        self.assertLess(max(time), min(date))

    def test_clock_and_date_are_centered_within_the_clock_card(self):
        for text, top, font in (
            ('08:01', draw.TIME_TOP, 'Montserrat Bold 73'),
            ('23:59', draw.TIME_TOP, 'Montserrat Bold 73'),
            ('Понедельник · 30 сентября', draw.DATE_TOP, 'Noto Sans SemiBold 17'),
        ):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, draw.WIDTH, draw.HERO_HEIGHT)
            draw.label(cairo.Context(surface), text, 16, top, font, '#293a49',
                       draw.WIDTH - 32, centered=True)
            surface.flush()
            pixels, stride = bytes(surface.get_data()), surface.get_stride()
            ink = [x for x in range(draw.WIDTH)
                   if any(pixels[y * stride + x * 4 + 3]
                          for y in range(draw.HERO_HEIGHT))]
            self.assertTrue(ink, text)
            self.assertAlmostEqual((min(ink) + max(ink)) / 2, draw.WIDTH / 2,
                                   delta=8, msg=text)
            self.assertGreaterEqual(min(ink), 16)
            self.assertLess(max(ink), draw.WIDTH - 16)

    def test_widget_paints_on_existing_cairo_surface(self):
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 800, 600)
        context = cairo.Context(surface)
        palette = palette_backend.PALETTES['sky']
        snapshot = {'cpu': 44, 'used': 3200000, 'total': 7800000,
                    'battery': 81, 'battery_state': 'Charging'}
        draw.paint(context, 800, 600, datetime(2026, 11, 18, 18, 42),
                   snapshot, palette)
        surface.flush()
        x, y, _w, _h, _scale = draw.bounds(800, 600)
        offset = ((y + 25) * surface.get_stride() + (x + 25) * 4)
        self.assertNotEqual(bytes(surface.get_data()[offset:offset + 4]), b'\0' * 4)

    def test_cards_keep_only_useful_text(self):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 620)
        snapshot = {'cpu': 44, 'used': 3200000, 'total': 7800000,
                    'battery': 81, 'battery_state': 'Discharging'}
        with patch.object(draw, 'label', wraps=draw.label) as text:
            draw.paint(cairo.Context(surface), 900, 620, datetime(2026, 11, 18, 18, 42),
                       snapshot, palette_backend.PALETTES['sky'])
        labels = [call.args[1] for call in text.call_args_list]
        self.assertNotIn('СЕГОДНЯ', labels)
        self.assertNotIn('СИСТЕМА', labels)
        self.assertIn('18:42', labels)
        self.assertIn('CPU', labels)
        self.assertIn('RAM', labels)
        clock, date = text.call_args_list[:2]
        self.assertTrue(clock.kwargs['centered'])
        self.assertTrue(date.kwargs['centered'])
        self.assertEqual(clock.args[2], 16)
        self.assertEqual(date.args[2], 16)

    def test_wallpaper_cache_has_a_bounded_number_of_fullscreen_surfaces(self):
        self.assertLessEqual(wallpaper_ui.render_wallpaper.cache_info().maxsize, 4)

    def test_split_layout_damage_covers_every_changed_pixel(self):
        # Exercise fractional scaling, old-position erasure, a missing first
        # sample and midnight: each timer must invalidate its own corner.
        width, height = 640, 480
        window = Mock(widget_clock=True, widget_system=True)
        window.get_allocated_width.return_value = width
        window.get_allocated_height.return_value = height
        classic, split = (palette_backend.PALETTES[key] for key in ('sky', 'sky-wheat'))
        before, after = datetime(2026, 11, 18, 23, 59), datetime(2026, 11, 19)
        sample = {'battery': 100, 'battery_state': 'Charging', 'cpu': 3, 'used': 1, 'total': 1}

        def damage(palette, part):
            window.widget_palette = palette
            window.queue_draw_area.reset_mock()
            wallpaper_ui.WallpaperShade.queue_widget_area(window, part)
            return [call.args for call in window.queue_draw_area.call_args_list]

        def render(palette, now, stats):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            draw.paint(cairo.Context(surface), width, height, now, stats, palette)
            surface.flush()
            return surface

        frame = render(classic, before, None)
        corners = damage(split, 'all')
        self.assertEqual(len(corners), 2)
        self.assertTrue(all(h < height / 2 for _, _, _, h in corners))
        for now, stats, rects in ((before, None, damage(classic, 'all') + corners),
                                  (before, sample, damage(split, 'system')),
                                  (after, sample, damage(split, 'clock'))):
            # Copy only scheduled damage from the new raster. This isolates
            # stale pixels from Cairo's clip-dependent subpixel antialiasing.
            fresh = render(split, now, stats)
            ctx = cairo.Context(frame)
            for rect in rects:
                ctx.rectangle(*rect)
            ctx.clip()
            ctx.set_operator(cairo.OPERATOR_SOURCE)
            ctx.set_source_surface(fresh)
            ctx.paint()
            frame.flush()
            self.assertTrue(frame.get_data() == fresh.get_data(), 'Остались старые пиксели')

    def test_system_card_without_clock_is_at_the_top(self):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 600)
        clock = datetime(2026, 11, 18, 18, 42)
        draw.paint(cairo.Context(surface), 800, 600, clock, None,
                   palette_backend.PALETTES['sky'], system=True, clock=False)
        surface.flush()
        x, y, _w, h, _scale = draw.bounds(800, 600, system=True, clock=False)
        pixels = bytes(surface.get_data())
        stride = surface.get_stride()
        self.assertNotEqual(pixels[(y + 25) * stride + (x + 25) * 4 + 3], 0)
        self.assertEqual(pixels[(y + h + 12) * stride + (x + 25) * 4 + 3], 0)

    def test_hidden_desktop_has_no_timer_or_sensor_reads(self):
        app = wallpaper_ui.WallpaperShade()
        hidden = Mock()
        hidden.show_widgets = False
        hidden.widget_clock = True
        hidden.widget_system = True
        hidden.get_visible.return_value = True
        hidden.get_allocated_width.return_value = 1920
        hidden.get_allocated_height.return_value = 1200
        app.surfaces = {'eDP-1': hidden}
        with patch.object(backend, 'system_snapshot') as sensors, \
                patch.object(wallpaper_ui.GLib, 'timeout_add_seconds') as timer:
            app.sync_widget_timers()
        sensors.assert_not_called()
        timer.assert_not_called()
        hidden.show_widgets = True
        with patch.object(backend, 'system_snapshot', return_value=((10, 5), {'cpu': None})) as sensors, \
                patch.object(wallpaper_ui.GLib, 'timeout_add_seconds',
                             side_effect=(101, 102)) as timer:
            app.sync_widget_timers()
        sensors.assert_called_once()
        self.assertEqual(timer.call_count, 2)
        self.assertEqual([call.args[0] for call in timer.call_args_list][-1], 1)
        hidden.show_widgets = False
        with patch.object(wallpaper_ui.GLib, 'source_remove') as remove:
            app.sync_widget_timers()
        self.assertEqual(remove.call_count, 2)
        self.assertIsNone(app.cpu_previous)

    def test_system_only_skips_clock_timer_and_clock_only_skips_sensors(self):
        app = wallpaper_ui.WallpaperShade()
        window = Mock()
        window.show_widgets = True
        window.get_visible.return_value = True
        window.get_allocated_width.return_value = 1920
        window.get_allocated_height.return_value = 1200
        app.surfaces = {'eDP-1': window}
        window.widget_clock, window.widget_system = False, True
        with patch.object(backend, 'system_snapshot', return_value=((100, 50), {'cpu': None})) as sensors, \
                patch.object(wallpaper_ui.GLib, 'timeout_add_seconds', return_value=101) as timer, \
                patch.object(wallpaper_ui.GLib, 'source_remove'):
            app.sync_widget_timers()
            self.assertIsNone(app.clock_timer)
            self.assertEqual(timer.call_count, 1)
            self.assertEqual(timer.call_args.args[0], 1)
            self.assertEqual(draw.bounds(1920, 1200, system=True, clock=False)[3],
                             draw.SYSTEM_HEIGHT)
            app.stats_tick()
            self.assertEqual(timer.call_args.args[0], 15)
            window.widget_clock, window.widget_system = True, False
            window.widget_snapshot = None
            app.sync_widget_timers()
            self.assertIsNone(app.stats_timer)
            self.assertIsNotNone(app.clock_timer)
        self.assertEqual(sensors.call_count, 2)

    def test_occupied_desktop_and_disabled_preferences_drop_cached_readings(self):
        app = wallpaper_ui.WallpaperShade()
        window = Mock()
        window.wallpaper = object()
        window.show_widgets = False
        window.widget_clock = False
        window.widget_system = False
        window.widgets_allowed = False
        window.music_allowed = False
        window.widget_music = None
        window.widget_palette = None
        window.get_visible.return_value = True
        window.get_allocated_width.return_value = 1920
        window.get_allocated_height.return_value = 1200
        app.surfaces = {'eDP-1': window}
        monitor = Mock()
        monitor.get_geometry.return_value = SimpleNamespace(x=0, y=0)
        display = Mock()
        display.get_n_monitors.return_value = 1
        display.get_monitor.return_value = monitor
        with patch.object(app.music, 'start') as music_start, \
                patch.object(app.music, 'stop') as music_stop, \
                patch.object(wallpaper_ui.Gdk.Display, 'get_default', return_value=display), \
                patch.object(wallpaper_ui.GtkLayerShell, 'set_monitor'), \
                patch.object(app, 'load_wallpaper', return_value=window.wallpaper), \
                patch.object(backend, 'system_snapshot', return_value=((100, 50), {'cpu': None})), \
                patch.object(wallpaper_ui.GLib, 'timeout_add_seconds', side_effect=(101, 102)), \
                patch.object(wallpaper_ui.GLib, 'source_remove') as remove:
            self.assertTrue(app.apply_state('eDP-1:0:0:0'))
            self.assertTrue(window.show_widgets)
            self.assertTrue(window.widget_clock and window.widget_system)
            self.assertIsNotNone(window.widget_snapshot)
            music_start.assert_called()
            self.assertTrue(app.apply_state('eDP-1:0:0:1'))
            self.assertFalse(window.show_widgets)
            self.assertIsNone(window.widget_snapshot)
            self.assertIsNone(app.widget_snapshot)
            self.assertEqual(remove.call_count, 2)
            music_stop.assert_called()
            with patch.object(backend, 'preferences',
                              return_value={'enabled': False, 'system': False, 'music': False}):
                self.assertTrue(app.apply_state('eDP-1:0:0:0'))
            self.assertFalse(window.show_widgets)
            self.assertIsNone(app.stats_timer)


if __name__ == '__main__':
    unittest.main()
