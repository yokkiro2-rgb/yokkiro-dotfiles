#!/usr/bin/python
"""Window thumbnails and searchable cliphist history using installed tools."""
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell, Pango


def run(argv, data=None, timeout=4):
    return subprocess.run(argv, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=timeout).stdout


def window_items(clients):
    return sorted((w for w in clients if w.get('mapped', True) and not w.get('hidden')
                   and re.fullmatch(r'0x[0-9a-fA-F]+', w.get('address', ''))),
                  key=lambda w: w.get('focusHistoryID', 99999) if w.get('focusHistoryID', -1) >= 0 else 99999)


def clip_items(data):
    result = []
    for line in data.decode('utf-8', errors='replace').splitlines():
        ident, separator, preview = line.partition('\t')
        if separator and ident.isdigit():
            result.append((ident, preview))
    return result


def is_image(data):
    return (data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff')
            or data.startswith((b'GIF87a', b'GIF89a'))
            or (data.startswith(b'RIFF') and data[8:12] == b'WEBP'))


def image_pixbuf(data, width, height):
    loader = GdkPixbuf.PixbufLoader()
    def resize(loader, w, h):
        ratio = min(width / max(w, 1), height / max(h, 1), 1)
        loader.set_size(max(1, int(w * ratio)), max(1, int(h * ratio)))
    loader.connect('size-prepared', resize)
    loader.write(data)
    loader.close()
    return loader.get_pixbuf()


