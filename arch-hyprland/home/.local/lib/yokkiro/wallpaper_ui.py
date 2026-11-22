#!/usr/bin/python
"""Show a cached wallpaper effect without a fullscreen compositor blur pass."""
import sys
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell
import cairo
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

import desktop_widgets as widget_draw
import desktop_widgets_backend as widget_backend
from desktop_music import MusicWatcher
import palette_backend

NAMESPACE = 'yokkiro-wallpaper-shade'
WALLPAPER_CONFIG = Path.home() / '.config/hypr/hyprpaper.conf'
ALWAYS_WATCH = {WALLPAPER_CONFIG, widget_backend.CONFIG, palette_backend.STATE}
CSS = b'''
#yokkiro-wallpaper-shade {
    background: rgba(0, 0, 0, 0.13);
    background-image: none;
    border: none;
    border-radius: 0;
    box-shadow: none;
}
'''


@lru_cache(maxsize=1)
def wallpaper_entries(config_path, modified_ns, file_size):
    """Read hyprpaper's monitor assignments only when its config changes."""
    text = Path(config_path).read_text()
    text = re.sub(r'(?m)^[ \t]*#.*$', '', text)
    entries = []
    for block in re.findall(r'\bwallpaper\s*\{([^{}]*)\}', text):
        fields = dict(re.findall(r'(?m)^[ \t]*(monitor|path|fit_mode)[ \t]*=[ \t]*(.*?)[ \t]*$', block))
        if fields.get('path'):
            entries.append((fields.get('monitor', ''), fields['path'].strip('\"\''),
                            fields.get('fit_mode', 'cover')))
    return tuple(entries)


@lru_cache(maxsize=4)
def render_wallpaper(path, modified_ns, file_size, width, height, fit_mode, scale, occupied):
    """Cache a few opaque surfaces, not eight full-screen wallpaper copies."""
    with Image.open(path) as source:
        source = ImageOps.exif_transpose(source).convert('RGB')
        if fit_mode == 'contain':
            image = ImageOps.pad(source, (width, height), Image.Resampling.LANCZOS)
        elif fit_mode == 'fill':
            image = source.resize((width, height), Image.Resampling.LANCZOS)
        elif fit_mode == 'tile':
            image = Image.new('RGB', (width, height))
            for y in range(0, height, source.height):
                for x in range(0, width, source.width):
                    image.paste(source, (x, y))
        else:
            image = ImageOps.fit(source, (width, height), Image.Resampling.LANCZOS)
        if occupied:
            # Occupied desks get the calm blurred pass; empty desks show the
            # sharp original where hyprpaper used to sit.
            image = image.filter(ImageFilter.GaussianBlur(4 * scale))
            image = ImageEnhance.Brightness(image).enhance(0.87)
    # Cairo keeps this buffer alive with the surface. RGB24 also lets the
    # compositor skip the original wallpaper hidden beneath this opaque layer.
    pixels = bytearray(image.tobytes('raw', 'BGRX' if sys.byteorder == 'little' else 'XRGB'))
    return cairo.ImageSurface.create_for_data(pixels, cairo.FORMAT_RGB24, width, height)


def parse_state(value):
    result = {}
    for item in value.split(';'):
        if not item:
            continue
        fields = item.split(':')
        if len(fields) != 4:
            raise ValueError('Invalid monitor state')
        name, x, y, enabled = fields
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name) or enabled not in ('0', '1'):
            raise ValueError('Invalid monitor state')
        result[name] = (int(x), int(y), enabled == '1')
    return result


def queue_region(window, width, height, region):
    x, y, w, h, _scale = region
    # Include antialiased outlines, and clip to the monitor.
    left, top = max(0, x - 2), max(0, y - 2)
    window.queue_draw_area(left, top, min(width, x + w + 2) - left,
                           min(height, y + h + 2) - top)


