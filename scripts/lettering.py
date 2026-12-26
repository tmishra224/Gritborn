"""How the words of the clip arrive.

Some simply come, at the pace of speech. The others act out what they mean, letter by letter, with springs, weight
and gravity instead of a fixed curve. No two letters are quite alike, but every run of the program gives the same ones.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass


@dataclass
class Pose:
    x: float = 0.0                            # away from its place, in units of layout
    y: float = 0.0
    turn: float = 0.0                         # degrees
    wide: float = 1.0
    tall: float = 1.0                         # shrinks towards the line it stands on
    alpha: float = 1.0


def rest(u: float, quick: float) -> float:
    """What is left of the way at `u` seconds, for something heavy on a spring that never swings past its place."""
    return 1.0 if u <= 0 else math.exp(-u / quick) * (1 + u / quick)


def swing(u: float, turns: float, calm: float) -> float:
    """The same for a loose spring: `turns` swings a second, dying out at the rate `calm`."""
    return 1.0 if u <= 0 else math.exp(-calm * u) * math.cos(2 * math.pi * turns * u)


def shown(u: float, seconds: float = 0.09) -> float:
    return min(1.0, u / seconds)


def soft(u, i, n, luck):
    return Pose(y=9 * rest(u, 0.042), alpha=shown(u, 0.11))


def still(u, i, n, luck):
    return Pose(alpha=shown(u, 0.45))


def heavy(u, i, n, luck):
    return Pose(y=-20 * swing(u, 1.7, 13), alpha=shown(u))


def lift(u, i, n, luck):
    return Pose(y=17 * swing(u, 1.6, 8.5), alpha=shown(u))


def stiff(u, i, n, luck):
    """Up in two clicks, like a counter."""
    return Pose(y=17 * rest(u, 0.016) + 17 * rest(u - 0.15, 0.016), alpha=shown(u, 0.05))


def flinch(u, i, n, luck):
    v = max(0.0, u - 0.15)
    blow = 1.7 * math.exp(-8 * v) * math.sin(13 * v) * (0.7 + 0.6 * luck)
    return Pose(x=-13 * blow, y=9 * rest(u, 0.03) + 4 * blow, turn=9 * blow, alpha=shown(u, 0.05))


def recoil(u, i, n, luck):
    kick = 0.22 * math.exp(-u / 0.06)
    return Pose(y=5 * rest(u, 0.03), wide=1 + kick, tall=1 + kick, alpha=shown(u, 0.04))


def compress(u, i, n, luck):
    squeeze = math.exp(-9 * u) * math.cos(16 * u)
    return Pose(tall=1 - 0.55 * squeeze, wide=1 + 0.10 * squeeze, alpha=shown(u, 0.05))


def split(u, i, n, luck):
    """The ground opens in the middle of the word."""
    side, v = (-1 if i < n / 2 else 1), max(0.0, u - 0.10)
    gap = 3 * (1 - swing(v, 1.5, 8)) + 30 * (math.exp(-6 * v) - math.exp(-28 * v))
    return Pose(x=side * gap, turn=-side * 0.14 * gap, alpha=shown(u, 0.05))


def drop(u, i, n, luck):
    """A letter falls, bounces once and lies where it lands, not quite straight."""
    gravity, height, tilt = 3800.0, 118.0, (luck - 0.5) * 7
    fall = math.sqrt(2 * height / gravity)
    if u < fall:
        return Pose(y=gravity * u * u / 2 - height, turn=tilt + (luck - 0.5) * 70 * (1 - u / fall), alpha=shown(u, 0.05))
    v, up = u - fall, 0.30 * gravity * fall
    return Pose(y=min(0.0, gravity * v * v / 2 - up * v) if v < 2 * up / gravity else 0.0, turn=tilt)


def climb(u, i, n, luck):
    """Pulled up a slope in three goes, and it stays on the slope."""
    left = sum(rest(u - at, 0.028) for at in (0.0, 0.15, 0.30)) / 3
    return Pose(y=42 * left - 17 * i / max(1, n - 1), turn=2.4 - 5 * left, alpha=shown(u, 0.06))


def press(u, i, n, luck):
    """A low roof comes down on it."""
    down = 1 - swing(u - 0.15, 1.9, 9)
    return Pose(tall=1 - 0.24 * down, wide=1 + 0.03 * down, alpha=shown(u, 0.05))


def quake(u, i, n, luck):
    """Two jolts, the second one stronger."""
    x = y = turn = 0.0
    for at, strong in ((0.0, 0.8), (0.45, 1.3)):
        if u >= at:
            v = u - at
            force = strong * math.exp(-6.5 * v)
            x += 10 * force * math.sin(70 * v + 6 * luck)
            y += 8 * force * math.sin(83 * v + 11 * luck)
            turn += 9 * force * math.sin(61 * v + 17 * luck)
    return Pose(x=x, y=y, turn=turn, alpha=shown(u, 0.04))


def leap(u, i, n, luck):
    """Crouch, jump, land."""
    crouch, air, high = 0.17, 0.36, 27.0
    if u < crouch:
        return Pose(tall=1 - 0.34 * math.sin(math.pi / 2 * u / crouch), wide=1.03, alpha=shown(u, 0.05))
    v = u - crouch
    if v < air:
        return Pose(y=-4 * high * (v / air) * (1 - v / air), tall=1 + 0.13 * math.cos(math.pi * v / air))
    return Pose(tall=1 - 0.20 * math.exp(-11 * (v - air)) * math.cos(20 * (v - air)))


def lock(u, i, n, luck):
    """Two halves meet and lock."""
    side, hit = (-1 if i < n / 2 else 1), 0.20
    if u < hit:
        return Pose(x=side * 110 * (1 - (u / hit) ** 2), alpha=shown(u, 0.12))
    v = u - hit
    return Pose(x=side * 9 * math.exp(-13 * v) * abs(math.sin(24 * v)))


# -- for the small lines under the headlines, which act too, but more quietly ----------------------------------

def dash(u, i, n, luck):
    """A race: all set out together, and the first word is the fastest."""
    return Pose(x=90 * rest(u, 0.035 + 0.055 * i / n), alpha=shown(u, 0.07))


def widen(u, i, n, luck):
    """Close together at first, then further and further apart."""
    return Pose(x=-6.4 * i * swing(u, 1.1, 6.5), alpha=shown(u, 0.1))


def rise(u, i, n, luck):
    """Every letter grows out of the ground."""
    return Pose(tall=max(0.04, 1 - swing(u, 2.2, 9)), alpha=shown(u, 0.05))


def steepen(u, i, n, luck):
    """Level at first, then a slope, and it stays one."""
    up = 1 - rest(u - 0.12, 0.11)
    return Pose(y=-15 * up * i / max(1, n - 1), turn=2.2 * up, alpha=shown(u, 0.1))


def lower(u, i, n, luck):
    """The further along, the lower the roof."""
    return Pose(tall=1 - 0.28 * (1 - swing(u - 0.15, 1.8, 9)) * i / max(1, n - 1), alpha=shown(u, 0.1))


def worsen(u, i, n, luck):
    """The further along, the harder it shakes."""
    force = (1.5 + 9 * i / n) * math.exp(-3.8 * max(0.0, u - 0.15))
    return Pose(x=0.8 * force * math.sin(64 * u + 9 * luck), y=force * math.sin(77 * u + 5 * luck), turn=force * math.sin(58 * u + 17 * luck), alpha=shown(u))


def hop(u, i, n, luck):
    """One after another they jump."""
    v = min(1.0, max(0.0, u - 0.08) / 0.34)
    return Pose(y=-96 * v * (1 - v), alpha=shown(u, 0.07))


def key(u, i, n, luck):
    """Pressed down and let go again."""
    down = math.sin(math.pi * min(1.0, u / 0.17))
    return Pose(y=5 * down, tall=1 - 0.14 * down, alpha=shown(u, 0.03))


def stamp(u, i, n, luck):
    """The whole line at once, from close to the eye."""
    size = 1 + 0.8 * rest(u, 0.036)
    return Pose(x=13 * (i + 0.5) * (size - 1), wide=size, tall=size, alpha=shown(u, 0.06))


# For each way to arrive: seconds between letters, and how uneven that is
WAYS = {soft: (0.011, 0.02), still: (0, 0), heavy: (0.006, 0), lift: (0.017, 0.01), stiff: (0.045, 0), recoil: (0, 0),
        flinch: (0, 0), compress: (0, 0), split: (0, 0), drop: (0.004, 0.15), climb: (0.010, 0),
        press: (0, 0), quake: (0, 0), leap: (0.010, 0), lock: (0, 0),
        dash: (0, 0), widen: (0, 0), rise: (0.03, 0),
        steepen: (0, 0), lower: (0, 0), worsen: (0, 0), hop: (0.03, 0), key: (0.03, 0.01), stamp: (0, 0)}
LANDS = {"lock": 0.20}                                     # seconds until these fall into place, for the music
MOVES = {way.__name__: way for way in WAYS}


def pose(move: str, u: float, text: str, i: int) -> Pose | None:
    """Letter `i` of `text`, `u` seconds after the first one began. None: it is not there yet."""
    way, n = MOVES[move], len(text)
    if way is dash:                                       # whole words race, or nobody could read them
        i, n = text[:i].count(" "), text.count(" ") + 1
    gap, uneven = WAYS[way]
    luck = random.Random(f"{text}/{i}").random()
    u -= min(gap, 0.35 / n) * i + uneven * random.Random(f"{i}/{text}").random()
    return way(u, i, n, luck) if u >= 0 else None
