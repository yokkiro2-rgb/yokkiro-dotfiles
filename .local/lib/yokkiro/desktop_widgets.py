"""Paint small cards on the existing wallpaper surface; no extra layer/window."""
from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, tau

import cairo


@lru_cache(maxsize=1)
def text_engine():
    # Keep the PangoCairo font renderer unloaded on occupied desktops.
    import gi
    gi.require_version('Pango', '1.0')
    gi.require_version('PangoCairo', '1.0')
    from gi.repository import Pango, PangoCairo
    return Pango, PangoCairo

MONTHS = ('января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
          'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря')
DAYS = ('Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье')
WIDTH = 420
HERO_HEIGHT = 154
TIME_TOP = 12
DATE_TOP = 111
SYSTEM_TOP = 169
SYSTEM_HEIGHT = 105
# Measured from DarkShadowShell's 1920×1080 desktop screenshot.
STACK_WIDTH, DIGIT_HEIGHT, DIGIT_GAP = 160, 128, 16
STACK_HEIGHT = 2 * DIGIT_HEIGHT + DIGIT_GAP
BADGE_SIZE, BADGE_GAP = 104, 8


def color(hex_value):
    return tuple(int(hex_value[index:index + 2], 16) / 255 for index in (1, 3, 5))


def bounds(width, height, system=True, clock=True):
    scale = min(1.0, width / 900, height / 620)
    width_px = round(WIDTH * scale)
    height_px = round(((SYSTEM_TOP if clock else 0) + SYSTEM_HEIGHT if system
                       else HERO_HEIGHT if clock else 0) * scale)
    x = max(12, min(round(width * 0.055), width - width_px - 12))
    y = max(40, min(round(height * 0.14), height - height_px - 12))
    return x, y, width_px, height_px, scale


def edge_insets(width, height):
    return max(12, round(width * 0.055)), max(12, round(height * 0.07))


def widget_regions(width, height, palette, system=True, clock=True):
    """Monitor-local rectangles, shared by painting and partial GTK redraws."""
    x, y, w, _, scale = bounds(width, height, system, clock)
    regions = {}
    if palette is not None and palette.secondary:
        left = round(width * 54 / 1920)
        if clock:
            regions['clock'] = (left, max(40, round(height * 71 / 1080)), round(STACK_WIDTH * scale),
                                round(STACK_HEIGHT * scale), scale)
        if system:
            h = round(BADGE_SIZE * scale)
            regions['system'] = (left - round(scale), height - round(height * 106 / 1080) - h,
                                 round((3 * BADGE_SIZE + 2 * BADGE_GAP) * scale), h, scale)
    else:
        if clock:
            regions['clock'] = (x, y, w, round(HERO_HEIGHT * scale), scale)
        if system:
            regions['system'] = (x, y + (round(SYSTEM_TOP * scale) if clock else 0),
                                 w, round(SYSTEM_HEIGHT * scale), scale)
    return regions


def rounded(ctx, x, y, width, height, radius):
    ctx.new_sub_path()
    ctx.arc(x + width - radius, y + radius, radius, -1.5708, 0)
    ctx.arc(x + width - radius, y + height - radius, radius, 0, 1.5708)
    ctx.arc(x + radius, y + height - radius, radius, 1.5708, 3.14159)
    ctx.arc(x + radius, y + radius, radius, 3.14159, 4.71239)
    ctx.close_path()


def text_layout(ctx, text, font):
    Pango, PangoCairo = text_engine()
    layout = PangoCairo.create_layout(ctx)
    layout.set_font_description(Pango.FontDescription.from_string(font))
    layout.set_text(text, -1)
    return layout


def draw_text(ctx, layout, x, y, hex_value):
    _, PangoCairo = text_engine()
    ctx.set_source_rgb(*color(hex_value))
    ctx.move_to(x, y)
    PangoCairo.show_layout(ctx, layout)


def label(ctx, text, x, y, font, hex_value, max_width=None, centered=False):
    Pango, _ = text_engine()
    layout = text_layout(ctx, text, font)
    if max_width is not None:
        layout.set_width(max_width * Pango.SCALE)
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_single_paragraph_mode(True)
        if centered:
            layout.set_alignment(Pango.Alignment.CENTER)
    draw_text(ctx, layout, x, y, hex_value)


def fitted_label(ctx, text, x, y, width, height, font, foreground):
    """Fit the whole reading, including 100%, inside a padded face without ellipses."""
    layout = text_layout(ctx, text, font)
    ink, logical = layout.get_pixel_extents()
    # Keep equal digit advances (including 1), but center the visible cap height.
    left = min(0, ink.x)
    span = max(logical.width, ink.x + ink.width) - left
    scale = min(1.0, width / max(span, 1), height / max(ink.height, 1))
    ctx.save()
    ctx.translate(x + (width - scale * span) / 2, y + (height - scale * ink.height) / 2)
    ctx.scale(scale, scale)
    draw_text(ctx, layout, -left, -ink.y, foreground)
    ctx.restore()


