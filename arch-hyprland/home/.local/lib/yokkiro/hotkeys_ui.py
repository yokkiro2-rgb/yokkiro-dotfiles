#!/usr/bin/python
"""A read-only shortcut reference; opens on demand and exits when closed."""
import json
from pathlib import Path
import subprocess
import sys
import threading

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell, Pango
from hotkey_model import rows_from_binds, matches


class Hotkeys(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.yokkiro.hotkeys')
        self.rows = []
        self.closed = False
        self.error = 'Загрузка…'

    def do_startup(self):
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path.home()/'.config/yokkiro/desktop-ui.css'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_name('yokkiro-hotkeys')
        self.window.set_title('Горячие клавиши')
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        if GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_namespace(self.window, 'yokkiro-hotkeys')
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        else:
            self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.connect('key-press-event', self.key_press)
        self.window.connect('destroy', self.on_close)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panel.set_name('hotkeys-panel')
        panel.set_size_request(400, -1)
        self.window.add(panel)
        header = Gtk.Box(spacing=8)
        title = Gtk.Label(label='Горячие клавиши', xalign=0)
        title.get_style_context().add_class('hotkeys-title')
        header.pack_start(title, True, True, 0)
        hint = Gtk.Label(label='Win + H')
        hint.get_style_context().add_class('hotkeys-hint')
        header.pack_start(hint, False, False, 0)
        close = Gtk.Button(label='×')
        close.set_tooltip_text('Закрыть · Esc')
        close.connect('clicked', lambda _: self.window.destroy())
        header.pack_start(close, False, False, 0)
        panel.pack_start(header, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text('Найти действие…')
        self.search.connect('search-changed', lambda _: self.filter_rows())
        self.search.connect('stop-search', lambda _: self.window.destroy())
        panel.pack_start(self.search, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        # A bounded viewport keeps the reference small, even with many binds.
        scroll.set_min_content_height(280)
        scroll.set_max_content_height(280)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        scroll.add(self.list)
        panel.pack_start(scroll, False, False, 0)
        self.message = Gtk.Label(label='Загрузка…')
        self.message.get_style_context().add_class('hotkeys-hint')
        self.list.pack_start(self.message, True, True, 0)
        threading.Thread(target=self.load, daemon=True).start()

    def do_activate(self):
        if self.window.get_visible():
            self.window.destroy()
        else:
            self.window.show_all()
            self.search.grab_focus()

    def on_close(self, *unused):
        self.closed = True

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            window.destroy()
            return True
        return False

    def load(self):
        try:
            result = subprocess.run(['hyprctl', '-j', 'binds'], capture_output=True,
                                    text=True, check=True, timeout=3)
            bindings = json.loads(result.stdout)
            if not isinstance(bindings, list):
                raise ValueError('Expected binding list')
            config = (Path.home()/'.config/hypr/hyprland.lua').read_text()
            rows = rows_from_binds(bindings, config)
            message = '' if rows else 'Сочетания пока не найдены'
            if bindings and not any(item.get('description') for item in bindings):
                rows, message = [], 'Обнови настройки Hyprland и открой меню снова'
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f'Hotkeys: {error}', file=sys.stderr)
            rows, message = [], 'Не удалось прочитать сочетания'
        GLib.idle_add(self.loaded, rows, message)

    def loaded(self, rows, message):
        if self.closed:
            return GLib.SOURCE_REMOVE
        self.rows = rows
        self.error = message
        self.filter_rows()
        return GLib.SOURCE_REMOVE

    def filter_rows(self):
        for child in self.list.get_children():
            child.destroy()
        query = self.search.get_text()
        group = None
        count = 0
        for row in self.rows:
            if not matches(row, query):
                continue
            if row['group'] != group:
                group = row['group']
                heading = Gtk.Label(label=group, xalign=0)
                heading.get_style_context().add_class('hotkeys-section')
                self.list.pack_start(heading, False, False, 0)
            line = Gtk.Box(spacing=12)
            line.get_style_context().add_class('hotkey-row')
            title = Gtk.Label(label=row['title'], xalign=0)
            title.set_ellipsize(Pango.EllipsizeMode.END)
            title.set_max_width_chars(24)
            title.set_tooltip_text(row['title'])
            line.pack_start(title, True, True, 0)
            keys = Gtk.Label(label=row['shortcut'], xalign=1)
            keys.get_style_context().add_class('hotkey-keys')
            line.pack_start(keys, False, False, 0)
            self.list.pack_start(line, False, False, 0)
            count += 1
        if not count:
            message = Gtk.Label(label=getattr(self, 'error', '') or 'Ничего не найдено')
            message.set_line_wrap(True)
            message.set_max_width_chars(38)
            message.get_style_context().add_class('hotkeys-hint')
            self.list.pack_start(message, True, True, 0)
        self.list.show_all()


if __name__ == '__main__':
    raise SystemExit(Hotkeys().run([sys.argv[0]]))
