from __future__ import annotations

import io
import math
import shutil
import subprocess
from functools import lru_cache
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:
    from fontTools.ttLib import TTFont as _TTFont
except Exception:  # fontTools может отсутствовать в окружении
    _TTFont = None

# Явные пути — на случай, если fc-match недоступен (например, в urезанном
# докер-образе без fontconfig). Порядок важен: сначала шрифты с широким
# юникод-покрытием (Noto), потом DejaVu/Liberation.
DEFAULT_FONT_PATHS: Iterable[str] = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
)

# Символы, покрытие которых мы проверяем перед тем как согласиться
# использовать найденный шрифт — иначе кириллица/эмодзи улетают "тофу".
_PROBE_CHARS = "АБВГДЕЁЖЗИЙабвгдеёжзий"

# Шрифты с очень широким юникод-покрытием — на них переключаемся посимвольно,
# когда основной шрифт (Noto/DejaVu, заточенные под кириллицу+латиницу) не
# умеет в конкретный символ: математические стилизованные буквы (𝓐𝓶𝓸...),
# редкие письменности, символы и т.п. FreeSerif/FreeSans (проект GNU FreeFont)
# покрывают огромную часть юникода, Unifont — почти всё остальное (уродливо,
# но не пустым квадратом).
_FALLBACK_FONT_PATHS: Iterable[str] = (
    "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/opentype/unifont/unifont_upper.otf",
    "/usr/share/fonts/opentype/unifont/unifont.otf",
    "/usr/share/fonts/unifont/unifont_upper.otf",
    "/usr/share/fonts/unifont/unifont.otf",
)


