#!/usr/bin/python
"""Small, event-driven audio and laptop-profile popups."""
import concurrent.futures
from pathlib import Path
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell, Pango
import comfort_backend as backend


def label(text, style=None):
    item = Gtk.Label(label=text, xalign=0)
    item.set_ellipsize(Pango.EllipsizeMode.END)
    item.set_max_width_chars(38)
    if style:
        item.get_style_context().add_class(style)
    return item


def combo(items, active):
    widget = Gtk.ComboBoxText()
    for key, text in items:
        widget.append(str(key), text)
    widget.set_active_id(str(active))
    for cell in widget.get_cells():
        if isinstance(cell, Gtk.CellRendererText):
            cell.set_property('ellipsize', Pango.EllipsizeMode.END)
            cell.set_property('max-width-chars', 30)
    return widget


class Controls(Gtk.Application):
    def __init__(self, mode):
        super().__init__(application_id='local.yokkiro.controls.' + mode)
        self.mode = mode
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.closed = False
        self.busy = False
        self.pending_refresh = False
        self.refresh_timer = None
        self.volume_timers = {}
        self.dragging = False
        self.subscription = None
        self.mutations = 0
        self.power_bus = None
        self.power_signal = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path.home() / '.config/yokkiro/desktop-ui.css'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_name('yokkiro-controls')
        self.window.set_title('Звук' if self.mode == 'audio' else 'Профили ноутбука')
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        if GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_namespace(self.window, 'yokkiro-controls')
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
            GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.RIGHT, True)
            GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.TOP, 54)
            GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.RIGHT, 12)
        self.window.connect('key-press-event', self.on_key)
        self.window.connect('destroy', self.close)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.set_name('control-panel')
        panel.set_size_request(340, -1)
        self.window.add(panel)
        header = Gtk.Box(spacing=8)
        header.pack_start(label(self.window.get_title(), 'control-title'), True, True, 0)
        refresh = Gtk.Button(label='↻')
        refresh.set_tooltip_text('Обновить')
        refresh.connect('clicked', lambda _: self.refresh())
        header.pack_start(refresh, False, False, 0)
        close = Gtk.Button(label='×')
        close.set_tooltip_text('Закрыть · Esc')
        close.connect('clicked', lambda _: self.window.destroy())
        header.pack_start(close, False, False, 0)
        panel.pack_start(header, False, False, 0)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.pack_start(self.content, False, False, 0)
        self.status = label('Загрузка…', 'control-status')
        self.status.set_line_wrap(True)
        self.status.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.status.set_no_show_all(True)
        self.status.show()
        panel.pack_start(self.status, False, False, 0)
        if self.mode == 'audio':
            advanced = Gtk.Button(label='Полный микшер')
            advanced.connect('clicked', self.open_mixer)
            panel.pack_start(advanced, False, False, 0)
            self.subscribe_audio()
        else:
            subprocess.Popen([str(Path.home()/'.local/bin/yokkiro-profiles'), 'watch'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            Gio.bus_get(Gio.BusType.SYSTEM, None, self.power_bus_ready)
        self.refresh()

    def do_activate(self):
        if self.window.get_visible():
            self.window.destroy()
        else:
            self.window.show_all()

    def on_key(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            window.destroy()
            return True
        return False

    def close(self, *unused):
        self.closed = True
        for timer in [self.refresh_timer, *self.volume_timers.values()]:
            if timer:
                GLib.source_remove(timer)
        if self.subscription:
            self.subscription.force_exit()
        if self.power_bus and self.power_signal:
            self.power_bus.signal_unsubscribe(self.power_signal)
        self.pool.shutdown(wait=False, cancel_futures=True)

    def open_mixer(self, button):
        self.window.destroy()
        subprocess.Popen(['pavucontrol'])

    def work(self, action, success, mutating=False):
        future = self.pool.submit(action)
        future.add_done_callback(lambda done: GLib.idle_add(self.completed, done, success, mutating))

    def completed(self, future, success, mutating):
        if self.closed:
            return GLib.SOURCE_REMOVE
        if mutating:
            self.mutations -= 1
        try:
            result = future.result()
        except Exception as error:
            print(f'{self.mode} controls: {error}', file=sys.stderr)
            self.set_status('Настройка недоступна. Проверь подключение устройства или нажми ↻.'
                            if self.mode == 'audio' else 'Не удалось прочитать или изменить профиль. Нажми ↻, чтобы повторить.')
            if not mutating:
                self.busy = False
        else:
            success(result)
        return GLib.SOURCE_REMOVE

    def set_status(self, text):
        self.status.set_text(text)
        self.status.set_visible(bool(text))

    def refresh(self):
        if self.closed:
            return
        if self.busy or self.dragging or self.volume_timers or self.mutations:
            self.pending_refresh = True
            return
        self.busy = True
        self.work(backend.audio_state if self.mode == 'audio' else backend.power_state, self.render)

    def schedule_refresh(self):
        if not self.closed and self.refresh_timer is None:
            self.refresh_timer = GLib.timeout_add(200, self.refresh_later)

    def refresh_later(self):
        self.refresh_timer = None
        self.refresh()
        return GLib.SOURCE_REMOVE

    def render(self, state):
        self.busy = False
        if self.dragging or self.volume_timers or self.mutations:
            self.pending_refresh = True
            return
        focused = self.window.get_focus()
        focus_name = focused.get_name() if focused else None
        for child in self.content.get_children():
            child.destroy()
        self.set_status('')
        if self.mode == 'audio':
            self.render_audio(state)
        else:
            self.render_profiles(state)
        self.content.show_all()
        def restore_focus(widget):
            if widget.get_name() == focus_name:
                widget.grab_focus()
            elif isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    restore_focus(child)
        if focus_name and focus_name.startswith('control-'):
            restore_focus(self.content)
        if self.pending_refresh:
            self.pending_refresh = False
            self.schedule_refresh()

    def mutate(self, action):
        self.mutations += 1
        self.work(action, lambda result: self.schedule_refresh(), mutating=True)

    def choose_device(self, widget, kind):
        name = widget.get_active_id()
        if name:
            self.mutate(lambda: backend.switch_device(kind, name))

    def choose_port(self, widget, kind, index):
        name = widget.get_active_id()
        if name:
            self.mutate(lambda: backend.switch_port(kind, index, name))

    def volume_row(self, title, kind, ids, value, muted):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        head = Gtk.Box(spacing=6)
        head.pack_start(label(title), True, True, 0)
        percent = label(f'{value}%')
        percent.get_style_context().add_class('control-muted')
        head.pack_start(percent, False, False, 0)
        mute = Gtk.Button(label='Вкл' if muted else 'Выкл')
        mute.set_tooltip_text('Включить звук' if muted else 'Выключить звук')
        mute.connect('clicked', lambda _: self.mutate(lambda: backend.toggle_mute(kind, ids, muted)))
        head.pack_start(mute, False, False, 0)
        box.pack_start(head, False, False, 0)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        scale.set_draw_value(False)
        scale.set_value(min(100, max(0, value)))
        scale.connect('button-press-event', self.drag_start)
        scale.connect('button-release-event', self.drag_stop)
        key = (kind, tuple(ids))
        scale.set_name('control-volume-' + kind + '-' + '-'.join(map(str, ids)))
        scale.connect('value-changed', lambda slider: self.level_changed(key, slider.get_value(), percent))
        box.pack_start(scale, False, False, 0)
        return box

    def drag_start(self, *unused):
        self.dragging = True
        return False

    def drag_stop(self, *unused):
        self.dragging = False
        self.schedule_refresh()
        return False

    def level_changed(self, key, value, caption):
        caption.set_text(f'{round(value)}%')
        if key in self.volume_timers:
            GLib.source_remove(self.volume_timers[key])
        self.volume_timers[key] = GLib.timeout_add(100, self.commit_level, key, round(value))

    def commit_level(self, key, value):
        self.volume_timers.pop(key, None)
        self.mutate(lambda: backend.set_level(key[0], key[1], value))
        return GLib.SOURCE_REMOVE

    def render_audio(self, state):
        for kind, title, field in [('sink', 'Вывод', 'sinks'), ('source', 'Микрофон', 'sources')]:
            self.content.pack_start(label(title, 'control-section'), False, False, 0)
            devices = state[field]
            selected = next((d for d in devices if d['name'] == state[kind]), None)
            chooser = combo([(d['name'], d.get('description') or d['name']) for d in devices], state[kind])
            chooser.set_sensitive(bool(devices))
            chooser.set_name('control-device-' + kind)
            chooser.connect('changed', self.choose_device, kind)
            self.content.pack_start(chooser, False, False, 0)
            if selected:
                ports = [p for p in selected.get('ports', [])
                         if str(p.get('availability', '')).lower() not in ('not available', 'no')]
                if len(ports) > 1:
                    port_menu = combo([(p['name'], p.get('description', p['name'])) for p in ports], selected.get('active_port'))
                    index = int(selected['index'])
                    port_menu.set_name('control-port-' + kind)
                    port_menu.connect('changed', self.choose_port, kind, index)
                    self.content.pack_start(port_menu, False, False, 0)
                row = self.volume_row('Уровень', kind, [int(selected['index'])], backend.volume(selected), bool(selected.get('mute')))
                self.content.pack_start(row, False, False, 0)
        self.content.pack_start(label('Приложения', 'control-section'), False, False, 0)
        if state['apps']:
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_propagate_natural_height(True)
            scroll.set_max_content_height(220)
            apps = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            for item in state['apps']:
                apps.pack_start(self.volume_row(item['name'], 'sink-input', item['ids'], item['volume'], item['muted']), False, False, 0)
            scroll.add(apps)
            self.content.pack_start(scroll, False, False, 0)
        else:
            self.content.pack_start(label('Сейчас ничего не воспроизводится', 'control-muted'), False, False, 0)
        if state['recording']:
            self.content.pack_start(label('Микрофон используют: ' + ', '.join(state['recording']), 'control-muted'), False, False, 0)

    def render_profiles(self, state):
        self.profile_state = state
        choices = Gtk.Box(spacing=6, homogeneous=True)
        for profile, title in backend.PROFILE_NAMES.items():
            button = Gtk.Button(label=title)
            if profile == state['active']:
                button.get_style_context().add_class('control-selected')
            button.set_sensitive(profile in state['available'])
            button.set_tooltip_text({'power-saver': 'Экономия энергии и меньше нагрева',
                                     'balanced': 'Баланс скорости и энергопотребления',
                                     'performance': 'Максимальная доступная производительность'}[profile])
            button.connect('clicked', lambda _, profile=profile: self.mutate(lambda: backend.select_profile(profile)))
            choices.pack_start(button, True, True, 0)
        self.content.pack_start(choices, False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(label('Автоматически'), True, True, 0)
        automatic = Gtk.Switch()
        automatic.set_active(state['policy']['automatic'])
        row.pack_start(automatic, False, False, 0)
        self.content.pack_start(row, False, False, 0)
        modes = []
        for key, title in [('ac', 'От сети'), ('battery', 'От батареи')]:
            row = Gtk.Box(spacing=8)
            row.pack_start(label(title, 'control-muted'), True, True, 0)
            widget = combo([(p, name) for p, name in backend.PROFILE_NAMES.items() if p in state['available']], state['policy'][key])
            if widget.get_active_id() is None:
                widget.set_active_id('balanced')
            widget.set_sensitive(automatic.get_active())
            row.pack_start(widget, False, False, 0)
            self.content.pack_start(row, False, False, 0)
            modes.append(widget)

        def update(*unused):
            value = {'automatic': automatic.get_active(), 'ac': modes[0].get_active_id(),
                     'battery': modes[1].get_active_id()}
            def apply():
                backend.save_policy(value)
                backend.apply_policy()
            self.mutate(apply)
        for widget in modes:
            widget.connect('changed', update)
        automatic.connect('notify::active', update)
        if state['degraded']:
            self.set_status('Производительность временно ограничена системой.')

    def subscribe_audio(self):
        try:
            launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
            launcher.setenv('LC_ALL', 'C', True)
            self.subscription = launcher.spawnv(['pactl', 'subscribe'])
            self.events = Gio.DataInputStream.new(self.subscription.get_stdout_pipe())
            self.events.read_line_async(GLib.PRIORITY_DEFAULT, None, self.audio_event)
        except GLib.Error:
            pass

    def power_bus_ready(self, source, result):
        try:
            bus = Gio.bus_get_finish(result)
            if not self.closed:
                self.power_bus = bus
                self.power_signal = bus.signal_subscribe(backend.PP_NAME, backend.PROPERTIES,
                                                        'PropertiesChanged', backend.PP_PATH,
                                                        backend.PP_NAME, Gio.DBusSignalFlags.NONE,
                                                        lambda *args: self.schedule_refresh())
        except GLib.Error:
            pass

    def audio_event(self, stream, result):
        if self.closed:
            return
        try:
            line, length = stream.read_line_finish(result)
            if line is None:
                return
            text = line.decode('utf-8', errors='replace')
            if any(word in text for word in ('sink', 'source', 'server', 'card')):
                self.schedule_refresh()
            stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.audio_event)
        except GLib.Error:
            pass


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('audio', 'profiles'):
        raise SystemExit('Usage: comfort_ui.py audio|profiles')
    raise SystemExit(Controls(sys.argv[1]).run([sys.argv[0]]))
