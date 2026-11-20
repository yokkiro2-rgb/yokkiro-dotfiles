#!/usr/bin/python
"""Desktop menus and a reusable OSD with native D-Bus updates."""
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

POPUPS = ('power', 'quickmenu', 'calendar', 'system')
POPUP_GAP = 8
SYSTEM_POPUP_WIDTH = 280


def popup_left(click_x, monitor_x, monitor_width):
    return max(POPUP_GAP, min(click_x - monitor_x - SYSTEM_POPUP_WIDTH // 2,
                              monitor_width - SYSTEM_POPUP_WIDTH - POPUP_GAP))


def output(argv):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=4).stdout


def change_level(kind, action):
    """Apply the requested change even if the graphical OSD cannot start."""
    if kind == 'brightness':
        step = {'up': '+5%', 'down': '5%-'}[action]
        data = output(['brightnessctl', '-m', 'set', step])
        value = int(data.strip().split(',')[3].rstrip('%'))
        return value, False
    target = '@DEFAULT_AUDIO_SOURCE@' if kind == 'microphone' else '@DEFAULT_AUDIO_SINK@'
    if action == 'mute':
        output(['wpctl', 'set-mute', target, 'toggle'])
    else:
        step = {'up': '5%+', 'down': '5%-'}[action]
        output(['wpctl', 'set-volume', '-l', '1', target, step])
    data = output(['wpctl', 'get-volume', target])
    match = re.search(r'Volume:\s*([0-9.]+)', data)
    if not match:
        raise ValueError('Could not read audio volume')
    return round(float(match[1]) * 100), '[MUTED]' in data


# The hardware commands deliberately run before GTK initialization.
def main():
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == 'osd':
        try:
            value, muted = change_level(args[1], args[2])
        except (subprocess.SubprocessError, ValueError, KeyError, OSError) as error:
            print(f'yokkiro-osd: {error}', file=sys.stderr)
            return 1
        args = ['osd', args[1], str(value), str(int(muted))]
    elif len(args) == 4 and args[0] == 'osd-show':
        # The native wrapper already changed the hardware level. A cold start
        # must only display that result, never apply the same key twice.
        if args[1] not in ('volume', 'microphone', 'brightness') or not args[2].isdigit() or args[3] not in ('0', '1'):
            return 2
        args[0] = 'osd'
    elif len(args) != 1 or args[0] not in POPUPS:
        print('Usage: desktop_ui.py power|quickmenu|calendar|system | osd volume|microphone|brightness up|down|mute', file=sys.stderr)
        return 2
    app = DesktopUI(args[0])
    return app.run(['yokkiro-desktop-ui', *args[1:]])


import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell


class DesktopUI(Gtk.Application):
    def __init__(self, mode):
        super().__init__(application_id=f'local.yokkiro.{mode}',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.mode = mode
        self.window = None
        self.hide_timer = 0
        self.close_timer = 0
        self.pending_action = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path.home() / '.config/yokkiro/desktop-ui.css'))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_name('yokkiro-' + self.mode)
        self.window.set_title({'power': 'Питание', 'quickmenu': 'Быстрые настройки',
                               'calendar': 'Календарь', 'system': 'Нагрузка системы'}.get(self.mode, 'Индикатор'))
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        if GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_namespace(self.window, 'yokkiro-' + self.mode)
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            if self.mode == 'system':
                GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.ON_DEMAND)
                GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.TOP, True)
                GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.TOP, POPUP_GAP)
                self.anchor_system_popup()
            elif self.mode in POPUPS:
                GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
                if self.mode == 'calendar':
                    GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.TOP, True)
                    # The clock is centered in Waybar; unset horizontal anchors
                    # center its popup too, without extra geometry/IPC helpers.
                    # Layer-shell already follows Waybar's reserved zone.
                    GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.TOP, POPUP_GAP)
            else:
                GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.NONE)
                GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.BOTTOM, True)
                GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.BOTTOM, 45)
                self.window.connect('map', self.pass_pointer_input)
        else:
            # Also allows layout checks on the GTK Broadway test backend.
            self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.connect('key-press-event', self.on_key)
        if self.mode == 'power':
            self.build_power()
        elif self.mode == 'quickmenu':
            self.build_quick_menu()
        elif self.mode == 'calendar':
            self.build_calendar()
        elif self.mode == 'system':
            from system_popup import SystemPanel
            panel = SystemPanel(self.window.destroy)
            panel.set_size_request(SYSTEM_POPUP_WIDTH, -1)
            self.window.add(panel)
            self.buttons = [panel.close_button]
        else:
            self.build_osd()
            action = Gio.SimpleAction.new('level', GLib.VariantType.new('s'))
            action.connect('activate', self.update_osd)
            self.add_action(action)

    def anchor_system_popup(self):
        # Ask only on open; Waybar doesn't supply the click coordinate.
        try:
            cursor = json.loads(subprocess.check_output(
                ['hyprctl', '-j', 'cursorpos'], text=True, timeout=0.35))
            x, y = int(cursor['x']), int(cursor['y'])
            monitor = self.window.get_display().get_monitor_at_point(x, y)
            area = monitor.get_geometry()
            if area.y <= y < area.y + 64:
                GtkLayerShell.set_monitor(self.window, monitor)
                GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.LEFT, True)
                GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.LEFT,
                                         popup_left(x, area.x, area.width))
                return
        except (OSError, ValueError, KeyError, AttributeError, subprocess.SubprocessError):
            pass
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.RIGHT, POPUP_GAP)

    @staticmethod
    def pass_pointer_input(window):
        # Passive overlay: never steal mouse clicks or keyboard focus.
        import cairo
        window.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        if self.mode in POPUPS:
            if self.window.get_visible():
                self.window.destroy()
            else:
                self.window.show_all()
                if self.mode == 'calendar':
                    self.calendar.grab_focus()
                else:
                    self.buttons[0].grab_focus()
            return 0
        if len(args) != 3 or args[0] not in ('volume', 'microphone', 'brightness'):
            return 2
        kind, value, muted = args[0], int(args[1]), args[2] == '1'
        self.show_level(kind, value, muted)
        return 0

    def update_osd(self, action, parameter):
        fields = parameter.get_string().split(':')
        if (len(fields) == 3 and fields[0] in ('volume', 'microphone', 'brightness')
                and fields[1].isdigit() and fields[2] in ('0', '1')):
            self.show_level(fields[0], int(fields[1]), fields[2] == '1')

    def show_level(self, kind, value, muted):
        titles = {'volume': 'Громкость', 'microphone': 'Микрофон', 'brightness': 'Яркость'}
        if self.close_timer:
            GLib.source_remove(self.close_timer)
            self.close_timer = 0
        value_text = 'выкл' if muted else f'{value}%'
        self.caption.set_text(f'{titles[kind]} · {value_text}')
        self.level.set_fraction(0 if muted else min(1, max(0, value / 100)))
        self.window.show_all()
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
        self.hide_timer = GLib.timeout_add(1300, self.hide_osd)

    def hide_osd(self):
        self.hide_timer = 0
        self.window.hide()
        # Keep rapid hardware-key repeats warm, but do not keep a hidden GTK
        # process for the rest of the session after the last keypress.
        self.close_timer = GLib.timeout_add_seconds(8, self.close_osd)
        return GLib.SOURCE_REMOVE

    def close_osd(self):
        self.close_timer = 0
        self.window.destroy()
        return GLib.SOURCE_REMOVE

    def on_key(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.mode == 'power' and self.pending_action:
                self.show_actions()
            else:
                self.window.destroy()
            return True
        return False

    def build_power(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_name('power-panel')
        self.window.add(outer)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(140)
        outer.pack_start(self.stack, False, False, 0)
        actions = Gtk.Box(spacing=8, homogeneous=True)
        self.buttons = []
        for icon, label, action in [('\uf023', 'Блокировка', 'lock'),
                                     ('\uf186', 'Сон', 'suspend'),
                                     ('\uf2f1', 'Перезагрузка', 'reboot'),
                                     ('\uf011', 'Выключение', 'poweroff')]:
            button = Gtk.Button()
            button.get_style_context().add_class('power-action')
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            symbol = Gtk.Label(label=icon)
            symbol.get_style_context().add_class('power-icon')
            content.pack_start(symbol, False, False, 0)
            content.pack_start(Gtk.Label(label=label), False, False, 0)
            button.add(content)
            button.connect('clicked', lambda button, action=action: self.select_action(action))
            actions.pack_start(button, True, True, 0)
            self.buttons.append(button)
        self.stack.add_named(actions, 'actions')
        confirm = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.question = Gtk.Label()
        confirm.pack_start(self.question, True, True, 0)
        controls = Gtk.Box(spacing=8, homogeneous=True)
        cancel = Gtk.Button(label='Отмена')
        cancel.connect('clicked', lambda button: self.show_actions())
        self.confirm_button = Gtk.Button(label='Подтвердить')
        self.confirm_button.get_style_context().add_class('confirm')
        self.confirm_button.connect('clicked', lambda button: self.execute_action(self.pending_action))
        controls.pack_start(cancel, True, True, 0)
        controls.pack_start(self.confirm_button, True, True, 0)
        confirm.pack_start(controls, False, False, 0)
        self.stack.add_named(confirm, 'confirm')
        self.cancel_button = cancel
        self.show_actions()

    def show_actions(self):
        self.pending_action = None
        self.stack.set_visible_child_name('actions')
        self.buttons[0].grab_focus()

    def select_action(self, action):
        if action in ('reboot', 'poweroff'):
            self.pending_action = action
            self.question.set_text('Перезагрузить компьютер?' if action == 'reboot' else 'Выключить компьютер?')
            self.confirm_button.set_label('Перезагрузить' if action == 'reboot' else 'Выключить')
            self.stack.set_visible_child_name('confirm')
            self.cancel_button.grab_focus()
        else:
            self.execute_action(action)

    def execute_action(self, action):
        commands = {'lock': ['hyprlock'], 'suspend': ['systemctl', 'suspend'],
                    'reboot': ['systemctl', 'reboot'], 'poweroff': ['systemctl', 'poweroff']}
        if action not in commands:
            return
        self.window.destroy()
        # Let Wayland release exclusive keyboard focus before locking/sleeping.
        Gio.Subprocess.new(commands[action], Gio.SubprocessFlags.NONE)

    def build_quick_menu(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        panel.set_name('quick-menu-panel')
        self.window.add(panel)
        self.buttons = []
        items = [
            ('audio-volume-high-symbolic', 'Звук', ['/home/yokkiro/.local/bin/yokkiro-audio']),
            ('power-profile-balanced-symbolic', 'Профили ноутбука', ['/home/yokkiro/.local/bin/yokkiro-profiles']),
            ('input-keyboard-symbolic', 'Горячие клавиши', ['/home/yokkiro/.local/bin/yokkiro-hotkeys']),
            ('network-wireless-symbolic', 'Сеть', ['kitty', '--class', 'yokkiro-quick-terminal', '-e', 'nmtui']),
            ('bluetooth-active-symbolic', 'Bluetooth', ['blueman-manager']),
            ('system-shutdown-symbolic', 'Питание', ['/home/yokkiro/.local/bin/yokkiro-power']),
        ]
        for icon_name, label, argv in items:
            button = Gtk.Button()
            content = Gtk.Box(spacing=13)
            icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
            content.pack_start(icon, False, False, 0)
            content.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            button.add(content)
            button.connect('clicked', lambda button, argv=argv: self.launch_quick_item(argv))
            panel.pack_start(button, False, False, 0)
            self.buttons.append(button)

    def launch_quick_item(self, argv):
        self.window.destroy()
        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)

    def build_calendar(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.set_name('calendar-panel')
        self.window.add(panel)
        self.calendar = Gtk.Calendar()
        self.calendar.set_display_options(Gtk.CalendarDisplayOptions.SHOW_HEADING |
                                          Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES)
        self.calendar.connect('month-changed', self.mark_today)
        panel.pack_start(self.calendar, False, False, 0)
        self.mark_today(self.calendar)

    def mark_today(self, calendar):
        today = date.today()
        year, month, _ = calendar.get_date()
        calendar.clear_marks()
        if year == today.year and month == today.month - 1:
            calendar.mark_day(today.day)
            calendar.select_day(today.day)
        else:
            calendar.select_day(0)

    def build_osd(self):
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        row.set_name('osd-panel')
        self.window.add(row)
        self.caption = Gtk.Label(xalign=0.5)
        self.caption.get_style_context().add_class('osd-caption')
        row.pack_start(self.caption, False, False, 0)
        self.level = Gtk.ProgressBar()
        self.level.set_size_request(200, -1)
        row.pack_start(self.level, False, False, 0)


if __name__ == '__main__':
    raise SystemExit(main())
