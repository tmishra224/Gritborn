"""Drawing primitives, controls and charts for the pygame interface.

Everything is laid out in logical pixels. The canvas multiplies by the scale of the screen, so shapes and
text are drawn at full resolution instead of being stretched by the operating system.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

import pygame

# The interface itself is black, grey and silver. Colour is kept for what matters: green for nature, growth and
# the goal, orange for energy and action, magenta for trouble (red is too close to the orange).
BACKGROUND, PANEL, RAISED = (8, 9, 11), (17, 18, 21), (30, 32, 37)
GRID, LINE = (36, 38, 43), (62, 66, 74)
INK, MUTED = (246, 247, 248), (156, 162, 171)
SILVER, STEEL = (208, 213, 219), (108, 115, 126)
ACCENT, ON_ACCENT = (255, 112, 46), (18, 8, 3)       # energy, and the one thing to press next
GOOD = (46, 212, 130)                                # what grows, the goal, and reaching it
CRITICAL = (238, 92, 214)
SENSE = (104, 186, 255)
CORNER = 4                                           # radius of every panel, card and button
CATCH = 4                                            # how near a slider must come to catch at the value in effect

Rect = pygame.Rect


def mix(a, b, t: float) -> tuple[int, int, int]:
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def _font(size: int, strong: bool) -> pygame.font.Font:
    # Titles and numbers in Bahnschrift, drawn after the lettering on machines and road signs.
    # Asking for "segoeui" by name may return its Light variant, which is too thin to read when small.
    path = Path(os.environ.get("WINDIR", "")) / "Fonts" / ("bahnschrift.ttf" if strong else "segoeui.ttf")
    if path.exists():
        return pygame.font.Font(str(path), size)
    return pygame.font.SysFont("dejavusans,arial", size, bold=strong)


class Fonts:
    def __init__(self, scale: float = 1.0) -> None:
        def make(size: int, strong: bool = False) -> pygame.font.Font:
            return _font(round(size * scale), strong)
        self.small, self.note, self.body, self.bold = make(13), make(14), make(16), make(15, True)
        self.press = make(14, True)                          # on every button
        self.strong, self.title = make(17, True), make(22, True)
        self.number, self.hero = make(20, True), make(34, True)
        # Bahnschrift has less air above its letters. Lower it, so that every font shares one baseline.
        self.drop, self.tall = {}, {}
        for name, size in (("press", 14), ("bold", 15), ("strong", 17), ("title", 22), ("number", 20), ("hero", 34)):
            plain = make(size)
            self.drop[name] = max(0, plain.get_ascent() - getattr(self, name).get_ascent())
            self.tall[name] = max(plain.get_height(), getattr(self, name).get_height())


class Canvas:
    """A surface addressed in logical pixels."""

    def __init__(self, surface: pygame.Surface, scale: float = 1.0, fonts: Fonts | None = None) -> None:
        self.surface, self.scale, self.fonts = surface, scale, fonts or Fonts(scale)
        self._images: dict[tuple, pygame.Surface] = {}
        self.seconds, self.clock = 0.0, 0.0         # since the last frame, and in total
        self.pointing = False                       # whether the mouse is on something that can be pressed
        self._levels: dict[Any, float] = {}
        self._said: dict[Any, str] = {}

    # -- motion -----------------------------------------------------------------------

    def tick(self, seconds: float) -> None:
        """Start a new frame."""
        self.seconds, self.pointing = seconds, False
        self.clock += seconds

    def glide(self, key, target: float, rate: float = 14) -> float:
        """A number that eases towards `target` from frame to frame. It starts there."""
        now, target = self._levels.get(key, float(target)), float(target)
        now += (target - now) * (1 - math.exp(-rate * self.seconds))
        self._levels[key] = target if abs(target - now) < 0.004 else now
        return self._levels[key]

    def jump(self, key, value: float) -> None:
        self._levels[key] = value

    def over(self, r: Rect, mouse) -> bool:
        """Whether the mouse is on `r`, which can be pressed. The cursor becomes a hand there."""
        clip = self.surface.get_clip()
        hot = r.collidepoint(mouse) and bool(clip.collidepoint(self._p(mouse)))
        self.pointing |= hot
        return hot

    # -- geometry ---------------------------------------------------------------------

    def _p(self, p) -> tuple[float, float]:
        return p[0] * self.scale, p[1] * self.scale

    def _r(self, r) -> Rect:
        k, (x, y, w, h) = self.scale, r
        left, top = round(x * k), round(y * k)
        return Rect(left, top, max(1, round((x + w) * k) - left), max(1, round((y + h) * k) - top))

    @property
    def size(self) -> tuple[int, int]:
        w, h = self.surface.get_size()
        return int(w / self.scale), int(h / self.scale)

    def clip(self, r: Rect | None) -> None:
        self.surface.set_clip(self._r(r) if r else None)

    # -- shapes -----------------------------------------------------------------------

    def fill(self, color, r, radius: int = 0, corners: str = "all") -> None:
        """A filled rectangle with smooth corners. `corners` may be "all", "top", "left" or "right"."""
        self._fill(color, self._r(r), round(radius * self.scale), corners)

    def _fill(self, color, r: Rect, k: int, corners: str = "all") -> None:
        """As `fill`, but in the pixels of the screen."""
        k = min(k, r.width // 2, r.height // 2)
        if k <= 0:
            pygame.draw.rect(self.surface, color, r)
            return
        round_tl, round_bl = corners != "right", corners in ("all", "left")
        round_tr, round_br = corners != "left", corners in ("all", "right")
        pygame.draw.rect(self.surface, color, r, border_top_left_radius=k * round_tl,
                         border_top_right_radius=k * round_tr, border_bottom_left_radius=k * round_bl,
                         border_bottom_right_radius=k * round_br)
        for on, x, y in ((round_tl, r.x + k, r.y + k), (round_tr, r.right - k - 1, r.y + k),
                         (round_bl, r.x + k, r.bottom - k - 1),
                         (round_br, r.right - k - 1, r.bottom - k - 1)):
            if on:
                pygame.draw.aacircle(self.surface, color, (x, y), k)

    def panel(self, r: Rect, color=PANEL, border=GRID, radius: int = CORNER, corners: str = "all") -> None:
        r, k, edge = self._r(r), round(radius * self.scale), max(1, round(self.scale))
        if border:                              # equally thin on every side, whatever the scale
            self._fill(border, r, k, corners)
            r, k = r.inflate(-2 * edge, -2 * edge), k - edge
        self._fill(color, r, k, corners)

    def shine(self, r, corners: str = "all") -> None:
        """A little light from above, as on metal."""
        r, k = self._r(r), round(CORNER * self.scale)

        def make() -> pygame.Surface:
            image = pygame.Surface(r.size, pygame.SRCALPHA)
            for y in range(r.height):
                image.fill((255, 255, 255, 34 if y == 1 else round(11 * (1 - y / r.height))), (0, y, r.width, 1))
            mask = pygame.Surface(r.size, pygame.SRCALPHA)
            left, right = k * (corners != "right"), k * (corners != "left")
            pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), 0, -1, left, right, left, right)
            image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            return image
        self.surface.blit(self._cached(("shine", r.size, corners), make), r)

    def _cached(self, key: tuple, make: Callable[[], pygame.Surface]) -> pygame.Surface:
        if key not in self._images:
            if len(self._images) > 200:              # sizes change while a window is being resized
                self._images.clear()
            self._images[key] = make()
        return self._images[key]

    def gradient(self, r: Rect, top, bottom) -> None:
        """A vertical gradient."""
        r = self._r(r)

        def make() -> pygame.Surface:
            column = pygame.Surface((1, r.height))
            for y in range(r.height):
                column.set_at((0, y), mix(top, bottom, y / r.height))
            return pygame.transform.scale(column, r.size)
        self.surface.blit(self._cached((r.size, top, bottom), make), r)

    def round_off(self, r: Rect, radius: int = CORNER, behind=BACKGROUND, corners: str = "all") -> None:
        """Paint the corners of `r` over, so that whatever was drawn in it looks rounded."""
        r, k = self._r(r), round(radius * self.scale)

        def make() -> pygame.Surface:
            image = pygame.Surface((2 * k, 2 * k), pygame.SRCALPHA)
            image.fill((*behind, 255))
            hole = pygame.Surface((2 * k, 2 * k), pygame.SRCALPHA)
            pygame.draw.aacircle(hole, (0, 0, 0, 255), (k - 0.5, k - 0.5), k)
            image.blit(hole, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            return image
        image = self._cached((k, behind), make)
        for i, (x, y) in enumerate(((r.x, r.y), (r.right - k, r.y), (r.x, r.bottom - k),
                                    (r.right - k, r.bottom - k))):
            if i < 2 or corners == "all":
                self.surface.blit(image, (x, y), (i % 2 * k, i // 2 * k, k, k))

    def line(self, color, a, b, width: float = 1) -> None:
        a, b, w = self._p(a), self._p(b), max(1, round(width * self.scale))
        if round(a[0]) == round(b[0]) or round(a[1]) == round(b[1]):
            pygame.draw.line(self.surface, color, a, b, w)
        else:
            pygame.draw.aaline(self.surface, color, a, b, w)

    def lines(self, color, points, width: float = 2) -> None:
        if round(width * self.scale) <= 1 and len(points) > 1:
            pygame.draw.aalines(self.surface, color, False, [self._p(p) for p in points])
            return
        for a, b in zip(points, points[1:]):
            self.line(color, a, b, width)

    def circle(self, color, center, radius: float, width: float = 0) -> None:
        pygame.draw.aacircle(self.surface, color, self._p(center), radius * self.scale,
                             max(1, round(width * self.scale)) if width else 0)

    def polygon(self, color, points) -> None:
        points = [self._p(p) for p in points]
        pygame.draw.polygon(self.surface, color, points)
        pygame.draw.aalines(self.surface, color, True, points)

    def arc(self, color, r, start: float, stop: float, width: float = 2) -> None:
        pygame.draw.arc(self.surface, color, self._r(r), start, stop, max(1, round(width * self.scale)))

    def icon(self, name: str, center, size: float, color=INK) -> None:
        """Simple signs, drawn rather than taken from a font that may be missing."""
        (x, y), s = center, size / 2
        if name == "play":
            self.polygon(color, [(x - s * .7, y - s), (x + s, y), (x - s * .7, y + s)])
        elif name == "pause":
            for side in (-1, 1):
                self.fill(color, Rect(x + side * s * .6 - s * .3, y - s, max(2, s * .6), 2 * s))
        elif name in ("back", "next"):
            d = s * .55 if name == "back" else -s * .55
            self.lines(color, [(x + d, y - s), (x - d, y), (x + d, y + s)], 2)
        elif name == "plus":
            self.line(color, (x - s, y), (x + s, y), 2)
            self.line(color, (x, y - s), (x, y + s), 2)
        elif name == "check":
            self.lines(color, [(x - s, y), (x - s * .25, y + s * .7), (x + s, y - s * .7)], 2)

    def battery(self, r: Rect, left: float) -> None:
        """A battery with as much in it as is `left`, from 0 to 1."""
        self.panel(r, BACKGROUND, MUTED, 2)
        self.fill(MUTED, (r.right, r.y + 3, 2, r.height - 6))
        if left > 0:
            self.fill(ACCENT, (r.x + 2, r.y + 2, max(1, (r.width - 4) * left), r.height - 4))

    # -- text -------------------------------------------------------------------------

    def width(self, s: str, font: str = "small") -> float:
        return getattr(self.fonts, font).size(s)[0] / self.scale

    def height(self, font: str = "small") -> float:
        return self.fonts.tall.get(font, getattr(self.fonts, font).get_height()) / self.scale

    def text(self, s: str, pos: tuple[float, float], font: str = "small",
             color=INK, align: str = "left", width: float | None = None) -> Rect:
        if width is not None and self.width(s, font) > width:
            while s and self.width(s + "…", font) > width:
                s = s[:-1]
            s += "…"
        image = getattr(self.fonts, font).render(s, True, color)
        r = image.get_rect(topleft=self._p(pos))
        r.y += self.fonts.drop.get(font, 0)
        if align == "right":
            r.right = int(pos[0] * self.scale)
        elif align == "center":
            r.centerx = int(pos[0] * self.scale)
        self.surface.blit(image, r)
        k = self.scale
        return Rect(int(r.x / k), int(r.y / k), int(r.width / k), int(r.height / k))

    def name(self, title: str, pos: tuple[float, float], font: str, width: float) -> Rect:
        """The title of an evolution. If it is too long, the end with the seed stays, as that tells two apart."""
        start, comma, seed = title.rpartition(", seed ")
        if comma and self.width(title, font) > width:
            while start and self.width(f"{start}…{comma}{seed}", font) > width:
                start = start[:-1]
            title = f"{start.rstrip()}…{comma}{seed}"
        return self.text(title, pos, font, width=width)

    def fresh(self, key, s: str, pos: tuple[float, float], font: str = "small", color=INK, align: str = "left",
              width: float | None = None) -> Rect:
        """Text that lights up whenever it changes, so that the eye notices."""
        if self._said.get(key, s) != s:
            self.jump(key, 0.0)
        self._said[key] = s
        t = self.glide(key, 1.0, 9)
        return self.text(s, (pos[0], pos[1] + 3 * (1 - t)), font, mix(mix(PANEL, color, 0.4), color, t), align, width)

    def label(self, r: Rect, s: str, font: str = "small", color=INK, align: str = "center",
              pad: int = 0) -> Rect:
        """One line of text, centred vertically in `r`."""
        x = {"left": r.x + pad, "right": r.right - pad, "center": r.centerx}[align]
        return self.text(s, (x, r.centery - self.height(font) / 2), font, color, align, r.width - 2 * pad)

    def paragraph(self, s: str, pos: tuple[float, float], width: float, font: str = "body",
                  color=MUTED, leading: int = 22) -> float:
        """Wrapped text. Returns the y below it."""
        x, y = pos
        for line in self.wrap(s, width, font):
            self.text(line, (x, y), font, color)
            y += leading
        return y

    def wrap(self, s: str, width: float, font: str = "body") -> list[str]:
        lines, line = [], ""
        for word in s.split():
            longer = f"{line} {word}".strip()
            if line and self.width(longer, font) > width:
                lines.append(line)
                line = word
            else:
                line = longer
        return lines + [line] if line else lines


def scrollbar(c: Canvas, area: Rect, hidden: int, offset: int) -> None:
    """A thin bar on the right edge, drawn only when `hidden` pixels do not fit."""
    if hidden <= 0:
        return
    size = max(24, area.height * area.height // (area.height + hidden))
    y = area.y + (area.height - size) * offset // hidden
    c.fill(LINE, Rect(area.right - 6, y, 4, size), 2)


def short_number(n: int) -> str:
    return f"{n:,}" if n < 100_000 else f"{n / 1000:.0f}k" if n < 1_000_000 else f"{n / 1e6:.1f}M"


class Button:
    """`kind` is "plain", "primary" (the one thing to press next), "quiet" (only its words), "segment"
    (one part of a `tray`) or "row" (a setting: its name on the left and its value on the right).
    `corners` says which ones are round, so that two buttons can be joined into one."""

    def __init__(self, label: Callable[[], str] | str, action: Callable[[], None],
                 kind: str = "plain", active: Callable[[], bool] = lambda: False,
                 icon: Callable[[], str] | str = "", font: str = "press",
                 enabled: Callable[[], bool] = lambda: True, corners: str = "all") -> None:
        self.label, self.action, self.kind, self.active = label, action, kind, active
        self.icon, self.font, self.enabled, self.corners = icon, font, enabled, corners
        self.rect, self.pressed = Rect(0, 0, 0, 0), False

    @property
    def text(self) -> str:
        return self.label() if callable(self.label) else self.label

    def wanted(self, c: Canvas) -> int:
        """The width that shows everything."""
        return int(c.width(self.text, self.font)) + 28 + (22 if self.icon and self.text else 0)

    def draw(self, c: Canvas, mouse: tuple[int, int]) -> None:
        r = self.rect
        on = c.glide((id(self), "on"), self.active())
        dim = 1 - c.glide((id(self), "able"), self.enabled())
        hot = c.glide((id(self), "hot"), self.enabled() and c.over(r, mouse))
        if self.pressed:                    # sinks at once, then comes back up
            c.jump((id(self), "down"), 1.0)
            self.pressed = False
        down = c.glide((id(self), "down"), 0.0, 9)
        box = (r.x + down, r.y + down, r.width - 2 * down, r.height - 2 * down)
        if self.kind == "primary":
            fill = mix(mix(ACCENT, INK, 0.1 * hot + 0.12 * down), PANEL, 0.75 * dim)
            c.panel(box, fill, fill, corners=self.corners)
            c.shine(box, self.corners)
            ink = mix(ON_ACCENT, mix(PANEL, ACCENT, 0.7), dim)
        else:
            ink = mix(mix(mix(MUTED, INK, 0.55 if self.kind == "plain" else 0.1), INK, max(hot, down)),
                      BACKGROUND, on)
            if self.kind == "plain":
                fill = mix(mix(RAISED, LINE, 0.55 * hot + 0.45 * down), SILVER, on)
                c.panel(box, fill, mix(mix(LINE, STEEL, hot), SILVER, on), corners=self.corners)
                c.shine(box, self.corners)
            ink = mix(ink, STEEL, dim)
        self._draw_content(c, r, ink, hot)

    def _draw_content(self, c: Canvas, r: Rect, ink, hot: float) -> None:
        if self.kind == "row":
            name, value = self.text.split(": ", 1)
            c.fill(mix(PANEL, RAISED, hot), Rect(r.x - 6, r.y, r.width + 12, r.height), CORNER)
            c.label(r, name, "small", mix(MUTED, INK, hot), "left")
            c.icon("next", (r.right - 4 + hot, r.centery), 8, mix(STEEL, ACCENT, hot))
            c.label(Rect(r.x, r.y, r.width - 16, r.height), value, "press", INK, "right")
            return
        icon = self.icon() if callable(self.icon) else self.icon
        if not icon:
            c.label(r, self.text, self.font, ink, pad=4)
            return
        lean = {"back": -2.0, "next": 2.0, "play": 1.0}.get(icon, 0.0) * hot      # towards where it leads
        size = 12 + (2 * hot if icon == "plus" else 0)
        if not self.text:
            c.icon(icon, (r.centerx + lean, r.centery), size, ink)
            return
        width = c.width(self.text, self.font) + 20
        x = r.centerx - width / 2
        if icon == "next":                  # an arrow onwards follows the words
            c.text(self.text, (x, r.centery - c.height(self.font) / 2), self.font, ink)
            c.icon(icon, (x + width - 5 + lean, r.centery), 10, ink)
            return
        c.icon(icon, (x + 6 + lean, r.centery), size, ink)
        c.text(self.text, (x + 20, r.centery - c.height(self.font) / 2), self.font, ink)

    def handle(self, event: pygame.event.Event) -> bool:
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                and self.rect.collidepoint(event.pos)):
            if self.enabled():
                self.pressed = True
                self.action()
            return True
        return False


class NumberField:
    """A whole number to type. Whatever is typed counts at once, and an empty field goes back to what it held."""

    def __init__(self, get: Callable[[], int], changed: Callable[[int], None], digits: int = 6) -> None:
        self.get, self.changed, self.digits = get, changed, digits
        self.rect, self.active, self.typed = Rect(0, 0, 0, 0), False, ""

    def wanted(self, c: Canvas) -> int:
        return int(c.width("0" * self.digits, "press")) + 24

    def draw(self, c: Canvas, mouse: tuple[int, int]) -> None:
        r = self.rect
        on, hot = c.glide((id(self), "on"), self.active), c.glide((id(self), "hot"), c.over(r, mouse))
        c.panel(r, BACKGROUND, mix(mix(LINE, STEEL, hot), ACCENT, on))
        text = self.typed if self.active else str(self.get())
        end = c.label(r, text, "press", INK, "left", 10).right if text else r.x + 10
        if self.active and c.clock % 1 < 0.6:
            c.line(ACCENT, (end + 2, r.y + 7), (end + 2, r.bottom - 7), 2)

    def handle(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            inside = self.rect.collidepoint(event.pos)
            if inside and not self.active:
                self.typed = ""                     # the first digit replaces the old number
            self.active = inside
            return inside
        if not self.active or event.type != pygame.KEYDOWN:
            return False
        digit = getattr(event, "unicode", "")
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_TAB):
            self.active = False
        elif event.key == pygame.K_BACKSPACE:
            self.typed = self.typed[:-1]
        elif digit.isascii() and digit.isdigit() and len(self.typed) < self.digits:
            self.typed = (self.typed + digit).lstrip("0")
        if self.typed and int(self.typed) != self.get():
            self.changed(int(self.typed))
        return True


def tray(c: Canvas, r: Rect, buttons: Sequence[Button], mouse: tuple[int, int]) -> None:
    """Buttons that belong together, side by side in one frame. What is on is lit, and where only one can be
    on, the light slides from the old choice to the new one."""
    c.panel(r, BACKGROUND, LINE)
    words = [int(c.width(b.text, b.font)) or 13 for b in buttons]         # the same air around every word
    widths, x = [w + (r.width - sum(words)) // len(buttons) for w in words], r.x
    for i, (b, w) in enumerate(zip(buttons, widths)):
        b.kind = "segment"
        b.rect = Rect(x, r.y, r.right - x if i == len(buttons) - 1 else w, r.height)
        x += w
    lit = [b for b in buttons if b.active()]
    if len(lit) == 1:
        at = lit[0].rect
        x = c.glide((id(buttons[0]), "x"), at.x - r.x, 18)
        w = c.glide((id(buttons[0]), "w"), at.width, 18)
        spots = [(r.x + x, w)]
    else:
        spots = [(b.rect.x, b.rect.width) for b in lit]
    for x, w in spots:
        c.fill(SILVER, (x + 3, r.y + 3, w - 6, r.height - 6), CORNER - 1)
    for b in buttons:
        b.draw(c, mouse)


class Slider:
    """`home` gives the value in effect. It is marked on the track once the slider has left it, and the slider
    catches there, because the steps may not lead back to it exactly. `zero` is the word shown for 0."""

    def __init__(self, label: str, lo: float, hi: float, value: float, step: float, changed: Callable[[Any], None],
                 unit: str = "", home: Callable[[], float] | None = None, zero: str = "") -> None:
        self.label, self.lo, self.hi, self.step = label, lo, hi, step
        self.value, self.changed, self.unit, self.home, self.zero = value, changed, unit, home, zero
        self.rect, self.dragging = Rect(0, 0, 0, 0), False
        self.grip = 0.0                 # from the mouse to the middle of the knob
        self.leaving = False            # started at home, so small steps away from it are meant

    def _x(self, value: float) -> float:
        return self.rect.left + self.rect.width * min(1, max(0, (value - self.lo) / (self.hi - self.lo)))

    def draw(self, c: Canvas, mouse: tuple[int, int]) -> None:
        r = self.rect
        digits = 0 if self.step >= 1 else 2
        c.text(self.label, r.topleft, color=MUTED)
        words = self.zero if self.zero and not self.value else f"{self.value:.{digits}f}{self.unit}"
        c.text(words, (r.right, r.top), align="right")
        y, x = r.bottom - 6, self._x(self.value)
        c.line(LINE, (r.left, y), (r.right, y), 3)
        c.line(SILVER, (r.left, y), (x, y), 3)
        if self.home and self.home() != self.value:
            at = self._x(self.home())
            c.line(ACCENT, (at, y - 5), (at, y + 5), 2)
        c.circle(INK, (x, y), 5 + 1.5 * c.glide((id(self), "hot"), self.dragging or c.over(r, mouse)))

    def _at(self, x: float) -> float:
        """The value under the mouse."""
        raw = self.lo + min(1, max(0, (x - self.rect.left) / self.rect.width)) * (self.hi - self.lo)
        value = self.lo + round((raw - self.lo) / self.step) * self.step
        value = int(round(value)) if self.step >= 1 else round(value, 4)
        if self.home:
            home = self.home()
            near = abs(x - self._x(home)) <= CATCH
            self.leaving &= near
            if near and not self.leaving or abs(value - home) <= self.step / 2:
                return home
        return value

    def handle(self, event: pygame.event.Event) -> bool:
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                and self.rect.inflate(10, 2).collidepoint(event.pos)):
            self.dragging = True
            self.leaving = bool(self.home) and self.value == self.home()
            knob = self._x(self.value) - event.pos[0]
            self.grip = knob if abs(knob) <= 7 else 0.0     # taking hold of the knob must not move it
        elif event.type == pygame.MOUSEBUTTONUP and self.dragging:
            self.dragging = False
            return True
        if self.dragging and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
            if event.type == pygame.MOUSEBUTTONDOWN and self.grip:
                return True
            value = self._at(event.pos[0] + self.grip)
            if value != self.value:
                self.value = value
                self.changed(value)
            return True
        return False


@dataclass
class Series:
    name: str
    values: Sequence[float]
    color: tuple[int, int, int]


def line_chart(c: Canvas, r: Rect, title: str, series: list[Series],
               mouse: tuple[int, int], bounds: tuple[float, float] | None = None) -> None:
    """Lines against generation, with a crosshair readout. Legend only for several series."""
    c.panel(r)
    c.text(title, (r.x + 10, r.y + 6), "bold")
    plot = Rect(r.x + 40, r.y + 56, r.width - 52, r.height - 76)
    n = len(series[0].values)
    hover = None
    if n and plot.inflate(8, 8).collidepoint(mouse):
        hover = min(n - 1, max(0, round((mouse[0] - plot.x) / max(1, plot.width) * max(1, n - 1))))
    if len(series) > 1 or hover is not None:
        x = r.x + 10
        labels = [s.name if hover is None else f"{s.name} {s.values[hover]:.2f}" for s in series]
        if sum(24 + c.width(t) for t in labels) > r.width - 10:
            labels = [t.split()[-1] for t in labels]        # colours identify the values
        for s, label in zip(series, labels):
            c.line(s.color, (x, r.y + 36), (x + 10, r.y + 36), 3)
            x = c.text(label, (x + 14, r.y + 27), color=MUTED).right + 10
    if not n:
        c.text("No generations yet", (plot.centerx, plot.centery - 8), color=MUTED, align="center")
        return
    lo, hi = bounds or (min(0.0, *(min(s.values) for s in series)),
                        max(max(s.values) for s in series))
    if hi - lo < 1e-9:
        hi = lo + 1
    for k in range(3):
        v = lo + (hi - lo) * k / 2
        y = plot.bottom - plot.height * k / 2
        c.line(GRID, (plot.x, y), (plot.right, y))
        digits = 1 if hi - lo >= 1 else 2
        v = round(v, digits) + 0.0       # avoids "-0.0"
        c.text(f"{v:.{digits}f}", (plot.x - 6, y - 9), color=MUTED, align="right")

    def point(i: int, v: float) -> tuple[float, float]:
        t = min(1, max(0, (v - lo) / (hi - lo)))
        return plot.x + plot.width * i / max(1, n - 1), plot.bottom - t * plot.height
    for s in series:
        points = [point(i, v) for i, v in enumerate(s.values)]
        if n > 1:
            c.lines(s.color, points, 2)
        else:
            c.circle(s.color, points[0], 4)
    c.text("0", (plot.x, plot.bottom + 2), color=MUTED)
    c.text(f"gen {n - 1 if hover is None else hover}", (plot.right, plot.bottom + 2),
           color=MUTED, align="right")
    if hover is not None:
        x = point(hover, lo)[0]
        c.line(MUTED, (x, plot.y), (x, plot.bottom))
        for s in series:
            c.circle(PANEL, point(hover, s.values[hover]), 6)
            c.circle(s.color, point(hover, s.values[hover]), 4)


def bar_list(c: Canvas, r: Rect, title: str, rows: list[tuple[str, float]], label_width: int) -> None:
    """Horizontal bars of one measure, each labelled with its value."""
    c.panel(r)
    c.text(title, (r.x + 10, r.y + 6), "bold")
    if not rows:
        c.text("No data yet", (r.centerx, r.centery - 8), color=MUTED, align="center")
        return
    top, height = r.y + 30, min(20, (r.height - 36) / len(rows))
    peak = max(v for _, v in rows) or 1
    x0, room = r.x + 10 + label_width, r.width - label_width - 54
    for i, (name, value) in enumerate(rows):
        y = top + i * height
        c.text(name, (r.x + 10, y + height / 2 - 9), color=MUTED)
        bar = Rect(x0, int(y + 2), max(2, int(room * value / peak)), max(3, int(height - 4)))
        c.fill(STEEL, bar)
        c.text(f"{value:g}", (bar.right + 6, y + height / 2 - 9))
