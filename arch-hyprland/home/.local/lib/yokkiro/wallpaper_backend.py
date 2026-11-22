"""Choose wallpapers without changing the compositor or starting another daemon."""
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

FOLDER = Path.home() / 'Pictures/wallpapers'
PAPER_CONFIG = Path.home() / '.config/hypr/hyprpaper.conf'
LOCK_CONFIG = Path.home() / '.config/hypr/hyprlock.conf'
FORMATS = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.webp': 'WEBP'}
BLOCK = re.compile(r'(?m)^[ \t]*(?P<kind>wallpaper|background)[ \t]*\{(?P<body>[^{}]*)^[ \t]*\}')
PATH = re.compile(r'(?m)^([ \t]*path[ \t]*=[ \t]*)([^\r\n]*)')


def blocks(text, kind):
    for match in BLOCK.finditer(text):
        if match.group('kind') == kind:
            yield match


def image_path(value):
    # Loading the gallery does not need Pillow; validate only on import/apply.
    from PIL import Image

    path = Path(value).expanduser().resolve(strict=True)
    if not path.is_file() or any(ord(char) < 32 or char in '#\x7f' for char in str(path)):
        raise ValueError('Некорректный путь к изображению.')
    expected = FORMATS.get(path.suffix.lower())
    if not expected:
        raise ValueError('Поддерживаются PNG, JPEG и WebP.')
    with Image.open(path) as image:
        if image.format != expected:
            raise ValueError('Формат изображения не совпадает с расширением файла.')
        image.verify()
    return path


def wallpapers():
    if not FOLDER.is_dir():
        return []
    return sorted((item for item in FOLDER.iterdir()
                   if item.is_file() and item.suffix.lower() in FORMATS),
                  key=lambda item: item.name.casefold())


def current():
    for block in blocks(PAPER_CONFIG.read_text(), 'wallpaper'):
        match = PATH.search(block.group('body'))
        if match:
            return Path(match.group(2).strip().strip('"\'')).expanduser()
    return None


def replace_path(text, kind, value):
    for block in blocks(text, kind):
        body = block.group('body')
        if PATH.search(body):
            updated = PATH.sub(lambda match: match.group(1) + str(value), body, count=1)
            return text[:block.start('body')] + updated + text[block.end('body'):]
    raise ValueError(f'В конфигурации {kind} не найден путь к обоям.')


def atomic_write(path, text):
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def apply(value):
    path = image_path(value)
    old_paper = PAPER_CONFIG.read_text()
    old_lock = LOCK_CONFIG.read_text()
    new_paper = replace_path(old_paper, 'wallpaper', path)
    new_lock = replace_path(old_lock, 'background', path)
    changes = [(PAPER_CONFIG, old_paper, new_paper), (LOCK_CONFIG, old_lock, new_lock)]
    written = []
    try:
        for config, old, new in changes:
            if old != new:
                atomic_write(config, new)
                written.append((config, old))
    except Exception:
        for config, old in reversed(written):
            atomic_write(config, old)
        raise
    # The existing wallpaper layer watches hyprpaper.conf and updates itself.
    return bool(written)


def import_image(value):
    source = image_path(value)
    FOLDER.mkdir(parents=True, exist_ok=True)
    if source.parent == FOLDER.resolve():
        return source
    for index in range(1000):
        name = source.name if index == 0 else f'{source.stem}-{index}{source.suffix}'
        target = FOLDER / name
        try:
            with source.open('rb') as input_file, target.open('xb') as output_file:
                try:
                    shutil.copyfileobj(input_file, output_file)
                except Exception:
                    target.unlink()
                    raise
            return target
        except FileExistsError:
            continue
    raise FileExistsError('В папке обоев слишком много файлов с таким именем.')
