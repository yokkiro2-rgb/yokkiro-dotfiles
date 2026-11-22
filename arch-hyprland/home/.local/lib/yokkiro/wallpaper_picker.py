"""An on-demand wallpaper gallery inside Yokkiro Settings."""
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf, GLib, Gtk, Pango

import wallpaper_backend as backend


class WallpaperPage(Gtk.Box):
    def __init__(self, settings):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.settings = settings
        self.current = None
        self.selected = None
        self.thumbnail_source = None
        self.busy = False

        intro = Gtk.Label(label='Выбери изображение для рабочего стола и экрана блокировки.',
                          xalign=0)
        intro.get_style_context().add_class('settings-muted')
        self.pack_start(intro, False, False, 0)

        preview = Gtk.Box(spacing=14)
        preview.get_style_context().add_class('settings-card')
        self.preview = Gtk.Image()
        self.preview.set_size_request(260, 155)
        self.preview.get_style_context().add_class('wallpaper-preview')
        preview.pack_start(self.preview, False, False, 0)
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        details.set_valign(Gtk.Align.CENTER)
        self.name = Gtk.Label(xalign=0)
        self.name.get_style_context().add_class('settings-section')
        self.name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        details.pack_start(self.name, False, False, 0)
        self.path = Gtk.Label(xalign=0)
        self.path.get_style_context().add_class('settings-muted')
        self.path.set_line_wrap(True)
        self.path.set_selectable(True)
        details.pack_start(self.path, False, False, 0)
        self.apply_button = Gtk.Button(label='Применить')
        self.apply_button.get_style_context().add_class('wallpaper-apply')
        self.apply_button.connect('clicked', self.apply)
        details.pack_start(self.apply_button, False, False, 0)
        preview.pack_start(details, True, True, 0)
        self.pack_start(preview, False, False, 0)

        actions = Gtk.Box(spacing=9)
        self.folder_label = Gtk.Label(label='~/Pictures/wallpapers', xalign=0)
        self.folder_label.get_style_context().add_class('settings-muted')
        actions.pack_start(self.folder_label, True, True, 0)
        reload_button = Gtk.Button(label='Обновить')
        reload_button.connect('clicked', lambda _: self.resume())
        actions.pack_start(reload_button, False, False, 0)
        add_button = Gtk.Button(label='Добавить изображение…')
        add_button.connect('clicked', self.add_image)
        actions.pack_start(add_button, False, False, 0)
        self.pack_start(actions, False, False, 0)

        self.gallery = Gtk.FlowBox()
        self.gallery.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.gallery.set_column_spacing(10)
        self.gallery.set_row_spacing(10)
        self.gallery.set_min_children_per_line(2)
        self.gallery.set_max_children_per_line(3)
        self.gallery.connect('selected-children-changed', self.selection_changed)
        self.pack_start(self.gallery, False, False, 0)
        self.message = Gtk.Label(xalign=0)
        self.message.get_style_context().add_class('settings-muted')
        self.message.set_line_wrap(True)
        self.pack_start(self.message, False, False, 0)

    def suspend(self):
        # Hidden pages retain their GTK widgets, but not decoded wallpaper pixels.
        if self.thumbnail_source:
            GLib.source_remove(self.thumbnail_source)
            self.thumbnail_source = None
        self.preview.clear()
        for child in self.gallery.get_children():
            self.gallery.remove(child)
        self.selected = None

    def resume(self):
        try:
            self.current = backend.current()
        except OSError as error:
            self.current = None
            self.name.set_text('Обои недоступны')
            self.apply_button.set_sensitive(False)
            self.set_message(f'Не удалось прочитать конфигурацию обоев: {error}', True)
            return
        self.refresh()

    def set_message(self, text, error=False):
        self.message.set_text(text)
        context = self.message.get_style_context()
        (context.add_class if error else context.remove_class)('error')

    @staticmethod
    def thumbnail(path, width, height):
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), width, height, True)

    def refresh(self, selected=None):
        self.suspend()
        items = backend.wallpapers()
        if self.current and self.current.is_file() and self.current not in items:
            items.insert(0, self.current)
        for child in self.gallery.get_children():
            self.gallery.remove(child)
        self.selected = None
        thumbnails = []
        for item in items:
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            tile.get_style_context().add_class('wallpaper-tile')
            image = Gtk.Image()
            image.set_size_request(154, 92)
            tile.pack_start(image, False, False, 0)
            caption = Gtk.Label(label=item.name, xalign=0)
            caption.set_max_width_chars(20)
            caption.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            tile.pack_start(caption, False, False, 0)
            if item == self.current:
                marker = Gtk.Label(label='✓  Сейчас', xalign=0)
                marker.get_style_context().add_class('settings-muted')
                tile.pack_start(marker, False, False, 0)
            child = Gtk.FlowBoxChild()
            child.path = item
            child.add(tile)
            self.gallery.add(child)
            thumbnails.append((image, item))
        self.gallery.show_all()
        chosen = next((child for child in self.gallery.get_children()
                       if child.path == (selected or self.current)), None)
        if chosen:
            self.gallery.select_child(chosen)
        elif items:
            self.gallery.select_child(self.gallery.get_child_at_index(0))
        else:
            self.preview.clear()
            self.name.set_text('В папке пока нет обоев')
            self.path.set_text('Добавь PNG, JPEG или WebP.')
            self.apply_button.set_sensitive(False)
        self.set_message('' if items else 'Выбери файл кнопкой «Добавить изображение…».')

        def load_next():
            if not thumbnails:
                self.thumbnail_source = None
                return GLib.SOURCE_REMOVE
            image, path = thumbnails.pop(0)
            try:
                image.set_from_pixbuf(self.thumbnail(path, 154, 92))
            except GLib.Error:
                image.set_from_icon_name('image-missing', Gtk.IconSize.DIALOG)
            if not thumbnails:
                self.thumbnail_source = None
                return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE
        if thumbnails:
            self.thumbnail_source = GLib.idle_add(load_next)

    def selection_changed(self, gallery):
        children = gallery.get_selected_children()
        if not children:
            return
        self.selected = children[0].path
        self.name.set_text(self.selected.name)
        self.path.set_text(str(self.selected))
        self.apply_button.set_sensitive(not self.busy and self.selected != self.current)
        try:
            self.preview.set_from_pixbuf(self.thumbnail(self.selected, 260, 155))
        except GLib.Error:
            self.preview.set_from_icon_name('image-missing', Gtk.IconSize.DIALOG)
            self.apply_button.set_sensitive(False)
            self.set_message('Не удалось прочитать изображение.', True)

    def add_image(self, _button):
        dialog = Gtk.FileChooserDialog(title='Добавить обои', transient_for=self.settings.window,
                                       action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons('Отмена', Gtk.ResponseType.CANCEL, 'Добавить', Gtk.ResponseType.ACCEPT)
        image_filter = Gtk.FileFilter()
        image_filter.set_name('Изображения PNG, JPEG, WebP')
        for mime in ('image/png', 'image/jpeg', 'image/webp'):
            image_filter.add_mime_type(mime)
        dialog.add_filter(image_filter)
        try:
            if dialog.run() == Gtk.ResponseType.ACCEPT:
                source = Path(dialog.get_filename())
                try:
                    image = backend.import_image(source)
                except (OSError, ValueError) as error:
                    self.set_message(f'Не удалось добавить изображение: {error}', True)
                else:
                    self.refresh(selected=image)
                    self.set_message('Изображение добавлено. Нажми «Применить», чтобы сменить обои.')
        finally:
            dialog.destroy()

    def apply(self, _button):
        if self.busy or not self.selected or self.selected == self.current:
            return
        path = self.selected
        self.busy = True
        self.apply_button.set_sensitive(False)

        def applied(_changed):
            self.busy = False
            self.current = path
            if self.settings.stack.get_visible_child_name() == 'wallpaper':
                self.refresh(selected=path)
            self.set_message('Обои установлены для рабочего стола и экрана блокировки.')

        def failed(error):
            self.busy = False
            if self.settings.stack.get_visible_child_name() == 'wallpaper':
                self.apply_button.set_sensitive(True)
            self.set_message(f'Не удалось применить обои: {error}', True)

        self.settings.work(lambda: backend.apply(path), applied, failed)
