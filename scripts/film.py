"""Make the tutorial, an upright clip and the pictures, all from real evolutions.

    python scripts/film.py                       everything
    python scripts/film.py tutorial clip         only these films (also: pictures)
    python scripts/film.py clip --join           only join filmed scenes again, after a change to music.py
    python scripts/film.py --still tutorial:3@4  one frame of a scene, to look at (tutorial:5@8 is docs/generations.png)

Needs ffmpeg, named by --ffmpeg or the environment variable FFMPEG if it is not on the path. The scenes in the hard
worlds need winners, which take about half an hour to evolve:

    python scripts/answers.py evolve runs/film --worlds canyons boulders caves mountain quake leap --seeds 701 --generations 60

Nothing here is drawn by hand. Machines are simulated while they are filmed, by the same code as in the window, and
every number comes from a saved evolution. Each scene is filmed by its own process and then joined to the others.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

import lettering
import music
from mechgenesis import NAME, TAGLINE
from mechgenesis.challenges.base import make_challenge
from mechgenesis.core.worlds import WORLDS, amount
from mechgenesis.evolution.engine import Evolution
from mechgenesis.genetics.genome import Genome
from mechgenesis.morphology.development import develop
from mechgenesis.physics.world import Trial
from mechgenesis.storage import checkpoints
from mechgenesis.storage.library import EXAMPLES
from mechgenesis.visualization import renderer
from mechgenesis.visualization.renderer import Scenery, Viewer
from mechgenesis.visualization.widgets import (ACCENT, BACKGROUND, GOOD, GRID, INK, LINE, MUTED, PANEL, SILVER, STEEL,
                                               Canvas, Fonts, Rect, _font, mix)

FPS = 60
SMOOTH = 1 if os.environ.get("DRAFT") else 2     # drawn at twice the size and shrunk, so that slanted edges are smooth
SCALE = 1.5                               # pixels of the film to one unit of layout
WIDE, TALL = (1920, 1080), (1080, 1350)
DARK = Scenery(PANEL, PANEL, (10, 46, 32), GOOD)
HARD = ("canyons", "boulders", "mountain", "caves", "quake", "leap")
BEAT = 0.6                                # seconds, or 100 beats a minute. The cuts of the clip fall on it, its words on quarters of it


def steady() -> None:
    """The window plays slower when the computer is busy. A film must not."""
    renderer.time = SimpleNamespace(perf_counter=lambda: 0.0)


# -- small helpers ------------------------------------------------------------------------------------

def ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def ramp(t: float, start: float, seconds: float = 0.5) -> float:
    """From 0 to 1, beginning at `start`."""
    return ease((t - start) / seconds)


def between(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class Page(Canvas):
    """A canvas with large lettering, and text that can fade over a picture.

    A `loud` page is for the clip, which is seen small and in passing: its words are larger and move, as lettering.py
    says. `cues` notes when a coloured word lands and when a finish line is crossed, for music.py.
    """

    def __init__(self, size: tuple[int, int], loud: bool = False) -> None:
        k = SCALE * SMOOTH
        super().__init__(pygame.Surface((size[0] * SMOOTH, size[1] * SMOOTH)), k, Fonts(k))
        self.tall, self.loud = size[1] > size[0], loud
        self.now, self.cues, self._letters = 0.0, [], {}
        for name, points in (("caption", 34 if self.tall else 36), ("giant", 76), ("big", 48), ("sub", 21), ("tag", 27),
                             ("loud", 50), ("note_loud", 27), ("lane", 27), ("shout", 74), ("name", 108), ("tag_loud", 36),
                             ("stamp", 46)):
            font = _font(round(points * k), name not in ("sub", "note_loud"))
            setattr(self.fonts, name, font)

    def speak(self, t: float, pos, font: str, groups, color=INK, align: str = "left") -> None:
        """One line of text, said in `groups`: when each begins, its words, how they arrive, and their colour."""
        face, k, line = getattr(self.fonts, font), self.scale, "".join(g[1] for g in groups)
        x, y, before = pos[0] - (face.size(line)[0] / k / 2 if align == "center" else 0), pos[1], 0
        for start, words, *more in groups:
            move, tint = (*more, "soft", color)[:2] if len(more) != 1 else (more[0], color)
            if tint == ACCENT and move not in ACTS.values() and -1e-6 <= t - start < 1 / FPS - 1e-6:
                self.cues.append((round(self.now + start - t + lettering.LANDS.get(move, 0), 4), "word"))
            for i, letter in enumerate(words):
                if letter != " " and (pose := lettering.pose(move, t - start + 1e-6, words, i)):
                    self._letter(face, letter, tint, x + face.size(line[:before + i])[0] / k, y, pose)
            before += len(words)

    def _letter(self, face, letter: str, color, x: float, y: float, pose) -> None:
        key = id(face), letter, color
        if key not in self._letters:
            self._letters[key] = face.render(letter, True, color)
        image, k = self._letters[key], self.scale
        w, h = image.get_width() / k, image.get_height() / k
        middle = [x + w / 2 + pose.x, y + h / 2 + pose.y]
        if abs(pose.wide - 1) > 0.002 or abs(pose.tall - 1) > 0.002:
            middle[1] += 0.36 * h * (1 - pose.tall)                      # letters stand on a line above the image's edge
            image = pygame.transform.smoothscale(image, (max(1, round(image.get_width() * pose.wide)),
                                                         max(1, round(image.get_height() * pose.tall))))
        if abs(pose.turn) > 0.05:
            image = pygame.transform.rotozoom(image, pose.turn, 1)
        self._stamp(image, middle, 1.0, pose.alpha)

    def _stamp(self, image: pygame.Surface, middle, size: float = 1.0, alpha: float = 1.0) -> None:
        if size != 1:
            image = pygame.transform.smoothscale(image, tuple(max(1, round(v * size)) for v in image.get_size()))
        if alpha < 1:
            image = image.copy()
            image.set_alpha(round(255 * max(0.0, alpha)))
        self.surface.blit(image, image.get_rect(center=(round(middle[0] * self.scale), round(middle[1] * self.scale))))

    def say(self, s: str, pos, font: str, color=INK, alpha: float = 1.0, align: str = "left") -> Rect:
        image = getattr(self.fonts, font).render(s, True, color)
        r = image.get_rect(topleft=self._p(pos))
        if align == "center":
            r.centerx = int(pos[0] * self.scale)
        elif align == "right":
            r.right = int(pos[0] * self.scale)
        if alpha < 1:
            image.set_alpha(round(255 * max(0.0, alpha)))
        self.surface.blit(image, r)
        k = self.scale
        return Rect(int(r.x / k), int(r.y / k), int(r.width / k), int(r.height / k))

    def caption(self, s: str, note: str = "", alpha: float = 1.0) -> int:
        """What is going on, above the stage."""
        w, _ = self.size
        s = s.replace("\n", " ")
        x, y = (32, 42) if self.tall else (48, 30)
        for line in self.wrap(s, w - 2 * x, "caption"):
            self.say(line, (x, y), "caption", INK, alpha)
            y += 44
        for line in self.wrap(note, w - 2 * x, "sub"):
            self.say(line, (x, y + 5), "sub", MUTED, alpha)
            y += 28
        return y

    @property
    def stage(self) -> Rect:
        w, h = self.size
        if self.loud:
            return Rect(32, 236, w - 64, h - 236 - 50)
        return Rect(32, 182, w - 64, h - 182 - 40) if self.tall else Rect(48, 128, w - 96, h - 128 - 36)

    def headline(self, t: float, lines, note=()) -> None:
        """The same on a loud page: `lines` and `note` as `speak` takes them."""
        for i, line in enumerate(lines):
            self.speak(t, (32, 40 + 59 * i), "loud", line)
        if note:
            self.speak(t, (32, 46 + 59 * len(lines)), "note_loud", note, SILVER)

    def shade(self, r: Rect, strength: float, top: bool = True) -> None:
        """Darken the top or bottom of a picture, so that text on it can be read."""
        r = self._r(r)

        def make() -> pygame.Surface:
            image = pygame.Surface(r.size, pygame.SRCALPHA)
            image.fill((*BACKGROUND, 0))
            t = np.linspace(1, 0, r.height) if top else np.linspace(0, 1, r.height)
            grain = np.random.default_rng(1).random(r.size)          # without it, dark skies show stripes
            pygame.surfarray.pixels_alpha(image)[:] = np.floor(254 * strength * t + grain)
            return image
        self.surface.blit(self._cached(("shade", r.size, strength, top), make), r)


class Evolving:
    """A word that evolves as the machines do. It begins small and grey, every letter in any font and size. In each
    generation some letters change. One that is right survives, and in the end all of them are."""

    STEP, MELT = 0.15, 0.12                    # seconds from one generation to the next, and how long a change takes
    FACES = ("georgia", "couriernew", "impact", "comicsansms", "timesnewroman", "consolas", "segoescript", "trebuchetms")

    def __init__(self, c: Page, word: str, points: float, start: float) -> None:
        self.c, self.start, rng = c, start, random.Random(3)
        letters = [i for i, letter in enumerate(word) if letter != " "]
        order = dict(zip(letters, rng.sample(range(len(letters)), len(letters))))
        self.last = len(letters) + 1                                    # one letter more is right in every generation from the second
        self.lands, self.rows, self.wide = start + self.last * self.STEP, [], []
        looks: list = [None] * len(word)
        for g in range(self.last + 1):
            grown = between(0.42, 1, g / self.last)
            for i in range(len(word)):
                if g >= 2 + order.get(i, 0):
                    looks[i] = None, 1.0, ACCENT, 0.0, 0.0
                elif g == 0 or rng.random() < 0.7:
                    looks[i] = (rng.choice(self.FACES), rng.uniform(0.75, 1.35), mix(MUTED, INK, 0.9 * rng.random()),
                                rng.uniform(-16, 16), rng.uniform(-5, 5))
            row, x = [], 0.0
            for letter, (name, size, color, turn, up) in zip(word, looks):
                height = round(points * grown * size * c.scale)
                face = pygame.font.SysFont(name, height) if name else _font(height, True)
                image = face.render(letter, True, INK)
                row.append((pygame.surfarray.array_alpha(image).astype(np.float32), face.get_ascent(), x, np.array(color), turn, up))
                x += image.get_width() / c.scale + 0.5
            self.rows.append(row)
            self.wide.append(x)

    def _melt(self, a, b, p: float) -> tuple[np.ndarray, int]:
        """A shape on its way from one letter to another, and where its line is."""
        above = max(a[1], b[1])
        size = max(a[0].shape[0], b[0].shape[0]) + 24, above + max(a[0].shape[1] - a[1], b[0].shape[1] - b[1]) + 24
        both = np.zeros(size, np.float32)
        for (shape, ascent, *_), much in ((a, 1 - p), (b, p)):
            x, y = (size[0] - shape.shape[0]) // 2, 12 + above - ascent
            both[x:x + shape.shape[0], y:y + shape.shape[1]] += much * shape
        soft = math.sin(math.pi * p)
        if soft > 0.05:                                              # blurred and made sharp again, two shapes run into one
            image = pygame.surfarray.make_surface(np.repeat(both[:, :, None], 3, 2).astype(np.uint8))
            both = pygame.surfarray.array_red(pygame.transform.gaussian_blur(image, max(1, round(5 * soft * SMOOTH)))).astype(np.float32)
            both = np.clip((both - 118) * (1 + 5 * soft) + 118 + 20 * soft, 0, 255)
        return both, 12 + above

    def draw(self, t: float, x: float, line: float, align: str = "left") -> None:
        """At second `t`, standing on `line`."""
        u = t - self.start + 1e-6
        if u < 0:
            return
        g = min(self.last, int((u + self.MELT) / self.STEP))         # it is on its way to this generation
        p = 1.0 if g == 0 else ease((u - g * self.STEP + self.MELT) / self.MELT)
        swell = 1 + 0.10 * lettering.swing(t - self.lands, 2.4, 9) if t >= self.lands else 1.0
        if align == "center":
            x -= swell * between(self.wide[max(0, g - 1)], self.wide[g], p) / 2
        for a, b in zip(self.rows[max(0, g - 1)], self.rows[g]):
            shape, ascent = self._melt(a, b, p)
            image = pygame.Surface(shape.shape, pygame.SRCALPHA)
            image.fill([round(v) for v in between(a[3], b[3], p)])
            pygame.surfarray.pixels_alpha(image)[:] = shape.astype(np.uint8)
            wide = between(a[0].shape[0], b[0].shape[0], p) / self.c.scale
            middle = (x + swell * (between(a[2], b[2], p) + wide / 2), line + swell * ((shape.shape[1] / 2 - ascent) / self.c.scale + between(a[5], b[5], p)))
            if turn := between(a[4], b[4], p):
                image = pygame.transform.rotozoom(image, turn, 1)
            self.c._stamp(image, middle, swell, min(1.0, u / 0.1))


class Run:
    """One machine's test, moved on exactly as far as the film is."""

    def __init__(self, genome: Genome, cfg, speed: float = 1.0) -> None:
        challenge = make_challenge(cfg)
        self.trial, self.speed, self._debt = Trial(genome, cfg, challenge, challenge.scenarios()[0]), speed, 0.0
        self.ended = None                          # the moment of the film at which it was done
        while self.trial.settling:                # the moment before the motors start is not worth watching
            self.trial.step()

    def move(self, seconds: float) -> None:
        self._debt += seconds * self.speed
        while self._debt >= self.trial.dt:
            self._debt -= self.trial.dt
            if not self.trial.done:
                self.trial.step()

    def far(self) -> float:
        return self.trial.displacement()


