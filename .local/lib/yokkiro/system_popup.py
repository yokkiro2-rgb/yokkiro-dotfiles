"""On-demand Waybar telemetry: no sensors or timers when the popup is unmapped."""
import os
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

from desktop_widgets_backend import CPU_STAT, MEMINFO, cpu_percent, cpu_sample, memory

REFRESH_SECONDS = 20
FIRST_CPU_DELAY_MS = 350


def read_cpu():
    with CPU_STAT.open() as stats:
        return cpu_sample(stats.readline())


def read_memory():
    used, total = memory(MEMINFO.read_text())
    return f'{used / 1024**2:.1f} / {total / 1024**2:.1f} ГиБ'


def read_disk():
    stats = os.statvfs('/home')
    return f'{stats.f_bavail * stats.f_frsize / 1024**3:.1f} ГиБ свободно'


def read_uptime():
    seconds = int(float(Path('/proc/uptime').read_text().split()[0]))
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    return f'{days} д · {hours:02}:{seconds // 60:02}'


class SystemPanel(Gtk.Box):
    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_name('system-panel')
        self.previous_cpu = None
        self.first_cpu = self.refresh_source = 0

        header = Gtk.Box(spacing=12)
        title = Gtk.Label(label='Нагрузка системы', xalign=0)
        title.get_style_context().add_class('system-title')
        header.pack_start(title, True, True, 0)
        self.close_button = Gtk.Button(label='×')
        self.close_button.set_tooltip_text('Закрыть')
        self.close_button.connect('clicked', lambda _button: close())
        header.pack_start(self.close_button, False, False, 0)
        self.pack_start(header, False, False, 0)

        self.values = {}
        for key, label in (('cpu', 'CPU'), ('ram', 'Память'), ('disk', 'Диск /home'),
                           ('uptime', 'Время работы')):
            row = Gtk.Box(spacing=16)
            name = Gtk.Label(label=label, xalign=0)
            name.get_style_context().add_class('system-key')
            row.pack_start(name, True, True, 0)
            self.values[key] = Gtk.Label(label='—', xalign=1)
            row.pack_start(self.values[key], False, False, 0)
            self.pack_start(row, False, False, 0)
        self.connect('map', self.start)
        self.connect('unmap', self.stop)

    def update_cpu(self):
        try:
            sample = read_cpu()
            value = cpu_percent(self.previous_cpu, sample)
            self.previous_cpu = sample
        except (OSError, ValueError, IndexError):
            self.previous_cpu, value = None, None
        self.values['cpu'].set_text('—' if value is None else f'{value}%')

    def update(self):
        self.update_cpu()
        for key, read in (('ram', read_memory), ('disk', read_disk), ('uptime', read_uptime)):
            try:
                value = read()
            except (OSError, ValueError, KeyError, IndexError):
                value = '—'
            self.values[key].set_text(value)
        return GLib.SOURCE_CONTINUE

    def finish_first_cpu(self):
        self.first_cpu = 0
        self.update_cpu()
        return GLib.SOURCE_REMOVE

    def start(self, _widget):
        self.update()
        self.first_cpu = GLib.timeout_add(FIRST_CPU_DELAY_MS, self.finish_first_cpu)
        self.refresh_source = GLib.timeout_add_seconds(REFRESH_SECONDS, self.update)

    def stop(self, _widget):
        for source in (self.first_cpu, self.refresh_source):
            if source:
                GLib.source_remove(source)
        self.first_cpu = self.refresh_source = 0
        self.previous_cpu = None
