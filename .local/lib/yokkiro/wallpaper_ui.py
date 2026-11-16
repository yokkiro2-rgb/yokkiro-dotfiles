#!/usr/bin/python
"""Show a cached wallpaper effect without a fullscreen compositor blur pass."""
import sys
import re
from functools import lru_cache
from pathlib import Path
import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell
import cairo
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

NAMESPACE = 'yokkiro-wallpaper-shade'
WALLPAPER_CONFIG = Path.home() / '.config/hypr/hyprpaper.conf'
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


@lru_cache(maxsize=8)
def render_wallpaper(path, modified_ns, file_size, width, height, fit_mode, scale, occupied):
    """Cache opaque pixels; drawing or moving windows never runs this blur."""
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


class WallpaperShade(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.yokkiro.wallpaper',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.surfaces = {}
        self.last_error = None
        self.last_state = ''
        self.watchers = {}
        self.refresh_timer = None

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
        self.watch_files({WALLPAPER_CONFIG})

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
            self.watch_files({WALLPAPER_CONFIG} | {Path(item[1]).expanduser() for item in entries})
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

    def apply_state(self, value):
        try:
            states = parse_state(value)
        except ValueError:
            return False
        self.last_state = value
        for name in set(self.surfaces) - set(states):
            self.surfaces.pop(name).destroy()
        display = Gdk.Display.get_default()
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        for name, (x, y, occupied) in states.items():
            monitor = next((m for m in monitors if (m.get_geometry().x, m.get_geometry().y) == (x, y)), None)
            if monitor is None:
                if name in self.surfaces:
                    self.surfaces[name].hide()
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
            if not window.get_visible():
                window.show_all()
        return True


if __name__ == '__main__':
    raise SystemExit(WallpaperShade().run(sys.argv))
