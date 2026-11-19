"""Local artwork and an event-driven MPRIS lifecycle without changing playback."""
from dataclasses import replace
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cairo
from gi.repository import GLib
from PIL import Image

import desktop_music as music
import desktop_widgets as draw
import palette_backend
import wallpaper_ui


class MusicDataTests(unittest.TestCase):
    def test_metadata_is_bounded_and_live_streams_have_no_progress(self):
        title, artist, length, track_id, art_url = music.song_details({
            'xesam:title': 'a' * 200, 'xesam:artist': ['Singer', 'Другой'],
            'mpris:length': 9223372036854775807,
            'mpris:trackid': '/track/1', 'mpris:artUrl': 'https://example.org/a.jpg',
        })
        self.assertEqual(len(title), 120)
        self.assertEqual(artist, 'Singer, Другой')
        self.assertIsNone(length)
        self.assertEqual(track_id, '/track/1')
        self.assertEqual(art_url, 'https://example.org/a.jpg')
        self.assertEqual(music.song_details(None)[0], 'Без названия')
        self.assertIsNone(music.duration(True))

    def test_remote_covers_are_never_downloaded_and_local_image_is_bounded(self):
        with tempfile.TemporaryDirectory(dir='/tmp/opencode') as directory:
            cover = Path(directory) / 'cover.png'
            Image.new('RGB', (100, 100), '#50758d').save(cover)
            self.assertIsNotNone(music.local_cover(cover.as_uri()))
            self.assertIsNone(music.local_cover('https://example.org/cover.png'))
            self.assertIsNone(music.local_cover('file://remote-host/cover.png'))
            big = Path(directory) / 'too-large.png'
            big.write_bytes(b'x' * (5 * 1024 * 1024))
            self.assertIsNone(music.local_cover(big.as_uri()))

    def test_progress_is_elapsed_locally_without_polling_the_player(self):
        track = music.Track('org.mpris.MediaPlayer2.test', '/track/1', 'Title',
                            'Artist', 180000000, 30000000, 1000000, 1.0, '')
        self.assertEqual(music.elapsed(track, 11000000), 40000000)
        self.assertEqual(music.elapsed(track, 999999999), 180000000)
        layout = draw.music_layout(track)
        x, y, w, h, factor = draw.music_bounds(1920, 1200, layout)
        main_x, main_y, main_width, _height, _factor = draw.bounds(1920, 1200)
        self.assertGreaterEqual(x, main_x + main_width)
        self.assertEqual(y, main_y)
        self.assertLessEqual(x + w, 1920)
        self.assertLessEqual(y + h, 1200)
        for width, height in ((900, 620), (640, 480)):
            x, y, w, h, _scale = draw.music_bounds(width, height, layout)
            self.assertLessEqual(x + w, width)
            self.assertLessEqual(y + h, height)
            stream = draw.music_layout(replace(track, length=None))
            self.assertLess(draw.music_bounds(width, height, stream)[3], h)

    def test_music_card_renders_with_or_without_local_cover(self):
        with tempfile.TemporaryDirectory(dir='/tmp/opencode') as directory:
            path = Path(directory) / 'art.png'
            Image.new('RGB', (100, 100), '#50758d').save(path)
            heights = []
            for art in (None, music.local_cover(path.as_uri())):
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 620)
                track = music.Track('org.mpris.MediaPlayer2.test', '/track/1',
                                    'Очень длинная песня ' * 20, 'Исполнитель',
                                    180000000, 30000000, GLib.get_monotonic_time(),
                                    1.0, path.as_uri(), art)
                draw.paint_music(cairo.Context(surface), 900, 620, track,
                                 palette_backend.PALETTES['sky'])
                surface.flush()
                x, y, _w, h, _scale = draw.music_bounds(900, 620, draw.music_layout(track))
                heights.append(h)
                pixels = bytes(surface.get_data())
                self.assertGreater(pixels[(y + 60) * surface.get_stride() +
                                           (x + 130) * 4 + 3], 0)
            self.assertLess(heights[0], heights[1] / 2)

    def test_live_stream_keeps_only_track_and_artist(self):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 620)
        track = music.Track('org.mpris.MediaPlayer2.test', '/track/1',
                            'Трек', '', None, 0, GLib.get_monotonic_time(), 1.0, '')
        with patch.object(draw, 'label', wraps=draw.label) as text:
            draw.paint_music(cairo.Context(surface), 900, 620, track,
                             palette_backend.PALETTES['sky'])
        self.assertEqual([call.args[1] for call in text.call_args_list], ['Трек'])


class MusicWatcherTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.watcher = music.MusicWatcher(
            lambda track, progress: self.events.append((track, progress)))
        self.watcher.active = True
        self.watcher.bus = Mock()
        self.watcher.cancel = Mock()
        self.name = 'org.mpris.MediaPlayer2.test'
        self.properties = {'PlaybackStatus': GLib.Variant('s', 'Playing'),
                           'Metadata': GLib.Variant('a{sv}', {
                               'xesam:title': GLib.Variant('s', 'Трек'),
                               'xesam:artist': GLib.Variant('as', ['Артист']),
                               'mpris:trackid': GLib.Variant('o', '/track/1'),
                               'mpris:length': GLib.Variant('x', 120000000)}),
                           'Rate': GLib.Variant('d', 1.0),
                           'Position': GLib.Variant('x', 10000000)}
        self.proxy = Mock()
        self.proxy.get_cached_property.side_effect = self.properties.get
        self.watcher.proxies[self.name] = (self.proxy, (1, 2))
        self.watcher.known_names.add(self.name)

    def test_play_pause_resume_seek_and_stop_release_all_work(self):
        with patch.object(self.watcher, 'refresh_position') as position, \
                patch.object(music, 'local_cover', return_value=None), \
                patch.object(music.GLib, 'timeout_add_seconds', return_value=51) as timer, \
                patch.object(music.GLib, 'source_remove') as remove:
            self.watcher.choose_player()
            self.assertEqual(self.watcher.snapshot.title, 'Трек')
            self.assertEqual(self.events[-1][0].artist, 'Артист')
            self.assertEqual(timer.call_count, 1)
            position.assert_called_once()
            self.watcher.choose_player()
            self.assertEqual(timer.call_count, 1)
            self.watcher.progress_tick()
            self.assertTrue(self.events[-1][1])
            self.watcher.player_signal(self.name, 'Seeked', GLib.Variant('(x)', (45000000,)))
            self.assertEqual(self.watcher.snapshot.position, 45000000)
            self.properties['PlaybackStatus'] = GLib.Variant('s', 'Paused')
            self.watcher.choose_player()
            self.assertIsNone(self.watcher.snapshot)
            self.assertIsNone(self.watcher.progress_timer)
            self.properties['PlaybackStatus'] = GLib.Variant('s', 'Playing')
            self.watcher.choose_player()
            self.assertIsNotNone(self.watcher.snapshot)
            self.watcher.stop()
            self.assertFalse(self.watcher.active)
            self.assertIsNone(self.watcher.snapshot)
            self.assertFalse(self.watcher.proxies)
            self.assertIsNone(self.watcher.progress_timer)
            self.assertGreaterEqual(remove.call_count, 2)
        self.assertIsNone(self.watcher.bus)
        self.assertIsNone(self.watcher.cancel)

    def test_stale_async_result_after_stop_is_ignored(self):
        previous = self.watcher.generation
        self.watcher.stop()
        with patch.object(music.Gio.DBusProxy, 'new_finish', return_value=self.proxy):
            self.watcher.proxy_ready(self.name, Mock(), previous)
        self.assertFalse(self.watcher.proxies)
        self.assertEqual(self.events, [])

    def test_late_local_cover_expands_on_metadata_without_polling(self):
        with tempfile.TemporaryDirectory(dir='/tmp/opencode') as directory, \
                patch.object(self.watcher, 'refresh_position'), \
                patch.object(music.GLib, 'timeout_add_seconds', return_value=51), \
                patch.object(music.GLib, 'source_remove'):
            path = Path(directory) / 'later.png'
            metadata = GLib.VariantDict.new(self.properties['Metadata'])
            metadata.insert_value('mpris:artUrl', GLib.Variant('s', path.as_uri()))
            self.properties['Metadata'] = metadata.end()
            changed = GLib.Variant('a{sv}', {'Metadata': self.properties['Metadata']})
            self.watcher.choose_player()
            compact = self.watcher.snapshot
            self.assertIsNone(compact.art)
            Image.new('RGB', (96, 80), '#50758d').save(path)
            with patch.object(music, 'local_cover', wraps=music.local_cover) as decode:
                self.watcher.progress_tick()
                self.watcher.choose_player()
                decode.assert_not_called()
                self.watcher.properties_changed(self.name, self.proxy, changed)
                expanded = self.events[-1][0]
                self.assertIsNotNone(expanded.art)
                self.assertGreater(draw.music_layout(expanded).height, draw.music_layout(compact).height)
                self.watcher.properties_changed(self.name, self.proxy, changed)
                decode.assert_called_once_with(path.as_uri())