class Stage(Viewer):
    """The stage of the window, for one machine after another."""

    def __init__(self, genome: Genome, cfg, speed: float = 1.0) -> None:
        super().__init__()
        self.show_trail = False
        self.show([genome], cfg)
        self.speed = speed
        while self.trials[0].settling:
            self.trials[0].step()


class Held(Stage):
    """The stage for one world after another. Whatever the machine and the world, it stands on the same spot, about as
    large and with the ground at the same height, so that at a cut only the machine and the landscape change."""

    def __init__(self, genome: Genome, cfg, speed: float, begin: float, before: "Held | None" = None) -> None:
        super().__init__(genome, cfg, speed)
        challenge, trial = make_challenge(cfg), self.trials[0]
        ahead, line, sizes = Trial(genome, cfg, challenge, challenge.scenarios()[0]), [], []
        while not ahead.done and len(line) < 90 / ahead.dt:            # go the whole way first, to know where to look
            x, _ = ahead.com()
            near = [ahead.scenario.terrain.height(x + d) for d in (-0.2, -0.1, 0.0, 0.1, 0.2)]
            solid = [y for y in near if y > -0.3]                      # what lies at the bottom of a chasm does not count
            line.append((x, sum(solid) / len(solid) if solid else line[-1][1] if line else 0.0))
            if ahead.steps % 20 == 0:
                corners = [b.local_to_world((i * g.length / 2, j * g.width / 2)) for b, g in
                           zip(ahead.bodies, (q.gene for q in ahead.phenotype.parts)) for i in (-1, 1) for j in (-1, 1)]
                sizes.append(max(max(q[i] for q in corners) - min(q[i] for q in corners) for i in (0, 1)))
            ahead.step()
        wide = round(0.35 * speed / trial.dt)                          # steps over which its lurching is evened out
        bell = np.exp(-0.5 * np.linspace(-2.5, 2.5, 2 * wide + 1) ** 2)
        self.path = [np.convolve(np.pad(v, wide, "edge"), bell / bell.sum(), "valid") for v in np.array(line).T]
        self.follow, self.zoomed, self.size = False, True, float(np.median(sizes))
        while not trial.done and trial.displacement() < begin:
            trial.step()
        self.drift = before.camera[0] + before.drift - self.path[0][trial.steps] if before else 0.0

    def hold(self, c: Page, r: Rect, header: int, ground: float, large: float) -> None:
        """Draw it with the ground under the machine at `ground` and the machine `large`, both in units of layout."""
        self.scale, self.ground = large / self.size, ground
        x, y = (float(v[min(self.trials[0].steps, len(v) - 1)]) for v in self.path)
        self.camera = [x, y + (ground - r.y - header - 0.62 * (r.height - header)) / self.scale]
        self.draw(c, r, header=header, plain=True, radius=0)

    def _draw_distance(self, c: Canvas, r: Rect, base: float) -> None:
        here = self.camera[0]
        self.camera[0] += self.drift                                   # the hills go on from one world to the next
        super()._draw_distance(c, r, self.ground)
        self.camera[0] = here


