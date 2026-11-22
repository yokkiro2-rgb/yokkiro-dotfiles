"""Waybar controls in Settings, with a static preview and no polling."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

import bar_backend as backend

PREVIEW = {
    'hyprland/workspaces': '1  2  3',
    'hyprland/window': 'Окно',
    'clock': 'Ср · 12:34',
    'group/apps': '⋯',
    'custom/system': '↗',
    'group/controls': 'RU  ◉  ♪  ☀',
    'group/laptop': '◈  ▰',
    'custom/notification': '♧',
}


class BarPage(Gtk.Box):
    def __init__(self, settings):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.settings = settings
        self.current = backend.current()
        self.selected = {'mode': self.current['mode'],
                         'modules': self.current['modules'].copy()}
        self.busy = False

        intro = Gtk.Label(label='Настройка уже работающего Waybar. Сначала выбери, затем примени.',
                          xalign=0)
        intro.get_style_context().add_class('settings-muted')
        self.pack_start(intro, False, False, 0)

        self.preview = Gtk.Box(spacing=8)
        self.preview.get_style_context().add_class('bar-preview')
        self.preview_labels = {}
        for area in backend.AREAS:
            label = Gtk.Label(xalign=0.5)
            label.set_no_show_all(True)
            label.get_style_context().add_class('bar-preview-pill')
            self.preview.pack_start(label, area == 'center', area == 'center', 0)
            self.preview_labels[area] = label
        self.pack_start(self.preview, False, False, 0)

        size = Gtk.Box(spacing=12)
        title = Gtk.Label(label='Размер панели', xalign=0)
        title.get_style_context().add_class('settings-section')
        size.pack_start(title, True, True, 0)
        self.normal = Gtk.RadioButton.new_with_label_from_widget(None, 'Обычная')
        self.compact = Gtk.RadioButton.new_with_label_from_widget(self.normal, 'Компактная')
        self.normal.set_active(self.selected['mode'] == 'normal')
        self.compact.set_active(self.selected['mode'] == 'compact')
        for widget, name in ((self.normal, 'normal'), (self.compact, 'compact')):
            widget.connect('toggled', lambda button, name=name: self.change_mode(name)
                           if button.get_active() else None)
            size.pack_start(widget, False, False, 0)
        self.pack_start(size, False, False, 0)

        heading = Gtk.Label(label='Элементы панели', xalign=0)
        heading.get_style_context().add_class('settings-section')
        self.pack_start(heading, False, False, 0)
        grid = Gtk.Grid(column_spacing=16, row_spacing=7)
        for index, name in enumerate(backend.LABELS):
            title, note = backend.LABELS[name]
            row = Gtk.Box(spacing=8)
            row.get_style_context().add_class('bar-module-row')
            captions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title_label = Gtk.Label(label=title, xalign=0)
            title_label.get_style_context().add_class('settings-row-title')
            note_label = Gtk.Label(label=note, xalign=0)
            note_label.get_style_context().add_class('settings-muted')
            captions.pack_start(title_label, False, False, 0)
            captions.pack_start(note_label, False, False, 0)
            row.pack_start(captions, True, True, 0)
            toggle = Gtk.Switch(valign=Gtk.Align.CENTER)
            toggle.set_active(self.selected['modules'][name])
            toggle.connect('notify::active', lambda widget, _, name=name:
                           self.change_module(name, widget.get_active()))
            row.pack_start(toggle, False, False, 0)
            grid.attach(row, index % 2, index // 2, 1, 1)
        self.pack_start(grid, False, False, 0)

        actions = Gtk.Box(spacing=12)
        self.hint = Gtk.Label(xalign=0)
        self.hint.set_line_wrap(True)
        self.hint.get_style_context().add_class('settings-muted')
        actions.pack_start(self.hint, True, True, 0)
        self.apply_button = Gtk.Button(label='Применить панель')
        self.apply_button.get_style_context().add_class('bar-apply')
        self.apply_button.connect('clicked', self.apply)
        actions.pack_start(self.apply_button, False, False, 0)
        self.pack_start(actions, False, False, 0)
        self.update_preview()

    def change_mode(self, mode):
        self.selected['mode'] = mode
        self.update_preview()

    def change_module(self, name, enabled):
        self.selected['modules'][name] = enabled
        self.update_preview()

    def update_preview(self):
        context = self.preview.get_style_context()
        (context.add_class if self.selected['mode'] == 'compact'
         else context.remove_class)('compact')
        for area, names in backend.AREAS.items():
            text = '  '.join(PREVIEW[name] for name in names
                             if self.selected['modules'][name])
            self.preview_labels[area].set_text(text)
            self.preview_labels[area].set_visible(bool(text))
        valid = any(self.selected['modules'].values())
        self.apply_button.set_sensitive(valid and not self.busy and self.selected != self.current)
        self.hint.set_text('Оставь хотя бы один элемент.' if not valid else
                           ('Изменения пока не применены.' if self.selected != self.current
                            else 'Панель уже настроена так.'))

    def apply(self, _button):
        if self.busy or self.selected == self.current or not any(self.selected['modules'].values()):
            return
        value = {'mode': self.selected['mode'], 'modules': self.selected['modules'].copy()}
        self.busy = True
        self.apply_button.set_sensitive(False)

        def done(_changed):
            self.busy = False
            self.current = value
            self.update_preview()
            self.settings.set_status('Панель Waybar обновлена.')

        def failed(error):
            self.busy = False
            self.update_preview()
            self.settings.set_status(f'Не удалось обновить панель: {error}', True)

        self.settings.work(lambda: backend.apply(value), done, failed)