def card(ctx, y, height, palette, width=WIDTH, tint=None):
    ctx.set_source_rgba(*color(tint or palette.surface), 0.95 if tint else 0.83)
    rounded(ctx, 0, y, width, height, 19)
    ctx.fill_preserve()
    ctx.set_source_rgba(*color(palette.ink if tint else palette.accent), 0.25)
    ctx.set_line_width(1)
    ctx.stroke()


def formatted_date(now):
    return f'{DAYS[now.weekday()]} · {now.day} {MONTHS[now.month - 1]}'


def columns(snapshot):
    snapshot = snapshot or {}
    charge = snapshot.get('battery')
    battery_text = '—' if charge is None else f'{charge}%'
    cpu = snapshot.get('cpu')
    cpu_text = '—' if cpu is None else f'{cpu}%'
    total = snapshot.get('total', 0)
    used = snapshot.get('used', 0)
    ram_text = '—' if not total else f'{used / 1048576:.1f} / {total / 1048576:.1f} ГБ'
    return [('БАТАРЕЯ', battery_text, None if charge is None else charge / 100),
            ('CPU', cpu_text, None if cpu is None else cpu / 100),
            ('RAM', ram_text, None if not total else used / total)]


def system_bars(ctx, snapshot, palette):
    card(ctx, 0, SYSTEM_HEIGHT, palette)
    for index, (title, value, fraction) in enumerate(columns(snapshot)):
        left = 24 + index * 134
        label(ctx, title, left, 14, 'Noto Sans Bold 10', palette.muted)
        label(ctx, value, left, 39, 'Noto Sans SemiBold 15', palette.ink)
        rounded(ctx, left, 79, 105, 5, 2.5)
        ctx.set_source_rgba(*color(palette.accent), 0.15)
        ctx.fill()
        if fraction is not None:
            rounded(ctx, left, 79, max(5, 105 * min(1, fraction)), 5, 2.5)
            ctx.set_source_rgb(*color(palette.accent))
            ctx.fill()


def system_badges(ctx, snapshot, palette):
    stats = snapshot or {}
    total = stats.get('total', 0)
    ram = round(100 * stats.get('used', 0) / total) if total else None
    radius = BADGE_SIZE / 2 - 1
    for index, (title, value) in enumerate((('CPU', stats.get('cpu')), ('GPU', stats.get('gpu')),
                                             ('RAM', ram))):
        x = index * (BADGE_SIZE + BADGE_GAP)
        cx, cy = x + BADGE_SIZE / 2, BADGE_SIZE / 2
        mid = title == 'GPU'
        ctx.new_path()
        if mid:
            ctx.arc(cx, cy, radius, 0, tau)
        else:
            for i in range(240):
                a = tau * i / 240
                r = radius * (0.92 + 0.08 * cos(9 * a + 1.4))
                (ctx.line_to if i else ctx.move_to)(cx + r * cos(a), cy + r * sin(a))
            ctx.close_path()
        ctx.set_source_rgb(*color(palette.secondary if mid else palette.ink))
        ctx.fill()
        percent = '—' if value is None else f'{max(0, min(value, 100))}%'
        foreground = palette.ink if mid else palette.surface
        fitted_label(ctx, percent, x + 9, 29, BADGE_SIZE - 18, 30,
                     'Noto Sans SemiBold 25px', foreground)
        fitted_label(ctx, title, x + 9, 60, BADGE_SIZE - 18, 16,
                     'Noto Sans 13px', foreground)


def stacked_clock(ctx, now, palette):
    font = 'Big Shoulders 160px @wght=620,opsz=72'
    for row, (digits, foreground) in enumerate(((now.strftime('%H'), palette.surface),
                                               (now.strftime('%M'), palette.secondary))):
        fitted_label(ctx, digits, 0, row * (DIGIT_HEIGHT + DIGIT_GAP),
                     STACK_WIDTH, DIGIT_HEIGHT, font, foreground)


def in_clip(ctx, x, y, w, h):
    left, top, right, bottom = ctx.clip_extents()
    return left < x + w and x < right and top < y + h and y < bottom


def paint(ctx, width, height, now, snapshot, palette, system=True, clock=True):
    for part, (x, y, w, h, scale) in widget_regions(width, height, palette, system, clock).items():
        if not in_clip(ctx, x - 2, y - 2, w + 4, h + 4):
            continue
        ctx.save()
        ctx.translate(x, y)
        ctx.scale(scale, scale)
        if part == 'system':
            if palette.secondary:
                system_badges(ctx, snapshot, palette)
            else:
                system_bars(ctx, snapshot, palette)
        elif palette.secondary:
            stacked_clock(ctx, now, palette)
        else:
            card(ctx, 0, HERO_HEIGHT, palette)
            label(ctx, now.strftime('%H:%M'), 16, TIME_TOP, 'Montserrat Bold 73',
                  palette.ink, WIDTH - 32, centered=True)
            label(ctx, formatted_date(now), 16, DATE_TOP, 'Noto Sans SemiBold 17',
                  palette.muted, WIDTH - 32, centered=True)
        ctx.restore()