class Artist(Viewer):
    """Draws single machines anywhere, without a world around them."""

    def __init__(self, look: Scenery = DARK) -> None:
        super().__init__()
        self.look = look

    def put(self, c: Canvas, trial, at, scale: float) -> None:
        """Draw so that the point (0, 0) of the world lies at `at`."""
        self.scale = scale
        self._draw_organism(c, lambda p: (at[0] + p[0] * scale, at[1] - p[1] * scale), trial, [], False, True, False)

    def _draw_pin(self, c: Canvas, screen, trial, link, gap) -> None:
        """On a tiny machine a joint of the usual size would hide the bars, so it shrinks and only motors are marked."""
        if self.scale >= 90:
            super()._draw_pin(c, screen, trial, link, gap)
        elif link.gene.motor:
            c.circle(ACCENT, screen(trial.bodies[link.child].local_to_world(link.child_local)), max(1.0, 0.022 * self.scale))


class Still:
    """A machine as it is built, standing still. `Artist` draws it like a running one."""

    class Body:
        def __init__(self, part) -> None:
            self.position, self.angle = (part.x, part.y), part.angle

        def local_to_world(self, p):
            c, s = math.cos(self.angle), math.sin(self.angle)
            return self.position[0] + c * p[0] - s * p[1], self.position[1] + s * p[0] + c * p[1]

    def __init__(self, genome: Genome) -> None:
        self.phenotype = develop(genome)
        self.bodies, self.motors, self.senses = [self.Body(p) for p in self.phenotype.parts], [], []


def example(name: str) -> Evolution:
    return checkpoints.load(EXAMPLES / f"{name}.json.gz")


def winner(world: str) -> Evolution:
    """The one evolution made for the film in this world. Not the best of several, so nothing is picked by hand."""
    path = ROOT / "runs" / "film" / f"{world}-701.json.gz"
    if not path.exists():
        raise SystemExit(f"runs/film holds no evolution in the world {world!r}. See the top of this file.")
    return checkpoints.load(path)


def frames(seconds: float):
    for i in range(round(seconds * FPS)):
        yield i / FPS


# -- the scenes. Each draws one frame, then yields ---------------------------------------------------------

