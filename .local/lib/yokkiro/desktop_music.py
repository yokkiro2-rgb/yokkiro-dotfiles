"""MPRIS metadata for the visible desktop only; no process or network polling."""
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import unquote, urlsplit

from gi.repository import Gio, GLib

PREFIX = 'org.mpris.MediaPlayer2.'
PATH = '/org/mpris/MediaPlayer2'
PLAYER = 'org.mpris.MediaPlayer2.Player'
DBUS = 'org.freedesktop.DBus'
DBUS_PATH = '/org/freedesktop/DBus'
PROPERTIES = 'org.freedesktop.DBus.Properties'
MAX_DURATION = 24 * 60 * 60 * 1000000


def local_cover(url):
    """Only decode small local images. Never fetch http(s) album art."""
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != 'file' or parsed.netloc not in ('', 'localhost')
                or parsed.query or parsed.fragment):
            return None
        path = Path(unquote(parsed.path))
        if not path.is_file() or not 0 < path.stat().st_size < 5 * 1024 * 1024:
            return None
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf
        _format, width, height = GdkPixbuf.Pixbuf.get_file_info(str(path))
        if not width or not height or width * height > 16000000:
            return None
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 180, 180, True)
    except (OSError, ValueError, GLib.Error):
        return None


def duration(value):
    return value if type(value) is int and 0 < value <= MAX_DURATION else None


def title(value, fallback):
    return value.strip()[:120] if isinstance(value, str) and value.strip() else fallback


def song_details(metadata):
    if not isinstance(metadata, dict):
        metadata = {}
    artist = metadata.get('xesam:artist')
    if isinstance(artist, (list, tuple)):
        artist = ', '.join(item for item in artist[:3] if isinstance(item, str))
    return (title(metadata.get('xesam:title'), 'Без названия'),
            title(artist, ''),
            duration(metadata.get('mpris:length')),
            title(metadata.get('mpris:trackid'), ''),
            metadata.get('mpris:artUrl') if isinstance(metadata.get('mpris:artUrl'), str) else '')


@dataclass(frozen=True)
class Track:
    name: str
    track_id: str
    title: str
    artist: str
    length: int | None
    position: int
    observed: int
    rate: float
    art_url: str
    art: object = field(default=None, repr=False)


def elapsed(track, now=None):
    if now is None:
        now = GLib.get_monotonic_time()
    micros = track.position + max(0, now - track.observed) * track.rate
    return min(track.length, max(0, int(micros))) if track.length else max(0, int(micros))