MUSIC_WIDTH = 360


@dataclass(frozen=True)
class MusicLayout:
    title_y: int
    artist_y: int | None
    progress_y: int | None
    height: int


def music_layout(song):
    # Only a decoded cover occupies space; an art URL alone carries no pixels.
    covered = song.art is not None
    title_y = 172 if covered else 8
    artist_y = title_y + 35 if song.artist else None
    text_end = artist_y + 25 if artist_y is not None else title_y + 32
    progress_y = text_end + 16 if song.length else None
    height = text_end + 10 if progress_y is None else progress_y + (34 if covered else 16)
    return MusicLayout(title_y, artist_y, progress_y, height)


def music_bounds(width, height, layout, clock=True, system=True, *, palette=None):
    x, y, _w, _h, factor = bounds(width, height, system, clock)
    music_width, music_height = round(MUSIC_WIDTH * factor), round(layout.height * factor)
    if palette is not None and palette.secondary:
        right, bottom = edge_insets(width, height)
        return (width - music_width - right, height - music_height - bottom,
                music_width, music_height, factor)
    if clock or system:
        x += round((WIDTH + 18) * factor)
    return (min(x, width - music_width - 12),
            min(y, height - music_height - 12), music_width, music_height, factor)


def wave_progress(ctx, y, played, length, ink):
    width = MUSIC_WIDTH - 48
    tip = width * played / length
    ctx.save()
    ctx.translate(24, y)
    ctx.set_line_width(3)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if tip + 4 < width:
        ctx.set_source_rgba(*color(ink), 0.25)
        ctx.move_to(tip + 4, 0)
        ctx.line_to(width, 0)
        ctx.stroke()
    if tip > 0:
        ctx.set_source_rgb(*color(ink))
        ctx.move_to(0, 0)
        for x in range(3, int(tip), 3):
            ctx.line_to(x, 2.6 * sin(x * tau / 20))
        ctx.line_to(tip, 2.6 * sin(tip * tau / 20))
        ctx.stroke()
    ctx.restore()


def paint_music(ctx, width, height, song, palette, clock=True, system=True):
    from desktop_music import elapsed
    layout = music_layout(song)
    x, y, w, h, factor = music_bounds(width, height, layout, clock, system, palette=palette)
    if not in_clip(ctx, x - 2, y - 2, w + 4, h + 4):
        return
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(factor, factor)
    card(ctx, 0, layout.height, palette, MUSIC_WIDTH, tint=palette.secondary)
    accent = palette.ink if palette.secondary else palette.accent
    detail = palette.ink if palette.secondary else palette.muted
    if song.art is not None:
        from gi.repository import Gdk
        ctx.save()
        rounded(ctx, 110, 22, 140, 140, 13)
        ctx.clip()
        art_width, art_height = song.art.get_width(), song.art.get_height()
        size = max(140 / art_width, 140 / art_height)
        ctx.translate(110 - (art_width * size - 140) / 2,
                      22 - (art_height * size - 140) / 2)
        ctx.scale(size, size)
        Gdk.cairo_set_source_pixbuf(ctx, song.art, 0, 0)
        ctx.paint()
        ctx.restore()
    label(ctx, song.title, 24, layout.title_y, 'Noto Sans Bold 18', palette.ink,
          MUSIC_WIDTH - 48)
    if layout.artist_y is not None:
        label(ctx, song.artist, 24, layout.artist_y, 'Noto Sans 13', detail,
              MUSIC_WIDTH - 48)
    if layout.progress_y is not None:
        played = elapsed(song)
        bar_y = layout.progress_y
        if palette.secondary:
            wave_progress(ctx, bar_y, played, song.length, accent)
        else:
            rounded(ctx, 24, bar_y - 3, MUSIC_WIDTH - 48, 6, 3)
            ctx.set_source_rgba(*color(accent), 0.16)
            ctx.fill()
            rounded(ctx, 24, bar_y - 3, max(6, (MUSIC_WIDTH - 48) * played / song.length), 6, 3)
            ctx.set_source_rgb(*color(accent))
            ctx.fill()
        if song.art is not None:
            label(ctx, f'{played // 60000000}:{(played // 1000000) % 60:02d}',
                  24, bar_y + 9, 'Noto Sans 10', detail)
            label(ctx, f'{song.length // 60000000}:{(song.length // 1000000) % 60:02d}',
                  284, bar_y + 9, 'Noto Sans 10', detail)
    ctx.restore()
