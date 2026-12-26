"""The first screen, and the one for starting a new evolution."""
from __future__ import annotations

import os
import random

import pygame

from .. import NAME, TAGLINE
from ..core.config import ExperimentConfig
from ..core.worlds import WORLDS, amount, endless, enter
from ..evolution.engine import Evolution
from ..storage.library import Entry, name_of, settled
from .renderer import Viewer
from .widgets import (ACCENT, CORNER, CRITICAL, GOOD, GRID, INK, LINE, MUTED, ON_ACCENT, PANEL, RAISED, STEEL,
                      Button, Canvas, NumberField, Rect, mix, scrollbar)

MARGIN, GAP, WIDEST = 24, 18, 1180
PREVIEW, CARD = 150, 262


def outcome(evo: Evolution) -> tuple[bool, str]:
    """Whether the newest best machine solves the task, and what it did in plain words."""
    last, target = evo.history[-1], evo.cfg.challenge.target_distance
    if last["best_fitness"] >= 1 and not settled(evo.cfg):
        starts = evo.cfg.challenge.starts
        return False, f"Reached the goal, but tested from only {starts} start{'s' * (starts > 1)}"
    if last["best_fitness"] >= 1:
        return True, f"Reaches the goal in {last['best_time']:.0f} seconds"
    far = amount(evo.cfg, last["best_displacement"])
    if evo.cfg.challenge.name == "leap":
        return False, f"Jumps {far} so far"
    if endless(evo.cfg):
        return False, f"Gets {far}, and it only gets harder"
    return False, f"Gets {far} of {target:.0f} m so far"


class Card:
    """One evolution, with its best machine moving."""

    def __init__(self, entry: Entry) -> None:
        self.entry, self.rect, self.viewer = entry, Rect(0, 0, 0, 0), None

    def update(self, seconds: float) -> None:
        if self.entry.evo and not self.viewer:
            self.viewer = Viewer()
            self.viewer.speed = 2.0
            self.viewer.show([self.entry.evo.champion().genome], self.entry.evo.cfg)
        if self.viewer:
            self.viewer.update(seconds)

    def draw(self, c: Canvas, mouse) -> None:
        r, e = self.rect, self.entry
        hot = c.glide(id(self), not e.broken and c.over(r, mouse))
        edge = mix(GRID, ACCENT, hot)
        c.panel(r, mix(PANEL, RAISED, 0.6 * hot), edge)
        top = Rect(r.x + 1, r.y + 1, r.width - 2, PREVIEW)
        if self.viewer:
            self.viewer.draw(c, top, plain=True, radius=CORNER - 1, behind=edge, corners="top")
            c.round_off(r, corners="top")
        else:
            c.fill(RAISED, top, CORNER - 1, "top")
            c.label(top, "This file is damaged" if e.broken else "Opening…", "note", MUTED)
        x, width, y = r.x + 16, r.width - 32, top.bottom + 12
        c.name(e.title, (x, y), "strong", width - 24)
        if not e.broken:                    # an arrow comes in when the card is about to be opened
            c.icon("next", (r.right - 25 + 5 * hot, y + 13), 11, mix(mix(LINE, MUTED, 0.3), ACCENT, hot))
        y += 26
        for line in c.wrap(e.about, width, "note")[:2]:
            c.text(line, (x, y), "note", MUTED)
            y += 19
        if e.evo:
            solved, text = outcome(e.evo)
            y = r.bottom - 30
            if solved:
                c.icon("check", (x + 6, y + 10), 11, GOOD)
            else:
                c.circle(MUTED, (x + 6, y + 10), 4)
            c.text(text, (x + 20, y), "note", GOOD if solved else INK, width=width - 20)
        elif e.broken:
            c.text("It can't be opened. Nothing else is affected.", (x, r.bottom - 30), "note", CRITICAL,
                   width=width)


