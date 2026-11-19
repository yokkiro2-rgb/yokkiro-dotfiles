"""Desktop widget preferences and cheap system readings, only used when visible."""
import json
import os
from pathlib import Path
import re
import tempfile
from time import monotonic_ns

CONFIG = Path.home() / '.config/yokkiro/widgets.json'
CPU_STAT = Path('/proc/stat')
MEMINFO = Path('/proc/meminfo')
POWER = Path('/sys/class/power_supply')
DEFAULTS = {'enabled': True, 'system': True, 'music': True}


def validate(value):
    # Older two-switch files remain valid and acquire the new default in memory.
    if not isinstance(value, dict) or set(value) not in (set(DEFAULTS),
                                                        {'enabled', 'system'}):
        raise ValueError('Некорректные параметры виджетов.')
    if any(type(item) is not bool for item in value.values()):
        raise ValueError('Параметры виджетов должны быть переключателями.')
    return {**DEFAULTS, **value}


def preferences():
    try:
        return validate(json.loads(CONFIG.read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        return DEFAULTS.copy()


def atomic_write(text):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.widgets-', dir=CONFIG.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.replace(temporary, CONFIG)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def apply(value):
    value = validate(value)
    old = CONFIG.read_text(encoding='utf-8') if CONFIG.exists() else None
    if old is None and value == DEFAULTS:
        return False
    if old is not None:
        try:
            if validate(json.loads(old)) == value:
                return False
        except (ValueError, TypeError):
            pass
    atomic_write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    return True


def cpu_sample(text):
    fields = text.splitlines()[0].split()
    if fields[0] != 'cpu' or len(fields) < 6:
        raise ValueError('Не удалось прочитать загрузку CPU.')
    values = list(map(int, fields[1:]))
    return sum(values), values[3] + values[4]


def cpu_percent(old, new):
    if old is None:
        return None
    total = new[0] - old[0]
    idle = new[1] - old[1]
    if total <= 0 or idle < 0:
        return None
    return max(0, min(100, round(100 * (1 - idle / total))))


def memory(text):
    values = {}
    for line in text.splitlines():
        key, _, raw = line.partition(':')
        if key in ('MemTotal', 'MemAvailable'):
            values[key] = int(raw.split()[0])
    total, available = values['MemTotal'], values['MemAvailable']
    if total <= 0:
        raise ValueError('Не удалось прочитать объём RAM.')
    return max(0, total - available), total


def battery():
    for path in sorted(POWER.glob('BAT*')):
        try:
            percent = max(0, min(100, int((path / 'capacity').read_text().strip())))
            state = (path / 'status').read_text().strip()
            return percent, state
        except (OSError, ValueError):
            continue
    return None, ''


def intel_engine_counters():
    """Accessible DRM clients only. A shared DRM fd counts once, even across processes."""
    counters = {}
    seen = set()
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            with os.scandir(f'/proc/{pid}/fd') as fds:
                for fd in fds:
                    try:
                        if not os.readlink(fd.path).startswith('/dev/dri/'):
                            continue
                        text = Path(f'/proc/{pid}/fdinfo/{fd.name}').read_text()
                    except OSError:
                        continue
                    if not re.search(r'^drm-driver:\s*(i915|xe)$', text, re.M):
                        continue
                    client = re.search(r'^drm-client-id:\s*(\d+)$', text, re.M)
                    device = re.search(r'^drm-pdev:\s*(\S+)$', text, re.M)
                    if not client or not device:
                        continue
                    key = device[1], client[1]
                    if key in seen:
                        continue
                    seen.add(key)
                    capacities = dict(re.findall(r'^drm-engine-capacity-([\w-]+):\s*(\d+)$', text, re.M))
                    for engine, ns in re.findall(r'^drm-engine-([\w-]+):\s*(\d+) ns$', text, re.M):
                        counters[(*key, engine)] = (int(ns), max(1, int(capacities.get(engine, 1))))
        except OSError:
            continue
    return counters


def gpu_snapshot(previous):
    for path in sorted(Path('/sys/class/drm').glob('card[0-9]*/device/gpu_busy_percent')):
        try:
            return None, max(0, min(100, int(path.read_text())))
        except (OSError, ValueError):
            continue
    if not any(Path('/sys/bus/pci/drivers', driver).is_dir() for driver in ('i915', 'xe')):
        return None, None
    counters = intel_engine_counters()
    stamp = monotonic_ns()
    if not counters:
        return None, None
    busy = {}
    if previous and stamp > previous[0]:
        for key in counters.keys() & previous[1].keys():
            ns, capacity = counters[key]
            delta = ns - previous[1][key][0]
            if delta >= 0:
                engine = key[0], key[2]
                busy[engine] = busy.get(engine, 0) + delta / capacity
    value = min(100, round(100 * max(busy.values()) / (stamp - previous[0]))) if busy else None
    return (stamp, counters), value


def system_snapshot(previous=None, *, include_gpu=False):
    old_cpu, old_gpu = previous or (None, None)
    try:
        sample = cpu_sample(CPU_STAT.read_text())
        usage = cpu_percent(old_cpu, sample)
    except (OSError, ValueError, IndexError):
        sample, usage = None, None
    try:
        used, total = memory(MEMINFO.read_text())
    except (OSError, ValueError, KeyError, IndexError):
        used, total = 0, 0
    charge, state = battery()
    gpu_state, gpu = gpu_snapshot(old_gpu) if include_gpu else (None, None)
    return ((sample, gpu_state) if sample or gpu_state else None), {
        'cpu': usage, 'gpu': gpu, 'used': used, 'total': total,
        'battery': charge, 'battery_state': state}
