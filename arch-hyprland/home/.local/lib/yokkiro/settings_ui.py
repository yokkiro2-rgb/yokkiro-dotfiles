#!/usr/bin/python
"""Soft Graphite settings, created on demand and fully released on close."""
import concurrent.futures
import math
from pathlib import Path
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

import control_backend as backend
import desktop_widgets_backend as widgets_backend

PAGES = [('desktop', 'Рабочий стол', 'preferences-desktop-display-symbolic'),
         ('wallpaper', 'Обои', 'preferences-desktop-wallpaper-symbolic'),
         ('palette', 'Палитра', 'applications-graphics-symbolic'),
         ('bar', 'Панель', 'view-list-symbolic'),
         ('wifi', 'Wi-Fi', 'network-wireless-symbolic'),
         ('bluetooth', 'Bluetooth', 'bluetooth-active-symbolic'),
         ('notifications', 'Уведомления', 'preferences-system-notifications-symbolic'),
         ('devices', 'Звук и питание', 'audio-volume-high-symbolic'),
         ('diagnostics', 'Проверка системы', 'emblem-system-symbolic')]
PAGE_ALIASES = {'appearance': 'desktop'}


def label(value, style=None):
    widget = Gtk.Label(label=value, xalign=0)
    widget.set_line_wrap(True)
    widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    widget.set_max_width_chars(58)
    if style:
        widget.get_style_context().add_class(style)
    return widget