@lru_cache(maxsize=None)
def _fc_match_font() -> str | None:
    """Спросить у fontconfig реальный шрифт с поддержкой кириллицы.

    Гораздо надёжнее захардкоженных путей: работает независимо от
    дистрибутива/докер-образа, если только fontconfig вообще установлен.
    """
    if shutil.which("fc-match") is None:
        return None
    try:
        result = subprocess.run(
            ["fc-match", "-f", "%{file}", ":lang=ru:weight=bold"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        path = result.stdout.strip()
        return path or None
    except Exception:
        return None


def _font_supports_probe(font: ImageFont.FreeTypeFont, path: str | None = None) -> bool:
    if path is not None:
        cmap = _font_cmap(path)
        if cmap is not None:
            return all(ord(ch) in cmap for ch in _PROBE_CHARS)
    try:
        mask = font.getmask(_PROBE_CHARS)
        return mask.getbbox() is not None
    except Exception:
        return False


@lru_cache(maxsize=None)
def _resolve_font_path(bold: bool) -> str | None:
    candidates: list[str] = []

    fc_path = _fc_match_font()
    if fc_path:
        candidates.append(fc_path)

    candidates.extend(DEFAULT_FONT_PATHS)

    for path in candidates:
        try:
            probe = ImageFont.truetype(path, size=32)
        except Exception:
            continue
        if _font_supports_probe(probe, path):
            return path

    return None


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = _resolve_font_path(bold)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass

    # Крайний случай: ни одного подходящего шрифта в системе не нашлось.
    # load_default() умеет только ASCII, поэтому кириллица превратится
    # в кракозябры/пустоту — но хотя бы не упадёт с исключением.
    return ImageFont.load_default()


@lru_cache(maxsize=None)
def _load_font_at_path(path: str, size: int) -> ImageFont.FreeTypeFont | None:
    try:
        return ImageFont.truetype(path, size=size)
    except Exception:
        return None


@lru_cache(maxsize=None)
def _font_cmap(path: str) -> frozenset[int] | None:
    """Реальный набор кодпоинтов, которые умеет отрисовать шрифт.

    ВАЖНО: нельзя проверять поддержку символа через
    ``font.getmask(ch).getbbox() is not None`` — у отсутствующего глифа
    (.notdef) тоже есть чернила: большинство шрифтов рисуют его как видимый
    прямоугольник ("тофу"), и такая проверка ложно считает символ
    поддерживаемым. Читаем cmap-таблицу шрифта напрямую через fontTools.
    """
    if _TTFont is None:
        return None
    try:
        tt = _TTFont(path, fontNumber=0, lazy=True)
        cmap = tt.getBestCmap()
        return frozenset(cmap.keys()) if cmap else frozenset()
    except Exception:
        return None


def _glyph_supported(font: ImageFont.FreeTypeFont | None, ch: str, path: str | None = None) -> bool:
    if font is None:
        return False
    if ch.isspace():
        return True

    if path is not None:
        cmap = _font_cmap(path)
        if cmap is not None:
            return ord(ch) in cmap

    # fontTools недоступен или не смог прочитать cmap — используем менее
    # надёжный, но хоть какой-то признак: bbox маски. Тофу-квадрат тоже
    # даёт непустой bbox, так что это лишь запасной вариант.
    try:
        return font.getmask(ch).getbbox() is not None
    except Exception:
        return False


@lru_cache(maxsize=None)
def _fc_match_for_char(ch: str) -> str | None:
    """Спросить fontconfig, какой установленный шрифт умеет в этот конкретный
    символ — общий механизм на случай экзотики, которую не покрывают ни
    основной шрифт, ни жёстко прописанные фолбэки (например, редкие
    письменности или свежедобавленные в юникод блоки)."""
    if shutil.which("fc-match") is None:
        return None
    try:
        codepoint = format(ord(ch), "x")
        result = subprocess.run(
            ["fc-match", "-f", "%{file}", f":charset={codepoint}"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        path = result.stdout.strip()
        return path or None
    except Exception:
        return None


def _pick_font_for_char(ch: str, size: int, bold: bool) -> ImageFont.FreeTypeFont:
    primary_path = _resolve_font_path(bold)
    primary_font = _load_font_at_path(primary_path, size) if primary_path else None
    if _glyph_supported(primary_font, ch, primary_path):
        return primary_font

    for path in _FALLBACK_FONT_PATHS:
        font = _load_font_at_path(path, size)
        if _glyph_supported(font, ch, path):
            return font

    fc_path = _fc_match_for_char(ch)
    if fc_path:
        font = _load_font_at_path(fc_path, size)
        if _glyph_supported(font, ch, fc_path):
            return font

    # Ничего не нашли — рисуем тем, что было выбрано изначально (или тофу,
    # или пусто), лишь бы не падать.
    return primary_font or ImageFont.load_default()


def _draw_user_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int, bold: bool, fill) -> None:
    """Рисует произвольный пользовательский текст (имя/фамилию) слева
    направо, подбирая для каждого символа отдельно первый шрифт, который
    реально умеет его отрисовать. Обычный текст (кириллица/латиница) целиком
    идёт через один и тот же основной шрифт — переключение происходит только
    на символах, которые он не поддерживает."""
    x, y = xy
    for ch in text:
        font = _pick_font_for_char(ch, size, bold)
        draw.text((x, y), ch, font=font, fill=fill, anchor="la")
        x += draw.textlength(ch, font=font)


def _make_placeholder_avatar(size: int = 480) -> Image.Image:
    avatar = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(avatar)

    draw.ellipse((0, 0, size, size), fill=(70, 90, 140, 255))
    draw.ellipse((0, 0, size, size), outline=(200, 176, 108, 255), width=max(2, size // 60))

    draw.ellipse((size * 0.32, size * 0.16, size * 0.68, size * 0.52), fill=(214, 222, 236, 255))
    draw.pieslice(
        (size * 0.14, size * 0.42, size * 0.86, size * 1.05),
        180,
        360,
        fill=(214, 222, 236, 255),
    )

    return avatar


def _prepare_avatar(avatar_bytes: bytes | None, size: int = 480) -> Image.Image:
    if not avatar_bytes:
        return _make_placeholder_avatar(size)

    try:
        avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
    except Exception:
        return _make_placeholder_avatar(size)

    avatar = ImageOps.fit(avatar, (size, size), method=Image.Resampling.LANCZOS)

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.ellipse((0, 0, size, size), fill=255)

    cropped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cropped.paste(avatar, (0, 0), mask)
    return cropped


def _draw_guilloche(canvas: Image.Image, box: tuple[int, int, int, int], color: tuple[int, int, int, int], count: int = 26) -> None:
    """Тонкий орнамент из синусоидальных линий — как защитная сетка на бланках."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for i in range(count):
        t = i / max(count - 1, 1)
        base_y = y0 + t * h
        points = []
        steps = 60
        for s in range(steps + 1):
            px = x0 + (w * s / steps)
            wave = math.sin((s / steps) * math.pi * 3 + t * math.pi) * (h / (count * 1.4))
            points.append((px, base_y + wave))
        draw.line(points, fill=color, width=1)

    canvas.alpha_composite(overlay)


def _draw_seal(canvas: Image.Image, center: tuple[int, int], radius: int, font_small: ImageFont.FreeTypeFont) -> None:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    cx, cy = center

    gold = (198, 168, 96, 255)
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=gold, width=4)
    draw.ellipse((cx - radius + 14, cy - radius + 14, cx + radius - 14, cy + radius - 14), outline=gold, width=2)

    # звезда в центре
    points = []
    spikes = 8
    for i in range(spikes * 2):
        r = (radius - 34) if i % 2 == 0 else (radius - 60)
        angle = math.pi * i / spikes - math.pi / 2
        points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    draw.polygon(points, outline=gold, width=3)

    canvas.alpha_composite(overlay)


def render_passport_png(first_name: str, last_name: str | None = None, avatar_bytes: bytes | None = None) -> bytes:
    width, height = 1920, 1080
    canvas = Image.new("RGBA", (width, height), (14, 15, 20, 255))

    # --- фон: градиент + защитная сетка ---
    gradient = Image.new("L", (1, height), color=0)
    for y in range(height):
        gradient.putpixel((0, y), int(18 + 20 * (y / height)))
    gradient = gradient.resize((width, height))
    bg = ImageOps.colorize(gradient, black=(12, 14, 22), white=(28, 34, 52)).convert("RGBA")
    canvas.alpha_composite(bg)

    _draw_guilloche(canvas, (0, 0, width, height), (86, 110, 168, 26), count=34)

    draw = ImageDraw.Draw(canvas)

    # --- внешняя рамка ---
    margin = 46
    draw.rounded_rectangle(
        (margin, margin, width - margin, height - margin),
        radius=36,
        outline=(198, 168, 96, 255),
        width=4,
    )
    draw.rounded_rectangle(
        (margin + 14, margin + 14, width - margin - 14, height - margin - 14),
        radius=28,
        outline=(90, 100, 128, 255),
        width=1,
    )

    # --- шапка ---
    title_font = _load_font(58, bold=True)
    subtitle_font = _load_font(26)
    draw.text((width // 2, 128), "ИМПЕРСКИЙ ПАСПОРТ", anchor="mm", fill=(244, 238, 220, 255), font=title_font)
    draw.text((width // 2, 176), "УДОСТОВЕРЕНИЕ ЛИЧНОСТИ ГРАЖДАНИНА", anchor="mm", fill=(158, 168, 190, 255), font=subtitle_font)
    draw.line((width // 2 - 260, 202, width // 2 + 260, 202), fill=(198, 168, 96, 255), width=2)

    # --- левая колонка: фото ---
    avatar_size = 500
    avatar_x, avatar_y = 150, 280
    avatar = _prepare_avatar(avatar_bytes, size=avatar_size)

    frame_pad = 14
    draw.ellipse(
        (
            avatar_x - frame_pad,
            avatar_y - frame_pad,
            avatar_x + avatar_size + frame_pad,
            avatar_y + avatar_size + frame_pad,
        ),
        outline=(198, 168, 96, 255),
        width=6,
    )
    canvas.paste(avatar, (avatar_x, avatar_y), avatar)

    _draw_seal(canvas, (avatar_x + avatar_size + 60, avatar_y + avatar_size + 40), 90, subtitle_font)

    # --- правая колонка: данные ---
    text_x = avatar_x + avatar_size + 220
    label_font = _load_font(26, bold=True)
    meta_font = _load_font(30)

    name = (first_name or "Неведомый").strip() or "Неведомый"
    surname = (last_name or "").strip()

    field_y = 300
    draw.text((text_x, field_y), "ИМЯ", fill=(158, 168, 190, 255), font=label_font)
    _draw_user_text(draw, (text_x, field_y + 34), name, 88, True, (248, 250, 255, 255))

    field_y += 34 + 110
    if surname:
        draw.text((text_x, field_y), "ФАМИЛИЯ", fill=(158, 168, 190, 255), font=label_font)
        _draw_user_text(draw, (text_x, field_y + 34), surname, 72, True, (230, 234, 244, 255))
        field_y += 34 + 96

    field_y += 40
    draw.line((text_x, field_y, width - margin - 80, field_y), fill=(90, 100, 128, 255), width=2)
    field_y += 40

    draw.text((text_x, field_y), "СТАТУС РЕГИСТРАЦИИ", fill=(158, 168, 190, 255), font=label_font)
    draw.text((text_x, field_y + 34), "ГРАЖДАНСКИЙ ДЕКРЕТ, БЕССРОЧНО", fill=(210, 216, 230, 255), font=meta_font)

    # --- футер ---
    footer_font = _load_font(22)
    footer = "ОФИЦИАЛЬНОЕ ПОДТВЕРЖДЕНИЕ · ВЫДАНО АВТОМАТИЧЕСКИ"
    draw.text((width // 2, height - 90), footer, anchor="mm", fill=(120, 130, 150, 255), font=footer_font)

    # лёгкое виньетирование по краям
    vignette = Image.new("L", (width, height), 0)
    vdraw = ImageDraw.Draw(vignette)
    vdraw.rectangle((0, 0, width, height), fill=0)
    vdraw.ellipse((-width * 0.3, -height * 0.3, width * 1.3, height * 1.3), fill=255)
    vignette = vignette.filter(ImageFilter.GaussianBlur(180))
    dark = Image.new("RGBA", (width, height), (0, 0, 0, 90))
    canvas = Image.composite(canvas, Image.alpha_composite(canvas, dark), vignette)

    output = io.BytesIO()
    canvas.convert("RGB").save(output, format="PNG")
    return output.getvalue()