class Home:
    def __init__(self, app) -> None:
        self.app, self.cards, self.scroll, self.hidden = app, {}, 0, 0
        self.new = Button("Make your own", lambda: app.go(app.create), "primary", icon="plus", font="bold")
        self.mine = Button("Your evolutions", self._show_mine, "quiet")
        self.blank, self.mine_at = Rect(0, 0, 0, 0), 0

    def _show_mine(self) -> None:
        self.scroll = min(self.hidden, self.mine_at)

    def _cards(self, entries: list[Entry]) -> list[Card]:
        return [self.cards.setdefault(id(e), Card(e)) for e in entries]

    def update(self, seconds: float) -> None:
        w, h = self.app.canvas.size
        for card in self._cards(self.app.library.examples + self.app.library.saved):
            if card.rect.colliderect(Rect(0, 0, w, h)) or not card.rect.width:
                card.update(seconds)

    def handle(self, event) -> None:
        if event.type == pygame.MOUSEWHEEL:
            self.scroll = min(self.hidden, max(0, self.scroll - 60 * event.y))
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_DOWN, pygame.K_UP):
            step = 80 if event.key == pygame.K_DOWN else -80
            self.scroll = min(self.hidden, max(0, self.scroll + step))
        elif not self.new.handle(event) and not self.mine.handle(event) and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.blank.collidepoint(event.pos):
                self.app.go(self.app.create)
            for card in self._cards(self.app.library.examples + self.app.library.saved):
                if card.rect.collidepoint(event.pos) and not card.entry.broken:
                    self.app.open(card.entry)
                    return

    def draw(self, c: Canvas, mouse) -> None:
        w, h = c.size
        width = min(WIDEST, w - 2 * MARGIN)
        x, y = (w - width) // 2, 22 - self.scroll
        c.text(NAME, (x, y), "hero")
        c.text(TAGLINE, (x, y + 48), "strong")
        self.new.rect = Rect(x + width - self.new.wanted(c), y + 4, self.new.wanted(c), 42)
        self.new.draw(c, mouse)
        mine = self.mine.wanted(c) if self.app.library.saved else 0         # a short way past the ready-made ones
        self.mine.rect = Rect(self.new.rect.x - mine - 8, y + 4, mine, 42)
        if mine:
            self.mine.draw(c, mouse)
        y = c.paragraph("Machines that nobody designed. It starts with 100 random ones. The best are copied with small "
                        "random changes and tested again, generation after generation.",
                        (x, y + 80), min(width, 760)) + 20
        ready = self.app.library.examples
        y = self._section(c, mouse, "Explore a ready-made evolution", [e for e in ready if not e.hardship], x, y, width)
        y = self._section(c, mouse, "Shaped by hardship", [e for e in ready if e.hardship], x, y + 12, width,
                          note="After 60 generations. Each shows a typical result out of 8, not the best.")
        self.mine_at = int(y + 12 + self.scroll - 16)
        y = self._section(c, mouse, "Your evolutions", self.app.library.saved, x, y + 12, width, True,
                          "" if self.app.library.saved
                          else "None yet. The first one you start will appear here, and it saves itself.")
        self.hidden = max(0, int(y + self.scroll + 8 - h))
        self.scroll = min(self.scroll, self.hidden)
        scrollbar(c, Rect(0, 8, w, h - 16), self.hidden, self.scroll)

    def _section(self, c: Canvas, mouse, title: str, entries: list[Entry], x: int, y: int, width: int,
                 new: bool = False, note: str = "") -> int:
        columns = 3 if width >= 960 else 2
        if not entries and not new:
            return y
        c.text(title, (x, y), "title")
        y += 42
        if note:
            y = c.paragraph(note, (x, y - 6), width, "note", leading=20) + 10
        w = (width - GAP * (columns - 1)) // columns
        cards = self._cards(entries)
        for i in range(len(cards) + new):
            r = Rect(x + i % columns * (w + GAP), y + i // columns * (CARD + GAP), w, CARD)
            if i < len(cards):
                cards[i].rect = r
                if r.bottom > 0 and r.y < c.size[1]:
                    cards[i].draw(c, mouse)
                continue
            self.blank = r
            hot = c.glide("blank", c.over(r, mouse))
            c.panel(r, mix(PANEL, RAISED, 0.6 * hot), mix(GRID, ACCENT, hot))
            c.circle(mix(RAISED, ACCENT, hot), (r.centerx, r.y + 92), 28 + 3 * hot)
            c.icon("plus", (r.centerx, r.y + 92), 20 + 2 * hot, mix(ACCENT, ON_ACCENT, hot))
            c.text("Make your own", (r.centerx, r.y + 140), "strong", align="center")
            c.text("Pick a world and press Start.", (r.centerx, r.y + 168), "note", MUTED, "center")
        return y + -(-(len(cards) + new) // columns) * (CARD + GAP)


#: Every choice is safe: all combinations are valid worlds. (label, note, value)
GROUNDS = [(w.title, w.note, w.challenge) for w in WORLDS]
GRAVITIES = [("Moon", "1.6 m/s²", 1.62), ("Mars", "3.7 m/s²", 3.72), ("Earth", "9.8 m/s²", 9.81),
             ("Heavy", "20 m/s²", 20.0)]
GRIPS = [("Ice", "Very slippery", 0.1), ("Normal", "Firm footing", 0.6), ("Rubber", "Hardly slips", 1.0)]
CROWDS = [("Quicker, less variety", 0.5), ("The usual number", 1), ("Slower, more variety", 2)]      # times the usual


class Create:
    """Start a new evolution by picking from a few large choices."""

    def __init__(self, app) -> None:
        self.app, self.scroll, self.hidden = app, 0, 0
        self.ground, self.gravity, self.grip, self.crowd, self.luck = 0, 2, 1, 1, 1
        self.choices: list[tuple[Rect, str, int]] = []
        self.back = Button("Back", lambda: app.go(app.home), "quiet", icon="back")
        self.start = Button("Start evolving", self._start, "primary", icon="play", font="bold")
        self.seed = NumberField(lambda: self.luck, lambda n: setattr(self, "luck", n))
        self.shuffle = Button("Shuffle", self._shuffle)
        self.more = Button("All settings", self._more)
        self.viewer, self.shown = Viewer(), None

    def _crowds(self) -> list[tuple[str, str, int]]:
        usual = self.app.base.evolution.population
        return [(str(n), note, n) for note, times in CROWDS for n in (max(2, round(usual * times)),)]

    def config(self) -> ExperimentConfig:
        cfg = self.app.base.copy()
        enter(cfg, GROUNDS[self.ground][2])
        cfg.physics.gravity, cfg.physics.friction = GRAVITIES[self.gravity][2], GRIPS[self.grip][2]
        cfg.evolution.population, cfg.seed = self._crowds()[self.crowd][2], self.luck
        cfg.name = name_of(cfg)
        return cfg

    def _shuffle(self) -> None:
        self.luck = random.randint(1, 999)

    def _start(self) -> None:
        self.app.begin(self.config())
        self.app.go(self.app.explore)

    def _more(self) -> None:
        """Take these choices along to the Lab, where everything else can be set before the first generation."""
        self.app.begin(self.config(), run=False)
        self.app.go(self.app.laboratory)
        self.app.say("Your choices are set. Change anything else you like, then press Start.", 7)

    def update(self, seconds: float) -> None:
        now = (self.ground, self.gravity, self.grip, self.crowd, self.luck)
        if now != self.shown:                            # the first machine this evolution would build
            self.shown, cfg = now, self.config()
            self.viewer.show([Evolution(cfg).preview()], cfg)
        self.viewer.update(seconds)

    def handle(self, event) -> None:
        if event.type == pygame.MOUSEWHEEL:
            self.scroll = min(self.hidden, max(0, self.scroll - 60 * event.y))
        elif self.seed.handle(event):
            return
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self._start()
        elif any(b.handle(event) for b in (self.back, self.start, self.more, self.shuffle)):
            return
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for r, name, i in self.choices:
                if r.collidepoint(event.pos):
                    setattr(self, name, i)

    def draw(self, c: Canvas, mouse) -> None:
        w, h = c.size
        width = min(920, w - 2 * MARGIN)
        x, y = (w - width) // 2, 16 - self.scroll
        self.choices = []
        self.back.rect = Rect(x - 14, y, self.back.wanted(c), 42)
        self.back.draw(c, mouse)
        self.start.rect = Rect(x + width - self.start.wanted(c), y, self.start.wanted(c), 42)
        self.start.draw(c, mouse)
        self.more.rect = Rect(self.start.rect.x - 10 - self.more.wanted(c), y, self.more.wanted(c), 42)
        self.more.draw(c, mouse)
        c.text("Make your own evolution", (x, y + 48), "title")
        y += 88
        stage = Rect(x, y, width, max(130, min(420, h - 666)))
        self.viewer.draw(c, stage, plain=True)
        crowds = self._crowds()
        c.text(f"One of the {crowds[self.crowd][0]} random machines you would start with", (stage.x + 16, stage.y + 12), "note")
        y = stage.bottom + 16
        y = self._row(c, mouse, "Ground", "ground", GROUNDS[:2], x, y, width)
        y = self._row(c, mouse, "Hardship", "ground", GROUNDS[2:6], x, y, width, first=2)
        y = self._row(c, mouse, "", "ground", GROUNDS[6:], x, y - 4, width, first=6)
        y = self._row(c, mouse, "Gravity", "gravity", GRAVITIES, x, y, width)
        y = self._row(c, mouse, "Grip", "grip", GRIPS, x, y, width)
        y = self._row(c, mouse, "Machines", "crowd", crowds, x, y, width)
        c.text("Luck", (x, y + 3), "strong")
        word = c.text("Seed", (x + 86, y + 4), "body", MUTED)
        self.seed.rect = Rect(word.right + 10, y, self.seed.wanted(c), 32)
        self.seed.draw(c, mouse)
        self.shuffle.rect = Rect(self.seed.rect.right + 8, y, 84, 32)
        self.shuffle.draw(c, mouse)
        note = "Type any number. The same choices and seed always give the same evolution."
        left = self.shuffle.rect.right + 16
        lines = c.wrap(note, x + width - left, "note")
        for i, line in enumerate(lines):
            c.text(line, (left, y + 6 - 9 * (len(lines) - 1) + 19 * i), "note", MUTED)
        y += 48
        used, threads = self.app.lab.evaluator.workers, os.cpu_count() or 1
        c.text("This computer works everything out by itself" + (
            f", on {used} of its {threads} processor threads." if used < threads else "."), (x, y), "note", MUTED, width=width)
        self.hidden = max(0, int(y + 36 + self.scroll - h))
        self.scroll = min(self.scroll, self.hidden)
        scrollbar(c, Rect(0, 8, w, h - 16), self.hidden, self.scroll)

    def _row(self, c: Canvas, mouse, title: str, name: str, options, x: int, y: int, width: int,
             first: int = 0) -> int:
        c.text(title, (x, y + 16), "strong")
        n, left = len(options), x + 86
        each = (width - 86 - 10 * (n - 1)) // n
        for i, (label, note, _) in enumerate(options, first):
            r = Rect(left + (i - first) * (each + 10), y, each, 56)
            on = c.glide((name, i), getattr(self, name) == i)
            hot = c.glide((name, i, "hot"), c.over(r, mouse))
            c.panel(r, mix(PANEL, RAISED, max(on, 0.7 * hot)), mix(mix(GRID, STEEL, hot), ACCENT, on))
            c.text(label, (r.x + 14, r.y + 7), "bold", mix(mix(MUTED, INK, 0.6), INK, max(on, hot)), width=each - 44)
            c.text(note, (r.x + 14, r.y + 30), "small", MUTED, width=each - 18)
            if on > 0.1:
                c.icon("check", (r.right - 20, r.y + 18), 12 * on, ACCENT)
            self.choices.append((r, name, i))
        return y + 70
