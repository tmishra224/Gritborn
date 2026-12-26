"""Drives the real window through SDL's dummy video driver. Used by the window tests."""
import hashlib
import os
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from mechgenesis.visualization.app import App
from mechgenesis.visualization.widgets import Button


def launch(runs, examples, cfg=None, size=(1480, 900), **more):
    return App(cfg, workers=1, size=size, runs=str(runs), examples=examples, **more)


def click(app, rect):
    k = app.canvas.scale
    pos = tuple(v * k for v in pygame.Rect(rect).center)
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        app.handle(pygame.event.Event(kind, button=1, pos=pos))


def key(app, k):
    app.handle(pygame.event.Event(pygame.KEYDOWN, key=k))


def press(app, label):
    """Click a setting, scrolling down to it first as a person would."""
    lab = app.laboratory
    lab.side, lab.settings_scroll = "Controls", lab.settings_hidden
    app.frame(0.01)
    b = button(lab.new_buttons, label)
    assert lab.settings_area.contains(b.rect)
    click(app, b.rect)


def wait(app, condition):
    end = time.time() + 20
    while not condition():
        assert time.time() < end, app.lab.message
        app.frame(1 / 60)
        time.sleep(0.005)
    assert not app.lab.failed, app.lab.message


def idle(app):
    wait(app, lambda: not app.lab.busy and not app.lab.running and app.lab._commands.empty()
         and not app.opening)


def button(buttons, label):
    return next(b for b in buttons if b.text == label)


def digest(folder):
    return {p.name: hashlib.sha1(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()}


def open_example(app, i=0):
    card = app.home._cards(app.library.examples)[i]
    click(app, card.rect)
    wait(app, lambda: app.viewer.trials and app.selection)


def buttons_of(screen) -> list[Button]:
    if hasattr(screen, "_controls"):
        return screen._controls()
    found = [v for v in vars(screen).values() if isinstance(v, Button)]
    for v in vars(screen).values():
        if isinstance(v, list):
            found += [b for b in v if isinstance(b, Button)]
    return found
