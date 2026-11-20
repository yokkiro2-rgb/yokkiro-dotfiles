"""Waybar's SwayNC stream, acknowledging notifications when the panel is opened."""
import json
from pathlib import Path

from gi.repository import Gio, GLib

BUS = 'org.erikreider.swaync.cc'
PATH = '/org/erikreider/swaync/cc'
STATE = Path(GLib.get_user_runtime_dir()) / 'yokkiro-notifications-seen.json'


def status(count, dnd, visible, inhibited, seen):
    seen = count if visible else min(count, seen)
    unread = count - seen
    prefix = 'dnd-' if dnd else ''
    if inhibited:
        prefix += 'inhibited-'
    return seen, {
        'text': str(count),
        'alt': prefix + ('notification' if unread else 'none'),
        'tooltip': f'Уведомлений: {count} · новых: {unread}',
        'class': 'unread' if unread else 'quiet',
    }


def main():
    proxy = Gio.DBusProxy.new_for_bus_sync(
        Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START |
        Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES, None, BUS, PATH, BUS, None)
    owner, seen = None, 0
    last = None

    def publish(count, dnd, visible, inhibited):
        nonlocal seen, last
        current, result = status(count, dnd, visible, inhibited, seen)
        if current != seen and owner:
            seen = current
            try:
                STATE.write_text(json.dumps([owner, seen]), encoding='utf-8')
            except OSError:
                pass
        if result != last:
            print(json.dumps(result, ensure_ascii=False), flush=True)
            last = result

    def refresh(*_args):
        nonlocal owner, seen
        owner = proxy.get_name_owner()
        seen = 0
        if owner:
            try:
                saved_owner, saved_seen = json.loads(STATE.read_text(encoding='utf-8'))
                if saved_owner == owner and type(saved_seen) is int and saved_seen >= 0:
                    seen = saved_seen
            except (OSError, ValueError, TypeError):
                pass
            try:
                # GetSubscribeData returns a single struct; SubscribeV2 has four arguments.
                (dnd, visible, count, inhibited), = proxy.call_sync(
                    'GetSubscribeData', None, Gio.DBusCallFlags.NONE, 1000, None).unpack()
                publish(count, dnd, visible, inhibited)
                return
            except GLib.Error:
                pass
        publish(0, False, False, False)

    def signal(_proxy, sender, name, parameters):
        if name == 'SubscribeV2' and sender == owner:
            publish(*parameters.unpack())

    proxy.connect('g-signal', signal)
    proxy.connect('notify::g-name-owner', refresh)
    refresh()
    GLib.MainLoop().run()


if __name__ == '__main__':
    main()
