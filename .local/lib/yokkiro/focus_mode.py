#!/usr/bin/python
"""Toggle focus mode, retaining the previous window, Waybar and DND state."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys


def command(argv):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=3).stdout.strip()


def query(name):
    return json.loads(command(['hyprctl', '-j', name]))


def fullscreen(address, internal, client):
    if not re.fullmatch(r'0x[0-9a-fA-F]+', address):
        raise ValueError('Некорректный адрес окна')
    dispatcher = ('hl.dsp.window.fullscreen_state({'
                  f'window="address:{address}",action="set",'
                  f'internal={int(internal)},client={int(client)},layout_aware=false' + '})')
    result = command(['hyprctl', 'dispatch', dispatcher])
    if result != 'ok':
        raise RuntimeError(result)


def dnd_state():
    value = command(['swaync-client', '--get-dnd']).lower()
    if value not in ('true', 'false'):
        raise RuntimeError('Не удалось получить состояние уведомлений')
    return value == 'true'


def set_dnd(enabled):
    command(['swaync-client', '--dnd-on' if enabled else '--dnd-off'])


def visible_bars(layers):
    # This setup's normal Waybar is on TOP (2). Waybar's SIGUSR1 invisible
    # mode moves it to BOTTOM (1), but keeps the layer mapped. Hyprland's
    # layer alpha describes compositor fading, not Waybar's own opacity.
    pids = set()
    for monitor in layers.values():
        for layer in monitor.get('levels', {}).get('2', []):
            if layer.get('namespace') == 'waybar':
                pid = layer.get('pid')
                if isinstance(pid, int) and pid > 0:
                    pids.add(pid)
    return pids


def bar_identity(pid):
    """Verify process ownership/name and retain its start time against PID reuse."""
    try:
        proc = Path('/proc') / str(pid)
        if proc.stat().st_uid != os.getuid() or (proc / 'comm').read_text().strip() != 'waybar':
            return None
        return (proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def toggle_bar(pid, identity):
    if identity is not None and bar_identity(pid) == identity:
        try:
            os.kill(pid, signal.SIGUSR1)
        except ProcessLookupError:
            pass


def save_state(path, state):
    pending = path.with_suffix('.tmp')
    pending.write_text(json.dumps(state))
    pending.replace(path)


def restore(state):
    errors = []
    clients = query('clients')
    window = next((w for w in clients if w.get('address') == state['address']
                   and w.get('stableId') == state['stable_id']), None)
    if window:
        try:
            fullscreen(state['address'], state['internal'], state['client'])
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            errors.append(str(error))
    try:
        current_bars = visible_bars(query('layers'))
        for saved in state['bars']:
            if saved['pid'] not in current_bars:
                toggle_bar(saved['pid'], saved['identity'])
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        errors.append(str(error))
    try:
        set_dnd(state['dnd'])
    except (OSError, subprocess.SubprocessError) as error:
        errors.append(str(error))
    if errors:
        raise RuntimeError('; '.join(errors))


def enter(path):
    window = query('activewindow')
    if not re.fullmatch(r'0x[0-9a-fA-F]+', window.get('address', '')):
        return
    previous_dnd = dnd_state()
    bars = []
    for pid in visible_bars(query('layers')):
        identity = bar_identity(pid)
        if identity is not None:
            bars.append({'pid': pid, 'identity': identity})
    state = {'address': window['address'], 'stable_id': window.get('stableId'),
             'internal': int(window.get('fullscreen', 0)),
             'client': int(window.get('fullscreenClient', 0)),
             'dnd': previous_dnd, 'bars': bars}
    save_state(path, state)
    try:
        if not previous_dnd:
            set_dnd(True)
        for saved in bars:
            toggle_bar(saved['pid'], saved['identity'])
        # Internal fullscreen uses the display area without requesting app-level
        # fullscreen (which can hide browser tabs, editor toolbars, etc.).
        fullscreen(state['address'], 2, state['client'])
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
        try:
            restore(state)
            path.unlink(missing_ok=True)
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
            pass  # Retain state so the next press can retry restoration.
        raise


def toggle(path, off=False):
    if path.exists():
        state = json.loads(path.read_text())
        restore(state)
        path.unlink()
    elif not off:
        enter(path)


def main():
    if sys.argv[1:] not in ([], ['off']):
        return 2
    os.umask(0o077)
    runtime = Path(os.environ['XDG_RUNTIME_DIR'])
    session = hashlib.sha256(os.environ.get('HYPRLAND_INSTANCE_SIGNATURE', '').encode()).hexdigest()[:12]
    path = runtime / f'yokkiro-focus-{session}.json'
    with path.with_suffix('.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        try:
            toggle(path, off=sys.argv[1:] == ['off'])
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as error:
            print(f'yokkiro-focus: {error}', file=sys.stderr)
            subprocess.run(['notify-send', '-a', 'Фокус', '-u', 'critical',
                            'Режим фокусировки', 'Не удалось переключить режим. Повтори сочетание.'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