class MusicWatcher:
    """Asynchronous D-Bus signals while an empty desktop needs music data."""

    def __init__(self, changed):
        self.changed = changed
        self.active = False
        self.generation = 0
        self.bus = None
        self.cancel = None
        self.name_subscription = None
        self.known_names = set()
        self.pending = set()
        self.proxies = {}
        self.current = None
        self.snapshot = None
        self.progress_timer = None

    def alive(self, generation):
        return self.active and self.generation == generation

    def start(self):
        if self.active:
            return
        self.active = True
        self.generation += 1
        self.cancel = Gio.Cancellable()
        generation = self.generation
        Gio.bus_get(Gio.BusType.SESSION, self.cancel,
                    lambda _source, result: self.bus_ready(result, generation))

    def stop(self):
        if not self.active:
            return
        self.active = False
        self.generation += 1
        self.cancel.cancel()
        if self.name_subscription is not None:
            self.bus.signal_unsubscribe(self.name_subscription)
        self.name_subscription = None
        if self.progress_timer is not None:
            GLib.source_remove(self.progress_timer)
            self.progress_timer = None
        for proxy, handlers in self.proxies.values():
            for handler in handlers:
                proxy.disconnect(handler)
        self.proxies.clear()
        self.pending.clear()
        self.known_names.clear()
        self.current = None
        self.snapshot = None
        self.bus = None
        self.cancel = None

    def bus_ready(self, result, generation):
        try:
            bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        if not self.alive(generation):
            return
        self.bus = bus
        self.name_subscription = bus.signal_subscribe(
            DBUS, DBUS, 'NameOwnerChanged', DBUS_PATH, None,
            Gio.DBusSignalFlags.NONE, self.name_changed)
        bus.call(DBUS, DBUS_PATH, DBUS, 'ListNames', None, GLib.VariantType.new('(as)'),
                 Gio.DBusCallFlags.NO_AUTO_START, 2000, self.cancel,
                 lambda connection, result: self.names_ready(connection, result, generation))

    def names_ready(self, bus, result, generation):
        try:
            names = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            return
        if self.alive(generation):
            for name in names:
                if name.startswith(PREFIX):
                    self.known_names.add(name)
                    self.add_player(name, generation)

    def name_changed(self, _bus, _sender, _path, _interface, _signal, parameters):
        name, _old, owner = parameters.unpack()
        if not self.active or not name.startswith(PREFIX):
            return
        self.remove_player(name)
        if owner:
            self.known_names.add(name)
            self.add_player(name, self.generation)

    def add_player(self, name, generation):
        if name in self.proxies or name in self.pending or not self.bus:
            return
        self.pending.add(name)
        Gio.DBusProxy.new(self.bus, Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                         None, name, PATH, PLAYER, self.cancel,
                         lambda _source, result: self.proxy_ready(name, result, generation))

    def proxy_ready(self, name, result, generation):
        try:
            proxy = Gio.DBusProxy.new_finish(result)
        except GLib.Error:
            proxy = None
        if not self.alive(generation) or name not in self.known_names:
            return
        self.pending.discard(name)
        if proxy is None:
            return
        handlers = (
            proxy.connect('g-properties-changed',
                          lambda obj, changed, _invalidated: self.properties_changed(name, obj, changed)),
            proxy.connect('g-signal',
                          lambda _obj, _sender, signal, params: self.player_signal(name, signal, params)),
        )
        self.proxies[name] = (proxy, handlers)
        self.choose_player()

    def remove_player(self, name):
        self.known_names.discard(name)
        self.pending.discard(name)
        entry = self.proxies.pop(name, None)
        if entry:
            proxy, handlers = entry
            for handler in handlers:
                proxy.disconnect(handler)
        self.choose_player()

    def properties_changed(self, name, _proxy, changed):
        if self.active and name in self.proxies:
            keys = changed.unpack()
            if ('Position' in keys and name == self.current and self.snapshot is not None
                    and self.snapshot.length and type(keys['Position']) is int
                    and keys['Position'] >= 0 and
                    abs(keys['Position'] - elapsed(self.snapshot)) > 5000000):
                self.set_snapshot(replace(self.snapshot, position=keys['Position'],
                                          observed=GLib.get_monotonic_time()))
            if any(key in keys for key in ('PlaybackStatus', 'Metadata', 'Rate', 'Position')):
                self.choose_player(metadata_for=name if 'Metadata' in keys else None)

    def player_signal(self, name, signal, params):
        if (self.active and name == self.current and signal == 'Seeked'
                and self.snapshot and self.snapshot.length):
            self.set_snapshot(replace(self.snapshot, position=max(0, params.unpack()[0]),
                                      observed=GLib.get_monotonic_time()))

    def set_snapshot(self, value):
        if value == self.snapshot:
            return
        self.snapshot = value
        if self.progress_timer is not None:
            GLib.source_remove(self.progress_timer)
            self.progress_timer = None
        if value is not None and value.length:
            self.progress_timer = GLib.timeout_add_seconds(5, self.progress_tick)
        self.changed(value, False)

    def progress_tick(self):
        if not self.active or self.snapshot is None or not self.snapshot.length:
            self.progress_timer = None
            return GLib.SOURCE_REMOVE
        self.changed(self.snapshot, True)
        return GLib.SOURCE_CONTINUE

    @staticmethod
    def property(proxy, key, fallback):
        value = proxy.get_cached_property(key)
        return value.unpack() if value is not None else fallback

    def choose_player(self, metadata_for=None):
        if not self.active:
            return
        playing = [name for name, (proxy, _) in self.proxies.items()
                   if self.property(proxy, 'PlaybackStatus', '') == 'Playing']
        selected = self.current if self.current in playing else min(playing, default=None)
        if selected is None:
            self.current = None
            self.set_snapshot(None)
            return
        proxy = self.proxies[selected][0]
        metadata = self.property(proxy, 'Metadata', {})
        name, artist, length, track_id, art_url = song_details(metadata)
        rate = self.property(proxy, 'Rate', 1.0)
        if not isinstance(rate, (int, float)) or not 0 < rate < 10:
            rate = 1.0
        old = self.snapshot
        same_track = (old is not None and old.name == selected and old.track_id == track_id
                      and (track_id or (old.title == name and old.artist == artist)))
        same_cover = same_track and old.art_url == art_url
        # Some players announce the cache path before writing the cover. Retry
        # on their next Metadata signal, never on progress/position ticks.
        retry_cover = (same_cover and old.art is None and metadata_for == selected
                       and art_url.startswith('file:'))
        art = old.art if same_cover and not retry_cover else local_cover(art_url)
        if same_track and old.art is art and (old.title, old.artist, old.length, old.rate, old.art_url) == (
                name, artist, length, rate, art_url):
            return
        now = GLib.get_monotonic_time()
        position = (elapsed(old, now) if same_track else
                    self.property(proxy, 'Position', 0))
        if type(position) is not int or position < 0:
            position = 0
        self.current = selected
        self.set_snapshot(Track(selected, track_id, name, artist, length,
                                position, now, rate, art_url, art))
        if not same_track and length:
            self.refresh_position(selected, track_id, self.generation)

    def refresh_position(self, name, track_id, generation):
        if not self.bus:
            return
        self.bus.call(name, PATH, PROPERTIES, 'Get', GLib.Variant('(ss)', (PLAYER, 'Position')),
                      GLib.VariantType.new('(v)'), Gio.DBusCallFlags.NO_AUTO_START, 1500,
                      self.cancel, lambda bus, result: self.position_ready(
                          bus, result, name, track_id, generation))

    def position_ready(self, bus, result, name, track_id, generation):
        try:
            position = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            return
        if (self.alive(generation) and self.snapshot is not None and
                self.current == name and self.snapshot.track_id == track_id and
                self.snapshot.length and
                type(position) is int and position >= 0):
            self.set_snapshot(replace(self.snapshot, position=position,
                                      observed=GLib.get_monotonic_time()))
