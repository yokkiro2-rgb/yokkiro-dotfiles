"""Turn Hyprland's described bindings into compact searchable rows."""
import re

GROUPS = ['Приложения', 'Окна', 'Рабочие столы', 'Система', 'Звук и яркость', 'Медиа', 'Жесты и раскладка']
KEY_NAMES = {
    'super': 'Win', 'ctrl': 'Ctrl', 'alt': 'Alt', 'shift': 'Shift',
    'return': 'Enter', 'space': 'Space', 'tab': 'Tab',
    'left': '←', 'right': '→', 'up': '↑', 'down': '↓',
    'mouse:272': 'ЛКМ', 'mouse:273': 'ПКМ',
    'xf86audioraisevolume': 'Vol +', 'xf86audiolowervolume': 'Vol −',
    'xf86audiomute': 'Mute', 'xf86audiomicmute': 'Mic mute',
    'xf86monbrightnessup': 'Яркость +', 'xf86monbrightnessdown': 'Яркость −',
    'xf86audioplay': 'Play', 'xf86audiopause': 'Pause',
    'xf86audionext': 'Next', 'xf86audioprev': 'Prev',
}


def key_name(key):
    return KEY_NAMES.get(key.lower(), key.upper() if len(key) == 1 else key)


def ipc_key(item):
    parts = [name for bit, name in [(64, 'SUPER'), (4, 'CTRL'), (8, 'ALT'), (1, 'SHIFT')]
             if int(item.get('modmask', 0)) & bit]
    key = item.get('key') or (f"code:{item['keycode']}" if item.get('keycode') else '')
    return ' + '.join([*parts, key]) if key else ''


def compact_keys(keys):
    prefixes = {}
    for key in keys:
        parts = key.split(' + ')
        prefixes.setdefault(tuple(parts[:-1]), []).append(parts[-1])
    formatted = []
    for prefix, variants in prefixes.items():
        unique = list(dict.fromkeys(variants))
        if set(unique) == set('0123456789'):
            suffix = '1–9 / 0'
        elif {k.lower() for k in unique} == {'left', 'right', 'up', 'down'}:
            suffix = '← ↑ ↓ →'
        else:
            suffix = ' / '.join(key_name(k) for k in unique)
        formatted.append(' + '.join([*(key_name(k) for k in prefix), suffix]))
    return '\n'.join(formatted)


def rows_from_binds(bindings, config_text=''):
    grouped = {}
    for index, item in enumerate(bindings):
        description = str(item.get('description') or '')
        match = re.fullmatch(r'(.*?) \[([^\[\]]+)\]', description)
        if match:
            description, key = match.groups()
        else:
            key = ipc_key(item)
        if not key:
            continue
        group, separator, title = description.partition(': ')
        if not separator:
            group, title = 'Другие', description or 'Действие без подписи'
        submap = item.get('submap') or ''
        if submap:
            title += f' · {submap}'
        identity = (group, title, index if not description else None)
        row = grouped.setdefault(identity, {'group': group, 'title': title, 'keys': []})
        row['keys'].append(key)
    rows = list(grouped.values())
    if re.search(r'kb_options\s*=\s*"[^"]*grp:alt_shift_toggle', config_text):
        rows.append({'group': 'Жесты и раскладка', 'title': 'Сменить язык ввода', 'keys': ['ALT + SHIFT']})
    if re.search(r'hl\.gesture\(\{\s*fingers\s*=\s*3,\s*direction\s*=\s*"horizontal",\s*action\s*=\s*"workspace"', config_text):
        rows.append({'group': 'Жесты и раскладка', 'title': 'Переключить рабочий стол', 'keys': ['3 пальца ← / →']})
    for row in rows:
        row['shortcut'] = compact_keys(row['keys'])
        row['search'] = normalize(' '.join([row['group'], row['title'], row['shortcut'], *row['keys']]))
    return sorted(rows, key=lambda row: (GROUPS.index(row['group']) if row['group'] in GROUPS else len(GROUPS)))


def normalize(text):
    return text.casefold().replace('ё', 'е').replace('super', 'win').replace('вин', 'win')


def matches(row, query):
    words = re.findall(r'\w+', normalize(query))
    bank = row['search']
    compact = re.sub(r'\W', '', bank)
    return all(word in bank or word in compact for word in words)