class MusicIntegrationTests(unittest.TestCase):
    def test_wheat_player_damage_covers_resize_progress_and_hide(self):
        from gi.repository import GdkPixbuf
        art = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 96, 80)
        art.fill(0x50758dff)
        palette = palette_backend.PALETTES['sky-wheat']
        for width, height, length in ((1920, 1200, 180000000), (640, 480, None)):
            app = wallpaper_ui.WallpaperShade()
            window = Mock(widget_palette=palette, widget_clock=True, widget_system=True,
                          widget_music=None, widgets_allowed=True, music_allowed=True)
            window.get_allocated_width.return_value = width
            window.get_allocated_height.return_value = height
            window.get_visible.return_value = True
            app.surfaces = {'test': window}
            song = music.Track('test', '/track/1', 'Трек', 'Артист', length, 10000000,
                               GLib.get_monotonic_time(), 1.0, '')
            previous = None
            for track, tick in ((song, False), (replace(song, art=art), False),
                                (song, False), (song, bool(length)), (None, False)):
                window.queue_draw_area.reset_mock()
                app.music_changed(track, progress=tick)
                painted = None
                if track is not None:
                    surface = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, (0, 0, width, height))
                    draw.paint_music(cairo.Context(surface), width, height, track, palette)
                    painted = x, y, w, h = surface.ink_extents()
                    self.assertGreater(w * h, 0)
                    self.assertGreater(x + w / 2, width * 0.65)
                    self.assertGreater(y + h / 2, height * 0.65)
                    self.assertLessEqual(x + w, width)
                    self.assertLessEqual(y + h, height)
                    if previous:
                        self.assertAlmostEqual(y + h, previous[1] + previous[3], delta=1)
                damage = [call.args for call in window.queue_draw_area.call_args_list]
                for x, y, w, h in filter(None, (previous, painted)):
                    self.assertTrue(any(l <= x and t <= y and l + dw >= x + w and t + dh >= y + h
                                        for l, t, dw, dh in damage), 'Остался след старой карточки')
                previous = painted

    def test_music_only_visibility_and_hidden_desktop_do_not_poll(self):
        app = wallpaper_ui.WallpaperShade()
        window = Mock()
        window.widgets_allowed = True
        window.music_allowed = True
        window.widget_clock = False
        window.widget_system = False
        window.widget_music = None
        window.show_widgets = False
        window.get_visible.return_value = True
        window.get_allocated_width.return_value = 1920
        window.get_allocated_height.return_value = 1200
        app.surfaces = {'eDP-1': window}
        song = music.Track('org.mpris.MediaPlayer2.test', '/track/1', 'Title',
                           'Artist', 120000000, 0, 0, 1.0, '')
        with patch.object(app.music, 'start') as start, \
                patch.object(app.music, 'stop') as stop, \
                patch.object(wallpaper_ui.GLib, 'timeout_add_seconds') as timer:
            app.sync_music()
            start.assert_called_once()
            app.music_changed(song)
            self.assertTrue(window.show_widgets)
            self.assertEqual(window.widget_music, song)
            app.sync_widget_timers()
            timer.assert_not_called()
            app.music_changed(None)
            self.assertFalse(window.show_widgets)
            window.widgets_allowed = False
            app.sync_music()
            stop.assert_called_once()
            app.music_changed(song)
            self.assertIsNone(window.widget_music)

    def test_music_only_preference_starts_watcher_without_system_timers(self):
        app = wallpaper_ui.WallpaperShade()
        window = Mock()
        window.wallpaper = object()
        window.widgets_allowed = False
        window.music_allowed = False
        window.widget_clock = False
        window.widget_system = False
        window.widget_music = None
        window.widget_palette = None
        window.show_widgets = False
        window.get_visible.return_value = True
        window.get_allocated_width.return_value = 1920
        window.get_allocated_height.return_value = 1200
        app.surfaces = {'eDP-1': window}
        monitor = Mock()
        monitor.get_geometry.return_value = SimpleNamespace(x=0, y=0)
        display = Mock()
        display.get_n_monitors.return_value = 1
        display.get_monitor.return_value = monitor
        song = music.Track('org.mpris.MediaPlayer2.test', '/track/1', 'Title',
                           'Artist', None, 0, 0, 1.0, '')
        with patch.object(wallpaper_ui.Gdk.Display, 'get_default', return_value=display), \
                patch.object(wallpaper_ui.GtkLayerShell, 'set_monitor'), \
                patch.object(app, 'load_wallpaper', return_value=window.wallpaper), \
                patch.object(wallpaper_ui.widget_backend, 'preferences',
                             return_value={'enabled': False, 'system': False, 'music': True}), \
                patch.object(app.music, 'start') as start, \
                patch.object(app.music, 'stop') as stop, \
                patch.object(wallpaper_ui.GLib, 'timeout_add_seconds') as timer:
            app.apply_state('eDP-1:0:0:0')
            self.assertFalse(window.show_widgets)
            self.assertTrue(window.music_allowed)
            start.assert_called_once()
            timer.assert_not_called()
            app.music_changed(song)
            self.assertTrue(window.show_widgets)
            app.apply_state('eDP-1:0:0:1')
            stop.assert_called_once()
            self.assertFalse(window.show_widgets)
            self.assertIsNone(window.widget_music)


if __name__ == '__main__':
    unittest.main()
