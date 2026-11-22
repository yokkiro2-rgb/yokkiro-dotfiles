"""Lightweight palette previews: no images, timers or background workers."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

import palette_backend as backend


class PalettePage(Gtk.Box):
    def __init__(self, settings):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.settings = settings
        self.current = backend.active()
        self.selected = self.current
        self.busy = False

        intro = Gtk.Label(label='Палитра рабочего стола задаёт светлый или тёмный режим и акцент GTK.',
                          xalign=0)
        intro.set_line_wrap(True)
        intro.get_style_context().add_class('settings-muted')
        self.pack_start(intro, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        self.buttons = {}
        for index, (name, palette) in enumerate(backend.PALETTES.items()):
            button = Gtk.Button()
            button.get_style_context().add_class('palette-choice')
            content = Gtk.Box(spacing=12)
            sample = Gtk.DrawingArea()
            sample.set_size_request(86, 62)
            sample.connect('draw', self.draw_swatch, palette)
            content.pack_start(sample, False, False, 0)
            captions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            captions.set_valign(Gtk.Align.CENTER)
            title = Gtk.Label(label=palette.title, xalign=0)
            title.get_style_context().add_class('settings-row-title')
            note = Gtk.Label(label=palette.note, xalign=0)
            note.get_style_context().add_class('settings-muted')
            captions.pack_start(title, False, False, 0)
            captions.pack_start(note, False, False, 0)
            content.pack_start(captions, True, True, 0)
            button.add(content)
            button.connect('clicked', lambda _button, name=name: self.select(name))
            button.set_hexpand(True)
            grid.attach(button, index % 2, index // 2, 1, 1)
            self.buttons[name] = button
        self.pack_start(grid, False, False, 0)

        actions = Gtk.Box(spacing=12)
        self.hint = Gtk.Label(xalign=0)
        self.hint.get_style_context().add_class('settings-muted')
        actions.pack_start(self.hint, True, True, 0)
        self.apply_button = Gtk.Button(label='Применить палитру')
        self.apply_button.get_style_context().add_class('palette-apply')
        self.apply_button.connect('clicked', self.apply)
        actions.pack_start(self.apply_button, False, False, 0)
        self.pack_start(actions, False, False, 0)
        self.select(self.selected)

    @staticmethod
    def draw_swatch(widget, context, palette):
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        surface = backend.rgb(palette.surface)
        accent = backend.rgb(palette.accent)
        ink = backend.rgb(palette.ink)
        context.set_source_rgb(*(channel / 255 for channel in surface))
        context.rectangle(0, 0, width, height)
        context.fill()
        context.set_source_rgb(*(channel / 255 for channel in accent))
        context.rectangle(9, 11, width - 18, 17)
        context.fill()
        if palette.secondary:
            context.set_source_rgb(*(channel / 255 for channel in backend.rgb(palette.secondary)))
        context.rectangle(9, 37, 28, 14)
        context.fill()
        context.set_source_rgb(*(channel / 255 for channel in ink))
        context.rectangle(44, 39, width - 54, 3)
        context.fill()
        context.rectangle(44, 46, width - 67, 3)
        context.fill()
        return False

    def select(self, name):
        self.selected = name
        for item, button in self.buttons.items():
            context = button.get_style_context()
            (context.add_class if item == name else context.remove_class)('selected')
        self.apply_button.set_sensitive(not self.busy and name != self.current)
        self.hint.set_text('Выбрано: ' + backend.PALETTES[name].title +
                           (' · уже применяется' if name == self.current else ' · только предпросмотр'))

    def apply(self, _button):
        if self.busy or self.selected == self.current:
            return
        self.busy = True
        name = self.selected
        self.apply_button.set_sensitive(False)

        def done(_changed):
            self.busy = False
            self.current = name
            self.select(self.selected)
            self.settings.style_provider.load_from_path(str(backend.SETTINGS))
            self.settings.set_status('Палитра «' + backend.PALETTES[name].title + '» применена.')

        def failed(error):
            self.busy = False
            self.apply_button.set_sensitive(self.selected != self.current)
            self.settings.set_status(f'Не удалось применить палитру: {error}', True)

        self.settings.work(lambda: backend.apply(name), done, failed)