class Settings(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.yokkiro.settings',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.closed = False
        self.pages = {}
        self.pending = {}
        self.desktop_value = backend.preferences()
        self.saved = {'desktop': self.desktop_value.copy()}
        self.widget_value = widgets_backend.preferences()
        self.saved['widgets'] = self.widget_value.copy()
        self.updating = False
        self.writer = backend.LatestWriter(
            self.pool,
            {'desktop': lambda value: backend.apply_preferences(value),
             'notifications': lambda value: backend.apply_notifications(value),
             'widgets': lambda value: widgets_backend.apply(value)},
            self.write_completed)
        self.cc_bus = None
        self.cc_subscription = None
        self.system_bus = None
        self.bluetooth_subscriptions = []
        self.bluetooth_timer = None
        self.bluetooth_busy = False
        self.bluetooth_again = False
        self.cancellable = Gio.Cancellable()

    def do_startup(self):
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(backend.CONFIG / 'settings.css'))
        self.style_provider = provider
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_name('yokkiro-settings')
        self.window.set_title('Настройки · Yokkiro')
        self.window.set_default_size(820, 620)
        self.window.set_size_request(760, 460)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.set_decorated(False)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        self.window.connect('key-press-event', self.key_press)
        self.window.connect('destroy', self.close)
        quit_action = Gio.SimpleAction.new('quit', None)
        quit_action.connect('activate', lambda *_: self.window.destroy())
        self.add_action(quit_action)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.set_name('settings-panel')
        self.window.add(outer)
        header_event = Gtk.EventBox()
        header_event.connect('button-press-event', self.drag_window)
        header = Gtk.Box(spacing=12)
        header.get_style_context().add_class('settings-header')
        header.pack_start(label('Настройки', 'settings-title'), True, True, 0)
        brand = label('Yokkiro', 'settings-brand')
        brand.set_line_wrap(False)
        header.pack_start(brand, False, False, 0)
        close = Gtk.Button(label='×')
        close.get_style_context().add_class('close')
        close.set_tooltip_text('Закрыть · Esc')
        close.connect('clicked', lambda _: self.window.destroy())
        header.pack_start(close, False, False, 0)
        header_event.add(header)
        outer.pack_start(header_event, False, False, 0)
        body = Gtk.Box(spacing=0)
        outer.pack_start(body, True, True, 0)
        navigation = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        navigation.set_name('settings-navigation')
        self.sidebar = Gtk.ListBox()
        self.sidebar.set_name('settings-sidebar')
        self.sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.sidebar.set_activate_on_single_click(True)
        self.nav = {}
        for key, title, icon in PAGES:
            row = Gtk.ListBoxRow()
            row.page_key = key
            line = Gtk.Box(spacing=11)
            line.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
            line.pack_start(Gtk.Label(label=title, xalign=0), True, True, 0)
            row.add(line)
            self.sidebar.add(row)
            self.nav[key] = row
        self.sidebar.connect('row-selected', lambda _, row: self.show_page(row.page_key) if row else None)
        navigation.pack_start(self.sidebar, False, False, 0)
        shortcuts = Gtk.Button(label='Горячие клавиши  ↗')
        shortcuts.get_style_context().add_class('sidebar-help')
        shortcuts.set_tooltip_text('Твой справочник · Win + H')
        shortcuts.connect('clicked', lambda _: self.launch_local('yokkiro-hotkeys'))
        navigation.pack_end(shortcuts, False, False, 12)
        body.pack_start(navigation, False, False, 0)
        self.stack = Gtk.Stack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(100)
        body.pack_start(self.stack, True, True, 0)
        footer = Gtk.Box(spacing=10)
        footer.get_style_context().add_class('settings-footer')
        self.status = label('Окна — автоматически; обои, палитра и панель — по кнопке.', 'settings-note')
        footer.pack_start(self.status, True, True, 0)
        footer.pack_start(label('Win + Alt + S', 'settings-note'), False, False, 0)
        outer.pack_start(footer, False, False, 0)

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        if args:
            args[0] = PAGE_ALIASES.get(args[0], args[0])
        if len(args) > 1 or (args and args[0] not in self.nav):
            return 2
        key = args[0] if args else (self.stack.get_visible_child_name() or 'desktop')
        self.sidebar.select_row(self.nav[key])
        self.window.show_all()
        self.window.present()
        return 0

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            window.destroy()
            return True
        return False

    def drag_window(self, widget, event):
        if event.button == 1:
            self.window.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
            return True
        return False

    def close(self, *unused):
        # A slider moved just before closing should still be saved.
        for kind in list(self.pending):
            GLib.source_remove(self.pending.pop(kind))
            self.save(kind)
        if 'wallpaper' in self.pages:
            self.wallpaper_page.suspend()
        self.closed = True
        self.cancellable.cancel()
        if self.cc_bus and self.cc_subscription:
            self.cc_bus.signal_unsubscribe(self.cc_subscription)
        if self.bluetooth_timer:
            GLib.source_remove(self.bluetooth_timer)
        if self.system_bus:
            for subscription in self.bluetooth_subscriptions:
                self.system_bus.signal_unsubscribe(subscription)
        self.pool.shutdown(wait=False, cancel_futures=False)

    def set_status(self, message, error=False):
        if self.closed:
            return
        self.status.set_text(message)
        context = self.status.get_style_context()
        (context.add_class if error else context.remove_class)('error')

    def work(self, action, success=None, error=None):
        if self.closed:
            return
        future = self.pool.submit(action)

        def completed(done):
            def deliver():
                if self.closed:
                    return GLib.SOURCE_REMOVE
                try:
                    value = done.result()
                except Exception as failure:
                    if error:
                        error(failure)
                    else:
                        print(f'Yokkiro settings: {failure}', file=sys.stderr)
                        self.set_status('Не удалось применить настройку. Предыдущие значения сохранены.', True)
                else:
                    if success:
                        success(value)
                return GLib.SOURCE_REMOVE
            GLib.idle_add(deliver)
        future.add_done_callback(completed)

    def show_page(self, key):
        previous = self.stack.get_visible_child_name()
        if previous == 'wallpaper' and key != 'wallpaper':
            self.wallpaper_page.suspend()
        if key not in self.pages:
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.get_style_context().add_class('settings-page')
            title = next(title for name, title, icon in PAGES if name == key)
            heading = Gtk.Box(spacing=12)
            heading.pack_start(label(title, 'settings-page-title'), True, True, 0)
            if key == 'desktop':
                reset = Gtk.Button(label='↺')
                reset.set_tooltip_text('Вернуть исходные параметры окон')
                reset.connect('clicked', lambda _: self.restore_desktop())
                heading.pack_start(reset, False, False, 0)
            box.pack_start(heading, False, False, 0)
            if key == 'wifi':
                from network_ui import WifiPage
                self.wifi = WifiPage(self, self.launch)
                box.pack_start(self.wifi, False, False, 0)
            elif key == 'wallpaper':
                from wallpaper_picker import WallpaperPage
                self.wallpaper_page = WallpaperPage(self)
                box.pack_start(self.wallpaper_page, False, False, 0)
            elif key == 'palette':
                from palette_page import PalettePage
                self.palette_page = PalettePage(self)
                box.pack_start(self.palette_page, False, False, 0)
            elif key == 'bar':
                from bar_page import BarPage
                self.bar_page = BarPage(self)
                box.pack_start(self.bar_page, False, False, 0)
            else:
                getattr(self, 'build_' + key)(box)
            scroll.add(box)
            self.stack.add_named(scroll, key)
            self.pages[key] = box
            scroll.show_all()
        self.stack.set_visible_child_name(key)
        if key == 'wallpaper' and previous != 'wallpaper':
            self.wallpaper_page.resume()

    def launch(self, argv):
        try:
            subprocess.Popen(argv, start_new_session=True)
        except OSError:
            self.set_status('Не удалось запустить приложение.', True)
            return
        self.window.destroy()

    def launch_local(self, name):
        self.launch([str(Path.home() / '.local/bin' / name)])

    @staticmethod
    def row(title, note=None):
        row = Gtk.Box(spacing=14)
        row.get_style_context().add_class('settings-row')
        captions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        captions.pack_start(label(title, 'settings-row-title'), False, False, 0)
        if note:
            captions.pack_start(label(note, 'settings-muted'), False, False, 0)
        row.pack_start(captions, True, True, 0)
        return row

    def link(self, box, title, note, action):
        button = Gtk.Button()
        button.get_style_context().add_class('settings-link')
        row = self.row(title, note)
        row.pack_start(label('›', 'settings-arrow'), False, False, 0)
        button.add(row)
        button.connect('clicked', lambda _: action())
        box.pack_start(button, False, False, 0)

    @staticmethod
    def card(box):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class('settings-card')
        box.pack_start(card, False, False, 0)
        return card

    def values(self, kind):
        if kind == 'desktop':
            return self.desktop_value
        return self.widget_value if kind == 'widgets' else self.notification_value

    def desktop_changed(self, key, value):
        if self.updating or self.desktop_value[key] == value:
            return
        self.desktop_value[key] = value
        self.preview.queue_draw()
        self.update_preview_caption()
        self.queue_save('desktop')

    def queue_save(self, kind):
        if kind in self.pending:
            GLib.source_remove(self.pending.pop(kind))
        if self.writer.settled(kind, self.values(kind), self.saved.get(kind)):
            self.set_status('Изменений нет — всё уже сохранено.')
            return
        self.pending[kind] = GLib.timeout_add(400, self.save_later, kind)
        self.set_status('Сохранение…')

    def save_later(self, kind):
        self.pending.pop(kind, None)
        self.save(kind)
        return GLib.SOURCE_REMOVE

    def save(self, kind):
        self.writer.submit(kind, self.values(kind))

    def write_completed(self, kind, value, error):
        if not self.closed:
            GLib.idle_add(self.write_result, kind, value, error)

    def write_result(self, kind, value, error):
        if self.closed:
            return GLib.SOURCE_REMOVE
        current = self.values(kind)
        is_latest = value == current and kind not in self.pending and not self.writer.busy(kind)
        if error:
            if is_latest:
                self.set_status('Изменение не применилось. Возвращены сохранённые значения.', True)
                restored = (backend.preferences() if kind == 'desktop' else
                            widgets_backend.preferences() if kind == 'widgets' else
                            backend.notification_preferences())
                self.saved[kind] = restored.copy()
                if kind == 'desktop':
                    self.set_desktop_widgets(restored)
                elif kind == 'widgets':
                    self.set_widget_switches(restored)
                else:
                    self.updating = True
                    self.notification_value = restored
                    self.duration.set_active_id(str(restored['timeout']))
                    self.grouping.set_active(restored['notification-grouping'])
                    self.updating = False
        else:
            self.saved[kind] = value.copy()
            if is_latest:
                self.set_status('Сохранено.')
        return GLib.SOURCE_REMOVE

    def build_desktop(self, box):
        hero = Gtk.Box(spacing=16)
        hero.get_style_context().add_class('settings-hero')
        self.preview = Gtk.DrawingArea()
        self.preview.set_size_request(132, 56)
        self.preview.connect('draw', self.paint_preview)
        hero.pack_start(self.preview, False, False, 0)
        captions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                           valign=Gtk.Align.CENTER)
        captions.pack_start(label('Предпросмотр окон', 'settings-section'), False, False, 0)
        self.preview_caption = label('', 'settings-muted')
        captions.pack_start(self.preview_caption, False, False, 0)
        hero.pack_start(captions, True, True, 0)
        box.pack_start(hero, False, False, 0)
        self.update_preview_caption()
        self.desktop_widgets = {}
        effects = self.card(box)
        for key, title, note in [('animations', 'Анимации', 'Появление окон и переходы между столами'),
                                 ('blur', 'Размытие', 'Выключи, чтобы снизить нагрузку на видеоядро')]:
            row = self.row(title, note)
            switch = Gtk.Switch(valign=Gtk.Align.CENTER)
            switch.set_active(self.desktop_value[key])
            switch.connect('notify::active',
                           lambda widget, _, key=key: self.desktop_changed(key, widget.get_active()))
            row.pack_start(switch, False, False, 0)
            self.desktop_widgets[key] = switch
            effects.pack_start(row, False, False, 0)
        geometry = self.card(box)
        for key, title in [('rounding', 'Скругление окон'), ('gaps_in', 'Между плитками'),
                           ('gaps_out', 'Отступ от краёв')]:
            row = self.row(title)
            low, high = backend.RANGES[key]
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            scale.set_draw_value(False)
            scale.set_size_request(150, -1)
            scale.set_value(self.desktop_value[key])
            value = Gtk.Label(label=f'{self.desktop_value[key]} px', width_chars=5, xalign=1)
            value.get_style_context().add_class('settings-muted')

            def changed(widget, key=key, caption=value):
                number = round(widget.get_value())
                caption.set_text(f'{number} px')
                self.desktop_changed(key, number)
            scale.connect('value-changed', changed)
            row.pack_start(scale, False, False, 0)
            row.pack_start(value, False, False, 0)
            self.desktop_widgets[key] = scale
            geometry.pack_start(row, False, False, 0)
        geometry.set_tooltip_text('Отступы — для нескольких плиток. Правило одиночного окна сохранено.')
        widgets_card = self.card(box)
        widgets_card.pack_start(label('Виджеты рабочего стола', 'settings-section'),
                                False, False, 0)
        self.widget_switches = {}
        for key, title, note in (
                ('enabled', 'Часы', 'На пустом рабочем столе; вид часов зависит от палитры'),
                ('system', 'Состояние системы', 'Показатели обновляются, пока виден рабочий стол'),
                ('music', 'Сейчас играет', 'Трек и локальная обложка при воспроизведении')):
            row = self.row(title, note)
            switch = Gtk.Switch(valign=Gtk.Align.CENTER)
            switch.set_active(self.widget_value[key])
            switch.connect('notify::active', lambda widget, _, key=key:
                           self.widget_changed(key, widget.get_active()))
            row.pack_start(switch, False, False, 0)
            self.widget_switches[key] = switch
            widgets_card.pack_start(row, False, False, 0)
        links = Gtk.Box(spacing=8, homogeneous=True)
        for title, icon, action in [
                ('Обои', 'preferences-desktop-wallpaper-symbolic',
                 lambda: self.sidebar.select_row(self.nav['wallpaper'])),
                ('Палитра', 'applications-graphics-symbolic',
                 lambda: self.sidebar.select_row(self.nav['palette'])),
                ('Панель', 'view-list-symbolic',
                 lambda: self.sidebar.select_row(self.nav['bar']))]:
            button = Gtk.Button()
            row = Gtk.Box(spacing=10)
            row.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
            row.pack_start(label(title, 'settings-row-title'), True, True, 0)
            button.add(row)
            button.connect('clicked', lambda _, action=action: action())
            links.pack_start(button, True, True, 0)
        box.pack_start(links, False, False, 0)
        self.link(box, 'Шрифты и значки (GTK)', 'Режим оформления GTK задаётся в разделе «Палитра»',
                  lambda: self.launch(['nwg-look']))

    def widget_changed(self, key, value):
        if self.updating or self.widget_value[key] == value:
            return
        self.widget_value[key] = value
        self.queue_save('widgets')

    def set_widget_switches(self, value):
        self.updating = True
        self.widget_value = value.copy()
        for key, widget in self.widget_switches.items():
            widget.set_active(value[key])
        self.updating = False

    def restore_desktop(self):
        self.set_desktop_widgets(backend.DEFAULTS.copy())
        self.queue_save('desktop')

    def set_desktop_widgets(self, value):
        self.updating = True
        self.desktop_value = value.copy()
        for key, widget in self.desktop_widgets.items():
            if isinstance(widget, Gtk.Switch):
                widget.set_active(value[key])
            else:
                widget.set_value(value[key])
        self.updating = False
        self.preview.queue_draw()
        self.update_preview_caption()

    def update_preview_caption(self):
        value = self.desktop_value
        self.preview_caption.set_text(
            f"Скругление {value['rounding']} px\nОтступы {value['gaps_in']} / {value['gaps_out']} px")

    def paint_preview(self, widget, context):
        context.scale(1, widget.get_allocated_height() / 76)
        def rounded(x, y, width, height, radius, color):
            radius = min(radius, width / 2, height / 2)
            context.new_sub_path()
            for cx, cy, start in [(x + width - radius, y + radius, -math.pi / 2),
                                  (x + width - radius, y + height - radius, 0),
                                  (x + radius, y + height - radius, math.pi / 2),
                                  (x + radius, y + radius, math.pi)]:
                context.arc(cx, cy, radius, start, start + math.pi / 2)
            context.close_path()
            context.set_source_rgba(*color)
            context.fill()
        rounded(0, 0, 132, 76, 8, (0.075, 0.09, 0.12, 1))
        gap = 3 + self.desktop_value['gaps_in'] * 0.35
        outer = 7 + self.desktop_value['gaps_out'] * 0.15
        radius = self.desktop_value['rounding'] * 0.36
        width = (132 - outer * 2 - gap) / 2
        for index in range(2):
            x = outer + index * (width + gap)
            rounded(x, outer, width, 76 - 2 * outer, radius, (0.28, 0.32, 0.39, 1))
            rounded(x + 7, outer + 9, width - 14, 4, 2, (0.75, 0.79, 0.85, 0.8))
            for line in range(3):
                rounded(x + 7, outer + 22 + line * 8, (width - 14) * (1 - line * 0.17),
                        3, 1.5, (0.75, 0.79, 0.85, 0.23))
        return False

    def build_notifications(self, box):
        summary = self.card(box)
        self.notification_summary = label('Подключение к службе уведомлений…', 'settings-section')
        summary.pack_start(self.notification_summary, False, False, 0)
        controls = self.card(box)
        row = self.row('Не беспокоить', 'История сохраняется, всплывающие уведомления скрыты')
        self.dnd = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.dnd.set_sensitive(False)
        self.dnd_updating = False
        self.dnd.connect('notify::active', self.dnd_changed)
        row.pack_start(self.dnd, False, False, 0)
        controls.pack_start(row, False, False, 0)
        Gio.bus_get(Gio.BusType.SESSION, self.cancellable, self.cc_ready)
        self.notification_value = backend.notification_preferences()
        self.saved['notifications'] = self.notification_value.copy()
        row = self.row('Время показа', 'Для обычных уведомлений; важные остаются до закрытия')
        duration = Gtk.ComboBoxText()
        values = sorted({5, 8, 10, 15, 20, self.notification_value['timeout']})
        for value in values:
            duration.append(str(value), f'{value} сек.')
        duration.set_active_id(str(self.notification_value['timeout']))

        def duration_changed(widget):
            if self.updating:
                return
            self.notification_value['timeout'] = int(widget.get_active_id())
            self.queue_save('notifications')
        duration.connect('changed', duration_changed)
        self.duration = duration
        row.pack_start(duration, False, False, 0)
        controls.pack_start(row, False, False, 0)
        row = self.row('Группировать по приложениям')
        grouping = Gtk.Switch(valign=Gtk.Align.CENTER)
        grouping.set_active(self.notification_value['notification-grouping'])

        def grouping_changed(widget, _):
            if self.updating:
                return
            self.notification_value['notification-grouping'] = widget.get_active()
            self.queue_save('notifications')
        grouping.connect('notify::active', grouping_changed)
        self.grouping = grouping
        row.pack_start(grouping, False, False, 0)
        controls.pack_start(row, False, False, 0)
        test = Gtk.Button(label='Отправить тестовое уведомление')
        test.connect('clicked', lambda _: self.work(
            backend.test_notification,
            lambda _: self.set_status('Тест отправлен. В режиме «Не беспокоить» он останется в истории.')))
        box.pack_start(test, False, False, 0)
        self.link(box, 'Открыть центр управления', 'Wi-Fi, звук, яркость и история уведомлений',
                  lambda: self.launch_local('yokkiro-control-center'))

    def cc_ready(self, source, result):
        try:
            bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        if self.closed:
            return
        self.cc_bus = bus
        self.cc_subscription = bus.signal_subscribe(
            backend.CC_NAME, backend.CC_NAME, 'SubscribeV2', backend.CC_PATH, None,
            Gio.DBusSignalFlags.NONE, self.cc_event)
        bus.call(backend.CC_NAME, backend.CC_PATH, backend.CC_NAME, 'GetDnd', None,
                 None, Gio.DBusCallFlags.NO_AUTO_START, 3000, self.cancellable, self.dnd_ready)
        bus.call(backend.CC_NAME, backend.CC_PATH, backend.CC_NAME, 'NotificationCount', None,
                 None, Gio.DBusCallFlags.NO_AUTO_START, 3000, self.cancellable, self.count_ready)

    def count_ready(self, bus, result):
        try:
            count = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            return
        if not self.closed:
            self.notification_summary.set_text(f'В истории уведомлений: {count}')

    def dnd_ready(self, bus, result):
        try:
            active = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            return
        if not self.closed:
            self.update_dnd(active)

    def cc_event(self, bus, sender, path, interface, signal, parameters):
        if not self.closed:
            count, active, opened, inhibited = parameters.unpack()
            self.update_dnd(active)
            self.notification_summary.set_text(
                f'В истории уведомлений: {count}' + (' · временно скрыты приложением' if inhibited else ''))

    def update_dnd(self, active):
        self.dnd_updating = True
        self.dnd.set_active(active)
        self.dnd.set_sensitive(True)
        self.dnd_updating = False

    def dnd_changed(self, switch, _):
        if self.dnd_updating or not self.cc_bus:
            return
        desired = switch.get_active()
        switch.set_sensitive(False)
        self.cc_bus.call(backend.CC_NAME, backend.CC_PATH, backend.CC_NAME, 'SetDnd',
                         GLib.Variant('(b)', (desired,)), None,
                         Gio.DBusCallFlags.NO_AUTO_START, 3000, self.cancellable,
                         self.dnd_set, desired)

    def dnd_set(self, bus, result, desired):
        try:
            bus.call_finish(result)
        except GLib.Error:
            if not self.closed:
                self.update_dnd(not desired)
                self.set_status('Служба уведомлений недоступна.', True)
        else:
            if not self.closed:
                self.update_dnd(desired)

    def build_bluetooth(self, box):
        content = self.card(box)
        row = self.row('Bluetooth', 'Подключение беспроводных устройств')
        self.bluetooth_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.bluetooth_switch.set_sensitive(False)
        self.bluetooth_updating = False
        self.bluetooth_switch.connect('notify::active', self.bluetooth_changed)
        row.pack_start(self.bluetooth_switch, False, False, 0)
        content.pack_start(row, False, False, 0)
        self.bluetooth_info = label('Проверка адаптера…', 'settings-muted')
        content.pack_start(self.bluetooth_info, False, False, 0)
        self.bluetooth_help = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.bluetooth_help.set_no_show_all(True)
        self.bluetooth_help.pack_start(label(
            'Служба Bluetooth сейчас выключена. Чтобы переключатель заработал, '
            'один раз выполни в терминале:', 'settings-note'), False, False, 0)
        instruction = Gtk.Label(label='sudo systemctl enable --now bluetooth')
        instruction.set_selectable(True)
        instruction.get_style_context().add_class('settings-command')
        self.bluetooth_help.pack_start(instruction, False, False, 0)
        content.pack_start(self.bluetooth_help, False, False, 0)
        refresh = Gtk.Button(label='Проверить снова')
        refresh.connect('clicked', lambda _: self.refresh_bluetooth())
        box.pack_start(refresh, False, False, 0)
        self.link(box, 'Устройства и сопряжение', 'Открыть установленный менеджер Blueman',
                  lambda: self.launch(['blueman-manager']))
        self.refresh_bluetooth()
        Gio.bus_get(Gio.BusType.SYSTEM, self.cancellable, self.bluetooth_bus_ready)

    def bluetooth_bus_ready(self, source, result):
        try:
            bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        if self.closed:
            return
        self.system_bus = bus
        for interface, signal, path, argument in [
                (backend.PROPERTIES, 'PropertiesChanged', None, 'org.bluez.Adapter1'),
                (backend.PROPERTIES, 'PropertiesChanged', None, 'org.bluez.Device1'),
                ('org.freedesktop.DBus.ObjectManager', 'InterfacesAdded', '/', None),
                ('org.freedesktop.DBus.ObjectManager', 'InterfacesRemoved', '/', None)]:
            self.bluetooth_subscriptions.append(bus.signal_subscribe(
                'org.bluez', interface, signal, path, argument,
                Gio.DBusSignalFlags.NONE, self.schedule_bluetooth))
        self.bluetooth_subscriptions.append(bus.signal_subscribe(
            'org.freedesktop.DBus', 'org.freedesktop.DBus', 'NameOwnerChanged',
            '/org/freedesktop/DBus', 'org.bluez',
            Gio.DBusSignalFlags.NONE, self.schedule_bluetooth))

    def schedule_bluetooth(self, *unused):
        if not self.closed and self.bluetooth_timer is None:
            def refresh():
                self.bluetooth_timer = None
                self.refresh_bluetooth()
                return GLib.SOURCE_REMOVE
            self.bluetooth_timer = GLib.timeout_add(150, refresh)

    def refresh_bluetooth(self):
        if self.bluetooth_busy:
            self.bluetooth_again = True
            return
        self.bluetooth_busy = True

        def finish(objects):
            self.bluetooth_busy = False
            self.render_bluetooth(objects)
            if self.bluetooth_again:
                self.bluetooth_again = False
                self.schedule_bluetooth()
        self.work(backend.bluez_objects, finish, lambda _: finish(None))

    def render_bluetooth(self, objects):
        self.bluetooth_updating = True
        adapters = [props['org.bluez.Adapter1'] for props in (objects or {}).values()
                    if 'org.bluez.Adapter1' in props]
        self.bluetooth_switch.set_active(any(adapter.get('Powered') for adapter in adapters))
        self.bluetooth_switch.set_sensitive(bool(adapters))
        self.bluetooth_updating = False
        if objects is None:
            self.bluetooth_info.set_text('Служба Bluetooth не запущена. Системные службы я не менял.')
            self.bluetooth_help.show()
            for child in self.bluetooth_help.get_children():
                child.show()
        else:
            self.bluetooth_help.hide()
            devices = [props['org.bluez.Device1'] for props in objects.values()
                       if props.get('org.bluez.Device1', {}).get('Connected')]
            self.bluetooth_info.set_text(
                'Подключено: ' + ', '.join(device.get('Alias', 'Устройство') for device in devices)
                if devices else ('Нет подключённых устройств.' if adapters else 'Bluetooth-адаптер не найден.'))

    def bluetooth_changed(self, switch, _):
        if self.bluetooth_updating:
            return
        desired = switch.get_active()
        switch.set_sensitive(False)

        def change():
            backend.set_radio('bluetooth', desired)
            return backend.bluez_objects()
        self.work(change, self.render_bluetooth,
                  lambda _: (self.set_status('Не удалось переключить Bluetooth. Проверь rfkill.', True),
                             self.refresh_bluetooth()))

    def build_devices(self, box):
        summary = self.card(box)
        summary.pack_start(label('Ноутбук сейчас', 'settings-section'), False, False, 0)
        self.laptop_summary = label('Чтение состояния…', 'settings-muted')
        summary.pack_start(self.laptop_summary, False, False, 0)
        self.work(backend.laptop_state, lambda state: self.laptop_summary.set_text(
            f"Аккумулятор: {state['battery']}\nПрофиль: {state['profile']}"))
        for title, note, name in [
            ('Звук и микрофон', 'Устройства вывода, входа и громкость отдельных приложений', 'yokkiro-audio'),
            ('Профили ноутбука', 'Тихий, обычный, мощный; автоматическое переключение', 'yokkiro-profiles'),
            ('Меню питания', 'Блокировка, сон, перезагрузка и выключение', 'yokkiro-power')]:
            self.link(box, title, note, lambda name=name: self.launch_local(name))
        self.link(box, 'EasyEffects', 'Твои эффекты и обработка звука',
                  lambda: self.launch(['easyeffects']))

    def build_diagnostics(self, box):
        controls = Gtk.Box(spacing=8)
        self.check_button = Gtk.Button(label='Проверить снова')
        self.check_button.connect('clicked', lambda _: self.refresh_diagnostics())
        controls.pack_start(self.check_button, False, False, 0)
        self.copy_report = Gtk.Button(label='Скопировать отчёт')
        self.copy_report.set_sensitive(False)
        self.copy_report.connect('clicked', self.copy_diagnostics)
        controls.pack_start(self.copy_report, False, False, 0)
        box.pack_start(controls, False, False, 0)
        box.pack_start(label('Только проверка: службы, сеть и конфиги не изменяются.',
                             'settings-muted'), False, False, 0)
        self.checks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self.checks_box, False, False, 0)
        self.refresh_diagnostics()

    def refresh_diagnostics(self):
        self.check_button.set_sensitive(False)
        self.work(backend.diagnostics, self.render_diagnostics,
                  lambda _: (self.check_button.set_sensitive(True),
                             self.set_status('Не удалось завершить проверку.', True)))

    def render_diagnostics(self, checks):
        self.diagnostic_items = checks
        self.check_button.set_sensitive(True)
        self.copy_report.set_sensitive(True)
        for child in self.checks_box.get_children():
            child.destroy()
        for item in checks:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.get_style_context().add_class('settings-card')
            heading = Gtk.Box(spacing=10)
            heading.pack_start(label(item['title'], 'settings-row-title'), True, True, 0)
            state = label('Готово' if item['state'] == 'ok' else 'Внимание', 'check-state')
            state.get_style_context().add_class(item['state'])
            heading.pack_start(state, False, False, 0)
            card.pack_start(heading, False, False, 0)
            card.pack_start(label(item['detail'], 'settings-muted'), False, False, 0)
            self.checks_box.pack_start(card, False, False, 0)
        self.checks_box.show_all()

    def copy_diagnostics(self, _):
        self.copy_text(backend.diagnostic_report(self.diagnostic_items), 'Отчёт скопирован.')

    def copy_text(self, value, message):
        self.work(lambda: backend.copy_text(value), lambda _: self.set_status(message))


if __name__ == '__main__':
    # GTK 3's Wayland app_id otherwise defaults to "settings_ui.py".
    GLib.set_prgname('local.yokkiro.settings')
    GLib.set_application_name('Настройки Yokkiro')
    raise SystemExit(Settings().run(['yokkiro-settings', *sys.argv[1:]]))
