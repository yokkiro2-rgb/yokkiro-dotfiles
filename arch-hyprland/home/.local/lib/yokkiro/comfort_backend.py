"""Power policy and PulseAudio controls, independent of the GTK view."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

CONFIG = Path.home() / '.config/yokkiro/profiles.json'
PROFILE_NAMES = {'power-saver': 'Тихий', 'balanced': 'Обычный', 'performance': 'Мощный'}
PP_NAME = 'org.freedesktop.UPower.PowerProfiles'
PP_PATH = '/org/freedesktop/UPower/PowerProfiles'
PROPERTIES = 'org.freedesktop.DBus.Properties'
DEFAULT_POLICY = {'automatic': False, 'ac': 'balanced', 'battery': 'power-saver'}


def command(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=3,
                            env={**os.environ, 'LC_ALL': 'C'})
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f'{args[0]} failed')
    return result.stdout.strip()


def dbus_call(name, path, method, signature, args):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    return bus.call_sync(name, path, PROPERTIES, method, GLib.Variant(signature, args),
                         None, Gio.DBusCallFlags.NONE, 3000, None).unpack()


def power_properties():
    return dbus_call(PP_NAME, PP_PATH, 'GetAll', '(s)', (PP_NAME,))[0]


def set_profile(profile):
    from gi.repository import GLib
    if profile not in PROFILE_NAMES:
        raise ValueError('Unknown power profile')
    available = {p['Profile'] for p in power_properties()['Profiles']}
    if profile not in available:
        raise ValueError('This power profile is not supported')
    dbus_call(PP_NAME, PP_PATH, 'Set', '(ssv)',
              (PP_NAME, 'ActiveProfile', GLib.Variant('s', profile)))


def policy():
    try:
        value = json.loads(CONFIG.read_text())
        return {'automatic': value.get('automatic') is True,
                **{key: value.get(key) if value.get(key) in PROFILE_NAMES else DEFAULT_POLICY[key]
                   for key in ('ac', 'battery')}}
    except (OSError, ValueError, AttributeError):
        return DEFAULT_POLICY.copy()


def save_policy(value):
    if not isinstance(value.get('automatic'), bool) or any(value.get(k) not in PROFILE_NAMES for k in ('ac', 'battery')):
        raise ValueError('Invalid power policy')
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.profiles-', dir=CONFIG.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream)
            stream.write('\n')
        os.replace(name, CONFIG)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def on_battery():
    return bool(dbus_call('org.freedesktop.UPower', '/org/freedesktop/UPower',
                          'Get', '(ss)', ('org.freedesktop.UPower', 'OnBattery'))[0])


def apply_policy():
    value = policy()
    if not value['automatic']:
        return
    props = power_properties()
    available = {p['Profile'] for p in props['Profiles']}
    desired = value['battery' if on_battery() else 'ac']
    if desired not in available:
        desired = 'balanced' if 'balanced' in available else 'power-saver'
    if desired != props['ActiveProfile']:
        set_profile(desired)


def select_profile(profile):
    # A manual selection takes precedence over automatic switching.
    set_profile(profile)
    value = policy()
    value['automatic'] = False
    save_policy(value)


def power_state():
    props = power_properties()
    return {'available': [p['Profile'] for p in props['Profiles']],
            'active': props['ActiveProfile'], 'degraded': props.get('PerformanceDegraded', ''),
            'policy': policy()}


def volume(item):
    channels = list(item.get('volume', {}).values())
    return round(sum(int(v['value']) / 65536 * 100 for v in channels) / len(channels)) if channels else 0


def internal_stream(item):
    props = item.get('properties', {})
    app = str(props.get('application.id', '')).lower()
    name = str(props.get('application.name', '')).lower()
    node = str(props.get('node.name', '')).lower()
    return ('easyeffects' in app or 'easyeffects' in name or
            node.startswith(('ee_', 'easyeffects')) or props.get('media.role') == 'DSP')


def app_name(item):
    props = item.get('properties', {})
    return str(props.get('application.name') or props.get('media.name') or 'Приложение')


def group_streams(streams):
    grouped = {}
    for item in streams:
        if internal_stream(item):
            continue
        name = app_name(item)
        group = grouped.setdefault(name, {'name': name, 'ids': [], 'levels': [], 'muted': True})
        group['ids'].append(int(item['index']))
        group['levels'].append(volume(item))
        group['muted'] &= bool(item.get('mute', False))
    return [{**group, 'volume': round(sum(group['levels']) / len(group['levels']))}
            for name, group in sorted(grouped.items())]


def audio_state():
    snapshot = json.loads(command('pactl', '-f', 'json', 'list'))
    info = json.loads(command('pactl', '-f', 'json', 'info'))
    sinks = snapshot.get('sinks', [])
    sources = snapshot.get('sources', [])
    sources = [s for s in sources if not s['name'].endswith('.monitor') and not s.get('monitor_source') and
               s.get('monitor_of_sink') in (None, 4294967295, '4294967295')]
    streams = snapshot.get('sink_inputs', [])
    recording = snapshot.get('source_outputs', [])
    return {'sinks': sinks, 'sources': sources, 'apps': group_streams(streams),
            'recording': sorted({app_name(s) for s in recording if not internal_stream(s)}),
            'sink': info.get('default_sink_name') or '',
            'source': info.get('default_source_name') or ''}


def switch_device(kind, name):
    if kind not in ('sink', 'source'):
        raise ValueError('Invalid device kind')
    devices = json.loads(command('pactl', '-f', 'json', 'list', kind + 's'))
    if not any(d['name'] == name for d in devices):
        raise ValueError('Device disconnected')
    stream_kind = 'sink-input' if kind == 'sink' else 'source-output'
    streams = json.loads(command('pactl', '-f', 'json', 'list', stream_kind + 's'))
    command('pactl', 'set-default-' + kind, name)
    # Existing application streams follow the selection. DSP links retain
    # their routing, which prevents feeding EasyEffects back into itself.
    errors = []
    for stream in streams:
        if not internal_stream(stream):
            try:
                command('pactl', 'move-' + stream_kind, str(int(stream['index'])), name)
            except RuntimeError as error:
                errors.append(str(error))
    if errors:
        # Streams may finish naturally while switching; report only survivors.
        remaining = json.loads(command('pactl', '-f', 'json', 'list', stream_kind + 's'))
        target = next(d['index'] for d in devices if d['name'] == name)
        if any(not internal_stream(s) and int(s[kind]) != int(target) for s in remaining):
            raise RuntimeError('Some application streams could not be moved')


def switch_port(kind, index, name):
    if kind not in ('sink', 'source'):
        raise ValueError('Invalid device kind')
    devices = json.loads(command('pactl', '-f', 'json', 'list', kind + 's'))
    device = next((d for d in devices if int(d['index']) == int(index)), None)
    if not device or not any(p['name'] == name for p in device.get('ports', [])):
        raise ValueError('Port disconnected')
    command('pactl', 'set-' + kind + '-port', str(int(index)), name)


def set_level(kind, ids, level):
    if kind not in ('sink', 'source', 'sink-input'):
        raise ValueError('Invalid audio target')
    value = f'{max(0, min(100, int(level)))}%'
    failures = []
    for target in ids:
        try:
            command('pactl', 'set-' + kind + '-volume', str(int(target)), value)
        except RuntimeError as error:
            failures.append(error)
    if failures:
        raise failures[0]


def toggle_mute(kind, ids, muted):
    if kind not in ('sink', 'source', 'sink-input'):
        raise ValueError('Invalid audio target')
    for target in ids:
        command('pactl', 'set-' + kind + '-mute', str(int(target)), '0' if muted else '1')


def watch_profiles():
    """One event-driven session service, with no periodic polling."""
    from gi.repository import Gio, GLib

    class Watcher(Gio.Application):
        def __init__(self):
            super().__init__(application_id='local.yokkiro.profilepolicy')
            self.timer = None

        def do_startup(self):
            Gio.Application.do_startup(self)
            self.hold()
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            self.bus.signal_subscribe('org.freedesktop.UPower', PROPERTIES, 'PropertiesChanged',
                                      '/org/freedesktop/UPower', None, Gio.DBusSignalFlags.NONE,
                                      self.power_changed)
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            self.monitor = Gio.File.new_for_path(str(CONFIG.parent)).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self.monitor.connect('changed', self.file_changed)
            self.schedule()

        def do_activate(self):
            pass

        def power_changed(self, bus, sender, path, interface, signal, parameters):
            iface, changed, invalidated = parameters.unpack()
            if 'OnBattery' in changed or 'OnBattery' in invalidated:
                self.schedule()

        def file_changed(self, monitor, file, other, event):
            if any(f and f.get_basename() == CONFIG.name for f in (file, other)):
                self.schedule()

        def schedule(self):
            if self.timer is None:
                self.timer = GLib.timeout_add(250, self.apply)

        def apply(self):
            self.timer = None
            try:
                apply_policy()
            except Exception as error:
                print(f'Profile policy: {error}', flush=True)
            return GLib.SOURCE_REMOVE

    return Watcher().run(['yokkiro-profile-policy'])


def stream_profiles():
    """Waybar status updates follow D-Bus signals rather than a polling loop."""
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def emit(*unused):
        try:
            active = power_properties()['ActiveProfile']
            status = {'text': PROFILE_NAMES.get(active, active), 'alt': active, 'class': active,
                      'tooltip': 'Профиль: ' + PROFILE_NAMES.get(active, active) + '\nНажми, чтобы настроить'}
        except Exception:
            status = {'text': 'Профили', 'alt': 'balanced', 'class': 'unavailable',
                      'tooltip': 'Служба профилей недоступна'}
        print(json.dumps(status, ensure_ascii=False), flush=True)

    bus.signal_subscribe(PP_NAME, PROPERTIES, 'PropertiesChanged', PP_PATH,
                          PP_NAME, Gio.DBusSignalFlags.NONE, emit)
    bus.signal_subscribe('org.freedesktop.DBus', 'org.freedesktop.DBus', 'NameOwnerChanged',
                          '/org/freedesktop/DBus', PP_NAME, Gio.DBusSignalFlags.NONE, emit)
    emit()
    GLib.MainLoop().run()


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['status']:
        stream_profiles()
    else:
        raise SystemExit(watch_profiles())