def opening(c: Page, seconds: float):
    """A machine nobody designed."""
    evo = example("moon-walk")
    stage, (w, h) = Stage(evo.champion().genome, evo.cfg, 1.0), c.size
    if c.loud:
        word, shout = Evolving(c, "evolved.", 112, 2.25), c.fonts.shout
        c.cues.append((round(word.lands, 4), "word"))
    for t in frames(seconds):
        stage.update(1 / FPS)
        stage.draw(c, Rect(0, 0, w, h), header=round(0.25 * h), plain=True, radius=0)
        c.shade(Rect(0, 0, w, h // 2), 0.75)
        if c.loud:
            c.speak(t, (40, 84), "shout", [(0, "Nobody designed")])
            c.speak(t, (40, 170), "shout", [(0.9, "this machine.", "heavy")])
            c.speak(t, (40, 288), "shout", [(2.1, "It")])
            word.draw(t, 40 + shout.size("It ")[0] / c.scale, 288 + shout.get_ascent() / c.scale)
            yield
            continue
        x, y = (40, 96) if c.tall else (72, 72)
        lines = ["Nobody designed", "this machine."] if c.tall else ["Nobody designed this machine."]
        for i, line in enumerate(lines):
            c.say(line, (x, y + 60 * i), "big", INK, ramp(t, 0.2))
        c.say("It evolved.", (x, y + 60 * len(lines) + 4), "big", ACCENT, ramp(t, 1.7))
        yield


def title(c: Page, seconds: float):
    evo, (w, h) = example("on-ice"), c.size
    run, artist = Run(evo.champion().genome, evo.cfg, 1.0), Artist(Scenery(BACKGROUND, BACKGROUND))
    for t in frames(seconds):
        run.move(1 / FPS)
        c.surface.fill(BACKGROUND)
        c.say(NAME, (w / 2, h * 0.30), "giant", INK, ramp(t, 0.1), "center")
        c.say(TAGLINE, (w / 2, h * 0.30 + 104), "tag", ACCENT, ramp(t, 0.7), "center")
        y = h * 0.74
        c.line(GOOD, (w / 2 - 200 * ramp(t, 0.2, 1), y), (w / 2 + 200 * ramp(t, 0.2, 1), y), 2)
        artist.put(c, run.trial, (w / 2 - 110 - run.trial.start_x * 170, y), 170)
        yield


def hundred(c: Page, seconds: float):
    """All 100 machines of generation 0, from one of them to all of them."""
    evo = example("first-steps")
    runs = [Run(f.genome, evo.cfg) for f in Evolution(evo.cfg.copy())._founders()]
    artist, area = Artist(), c.stage
    columns = 10
    wide, high = area.width / columns, area.height / 10
    focus = 72                                        # machine 73, the best of them and the ancestor of all later ones
    for t in frames(seconds):
        c.surface.fill(BACKGROUND)
        near = 1 - ramp(t, 1.2, 1.8)                  # the view draws back
        zoom = between(1, 5.2, near)
        fx, fy = (focus % columns + 0.5) * wide, (focus // columns + 0.6) * high
        ox = area.width / 2 * near + fx * (1 - near)
        oy = area.height / 2 * near + fy * (1 - near)
        c.clip(area)
        for i, run in enumerate(runs):
            run.move(1 / FPS)
            x = area.x + ox + (i % columns * wide - fx) * zoom
            y = area.y + oy + (i // columns * high - fy) * zoom
            cell = Rect(round(x + 2), round(y + 2), round(wide * zoom - 4), round(high * zoom - 4))
            if not cell.colliderect(area):
                continue
            c.panel(cell, PANEL, GRID, 2)
            c.clip(cell.clip(area))
            ground = cell.bottom - 0.16 * cell.height
            c.line(mix(PANEL, GOOD, 0.7), (cell.x + 1, ground), (cell.right - 1, ground), 1)
            scale = min(wide / 1.35, high / 0.95) * zoom
            artist.put(c, run.trial, (cell.centerx - run.trial.com()[0] * scale, ground), scale)
            c.clip(area)
        c.clip(None)
        if c.loud:
            c.headline(t, [[(0, "It starts with")], [(0.9, "100 ", "stiff", ACCENT), (1.5, "random machines.")]],
                       [(3.0, "Bars, hinges and motors, "), (3.9, "put together by chance.", "heavy")])
        else:
            c.caption("It starts with 100 random machines.", "Bars, hinges and motors, put together by chance.", ramp(t, 0.2))
        yield


def lane(c: Page, r: Rect, run: Run, artist: Artist, name: str, metres: float, color=INK) -> None:
    """The whole course at once, with one machine on it."""
    c.panel(r, PANEL, GRID)
    c.clip(r)
    ground, scale, x0 = r.bottom - 0.2 * r.height, (r.width - 90) / metres, r.x + 50
    c.fill((10, 46, 32), (r.x + 1, ground, r.width - 2, r.bottom - ground - 1))
    c.line(GOOD, (r.x + 1, ground), (r.right - 1, ground), 2)
    goal = x0 + 10 * scale
    if goal < r.right:
        c.line(GOOD, (goal, ground), (goal, r.y + 0.3 * r.height), 2)
        c.polygon(GOOD, [(goal, r.y + 0.3 * r.height), (goal + 20, r.y + 0.3 * r.height + 6), (goal, r.y + 0.3 * r.height + 12)])
    artist.put(c, run.trial, (x0 - run.trial.start_x * scale, ground), scale)
    c.clip(None)
    far, reached = f"{max(0.0, run.far()):.1f} m", run.trial.success
    if run.trial.done and run.ended is None:
        run.ended = c.now
        if reached:
            c.cues.append((round(c.now, 4), "goal"))
    if not c.loud:
        c.text(name, (r.x + 14, r.y + 8), "title", color)
        c.text(far, (r.right - 14, r.y + 8), "title", GOOD if reached else INK, "right")
        return
    c.say(name, (r.x + 14, r.y + 8), "lane", color)
    since = (c.now - run.ended) / 0.45 if run.ended is not None else 1.0      # the final number swells for a moment
    image = c.fonts.lane.render(far, True, GOOD if reached else INK)
    wide, high = (v / c.scale for v in image.get_size())
    c._stamp(image, (r.right - 20 - wide / 2, r.y + 8 + high / 2), 1 + 0.35 * math.sin(math.pi * min(1.0, since)))


def testing(c: Page, seconds: float):
    """Four random machines on the course, then how far all 100 got."""
    evo = example("first-steps")
    founders = Evolution(evo.cfg.copy())._founders()
    records, area, artist = evo.lineage.records, c.stage, Artist()
    far = sorted(((records[f.id].displacement, f.id) for f in founders), reverse=True)
    shown = [far[0][1], far[2][1], far[1][1], far[40][1]]
    runs = [Run(next(f.genome for f in founders if f.id == i), evo.cfg, 5.0) for i in shown]
    split, high = 0.56 * seconds, (area.height - 3 * 10) / 4
    for t in frames(seconds):
        c.surface.fill(BACKGROUND)
        first = 1 - ramp(t, split - 0.4, 0.4)
        if t < split:
            for i, run in enumerate(runs):
                run.move(1 / FPS)
                lane(c, Rect(area.x, round(area.y + i * (high + 10)), area.width, round(high)), run, artist,
                     f"Machine #{shown[i]}", 10.6)
            c.say("5× speed", (area.right, area.bottom + 7), "note", MUTED, 1, "right")
            c.caption("Each one is tested alone. How far can it get?", "The goal is 10 metres away.", min(first, ramp(t, 0.2)))
            continue_shade(c, 1 - first)
        else:
            u = t - split
            c.panel(area, PANEL, GRID)
            plot = Rect(area.x + 24, area.y + 60, area.width - 48, area.height - 110)
            each, top = plot.width / len(far), 1.0                 # the axis ends at 1 m
            for i, (d, _) in enumerate(far):
                tall = max(0.004, min(top, d)) / top * plot.height * ramp(u, 0.2 + 0.006 * i, 0.6)
                c.fill(ACCENT if i < 5 else STEEL, (plot.x + i * each, plot.bottom - tall, each * 0.72, max(2, tall)))
            c.say(f"{far[0][0]:.1f} m", (plot.x + 2 * each, plot.y - 4), "title", INK, ramp(u, 0.7))
            c.text("The best five", (plot.x, plot.bottom + 14), "strong", ACCENT)
            c.text("All 100, sorted by how far they got", (plot.right, plot.bottom + 14), "note", MUTED, "right")
            still = sum(d < 0.1 for d, _ in far)
            c.caption(f"{still} of the 100 hardly move at all.", f"Less than 10 cm. The best gets {far[0][0]:.1f} m.", ramp(u, 0.1))
        yield


def continue_shade(c: Page, strength: float) -> None:
    """Fade the whole page to black by `strength`."""
    if strength > 0:
        k = round(255 * (1 - strength))
        c.surface.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)


def copying(c: Page, seconds: float):
    """A real parent and its real child, which differ in one number."""
    evo = example("first-steps")
    records, area, artist = evo.lineage.records, c.stage, Artist()
    parent, child = records[73], records[216]
    bar = child.mutations[0][1].split()                             # "body 519 width 0.044 -> 0.035 m"
    old, new = (float(v) * 1000 for v in (bar[3], bar[5]))
    split, slides, changes = (12 * BEAT, 1.5, 3.9) if c.loud else (0.52 * seconds, 0.9, 2.1)
    runs = [Run(r.genome, evo.cfg, 5.0) for r in (parent, child)]
    kids = [(r.displacement, records[r.parents[0]].displacement) for r in records.values() if r.parents and r.mutations]
    better = sum(a > b + 0.01 for a, b in kids)
    k, label = area.width * (0.62 if c.tall else 0.42) / 0.62, "lane" if c.loud else "title"
    if c.tall:                                                      # one above the other, or side by side
        home, away = ((area.centerx, area.y + much * area.height) for much in (0.34, 0.82))
    else:
        home, away = ((area.x + much * area.width, area.y + 0.62 * area.height) for much in (0.27, 0.75))
    for t in frames(seconds):
        c.surface.fill(BACKGROUND)
        if t < split:
            c.panel(area, PANEL, GRID)
            slide, change = ramp(t, slides, 1.0), ramp(t, changes, 0.7)
            at = tuple(between(a, b, slide) for a, b in zip(home, away))
            body = child.genome.copy()
            body.bodies[int(bar[1])].width = between(old, new, change) / 1000
            artist.put(c, Still(parent.genome), home, k)
            c.say("Parent", (home[0], home[1] + 24), label, MUTED, 1, "center")
            if slide > 0:
                artist.put(c, Still(body), at, k)
            c.say("Child", (at[0], at[1] + 24), label, mix(MUTED, ACCENT, change), slide, "center")
            if c.loud:
                c.speak(t, (away[0], away[1] - 200), "tag_loud",
                        [(3.9, "One bar, "), (4.2, f"{old - new:.0f} mm thinner", "compress")], ACCENT, "center")
                c.headline(t, [[(0, "The best are copied,")], [(1.2, "with small "), (1.65, "random ", "soft", ACCENT), (1.77, "changes.")]],
                           [(2.7, "Nobody chooses "), (3.3, "the changes.", "heavy")])
            else:
                if change > 0:
                    c.say(f"One bar, {old - new:.0f} mm thinner", (away[0], away[1] - (190 if c.tall else 250)), "title", ACCENT, change, "center")
                c.caption("The best are copied, with small random changes.", "Nobody chooses the changes. They are blind.", ramp(t, 0.2))
                continue_shade(c, ramp(t, split - 0.35, 0.35))
        else:
            u, high = t - split, (area.height - 12) / 2
            high = min(high, 300 if c.tall else 230)
            for i, (run, name) in enumerate(zip(runs, ("Parent", f"Child, one bar {old - new:.0f} mm thinner"))):
                run.move(1 / FPS)
                lane(c, Rect(area.x, round(area.y + i * (high + 12)), area.width, round(high)), run, artist, name, 4.9,
                     INK if i == 0 else ACCENT)
            c.say("5× speed", (area.right, area.y + 2 * high + 20), "sub" if c.loud else "note", MUTED, 1, "right")
            if c.loud:
                part = ease((u - 2.7) / 0.9)                                     # the numbers count up
                c.headline(u, [[(0, "Most changes "), (0.9, "hurt.", "flinch")], [(1.5, "A few "), (1.8, "help a lot.", "lift", ACCENT)]],
                           [(2.7, "Only "), (2.7, f"{between(100, better, part):.0f}", "still"), (2.7, " of "),
                            (2.7, f"{between(1000, len(kids), part):,.0f}", "still"), (3.3, " changed copies beat their parent.", "dash")])
            else:
                c.caption("Most changes hurt. A few help a lot.", f"Here, {better} of {len(kids):,} changed copies did better than "
                          "their parent.", ramp(u, 0.1))
        yield


def race(c: Page, seconds: float):
    """The best machines of five generations, each alone on its course, side by side for us."""
    evo = example("first-steps")
    shown, area, artist = (0, 2, 4, 5, len(evo.champions) - 1), c.stage, Artist()
    runs = [Run(evo.champion(g).genome, evo.cfg, 4.0) for g in shown]
    high = (area.height - 10 * (len(shown) - 1)) / len(shown)
    for t in frames(seconds):
        c.surface.fill(BACKGROUND)
        for i, (g, run) in enumerate(zip(shown, runs)):
            if t > (BEAT - 0.5 / FPS if c.loud else 0.5):
                run.move(1 / FPS)
            lane(c, Rect(area.x, round(area.y + i * (high + 10)), area.width, round(high)), run, artist, f"Generation {g}", 10.6)
        c.say("4× speed", (area.right, area.bottom + 7), "sub" if c.loud else "note", MUTED, 1, "right")
        if c.loud:
            c.headline(t, [[(0, "Test, ", "recoil"), (0.45, "copy, ", "recoil"), (0.9, "change.", "recoil")], [(1.65, "Again and again.")]],
                       [(2.4, "The best machine "), (3.0, "of each generation:", "heavy")])
        else:
            c.caption("Test, copy, change. Again and again.", "The best machine of each generation:", ramp(t, 0.2))
        yield


ACTS = {"canyons": "split", "boulders": "drop", "mountain": "climb", "caves": "press", "quake": "quake", "leap": "leap"}
NOTES = {"canyons": "widen", "boulders": "rise", "mountain": "steepen", "caves": "lower", "quake": "worsen", "leap": "hop"}


def hardship(c: Page, seconds: float):
    """Winners from six hard worlds, one after another."""
    (w, h), each, stage, last = c.size, seconds / len(HARD), None, None
    for n, world in enumerate(HARD):
        first = 4 * (n == 0)                           # beats for the caption, before the first name
        if c.loud:
            each = (4 + first) * BEAT
        evo, about = winner(world), next(x for x in WORLDS if x.challenge == world)
        # Start where it is already getting hard.
        stage = Held(evo.champion().genome, evo.cfg, 1.5, 0 if world == "leap" else 0.35 * evo.champion().displacement, stage)
        for t in frames(each):
            stage.update(1 / FPS)
            stage.hold(c, Rect(0, 0, w, h), round((0.3 if c.tall else 0.2) * h), 0.80 * h, 0.21 * w if c.tall else 0.12 * w)
            if last and t < 0.13:                                       # one world turns into the next
                last.set_alpha(round(255 * (1 - t / 0.13)))
                c.surface.blit(last, (0, 0))
            if t >= each - 1.5 / FPS:
                last = c.surface.copy()
            c.shade(Rect(0, 0, w, h // 2), 0.8)
            if c.loud:
                c.headline(t if n == 0 else 99, [[(0, "Now make "), (0.45, "the world harder.", "heavy")]])
                y = 111
                c.speak(t, (32, y), "shout", [(first * BEAT, about.title, ACTS[world])], ACCENT)
                c.speak(t, (32, y + 92), "tag_loud", [(first * BEAT + 0.6, about.note + ".", NOTES[world])])
                if t >= first * BEAT:
                    c.say(f"{amount(evo.cfg, stage.trials[0].displacement())}", (w - 32, y + 92), "tag_loud", INK, 1, "right")
                c.say("1.5× speed", (w - 32, h - 44), "sub", INK, 1, "right")
                yield
                continue
            c.caption("Now make the world harder.", "", 1 if n else ramp(t, 0.1))
            y = 96 if c.tall else 82
            c.say(about.title, (32 if c.tall else 48, y), "caption", ACCENT, ramp(t, 0.05, 0.25))
            c.say(about.note + ".", (32 if c.tall else 48, y + 46), "sub", INK, ramp(t, 0.15, 0.25))
            c.say(f"{amount(evo.cfg, stage.trials[0].displacement())}", (w - (32 if c.tall else 48), y), "caption", INK, 1, "right")
            c.say("1.5× speed", (w - (32 if c.tall else 48), h - 44), "note", INK, 1, "right")
            yield


class Stamp:
    """Words in a frame, struck onto the picture by hand: a little crooked, and the ink does not take everywhere."""

    TURN = 7.0                                 # degrees

    def __init__(self, c: Page, words: str, lands: float) -> None:
        self.c, self.lands, k = c, lands, c.scale
        text = c.fonts.stamp.render(words, True, ACCENT)
        w, h = text.get_width() + round(52 * k), text.get_height() + round(20 * k)
        image = pygame.Surface((w, h), pygame.SRCALPHA)
        image.fill((*ACCENT, 0))
        pygame.draw.rect(image, ACCENT, (0, 0, w, h), round(5 * k), round(12 * k))
        image.blit(text, text.get_rect(center=(w // 2, h // 2 + round(1.5 * k))))
        rng = np.random.default_rng(5)
        coarse, fine = (pygame.surfarray.array_red(pygame.transform.smoothscale(pygame.surfarray.make_surface(
            np.repeat(rng.integers(0, 256, (max(2, round(w / k / size)), max(2, round(h / k / size)), 1)), 3, 2).astype(np.uint8)), (w, h)))
            for size in (9, 1.6))
        ink = np.clip((0.55 * coarse + 0.45 * fine - 62) / 26, 0.12, 1)
        alpha = pygame.surfarray.pixels_alpha(image)
        alpha[:] = (alpha * ink).astype(np.uint8)
        del alpha
        self.image = pygame.transform.rotozoom(image, self.TURN, 1)

    def jolt(self, t: float) -> float:
        """How far the whole picture is knocked down by the blow."""
        u = t - self.lands
        return 9 * math.exp(-u / 0.07) * math.cos(38 * u) if u >= 0 else 0.0

    def draw(self, t: float, x: float, y: float) -> None:
        u = t - self.lands + 0.10                                    # it comes down just before, and hits on the note
        if u >= 0:
            p = min(1.0, u / 0.10)
            self.c._stamp(self.image, (x, y - 170 * (1 - p * p)), 1 + 1.1 * (1 - p * p), p)


def ending(c: Page, seconds: float):
    evo, (w, h) = example("first-steps"), c.size
    run, artist = Run(evo.champion().genome, evo.cfg, 1.0), Artist(Scenery(BACKGROUND, BACKGROUND))
    if c.loud:
        word = Evolving(c, "Evolve it.", 104, 5.1)                   # as the first scene says "It evolved."
        stamp = Stamp(c, "FREE ON GITHUB", seconds - music.BAR)         # on the last note of the music
        c.cues.append((round(word.lands, 4), "word"))
    for t in frames(seconds):
        run.move(1 / FPS)
        c.surface.fill(BACKGROUND)
        if c.loud:
            first, second = TAGLINE.split(". ")
            c.speak(t, (w / 2, 118), "name", [(BEAT - lettering.LANDS["lock"], NAME, "lock")], align="center")
            c.speak(t, (w / 2, 256), "tag_loud", [(1.5, first + ". "), (2.1, second, "heavy")], ACCENT, "center")
            c.speak(t, (w / 2, 372), "loud", [(3.0, "Something in your computer")], align="center")
            c.speak(t, (w / 2, 431), "loud", [(4.05, "wants to live.", "lift")], align="center")
            word.draw(t, w / 2, 600, "center")
            c.line(GOOD, (0, 728), (w, 728), 3)
            artist.put(c, run.trial, (-205 - run.trial.start_x * 150, 728), 150)      # it walks in from the left
            if jolt := round(stamp.jolt(t) * c.scale):
                c.surface.blit(c.surface.copy(), (0, jolt))
            stamp.draw(t, w / 2, 812)
            yield
            continue
        c.say(NAME, (w / 2, h * 0.24), "giant", INK, ramp(t, 0.1), "center")
        c.say(TAGLINE, (w / 2, h * 0.24 + 104), "tag", ACCENT, ramp(t, 0.4), "center")
        c.say("Something in your computer wants to live. Evolve it.", (w / 2, h * 0.24 + 158), "sub", INK, ramp(t, 1.0), "center")
        y = h * 0.80
        c.line(GOOD, (w / 2 - 260, y), (w / 2 + 260, y), 2)
        artist.put(c, run.trial, (w / 2 - 230 - run.trial.start_x * 150, y), 150)
        yield


# -- the real window, used by an invisible hand ---------------------------------------------------------

class Hand:
    """Moves a drawn mouse over the real window and films it, with a caption above."""

    def __init__(self, c: Page, size: tuple[int, int] = (1280, 720)) -> None:
        from mechgenesis.visualization.app import App
        self.c, self.folder, self.size, self.count = c, tempfile.mkdtemp(), size, 0
        self.app = App(None, workers=4, size=size, runs=self.folder, scale=SCALE * SMOOTH)
        self.app.library.wait()
        self.app.mouse = lambda: (int(self.at[0]), int(self.at[1]))
        self.at, self.pressed, self.quick = (0.7 * size[0], 0.78 * size[1]), 1.0, 1
        self.view = self.goal = (0.0, 0.0, float(size[0]), float(size[1]))
        self.words, self.since = lambda t: None, 0.0
        self._pace()

    def _pace(self) -> None:
        """Let evolution do one generation at a time, when the film says so. It is faster in real life."""
        self.gate, lab = threading.Semaphore(0), self.app.lab
        advance = lab._advance

        def wait_then_advance() -> None:
            while not self.gate.acquire(timeout=0.05):
                if not lab.running:
                    return
            advance()
        lab._advance = wait_then_advance

    def grow(self) -> None:
        lab = self.app.lab
        while self.app.opening or lab.evo is not self.app.evo:          # the new evolution is still being set up
            self.app._track_progress()
            time.sleep(0.01)
        before, end = lab.evo.generation, time.time() + 300
        self.gate.release()
        while lab.evo.generation == before or len(lab.evo.history) <= lab.evo.generation:
            if lab.failed or time.time() > end:
                raise SystemExit(f"evolution stopped while filming: {lab.message}")
            time.sleep(0.005)

    def tell(self, s: str, note: str = "") -> None:
        self.say(lambda t: self.c.caption(s, note, ramp(t + 1 / FPS, 0.0, 0.35)))

    def say(self, words) -> None:
        """`words` draws the text above the window, given the seconds since now."""
        self.words, self.since = words, 0.0

    def look(self, r=None, margin: float = 60) -> None:
        """Bring part of the window nearer, or show all of it. Only for the wide window."""
        if r is None:
            self.goal = (0.0, 0.0, 1280.0, 720.0)
            return
        x, y, w, h = r[0] - margin, r[1] - margin, r[2] + 2 * margin, r[3] + 2 * margin
        w = min(1280.0, max(w, h * 16 / 9))
        h = w * 9 / 16
        x, y = min(1280 - w, max(0.0, r[0] + r[2] / 2 - w / 2)), min(720 - h, max(0.0, r[1] + r[3] / 2 - h / 2))
        self.goal = (x, y, w, h)

    def shoot(self) -> None:
        c, app = self.c, self.app
        for _ in range(self.quick - 1):         # a time-lapse; the caption has to say so
            app.screen.update(1 / FPS)
        app.frame(1 / FPS)
        self.view = tuple(between(a, b, 0.07) for a, b in zip(self.view, self.goal))
        self.count += 1
        self.pressed = min(1.0, self.pressed + 1 / FPS / 0.4)
        c.surface.fill(BACKGROUND)
        w, h = c.size
        high = h - 128 - 24
        frame = c.stage if c.tall else Rect(round((w - high * 16 / 9) / 2), 128, round(high * 16 / 9), high)
        k, window = SCALE * SMOOTH, app.window.get_surface()
        part = pygame.Rect(*(round(v * k) for v in self.view)).clip(window.get_rect())
        inside = c._r(frame)
        c.panel(frame.inflate(2, 2), LINE, LINE)
        c.surface.blit(pygame.transform.smoothscale(window.subsurface(part), inside.size), inside)
        x, y = (frame.x + (self.at[0] - self.view[0]) / self.view[2] * frame.width,
                frame.y + (self.at[1] - self.view[1]) / self.view[3] * frame.height)
        if self.pressed < 1:
            c.circle(mix(ACCENT, BACKGROUND, self.pressed), (x, y), 8 + 22 * self.pressed, 2.5)
        arrow = [(0, 0), (0, 21), (5, 16.5), (8.5, 24), (12, 22.5), (8.6, 15.2), (15, 15)]
        c.polygon(BACKGROUND, [(x + 1.12 * a - 1, y + 1.12 * b - 1.4) for a, b in arrow])
        c.polygon(INK, [(x + a, y + b) for a, b in arrow])
        self.words(self.since)
        self.since += 1 / FPS

    def wait(self, seconds: float):
        for _ in frames(seconds):
            self.shoot()
            yield

    def until(self, beat: float):
        """Wait for this beat of the scene."""
        while self.count < round(beat * BEAT * FPS):
            self.shoot()
            yield

    def move(self, target, seconds: float = 0.8):
        """`target` is a rectangle or a point, or a function that gives one."""
        start = self.at
        for t in frames(seconds):
            r = target() if callable(target) else target
            end = Rect(r).center if len(r) == 4 else r
            self.at = tuple(between(a, b, ease((t + 1 / FPS) / seconds)) for a, b in zip(start, end))
            self.shoot()
            yield

    def click(self, target, seconds: float = 0.8):
        yield from self.move(target, seconds)
        yield from self.wait(0.15)
        self.pressed = 0.0
        k = self.app.canvas.scale
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            self.app.handle(pygame.event.Event(kind, button=1, pos=tuple(v * k for v in self.at)))
        yield from self.wait(0.25)

    def type(self, text: str):
        for letter in text:
            self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=ord(letter), unicode=letter))
            yield from self.wait(0.22)

    def scroll(self, screen, to: float, seconds: float = 0.9):
        start = screen.scroll
        for t in frames(seconds):
            screen.scroll = round(between(start, to, ease(t / seconds)))
            self.shoot()
            yield

    def close(self) -> None:
        self.app.close()
        shutil.rmtree(self.folder, ignore_errors=True)


def watching(c: Page, seconds: float):
    """Open a ready-made evolution and watch it improve."""
    h = Hand(c)
    app, x = h.app, h.app.explore
    h.tell("Start with a ready-made evolution.", "It opens with six. Nothing has to be computed first.")
    yield from h.wait(1.6)
    yield from h.click(lambda: app.home.cards[id(app.library.examples[0])].rect)
    while not (app.viewer.trials and app.selection):
        app._track_progress()
        time.sleep(0.01)
    h.tell("The best machine it ever produced starts to move.", "Silver bars are its body. The orange dot is a motor.")
    yield from h.wait(2.6)
    h.tell("Press Watch it evolve.", "The first generation, then better and better ones. Sped up here.")
    yield from h.click(lambda: x.watch.rect)
    h.quick = 4
    yield from h.wait(8.0)
    h.quick = 1
    h.tell("Or drag along the line to travel through time.", "White dots are new winners.")
    n = len(app.evo.champions) - 1

    def spot(g: float):
        return x.plot.x + x.plot.width * g / n, x.plot.y + 0.7 * x.plot.height
    yield from h.move(lambda: spot(0), 0.7)
    k = app.canvas.scale
    app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=tuple(v * k for v in h.at)))
    for t in frames(3.0):
        h.at = spot(12 * ease(t / 3.0))
        app.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=tuple(v * k for v in h.at), rel=(0, 0), buttons=(1, 0, 0)))
        h.shoot()
        yield
    app.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=tuple(v * k for v in h.at)))
    yield from h.wait(0.6)
    h.tell("Every machine has a family tree.", "See what changed from its parent, back to the first ancestor.")
    h.look((966, 300, 300, 200), 40)
    yield from h.click(lambda: x.parent.rect, 1.0)
    yield from h.wait(2.4)
    h.close()