class WallpaperShade(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.yokkiro.wallpaper',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.surfaces = {}
        self.last_error = None
        self.last_state = ''
        self.watchers = {}
        self.refresh_timer = None
        self.clock_timer = None
        self.stats_timer = None
        self.cpu_previous = None
        self.widget_snapshot = None
        self.music = MusicWatcher(self.music_changed)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        action = Gio.SimpleAction.new('state', GLib.VariantType.new('s'))
        action.connect('activate', lambda action, value: self.apply_state(value.get_string()))
        self.add_action(action)
        self.watch_files(ALWAYS_WATCH)

    def do_command_line(self, command_line):
        arguments = command_line.get_arguments()[1:]
        if arguments and arguments != ['serve']:
            return 0 if self.apply_state(arguments[0]) else 1
        return 0

    def make_surface(self, monitor):
        if not GtkLayerShell.is_supported():
            raise RuntimeError('Wallpaper effects require Wayland layer-shell')
        window = Gtk.ApplicationWindow(application=self)
        window.set_name(NAMESPACE)
        window.set_decorated(False)
        window.set_app_paintable(True)
        # Paint a prepared opaque image, rather than asking Hyprland to blur
        # a monitor-sized transparent surface on every damaged frame.
        window.wallpaper = None
        window.show_widgets = False
        window.widget_clock = False
        window.widget_system = False
        window.widgets_allowed = False
        window.music_allowed = False
        window.widget_music = None
        window.widget_palette = None
        window.widget_snapshot = None
        window.widget_time = datetime.now()
        window.connect('draw', self.paint_shade)
        window.set_accept_focus(False)
        window.set_focus_on_map(False)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, NAMESPACE)
        # Below all normal windows; covers the compositor's own background.
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.BOTTOM)
        GtkLayerShell.set_monitor(window, monitor)
        GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_exclusive_zone(window, -1)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(window, edge, True)
        window.connect('map', self.pass_input)
        window.connect('size-allocate', lambda window, allocation: self.mark_opaque(window))
        return window

    @staticmethod
    def paint_shade(window, context):
        context.save()
        context.set_operator(cairo.OPERATOR_SOURCE)
        if window.wallpaper is not None:
            context.scale(window.get_allocated_width() / window.wallpaper.get_width(),
                          window.get_allocated_height() / window.wallpaper.get_height())
            context.set_source_surface(window.wallpaper, 0, 0)
            context.get_source().set_extend(cairo.EXTEND_PAD)
        else:
            # A missing/invalid wallpaper must not cover the desktop in black.
            context.set_source_rgba(0, 0, 0, 0.13)
        context.paint()
        context.restore()
        if window.wallpaper is not None and window.show_widgets:
            context.save()
            context.set_operator(cairo.OPERATOR_OVER)
            if window.widget_clock or window.widget_system:
                widget_draw.paint(context, window.get_allocated_width(), window.get_allocated_height(),
                                  window.widget_time, window.widget_snapshot,
                                  window.widget_palette, window.widget_system, window.widget_clock)
            if window.widget_music is not None:
                widget_draw.paint_music(context, window.get_allocated_width(),
                                        window.get_allocated_height(), window.widget_music,
                                        window.widget_palette, window.widget_clock, window.widget_system)
            context.restore()
        return True

    @staticmethod
    def pass_input(window):
        window.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
        WallpaperShade.mark_opaque(window)

    @staticmethod
    def mark_opaque(window):
        if window.get_window() is not None:
            region = (cairo.Region(cairo.RectangleInt(0, 0, window.get_allocated_width(),
                                                      window.get_allocated_height()))
                      if window.wallpaper is not None else None)
            window.get_window().set_opaque_region(region)

    def watch_files(self, paths):
        # File events keep cached pixels in sync with wallpaper changes, with
        # no polling or compositor IPC while the desktop is idle or dragging.
        for path in self.watchers.keys() - paths:
            self.watchers.pop(path).cancel()
        for path in paths - self.watchers.keys():
            try:
                watcher = Gio.File.new_for_path(str(path)).monitor_file(Gio.FileMonitorFlags.NONE, None)
                watcher.connect('changed', self.schedule_refresh)
                self.watchers[path] = watcher
            except GLib.Error:
                pass

    def schedule_refresh(self, *unused):
        if self.refresh_timer is None:
            self.refresh_timer = GLib.timeout_add(150, self.refresh_wallpaper)

    def refresh_wallpaper(self):
        self.refresh_timer = None
        self.apply_state(self.last_state)
        return GLib.SOURCE_REMOVE

    def load_wallpaper(self, name, monitor, occupied):
        try:
            stat = WALLPAPER_CONFIG.stat()
            entries = wallpaper_entries(str(WALLPAPER_CONFIG), stat.st_mtime_ns, stat.st_size)
            self.watch_files(ALWAYS_WATCH | {Path(item[1]).expanduser() for item in entries})
            entry = next((item for item in reversed(entries) if item[0] == name), None)
            if entry is None:
                entry = next((item for item in reversed(entries) if not item[0]), None)
            if entry is None:
                raise ValueError(f'No wallpaper configured for {name}')
            path = Path(entry[1]).expanduser()
            stat = path.stat()
            geometry = monitor.get_geometry()
            scale = monitor.get_scale_factor()
            image = render_wallpaper(str(path), stat.st_mtime_ns, stat.st_size,
                                     geometry.width * scale, geometry.height * scale,
                                     entry[2], scale, occupied)
            self.last_error = None
            return image
        except (OSError, ValueError) as error:
            message = str(error)
            if message != self.last_error:
                print(f'Wallpaper effect: {message}', file=sys.stderr)
                self.last_error = message
            return None

    @staticmethod
    def queue_widget_area(window, part='system'):
        width, height = window.get_allocated_width(), window.get_allocated_height()
        if width < 100 or height < 100:
            return
        regions = widget_draw.widget_regions(width, height, window.widget_palette,
                                             window.widget_system, window.widget_clock)
        for name, region in regions.items():
            if part in (name, 'all'):
                queue_region(window, width, height, region)

    @staticmethod
    def queue_music_area(window):
        width, height = window.get_allocated_width(), window.get_allocated_height()
        if window.widget_music is None or width < 100 or height < 100:
            return
        region = widget_draw.music_bounds(
            width, height, widget_draw.music_layout(window.widget_music),
            window.widget_clock, window.widget_system, palette=window.widget_palette)
        queue_region(window, width, height, region)

    def music_changed(self, song, progress=False):
        for window in self.surfaces.values():
            if not (window.widgets_allowed and window.music_allowed and window.get_visible()):
                continue
            if progress:
                if window.widget_music is not None:
                    self.queue_music_area(window)
                continue
            if window.widget_music is not None:
                self.queue_music_area(window)
            window.widget_music = song
            window.show_widgets = bool(window.widget_clock or window.widget_system or song)
            if song is not None:
                self.queue_music_area(window)

    def sync_music(self):
        if any(window.widgets_allowed and window.music_allowed and window.get_visible()
               for window in self.surfaces.values()):
            self.music.start()
        else:
            self.music.stop()

    def visible_widgets(self):
        return [window for window in self.surfaces.values()
                if window.show_widgets and window.get_visible()]

    def stop_widgets(self):
        for name in ('clock_timer', 'stats_timer'):
            source = getattr(self, name)
            if source is not None:
                GLib.source_remove(source)
                setattr(self, name, None)
        self.cpu_previous = None
        self.widget_snapshot = None

    def clock_tick(self):
        self.clock_timer = None
        now = datetime.now()
        for window in self.visible_widgets():
            if window.widget_clock and window.widget_time.strftime('%Y-%m-%d %H:%M') != now.strftime('%Y-%m-%d %H:%M'):
                window.widget_time = now
                self.queue_widget_area(window, 'clock')
        if any(window.widget_clock for window in self.visible_widgets()):
            self.schedule_clock()
        return GLib.SOURCE_REMOVE

    def schedule_clock(self):
        if self.clock_timer is None:
            self.clock_timer = GLib.timeout_add_seconds(
                61 - datetime.now().second, self.clock_tick)

    def update_stats(self, windows):
        self.cpu_previous, snapshot = widget_backend.system_snapshot(
            self.cpu_previous, include_gpu=any(w.widget_palette and w.widget_palette.secondary for w in windows))
        if snapshot != self.widget_snapshot:
            self.widget_snapshot = snapshot
            for window in windows:
                window.widget_snapshot = snapshot
                self.queue_widget_area(window)

    def stats_tick(self):
        self.stats_timer = None
        windows = [window for window in self.visible_widgets() if window.widget_system]
        if windows:
            self.update_stats(windows)
            self.stats_timer = GLib.timeout_add_seconds(15, self.stats_tick)
        else:
            self.cpu_previous = None
            self.widget_snapshot = None
        return GLib.SOURCE_REMOVE

    def sync_widget_timers(self):
        windows = self.visible_widgets()
        if not windows:
            self.stop_widgets()
            return
        if any(window.widget_clock for window in windows):
            self.schedule_clock()
        elif self.clock_timer is not None:
            GLib.source_remove(self.clock_timer)
            self.clock_timer = None
        if any(window.widget_system for window in windows):
            if self.stats_timer is None:
                self.update_stats([window for window in windows if window.widget_system])
                # One quick second sample replaces the initial CPU placeholder.
                self.stats_timer = GLib.timeout_add_seconds(1, self.stats_tick)
        elif self.stats_timer is not None:
            GLib.source_remove(self.stats_timer)
            self.stats_timer = None
            self.cpu_previous = None
            self.widget_snapshot = None

    def apply_state(self, value):
        try:
            states = parse_state(value)
        except ValueError:
            return False
        self.last_state = value
        for name in set(self.surfaces) - set(states):
            self.surfaces.pop(name).destroy()
        preferences = widget_backend.preferences()
        display = Gdk.Display.get_default()
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        for name, (x, y, occupied) in states.items():
            monitor = next((m for m in monitors if (m.get_geometry().x, m.get_geometry().y) == (x, y)), None)
            if monitor is None:
                if name in self.surfaces:
                    window = self.surfaces[name]
                    window.show_widgets = False
                    window.widgets_allowed = False
                    window.widget_music = None
                    window.widget_snapshot = None
                    window.hide()
                continue
            window = self.surfaces.get(name)
            if window is None:
                window = self.make_surface(monitor)
                self.surfaces[name] = window
            GtkLayerShell.set_monitor(window, monitor)
            image = self.load_wallpaper(name, monitor, occupied)
            if window.wallpaper is not image:
                window.wallpaper = image
                self.mark_opaque(window)
                window.queue_draw()
            allowed = not occupied and image is not None
            music_allowed = preferences['music']
            song = self.music.snapshot if allowed and music_allowed else None
            show_widgets = allowed and bool(preferences['enabled'] or preferences['system'] or song)
            theme = (palette_backend.PALETTES[palette_backend.active()]
                     if show_widgets or (allowed and music_allowed) else None)
            if (window.show_widgets != show_widgets
                    or window.widgets_allowed != allowed
                    or window.widget_clock != preferences['enabled']
                    or window.widget_system != preferences['system']
                    or window.music_allowed != music_allowed
                    or window.widget_music != song
                    or ((show_widgets or (allowed and music_allowed))
                        and window.widget_palette != theme)):
                if window.show_widgets and (window.widget_clock or window.widget_system):
                    self.queue_widget_area(window, 'all')
                if window.widget_music is not None:
                    self.queue_music_area(window)
                window.show_widgets = show_widgets
                window.widgets_allowed = allowed
                window.widget_clock = preferences['enabled']
                window.widget_system = preferences['system']
                window.music_allowed = music_allowed
                window.widget_music = song
                window.widget_palette = theme
                window.widget_snapshot = (self.widget_snapshot
                                          if show_widgets and window.widget_system else None)
                window.widget_time = datetime.now()
                if show_widgets and (window.widget_clock or window.widget_system):
                    self.queue_widget_area(window, 'all')
                if song is not None:
                    self.queue_music_area(window)
            if not window.get_visible():
                window.show_all()
        self.sync_widget_timers()
        self.sync_music()
        return True


if __name__ == '__main__':
    raise SystemExit(WallpaperShade().run(sys.argv))
