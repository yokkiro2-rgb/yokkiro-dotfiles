"""On-demand Waybar layout settings; preserve custom modules and palette CSS."""
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile

CONFIG = Path.home() / '.config/waybar/config.jsonc'
STYLE = Path.home() / '.config/waybar/style.css'
BASELINE = Path.home() / '.config/yokkiro/bar-baseline.json'
START = '/* YOKKIRO BAR START */'
END = '/* YOKKIRO BAR END */'
AREAS = {
    'left': ('hyprland/workspaces', 'hyprland/window'),
    'center': ('clock',),
    'right': ('group/apps', 'custom/system', 'group/controls',
              'group/laptop', 'custom/notification'),
}
LABELS = {
    'hyprland/workspaces': ('Рабочие столы', 'Номера рабочих столов'),
    'hyprland/window': ('Активное окно', 'Заголовок рядом с рабочими столами'),
    'clock': ('Часы и дата', 'Календарь по нажатию'),
    'group/apps': ('Трей', 'Значки фоновых приложений'),
    'custom/system': ('Нагрузка', 'CPU, RAM, диск и аптайм по клику'),
    'group/controls': ('Быстрые настройки', 'Раскладка, сеть, звук и яркость'),
    'group/laptop': ('Ноутбук', 'Температура, профиль, батарея'),
    'custom/notification': ('Уведомления', 'SwayNC и режим «Не беспокоить»'),
}
GEOMETRY = ('height', 'margin-top', 'margin-left', 'margin-right', 'spacing')
COMPACT = {'height': 30, 'margin-top': 4, 'margin-left': 8,
           'margin-right': 8, 'spacing': 5}


def module_match(text, area):
    pattern = re.compile(r'(?m)^([ \t]*"modules-' + area +
                         r'"[ \t]*:[ \t]*)\[(?P<items>[^\]]*)\]')
    found = list(pattern.finditer(text))
    if len(found) != 1:
        raise ValueError(f'В конфигурации ожидается один список modules-{area}.')
    match = found[0]
    body = match.group('items')
    if '//' in body or '/*' in body:
        raise ValueError(f'Комментарии внутри modules-{area} нельзя безопасно сохранить.')
    items = json.loads('[' + body + ']')
    if not isinstance(items, list) or any(not isinstance(item, str) for item in items):
        raise ValueError(f'Неверный формат modules-{area}.')
    return match, items


def modules(text):
    result = {area: module_match(text, area)[1] for area in AREAS}
    for area, known in AREAS.items():
        for other, names in result.items():
            if other != area and any(name in names for name in known):
                raise ValueError('Известные модули перенесены между секциями; '
                                 'редактор не будет менять их расположение.')
    shown = [item for names in result.values() for item in names]
    if len(shown) != len(set(shown)):
        raise ValueError('В панели найдены повторяющиеся модули.')
    return result


def geometry(text):
    result = {}
    for key in GEOMETRY:
        pattern = re.compile(r'(?m)^[ \t]{0,2}"' + key + r'"[ \t]*:[ \t]*(\d+)')
        matches = pattern.findall(text)
        if len(matches) != 1:
            raise ValueError(f'В конфигурации ожидается одно значение {key}.')
        result[key] = int(matches[0])
    return result


def mode(style):
    if (style.count(START) != style.count(END) or style.count(START) > 1
            or (START in style and style.index(END) < style.index(START))):
        raise ValueError('Повреждён блок компактной панели в CSS.')
    return 'compact' if START in style else 'normal'


def current():
    shown = modules(CONFIG.read_text(encoding='utf-8'))
    return {'mode': mode(STYLE.read_text(encoding='utf-8')),
            'modules': {name: name in shown[area]
                        for area, names in AREAS.items() for name in names}}


def validate(value):
    if not isinstance(value, dict) or set(value) != {'mode', 'modules'}:
        raise ValueError('Неверные параметры панели.')
    if value['mode'] not in ('normal', 'compact') or not isinstance(value['modules'], dict):
        raise ValueError('Неверный размер или состав панели.')
    selected = value['modules']
    if set(selected) != set(LABELS) or any(type(enabled) is not bool for enabled in selected.values()):
        raise ValueError('Неверный список модулей.')
    if not any(selected.values()):
        raise ValueError('Оставь хотя бы один элемент на панели.')
    return value


def merged(existing, canonical, wanted):
    # Removing one group never removes its definition or an unrelated user module.
    result = [name for name in existing if name not in canonical or wanted[name]]
    for index, name in enumerate(canonical):
        if not wanted[name] or name in result:
            continue
        after = next((item for item in canonical[index + 1:] if item in result), None)
        before = next((item for item in reversed(canonical[:index]) if item in result), None)
        if after:
            result.insert(result.index(after), name)
        elif before:
            result.insert(result.index(before) + 1, name)
        else:
            result.append(name)
    return result