def making(c: Page, seconds: float):
    """Make an evolution of your own, from the empty list to the first saved one."""
    h = Hand(c)
    app, make = h.app, h.app.create
    app.home.scroll = 10_000
    h.shoot()
    h.tell("Now make your own.", "Your list is empty at first. It is there for you to fill.")
    yield from h.wait(1.6)
    yield from h.click(lambda: app.home.blank)
    h.tell("Pick a world.", "The ground, a hardship, gravity and grip.")
    yield from h.wait(0.8)
    pick = lambda name, i: lambda: next(r for r, n, j in make.choices if n == name and j == i)
    yield from h.click(pick("ground", 3), 0.8)
    yield from h.click(pick("ground", 7), 0.7)
    yield from h.click(pick("ground", 0), 0.7)
    yield from h.click(pick("gravity", 1), 0.8)
    yield from h.wait(0.5)
    yield from h.scroll(make, 10_000 if make.hidden > 10_000 else make.hidden, 0.7)
    h.tell("Pick your luck: any seed you like.", "The same choices and the same seed always give the same evolution.")
    h.look((make.seed.rect.x - 60, make.seed.rect.y - 60, 420, 120), 60)
    yield from h.click(lambda: make.seed.rect, 0.9)
    yield from h.move(lambda: (make.shuffle.rect.right + 60, make.seed.rect.bottom + 34), 0.4)
    yield from h.type(SEED)
    yield from h.wait(1.0)
    h.look()
    yield from h.scroll(make, 0, 0.7)
    h.tell("Press Start evolving.", "From here on, your own computer does the work.")
    yield from h.click(lambda: make.start.rect, 0.8)
    for g in range(GENERATIONS):                     # about two a second: a laptop with 24 threads does three
        h.grow()
        if g == 3:
            h.tell("Every generation comes from the best of the last.", "The green line shows how far the best machine got.")
        yield from h.wait(0.5)
    h.tell("Pause whenever you like. It saves itself.", "")
    yield from h.click(lambda: app.explore.evolve.rect, 0.8)
    while app.lab.busy or app.lab.running:
        time.sleep(0.01)
    yield from h.wait(0.9)
    m = app.lab.evo.history[-1]
    h.tell(f"This is what {len(app.lab.evo.history)} generations made of it.",
           f"It reaches the goal, 10 metres away, in {m['best_time']:.0f} seconds." if m["best_fitness"] >= 1 else "")
    yield from h.click(lambda: app.explore.best.rect, 0.8)
    yield from h.wait(4.0)
    yield from h.click(lambda: app.explore.back.rect, 0.8)
    app.library.wait()
    app.library.refresh()
    app.library.wait()
    h.tell("It is waiting for you on the first page.", "Open it again tomorrow and let it go on.")
    app.home.scroll = 0
    h.shoot()
    yield from h.move((900, 420), 0.3)
    yield from h.scroll(app.home, app.home.hidden, 1.0)
    yield from h.wait(2.2)
    h.close()


