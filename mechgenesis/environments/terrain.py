"""Ground made of solid sections. Sections are deep blocks, so bodies cannot tunnel through."""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from functools import lru_cache

from ..core.randomness import stream


@dataclass(frozen=True)
class Section:
    x0: float
    y0: float
    x1: float
    y1: float


class Terrain:
    """`abyss` is the height below which a machine has fallen and is lost, if there is one. `roof` lists the
    undersides of the rock overhead."""

    def __init__(self, sections: list[Section], abyss: float = -math.inf, roof: list[Section] = ()) -> None:
        self.sections, self.abyss, self.roof = sections, abyss, tuple(roof)
        self._roof_starts = [s.x0 for s in self.roof]
        self.lowest_roof = min((min(s.y0, s.y1) for s in self.roof), default=math.inf)
        self._starts = [s.x0 for s in sections]
        self.top = max(max(s.y0, s.y1) for s in sections)
        self.floor = min(min(s.y0, s.y1) for s in sections) - 2.0

    def height(self, x: float) -> float:
        s = self.sections[max(0, bisect.bisect_right(self._starts, x) - 1)]
        t = min(1.0, max(0.0, (x - s.x0) / (s.x1 - s.x0)))
        return s.y0 + t * (s.y1 - s.y0)

    def deeper(self, x: float, y: float, margin: float) -> bool:
        """Whether (x, y) lies more than `margin` below ground, ignoring walls that close sideways."""
        return (self.height(x) - y > margin and self.height(x - margin) - y > margin
                and self.height(x + margin) - y > margin)


    def _headroom(self, x: float) -> float:
        i = bisect.bisect_right(self._roof_starts, x) - 1
        return self.roof[i].y0 if i >= 0 and x < self.roof[i].x1 else math.inf

    def buried(self, x: float, y: float, margin: float) -> bool:
        """Whether (x, y) lies more than `margin` inside the rock overhead."""
        return y - max(self._headroom(x), self._headroom(x - margin), self._headroom(x + margin)) > margin


def flat() -> Terrain:
    return Terrain([Section(-60.0, 0.0, 80.0, 0.0)])


@lru_cache(maxsize=16)
def obstacles(seed: int, difficulty: float, length: float) -> Terrain:
    """A course of slopes, steps, rough ground and gaps after a level start."""
    rng = stream(seed, "terrain")
    d = difficulty
    sections = [Section(-60.0, 0.0, 2.0, 0.0)]
    x, y = 2.0, 0.0

    def add(dx: float, dy: float) -> None:
        nonlocal x, y
        sections.append(Section(x, y, x + dx, y + dy))
        x, y = x + dx, y + dy

    while x < length + 1:
        for kind in rng.permutation(["slope", "step", "rough", "gap"]):
            if kind == "slope":
                run = float(rng.uniform(0.8, 1.4))
                rise = run * float(rng.uniform(0.1, 0.4)) * d
                add(run, rise)
                add(0.4, 0.0)
                add(run, -rise)
            elif kind == "step":
                h = float(rng.uniform(0.03, 0.16)) * d
                y += h
                add(float(rng.uniform(0.5, 1.0)), 0.0)
                y -= h
            elif kind == "rough":
                level = y
                for _ in range(5):
                    add(0.2, level + float(rng.uniform(-0.08, 0.08)) * d - y)
                add(0.2, level - y)
            else:
                y -= 0.3
                add(float(rng.uniform(0.05, 0.3)) * d + 0.01, 0.0)
                y += 0.3
            add(0.4, 0.0)
    sections.append(Section(x, y, x + 80.0, y))
    return Terrain(sections)


CHASM = 3.0                          # m deep


@lru_cache(maxsize=16)
def uneven(seed: int, length: float = 8.0, roof: tuple[Section, ...] = ()) -> Terrain:
    """Nearly level ground with bumps of up to 1 cm, so that no two starts are quite the same."""
    rng = stream(seed, "uneven")
    sections, x, y = [Section(-60.0, 0.0, -8.0, 0.0)], -8.0, 0.0
    while x < length:
        width, height = float(rng.uniform(0.1, 0.3)), float(rng.uniform(0, 0.01))
        sections.append(Section(x, y, x + width, height))
        x, y = x + width, height
    return Terrain([*sections, Section(x, y, x + 1.0, 0.0), Section(x + 1.0, 0.0, 80.0, 0.0)], roof=roof)


@lru_cache(maxsize=16)
def mountain(seed: int, length: float) -> Terrain:
    """A climb that gets steeper all the way: by a rise of about 10 cm per metre with every metre."""
    rng = stream(seed, "mountain")
    sections, x, y = [Section(-60.0, 0.0, 0.7, 0.0)], 0.7, 0.0
    while x < length + 1:
        run = float(rng.uniform(0.3, 0.6))
        rise = run * 0.10 * (x - 0.7) * float(rng.uniform(0.7, 1.3))
        sections.append(Section(x, y, x + run, y + rise))
        x, y = x + run, y + rise
    return Terrain([*sections, Section(x, y, x + 80.0, y)])


@lru_cache(maxsize=16)
def caves(seed: int, length: float) -> Terrain:
    """Nearly level ground under a roof that starts 50 cm up and comes down by 12 cm with every metre."""
    rng = stream(seed, "caves")
    roof, x = [], 1.0
    while x < length + 1:
        width = float(rng.uniform(0.2, 0.5))
        height = max(0.03, (0.50 - 0.12 * (x - 1.0)) * float(rng.uniform(0.85, 1.15)))
        roof.append(Section(x, height, x + width, height))
        x += width
    return uneven(seed, length, tuple(roof))


@lru_cache(maxsize=16)
def growing(seed: int, length: float, kinds: tuple[str, ...]) -> Terrain:
    """A course whose obstacles start tiny and never stop growing.

    "gap" is a chasm, "rubble" is three blocks. With every metre a gap gets 9 cm wider and a block up to 6 cm
    higher. So the first ones stop nobody, a slightly better machine always gets slightly further, and
    sooner or later every machine meets one that is too much for it.
    """
    rng = stream(seed, "growing " + " ".join(kinds))
    sections = [Section(-60.0, 0.0, 0.7, 0.0)]
    x = 0.7

    def add(width: float, height: float) -> None:
        nonlocal x
        sections.append(Section(x, height, x + width, height))
        x += width

    while x < length + 1:
        for kind in rng.permutation(list(kinds)):
            if kind == "gap":
                add(float(rng.uniform(0.85, 1.15)) * (0.05 + 0.09 * (x - 0.7)), -CHASM)
                add(float(rng.uniform(0.5, 0.9)), 0.0)
            else:
                for _ in range(3):
                    add(float(rng.uniform(0.2, 0.5)), float(rng.uniform(0.3, 1)) * (0.02 + 0.06 * (x - 0.7)))
                add(0.4, 0.0)
    sections.append(Section(x, 0.0, x + 80.0, 0.0))
    return Terrain(sections, -CHASM / 2 if "gap" in kinds else -math.inf)