class Picker(Gtk.Application):
    def __init__(self, mode):
        super().__init__(application_id='local.yokkiro.' + mode,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.mode = mode
        self.window = None
        self.entries = []
        self.index = 0
        self.closing = False
        self.preview_cache = {}
        self.preview_times = {}
        self.capture_pending = set()
        self.capture_jobs = {}
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.connect('shutdown', lambda app: self.pool.shutdown(wait=False, cancel_futures=True))

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_name('yokkiro-picker')
        self.window.set_title('Окна' if self.mode == 'switcher' else 'Буфер обмена')
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_app_paintable(True)
        screen = self.window.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path.home() / '.config/yokkiro/desktop-ui.css'))
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        if GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_namespace(self.window, 'yokkiro-' + self.mode)
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        else:
            self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.connect('key-press-event', self.key_press)
        self.window.connect('key-release-event', self.key_release)
        self.window.connect('destroy', lambda window: setattr(self, 'closing', True))
        self.outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.outer.set_name('picker-panel')
        if self.mode == 'switcher':
            self.outer.set_spacing(0)
            self.outer.get_style_context().add_class('switcher-panel')
            for name, step in [('next', 1), ('back', -1)]:
                action = Gio.SimpleAction.new(name, None)
                action.connect('activate', lambda action, parameter, step=step: self.open_switcher(step))
                self.add_action(action)
            self.hold()
        self.window.add(self.outer)
        self.status = Gtk.Label(xalign=0)
        self.status.get_style_context().add_class('hint')
        self.status.set_line_wrap(True)
        if self.mode == 'switcher':
            self.build_switcher()
        else:
            self.build_clipboard()
        self.outer.pack_end(self.status, False, False, 0)

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        if self.mode == 'switcher':
            if args != ['serve']:
                self.open_switcher(-1 if args == ['back'] else 1)
        elif self.window.get_visible():
            self.window.destroy()
        else:
            self.window.show_all()
            self.search.grab_focus()
        return 0

    def open_switcher(self, step):
        if not self.window.get_visible():
            self.refresh_switcher()
            self.index = 0
        if self.entries:
            self.select((self.index + step) % len(self.entries))
        self.window.show_all()
        if self.entries:
            self.card_buttons[self.index].grab_focus()

    def dismiss(self):
        if self.mode == 'switcher':
            self.window.hide()
            # Queued screenshots are no longer useful after the picker closes.
            for stable_id, job in list(self.capture_jobs.items()):
                if job.cancel():
                    self.capture_jobs.pop(stable_id, None)
                    self.capture_pending.discard(stable_id)
        else:
            self.window.destroy()

    def build_switcher(self):
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.cards = Gtk.Box(spacing=6)
        self.scroll.add(self.cards)
        self.outer.pack_start(self.scroll, True, True, 0)
        # Loading the resident service must not query clients or capture hidden
        # thumbnails. The first actual opening already refreshes the list.
        self.card_buttons = []
        self.preview_images = {}

    def refresh_switcher(self):
        self.preview_images = {}
        for child in self.cards.get_children():
            child.destroy()
        self.status.set_text('')
        self.status.set_no_show_all(True)
        self.status.hide()
        try:
            self.entries = window_items(json.loads(run(['hyprctl', '-j', 'clients'])))
        except (subprocess.SubprocessError, ValueError, OSError):
            self.entries = []
            self.status.set_text('Не удалось получить список окон Hyprland')
        live_ids = {str(w.get('stableId', '')) for w in self.entries}
        self.preview_cache = {key: value for key, value in self.preview_cache.items() if key in live_ids}
        self.preview_times = {key: value for key, value in self.preview_times.items() if key in live_ids}
        width = min(850, max(218, len(self.entries) * 218))
        self.scroll.set_size_request(width, 172)
        self.card_buttons = []
        for index, client in enumerate(self.entries):
            button = Gtk.Button()
            button.get_style_context().add_class('window-card')
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            preview = Gtk.Box()
            preview.set_size_request(200, 126)
            image = Gtk.Image.new_from_icon_name('application-x-executable', Gtk.IconSize.DIALOG)
            preview.pack_start(image, True, True, 0)
            content.pack_start(preview, False, False, 0)
            title = Gtk.Label(label=client.get('title') or client.get('class') or 'Окно')
            title.set_max_width_chars(24)
            title.set_ellipsize(Pango.EllipsizeMode.END)
            title.get_style_context().add_class('window-title')
            content.pack_start(title, False, False, 0)
            button.add(content)
            button.connect('clicked', lambda button, index=index: self.activate_window(index))
            self.cards.pack_start(button, False, False, 0)
            self.card_buttons.append(button)
            stable_id = str(client.get('stableId', ''))
            self.preview_images[stable_id] = image
            if stable_id in self.preview_cache:
                image.set_from_pixbuf(self.preview_cache[stable_id])
            if (re.fullmatch(r'[0-9a-fA-F]+', stable_id) and stable_id not in self.capture_pending
                    and time.monotonic() - self.preview_times.get(stable_id, float('-inf')) >= 1):
                self.capture_pending.add(stable_id)
                self.capture_jobs[stable_id] = self.pool.submit(self.capture, stable_id)
        if not self.entries:
            if not self.status.get_text():
                self.status.set_text('Нет открытых окон')
            self.status.set_no_show_all(False)

    def capture(self, stable_id):
        try:
            data = run(['grim', '-s', '0.2', '-T', stable_id, '-'], timeout=2)
            pixbuf = image_pixbuf(data, 200, 126)
            GLib.idle_add(self.apply_capture, stable_id, pixbuf)
        except (subprocess.SubprocessError, OSError, GLib.Error):
            GLib.idle_add(self.apply_capture, stable_id, None)

    def apply_capture(self, stable_id, pixbuf):
        self.capture_pending.discard(stable_id)
        self.capture_jobs.pop(stable_id, None)
        if not self.closing and pixbuf is not None and stable_id in self.preview_images:
            self.preview_cache[stable_id] = pixbuf
            self.preview_times[stable_id] = time.monotonic()
            current_image = self.preview_images.get(stable_id)
            if current_image is not None:
                current_image.set_from_pixbuf(pixbuf)
        return GLib.SOURCE_REMOVE

    def preview_unavailable(self, image):
        if not self.closing:
            image.set_tooltip_text('Предпросмотр этого окна недоступен')
        return GLib.SOURCE_REMOVE

    def set_image(self, image, pixbuf):
        if not self.closing:
            image.set_from_pixbuf(pixbuf)
        return GLib.SOURCE_REMOVE

    def select(self, index):
        if not self.entries:
            return
        self.index = index
        self.card_buttons[index].grab_focus()
        for number, button in enumerate(self.card_buttons):
            style = button.get_style_context()
            if number == index:
                style.add_class('selected')
            else:
                style.remove_class('selected')
        GLib.idle_add(self.reveal_card)

    def reveal_card(self):
        if self.closing or not self.card_buttons:
            return GLib.SOURCE_REMOVE
        allocation = self.card_buttons[self.index].get_allocation()
        adjust = self.scroll.get_hadjustment()
        if allocation.x < adjust.get_value():
            adjust.set_value(allocation.x)
        elif allocation.x + allocation.width > adjust.get_value() + adjust.get_page_size():
            adjust.set_value(allocation.x + allocation.width - adjust.get_page_size())
        return GLib.SOURCE_REMOVE

    def activate_window(self, index):
        address = self.entries[index]['address']
        self.dismiss()
        # Address was validated before constructing the Lua dispatcher.
        subprocess.Popen(['hyprctl', 'dispatch', f'hl.dsp.focus({{window="address:{address}"}})'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def build_clipboard(self):
        self.outer.set_spacing(8)
        self.outer.get_style_context().add_class('clipboard-panel')
        self.search = Gtk.Entry()
        self.search.set_placeholder_text('')
        self.search.connect('changed', self.filter_clipboard)
        self.search.connect('activate', lambda entry: self.copy_selected())
        self.outer.pack_start(self.search, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_min_content_height(48)
        self.scroll.set_max_content_height(380)
        self.scroll.set_propagate_natural_height(True)
        self.scroll.set_size_request(480, -1)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect('row-activated', lambda box, row: self.copy_selected())
        self.scroll.add(self.listbox)
        self.outer.pack_start(self.scroll, True, True, 0)
        try:
            self.entries = clip_items(run(['cliphist', 'list']))
        except (subprocess.SubprocessError, OSError):
            self.status.set_text('История пока недоступна')
        self.rows = []
        thumbnail_count = 0
        for ident, preview in self.entries:
            row = Gtk.ListBoxRow()
            row.clip_id = ident
            row.preview = preview
            content = Gtk.Box(spacing=12)
            image_entry = preview.startswith('[[ binary data')
            if image_entry:
                image = Gtk.Image.new_from_icon_name('image-x-generic', Gtk.IconSize.LARGE_TOOLBAR)
                content.pack_start(image, False, False, 0)
                row.preview = 'Изображение ' + preview
            display_text = 'Изображение' if image_entry else preview
            label = Gtk.Label(label=display_text, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_max_width_chars(58)
            if not image_entry:
                label.set_tooltip_text(preview)
            content.pack_start(label, True, True, 0)
            row.add(content)
            self.listbox.add(row)
            self.rows.append(row)
            if image_entry and thumbnail_count < 24:
                thumbnail_count += 1
                self.pool.submit(self.clip_image, ident, image)
        if self.rows:
            self.listbox.select_row(self.rows[0])
            self.clipboard_status('')
        elif not self.status.get_text():
            self.clipboard_status('Пока пусто')

    def clipboard_status(self, text):
        self.status.set_text(text)
        self.status.set_no_show_all(not bool(text))
        self.status.set_visible(bool(text))

    def clip_image(self, ident, image):
        try:
            data = run(['cliphist', 'decode'], ident.encode())
            if is_image(data):
                pixbuf = image_pixbuf(data, 42, 32)
                GLib.idle_add(self.set_image, image, pixbuf)
        except (subprocess.SubprocessError, OSError, GLib.Error):
            pass

    def filter_clipboard(self, entry):
        query = entry.get_text().casefold()
        visible = []
        for row in self.rows:
            matches = query in row.preview.casefold()
            row.set_visible(matches)
            if matches:
                visible.append(row)
        self.listbox.select_row(visible[0] if visible else None)
        self.clipboard_status('' if visible else 'Ничего не найдено' if query else 'Пока пусто')

    def copy_selected(self):
        row = self.listbox.get_selected_row()
        if row is None:
            return
        try:
            data = run(['cliphist', 'decode'], row.clip_id.encode())
            # wl-copy detects the MIME type, preserving both images and text.
            # wl-copy forks a clipboard owner; don't leave capture pipes open
            # in that long-lived child while waiting for the launcher to exit.
            subprocess.run(['wl-copy'], input=data, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True, timeout=4)
        except (subprocess.SubprocessError, OSError):
            self.clipboard_status('Не удалось скопировать запись')
            return
        self.window.destroy()

    def delete_selected(self):
        row = self.listbox.get_selected_row()
        if row is None:
            return
        try:
            run(['cliphist', 'delete'], row.clip_id.encode())
        except (subprocess.SubprocessError, OSError):
            self.clipboard_status('Не удалось удалить запись')
            return
        self.rows.remove(row)
        self.listbox.remove(row)
        self.filter_clipboard(self.search)

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.dismiss()
            return True
        if self.mode == 'switcher':
            if event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab, Gdk.KEY_Left, Gdk.KEY_Right):
                backwards = event.keyval in (Gdk.KEY_Left, Gdk.KEY_ISO_Left_Tab) or bool(event.state & Gdk.ModifierType.SHIFT_MASK)
                if self.entries:
                    self.select((self.index + (-1 if backwards else 1)) % len(self.entries))
                return True
            if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.entries:
                self.activate_window(self.index)
                return True
        else:
            if event.keyval == Gdk.KEY_Delete:
                self.delete_selected()
                return True
            if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
                visible = [row for row in self.rows if row.get_visible()]
                if visible:
                    selected = self.listbox.get_selected_row()
                    index = visible.index(selected) if selected in visible else 0
                    index = max(0, min(len(visible) - 1, index + (-1 if event.keyval == Gdk.KEY_Up else 1)))
                    self.listbox.select_row(visible[index])
                    visible[index].grab_focus()
                return True
        return False

    def key_release(self, window, event):
        if self.mode == 'switcher' and event.keyval in (Gdk.KEY_Alt_L, Gdk.KEY_Alt_R) and self.entries:
            self.activate_window(self.index)
            return True
        return False


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] not in ('switcher', 'clipboard'):
        raise SystemExit('Usage: picker_ui.py switcher [back] | clipboard')
    app = Picker(sys.argv[1])
    raise SystemExit(app.run([sys.argv[0], *sys.argv[2:]]))