def yours(c: Page, seconds: float):
    """For the clip: make an evolution of your own in the real window, as narrow as the clip is."""
    h = Hand(c, (740, round(740 * c.stage.height / c.stage.width)))
    app, make, end = h.app, h.app.create, round(seconds / BEAT)
    app.go(make)
    make.luck = int(SEED)
    h.say(lambda t: c.headline(t, [[(0, "Now it is "), (0.45, "your ", "lift", ACCENT), (0.57, "turn.")]],
                               [(1.2, "Pick a world ", "key"), (1.65, "and press Start.", "key")]))
    yield from h.until(2.5)
    yield from h.click(lambda: next(r for r, n, j in make.choices if n == "gravity" and j == 1), 0.75)
    yield from h.until(5)
    yield from h.click(lambda: make.start.rect, 0.75)
    for g in range(GENERATIONS):                     # two for every beat, about as fast as a laptop with 24 threads
        yield from h.until(7 + 0.5 * g)
        if g == 0:
            h.say(lambda t: c.headline(t, [[(0, "Your "), (0.15, "own ", "lift", ACCENT), (0.27, "computer")], [(0.6, "does the work.")]],
                                       [(1.6, "No account. ", "stamp"), (2.26, "No cloud.", "stamp")]))
        h.grow()
    app.lab.pause()
    x = app.explore
    yield from h.click(lambda: (x.plot.right - 1, x.plot.y + 0.4 * x.plot.height), 0.75)        # the newest generation
    yield from h.until(end)
    h.close()


