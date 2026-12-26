"""The films show the real program, so a change to the program must not break them unnoticed."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path

import pygame
import pytest

os.environ.setdefault("DRAFT", "1")                       # quicker, with rougher edges
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import film
import lettering
import music
import numpy as np


@pytest.mark.parametrize("size", [film.WIDE, film.TALL])
@pytest.mark.parametrize("scene", [film.opening, film.title, film.hundred, film.testing, film.copying, film.race,
                                   film.ending, film.cover])
def test_every_scene_shows_something(scene, size):
    pygame.init()
    page = film.Page(size)
    for _ in islice(scene(page, 4.0), 0, 40):
        pass
    small = pygame.transform.smoothscale(page.surface, (54, 54))
    assert len({tuple(small.get_at((x, y))[:3]) for x in range(54) for y in range(54)}) > 20


def test_the_numbers_on_screen_are_those_of_the_evolution():
    """The film tells the story of one change. It has to be true."""
    evo = film.example("first-steps")
    parent, child = evo.lineage.records[73], evo.lineage.records[216]
    assert child.parents == [73] and [name for name, _ in child.mutations] == ["dimensions"]
    assert "width 0.044 -> 0.035" in child.mutations[0][1]
    assert (round(parent.displacement, 1), round(child.displacement, 1)) == (0.9, 3.9)
    assert film.Evolution(evo.cfg.copy())._founders()[72].genome == parent.genome


@pytest.mark.parametrize("move", lettering.MOVES)
def test_every_word_comes_to_rest_and_can_be_read(move):
    text = "biomechanical"
    for i in range(len(text)):
        assert lettering.pose(move, -0.01, text, i) is None
        a, b = lettering.pose(move, 1.6, text, i), lettering.pose(move, 1.6, text, i)
        later = lettering.pose(move, 3.0, text, i)
        assert a == b and a.alpha == 1
        assert abs(a.x - later.x) < 0.5 and abs(a.y - later.y) < 0.5 and abs(a.turn - later.turn) < 0.5
        assert abs(later.x) < 6 and abs(later.y) < 18 and abs(later.turn) < 5 and later.tall > 0.7


def test_the_clip_notes_what_the_music_follows():
    scenes = [scene for scene, _ in film.FILMS["clip"][2]]

    def noted(scene, frames=None):
        cues = []
        for _ in islice(film.shots("clip", scenes.index(scene), cues), frames):
            pass
        return cues
    assert noted(film.opening, 1) == [(3.6, "word")]                        # when the last letter of "evolved" is right
    assert [(kind, round(at, 1)) for at, kind in noted(film.race)] == [("goal", 4.8)]
    assert noted(film.ending, 200) == [(6.6, "word"), (1.5, "word"), (2.1, "word")]


def test_a_word_evolves_and_what_is_right_survives():
    pygame.init()
    page = film.Page(film.TALL, True)
    word, twin = (film.Evolving(page, "evolved.", 112, 2.25) for _ in range(2))
    right = [[tuple(color) == film.ACCENT and not turn and not up for *_, color, turn, up in row] for row in word.rows]
    assert not any(right[0] + right[1]) and all(right[-1])
    assert all(sum(b) == sum(a) + 1 and all(y for x, y in zip(a, b) if x) for a, b in zip(right[1:], right[2:]))
    assert all((a[0].shape == b[0].shape and (a[0] == b[0]).all()) for r, s in zip(word.rows, twin.rows) for a, b in zip(r, s))
    wide = [row[-1][2] + row[-1][0].shape[0] / page.scale for row in word.rows]
    assert wide[-1] == max(wide) > 1.8 * wide[0] and 40 + wide[-1] + 90 < page.size[0]


def test_the_stamp_hits_on_the_last_note_and_stays_in_the_picture():
    pygame.init()
    page, seconds = film.Page(film.TALL, True), film.FILMS["clip"][2][-1][1]
    stamp = film.Stamp(page, "FREE ON GITHUB", seconds - music.BAR)
    start = sum(s for _, s in film.FILMS["clip"][2][:-1])
    assert abs(start + stamp.lands - (len(music.CHORD) - 1) * music.BAR) < 1e-6
    assert stamp.jolt(stamp.lands - 0.01) == 0 and stamp.jolt(stamp.lands) > 5 and abs(stamp.jolt(stamp.lands + 0.6)) < 0.01

    def drawn(t):
        page.surface.fill((0, 0, 0))
        stamp.draw(t, page.size[0] / 2, 812)
        return pygame.mask.from_threshold(page.surface, film.ACCENT, (60, 60, 60)).get_bounding_rects()
    assert not drawn(stamp.lands - 0.11)
    box = drawn(stamp.lands)[0].unionall(drawn(stamp.lands))
    assert page.surface.get_rect().inflate(-30, -30).contains(box) and box.top > 728 * page.scale


def test_the_machine_stays_in_its_place_from_one_world_to_the_next():
    pygame.init()
    page, before, spots = film.Page(film.TALL, True), None, []
    w, h = page.size
    for name in ("first-steps", "moon-walk"):
        evo = film.example(name)
        before = held = film.Held(evo.champion().genome, evo.cfg, 1.5, 1.0, before)
        for _ in range(30):
            held.update(1 / film.FPS)
            held.hold(page, film.Rect(0, 0, w, h), 270, 720, 150)
            trial = held.trials[0]
            x, ground = trial.com()[0], trial.scenario.terrain.height(trial.com()[0])
            spots.append((w / 2 + (x - held.camera[0]) * held.scale,
                          270 + 0.62 * (h - 270) - (ground - held.camera[1]) * held.scale))
    assert all(abs(x - w / 2) < 40 and abs(y - 720) < 12 for x, y in spots)


def test_the_music_is_one_even_song_that_follows_the_picture():
    scenes = film.FILMS["clip"][2]
    starts = [round(sum(s for _, s in scenes[:i]), 3) for i in range(len(scenes) + 1)]
    seconds, moments = starts[-1], [(31.18, "goal"), (21.0, "word")]
    title = music.TITLE * music.BAR
    cuts = {*starts[1:-2], starts[2] + 12 * film.BEAT}                      # the scene of parent and child has a cut of its own
    assert {round(b * music.BAR, 3) for b in music.CUTS} == {round(t, 3) for t in cuts} and abs(starts[-2] + film.BEAT - title) < 1e-6
    with ThreadPoolExecutor(3) as pool:
        plain, x, again = pool.map(lambda m: music.compose(seconds, m), ((), moments, moments))
    assert (x == again).all()                                               # the same every time
    assert x.shape == (2, round(seconds * music.RATE)) and abs(x).max() <= music.PEAK + 1e-6
    assert abs(music.loudness(x) - music.LOUDNESS) < 0.5 and abs(x[:, -1]).max() < 1e-6

    def strong(sound, a, b):
        return 20 * np.log10(np.sqrt((sound[:, round(a * music.RATE):round(b * music.RATE)] ** 2).mean()))
    bars = [strong(plain, at, at + music.BAR) for at in np.arange(0, seconds - 1.5 * music.BAR, music.BAR)]
    assert max(abs(a - b) for a, b in zip(bars, bars[1:])) < 2              # never suddenly loud
    assert min(strong(plain, at, at + 0.15) for at in np.arange(0, 69, 0.15)) > -32       # and never silent
    assert max(bars) == bars[music.TITLE] and strong(plain, title, title + 0.5) > strong(plain, title - 0.6, title) + 0.5
    assert 2 < strong(x, 31.2, 31.8) - strong(plain, 31.2, 31.8) < 6
    assert abs((x - plain)[:, round(20.5 * music.RATE):round(20.99 * music.RATE)]).max() < 0.1 < abs((x - plain)[:, 21 * music.RATE:round(21.2 * music.RATE)]).max()
    with pytest.raises(ValueError):
        music.compose(seconds + 1)


def test_the_tutorial_has_smooth_music():
    last, moments = 41.0, [(14.25, "goal"), (45.0, "end")]                  # the same song in a third of the time
    with ThreadPoolExecutor(3) as pool:
        plain, x, again = pool.map(lambda m: music.smooth(45.0, last, m), ((), moments, moments))
    assert (x == again).all() and x.shape == (2, 45 * music.RATE) and abs(x).max() <= music.PEAK + 1e-6
    assert abs(music.loudness(x) - music.QUIET) < 0.5 and abs(x[:, -1]).max() < 1e-6
    strong = lambda sound, a, b: 20 * np.log10(np.sqrt((sound[:, round(a * music.RATE):round(b * music.RATE)] ** 2).mean()))
    bars = [strong(plain, at, at + 1) for at in range(42)]
    assert max(abs(a - b) for a, b in zip(bars, bars[1:])) < 2              # never suddenly loud
    assert min(strong(plain, at, at + 0.15) for at in np.arange(0, last + 1, 0.15)) > -34                   # and never silent
    assert 0.5 < strong(x, 14.3, 15) - strong(plain, 14.3, 15) < 5          # bells at the finish line
    for b, name in enumerate(music.SLOW):                                   # nothing in a bar grates
        root, notes = music.HELD[name]
        tune = (music.ASK if b % 2 == 0 else music.REPLY)[name]             # and there is a tune for every chord, where it falls
        every = {root, root + 12, *notes, *(n + 12 for n in notes), *(n for _, n in tune)}
        assert not any(n + 1 in every for n in every)


def test_the_hand_can_use_the_window():
    pygame.init()
    page = film.Page(film.WIDE)
    hand = film.Hand(page)
    try:
        assert not hand.app.library.saved
        hand.tell("A caption", "and a note")
        for _ in hand.click(lambda: hand.app.home.new.rect, 0.1):
            pass
        assert hand.app.screen is hand.app.create
        for _ in hand.click(lambda: hand.app.create.seed.rect, 0.1):
            pass
        for _ in hand.type("77"):
            pass
        assert hand.app.create.luck == 77
    finally:
        hand.close()