def replace_modules(text, wanted):
    for area, canonical in AREAS.items():
        match, old = module_match(text, area)
        new = merged(old, canonical, wanted)
        if new == old:
            continue
        prefix = match.group(1)
        indent = prefix[:prefix.index('"')]
        if '\n' in match.group('items') and new:
            items = '[\n' + ',\n'.join(indent + '  ' + json.dumps(item) for item in new)
            items += '\n' + indent + ']'
        else:
            items = json.dumps(new, ensure_ascii=False)
        text = text[:match.start('items') - 1] + items + text[match.end('items') + 1:]
    return text


def replace_geometry(text, settings):
    for key, value in settings.items():
        pattern = re.compile(r'(?m)^([ \t]{0,2}"' + key + r'"[ \t]*:[ \t]*)\d+')
        text, count = pattern.subn(lambda match: match.group(1) + str(value), text)
        if count != 1:
            raise ValueError(f'Не найдено значение {key}.')
    return text


def compact_css():
    return """
.modules-left, .modules-center, #apps, #custom-system, #controls, #laptop,
#custom-notification { border-radius: 7px; }
.modules-center, #controls, #laptop { padding: 0 2px; }
#clock { padding: 0 9px; font-size: 14px; }
#workspaces button { padding: 0 4px; margin: 3px 2px; min-width: 19px; }
#window { padding: 0 9px; }
#network, #backlight, #pulseaudio, #custom-laptop-profile, #battery,
#temperature { padding-left: 5px; padding-right: 5px; }
#language, #custom-notification, #custom-tray-toggle, #custom-system {
  padding-left: 7px; padding-right: 7px;
}
#custom-tray-toggle { font-size: 18px; }
"""


def replace_style(text, selected):
    if mode(text) == 'compact':
        begin = text.index(START)
        end = text.index(END) + len(END)
        if begin and text[begin - 1] == '\n':
            begin -= 1
        if text[end:end + 1] == '\n':
            end += 1
        text = text[:begin] + text[end:]
    if selected == 'normal':
        return text
    return text + '\n' + START + '\n' + compact_css().strip() + '\n' + END + '\n'


def baseline():
    try:
        data = json.loads(BASELINE.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError('Не найдены исходные размеры панели для восстановления.') from error
    if set(data) != set(GEOMETRY) or any(type(value) is not int or not 0 <= value <= 100
                                         for value in data.values()):
        raise ValueError('Исходные размеры панели повреждены.')
    return data


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    permissions = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temporary, permissions)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def reload_waybar():
    result = subprocess.run(['pgrep', '-u', str(os.getuid()), '-x', 'waybar'],
                            capture_output=True, text=True, timeout=3)
    if result.returncode == 1:
        return
    if result.returncode:
        raise RuntimeError('Не удалось найти Waybar для обновления.')
    for pid in result.stdout.split():
        try:
            os.kill(int(pid), signal.SIGUSR2)
        except ProcessLookupError:
            pass


def apply(value):
    value = validate(value)
    old_config = CONFIG.read_text(encoding='utf-8')
    old_style = STYLE.read_text(encoding='utf-8')
    shown = modules(old_config)
    previous = mode(old_style)
    old_baseline = BASELINE.read_text(encoding='utf-8') if BASELINE.exists() else None
    new_config = replace_modules(old_config, value['modules'])
    new_style = replace_style(old_style, value['mode'])
    new_baseline = None
    if value['mode'] != previous:
        new_baseline = geometry(old_config) if value['mode'] == 'compact' else baseline()
        new_config = replace_geometry(new_config, COMPACT if value['mode'] == 'compact'
                                      else new_baseline)
    if new_config == old_config and new_style == old_style:
        return False
    written = []
    try:
        if new_config != old_config:
            atomic_write(CONFIG, new_config)
            written.append((CONFIG, old_config))
        if new_style != old_style:
            atomic_write(STYLE, new_style)
            written.append((STYLE, old_style))
        if value['mode'] == 'compact' and previous == 'normal':
            atomic_write(BASELINE, json.dumps(new_baseline, indent=2) + '\n')
        reload_waybar()
    except Exception:
        for path, old in reversed(written):
            atomic_write(path, old)
        if old_baseline is None:
            BASELINE.unlink(missing_ok=True)
        else:
            atomic_write(BASELINE, old_baseline)
        if written:
            try:
                reload_waybar()
            except Exception:
                pass
        raise
    return True