# -- pictures -----------------------------------------------------------------------------------------------

def cover(c: Page, seconds: float):
    evo, (w, h) = example("moon-walk"), c.size
    stage = Stage(evo.champion().genome, evo.cfg)
    for _ in frames(seconds):
        stage.update(1 / FPS)
        stage.draw(c, Rect(0, 0, w, h), header=round(0.3 * h), plain=True, radius=0)
        c.shade(Rect(0, 0, w, h * 2 // 3), 0.7)
        c.say(NAME, (w / 2, 0.17 * h), "giant", INK, 1, "center")
        c.say(TAGLINE, (w / 2, 0.17 * h + 104), "tag", ACCENT, 1, "center")
        yield


def worlds(c: Page, seconds: float):
    """Six winners, each in the world that made it, about where life gets too hard for them."""
    area, stages = c.stage, []
    for world in HARD:
        evo = winner(world)
        stage, best = Stage(evo.champion().genome, evo.cfg), evo.champion().displacement
        trial = stage.trials[0]
        while not trial.done and trial.displacement() < 0.7 * best:
            trial.step()
        stage.camera[0] = trial.com()[0]
        stages.append((stage, next(x for x in WORLDS if x.challenge == world)))
    columns, gap = (2, 12) if c.tall else (3, 12)
    rows = len(HARD) // columns
    wide, high = (area.width - gap * (columns - 1)) // columns, (area.height - gap * (rows - 1)) // rows
    for _ in frames(seconds):
        c.surface.fill(BACKGROUND)
        for i, (stage, about) in enumerate(stages):
            r = Rect(area.x + i % columns * (wide + gap), area.y + i // columns * (high + gap), wide, high)
            stage.update(1 / FPS)
            stage.draw(c, r, header=56, plain=True)
            c.text(about.title, (r.x + 14, r.y + 10), "title")
            c.text(about.note, (r.x + 14, r.y + 38), "note", MUTED)
        c.caption("Six ways to make life hard.", "Each winner evolved in the world you see it in.")
        yield


def windows(folder: Path) -> None:
    """The real window, as someone sees it who has just started the program."""
    from mechgenesis.visualization.app import App
    app = App(None, workers=1, size=(1280, 720), runs=tempfile.mkdtemp(), scale=SCALE)
    app.library.wait()

    def shoot(name: str, seconds: float) -> None:
        for _ in frames(seconds):
            app.frame(1 / FPS)
        pygame.image.save(app.window.get_surface(), str(folder / name))
    shoot("6-window-first-page.png", 4)
    app.open(app.library.examples[4])
    while app.opening or not app.viewer.trials:
        app.frame(0.01)
        time.sleep(0.01)
    app.select_generation(24)
    shoot("7-window-evolution.png", 7)
    app.close()


PICTURES = [                              # file, scene, its length, and the moment to keep
    ("1-cover.png", cover, 5.0, 4.2), ("2-hundred-random-machines.png", hundred, 5.0, 4.6), ("3-nine-millimetres.png", copying, 13.0, 12.9),
    ("4-generations.png", race, 9.0, 8.5), ("5-six-hard-worlds.png", worlds, 1.5, 1.0)]


def pictures(folder: Path, only: int | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    steady()
    pygame.init()
    for i, (name, scene, seconds, moment) in enumerate(PICTURES):
        if only in (None, i):
            page = Page(TALL)
            for n, _ in enumerate(scene(page, seconds)):
                if n >= moment * FPS:
                    break
            pygame.image.save(pygame.transform.smoothscale(page.surface, TALL), str(folder / name))
    if only in (None, len(PICTURES)):
        windows(folder)


SEED, GENERATIONS = "2026", 15

FILMS = {
    "tutorial": (WIDE, "docs/tutorial.mp4", [
        (opening, 4.5), (title, 3.6), (hundred, 6.5), (testing, 10.5), (copying, 13.0), (race, 8.8),
        (watching, 0), (making, 0), (hardship, 19.2), (ending, 5.0)]),
    "clip": (TALL, "runs/film/clip.mp4", [(scene, beats * BEAT) for scene, beats in (
        (opening, 8), (hundred, 12), (copying, 24), (race, 12), (hardship, 28), (yours, 19), (ending, 17))]),
}


# -- the camera ---------------------------------------------------------------------------------------

def shots(film: str, number: int, cues: list | None = None):
    """Yield the finished frames of a scene, faded in and out. The clip is cut hard, on the beat, and only fades out at
    the very end. When a finish line is crossed is added to `cues`."""
    size, _, scenes = FILMS[film]
    scene, seconds = scenes[number]
    steady()
    pygame.init()
    loud = film == "clip"
    page = Page(size, loud)
    page.cues = page.cues if cues is None else cues
    rise, fade, i = 0 if loud else round(0.25 * FPS), 0 if loud and scene is not ending else round(0.25 * FPS), 0
    waiting: list[pygame.Surface] = []                # the end fades out, and only the scene knows when it comes
    for _ in scene(page, seconds):
        picture = pygame.transform.smoothscale(page.surface, size)
        if i < rise:
            k = round(255 * i / rise)
            picture.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
        i += 1
        page.now = i / FPS
        waiting.append(picture)
        if len(waiting) > fade:
            yield waiting.pop(0)
    for n, picture in enumerate(waiting):
        k = round(255 * (1 - (n + 1) / len(waiting)))
        picture.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
        yield picture


def encoder(ffmpeg: str) -> list[str]:
    """The first H.264 encoder that works here."""
    for options in (["libx264", "-preset", "slow", "-crf", "19"], ["h264_nvenc", "-preset", "p7", "-rc", "vbr", "-cq", "23", "-b:v", "0"],
                    ["h264_mf", "-b:v", "9M"], ["libopenh264", "-b:v", "9M"]):
        test = [ffmpeg, "-loglevel", "quiet", "-f", "lavfi", "-i", "color=s=640x360:d=0.1", "-c:v", *options, "-f", "null", "-"]
        if subprocess.run(test, capture_output=True).returncode == 0:
            return options
    raise SystemExit("this ffmpeg cannot write H.264")


def film_scene(film: str, number: int, out: str, ffmpeg: str) -> None:
    size = FILMS[film][0]
    camera = subprocess.Popen(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS),
         "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", *encoder(ffmpeg), "-pix_fmt", "yuv420p", "-g", str(FPS),
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
    cues: list[tuple[float, str]] = []
    count = 0
    for count, picture in enumerate(shots(film, number, cues), 1):
        camera.stdin.write(pygame.image.tobytes(picture, "RGB"))
    cues.append((count / FPS, "end"))
    camera.stdin.close()
    if camera.wait():
        raise SystemExit("ffmpeg failed")
    Path(out).with_suffix(".json").write_text(json.dumps(sorted(cues)))


def soundtrack(film: str, folder: Path) -> Path:
    """The music for a film, which follows what its scenes noted."""
    moments, start, last = [], 0.0, 0.0
    for n, (_, seconds) in enumerate(FILMS[film][2]):
        noted = json.loads((folder / f"{film}-{n}.json").read_text())
        moments += [(start + at, kind) for at, kind in noted]
        last = start                                      # some scenes know only afterwards how long they are
        start += seconds or max(at for at, _ in noted)
    path = folder / f"{film}.wav"
    music.write(path, music.compose(start, moments) if film == "clip" else music.smooth(start, last, moments))
    return path


def join(film: str, folder: Path, ffmpeg: str) -> None:
    """Put the scenes one after another, and the music under them."""
    parts, out = folder / f"{film}.txt", ROOT / FILMS[film][1]
    parts.write_text("".join(f"file '{(folder / f'{film}-{n}.mp4').resolve().as_posix()}'\n" for n in range(len(FILMS[film][2]))))
    out.parent.mkdir(exist_ok=True)
    sound = ["-i", str(soundtrack(film, folder)), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "320k" if film == "clip" else "192k"]
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(parts), *sound, "-c:v", "copy",
                    "-movflags", "+faststart", str(out)], check=True)
    print(f"{out.relative_to(ROOT)}: {out.stat().st_size / 1e6:.1f} MB")


def still(film: str, number: int, seconds: float, out: Path) -> None:
    for i, picture in enumerate(shots(film, number)):
        if i >= seconds * FPS:
            break
    pygame.image.save(picture, str(out))
    print(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="*", default=[])
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG") or shutil.which("ffmpeg"))
    parser.add_argument("--jobs", type=int, default=4, help="scenes filmed at once")
    parser.add_argument("--join", action="store_true", help="only join scenes that are already filmed, with new music")
    parser.add_argument("--still", nargs="+", metavar="FILM:SCENE@SECONDS")
    parser.add_argument("--out", default=str(ROOT / "runs" / "film"), help="folder for stills and unfinished scenes")
    parser.add_argument("--scene", nargs=3, help=argparse.SUPPRESS)
    a = parser.parse_args()
    folder = Path(a.out)
    folder.mkdir(parents=True, exist_ok=True)
    if a.scene and a.scene[0] == "pictures":
        return pictures(folder / "pictures", int(a.scene[1]))
    if a.scene:
        return film_scene(a.scene[0], int(a.scene[1]), a.scene[2], a.ffmpeg)
    if a.still:
        for spec in a.still:
            film, rest = spec.split(":")
            number, seconds = rest.split("@")
            still(film, int(number), float(seconds), folder / f"{film}-{number}-{seconds}.png")
        return
    if not a.ffmpeg:
        parser.error("ffmpeg was not found: name it with --ffmpeg")
    wanted = a.what or [*FILMS, "pictures"]
    jobs = [(f, n, str(folder / f"{f}-{n}.mp4")) for f in wanted if f in FILMS for n in range(len(FILMS[f][2]))]
    jobs += [("pictures", n, "") for n in range(len(PICTURES) + 1) if "pictures" in wanted]

    def work(job) -> None:
        started = time.time()
        subprocess.run([sys.executable, __file__, "--ffmpeg", a.ffmpeg, "--scene", *map(str, job)], check=True)
        print(f"{job[0]} {job[1]}: {time.time() - started:.0f} s", flush=True)
    if not a.join:
        with ThreadPoolExecutor(a.jobs) as pool:
            list(pool.map(work, jobs))
    for film in (f for f in wanted if f in FILMS):
        join(film, folder, a.ffmpeg)


if __name__ == "__main__":
    main()
