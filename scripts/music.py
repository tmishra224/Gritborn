"""The music of the films, worked out note by note. film.py calls it.

Nothing here is a recording or anyone else's tune: every sound is computed from sine waves and noise, so the films can be
shown anywhere. The clip has one song from the first picture to the last: wooden bars, a bass, a held chord and light drums, 100
beats a minute, with one short tune that keeps coming back. It grows by adding players, never by getting louder all at once.
No effects, no sweeps, no rumble and no silences: the user disliked each of those. The players follow the picture as
musicians would: a chord when a scene begins, a note on every coloured word, bells at the finish line, and a climax when
the title falls into place. The hard worlds have nothing of their own: the user did not like it.

The tutorial has a song of its own (`smooth`), because people read while it plays: slower, softer and without drums. Chords
melt into each other, wooden bars walk through them, and the tune comes and goes. The same film always gets the same music.
"""
from __future__ import annotations

import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

RATE, TAU = 48000, 2 * np.pi
BEAT = 0.6                                                # the same as in film.py
BAR = 4 * BEAT
LOUDNESS, PEAK = -14.0, 0.785                             # in LUFS, as loud as clips usually are; true peaks stay under -1.5 dB
QUIET = -18.0                                             # the tutorial's: something to read by
BELLS = (72, 76, 79, 84, 88)                              # C E G C E, as MIDI notes

# The song, bar by bar: its chord, and how many play, from 0 (a last chord) to 6. The scenes begin at bars 0, 2, 5 and 8,
# 11 (the race; its goal is at 13), 14 (the hard worlds, one a bar from 15) and 21 (your turn). The name falls into place on 26.
CHORD = "Am F  Am F C  Am F G  C G Am  F G C  Am F Dm F E Am G  C G Am F G  C F/G C C".split()
PLAYERS = [int(c) for c in "11 222 333 444 555 5555555 66666 7750".replace(" ", "")]
CUTS, TITLE = (2, 5, 8, 11, 14, 21), 26

# Chords as MIDI notes: the bass, and what lies above it.
NOTES = {"Am": (45, (57, 60, 64, 71)), "F": (41, (57, 60, 65, 67)), "C": (48, (55, 60, 64, 74)), "G": (43, (55, 59, 62, 69)),
         "Dm": (50, (57, 62, 65, 72)), "E": (40, (56, 59, 64, 71))}

# The tune: a climb in one bar and its answer in the next, as (sixteenth of the bar, note). It leans on 3 + 3 + 4, which
# pulls forward, and has the same shape over every chord.
CLIMB = {"Am": ((0, 69), (3, 72), (6, 76), (10, 74), (12, 76)), "F": ((0, 69), (3, 72), (6, 77), (10, 76), (12, 77)),
         "C": ((0, 67), (3, 72), (6, 76), (10, 74), (12, 79)), "G": ((0, 67), (3, 71), (6, 74), (10, 72), (12, 79)),
         "Dm": ((0, 69), (3, 74), (6, 77), (10, 76), (12, 81)), "E": ((0, 68), (3, 71), (6, 76), (10, 74), (12, 76))}
ANSWER = {"Am": ((0, 81), (3, 79), (6, 76), (8, 72), (11, 74), (14, 76)), "F": ((0, 81), (3, 79), (6, 77), (8, 72), (11, 74), (14, 76)),
          "C": ((0, 79), (3, 76), (6, 74), (8, 72), (11, 74), (14, 76)), "G": ((0, 79), (3, 77), (6, 74), (8, 71), (11, 72), (14, 74))}

# Bars in which the tune is another one.
SPECIAL = {
    25: ((0, 79), (3, 77), (6, 74), *((8 + k, n) for k, n in enumerate((71, 72, 74, 76, 77, 79, 81, 83)))),      # a run up to the title
    26: ((0, 84), (3, 79), (6, 84), (10, 86), (12, 88)), 27: ((0, 89), (3, 84), (6, 81), (8, 83), (11, 86), (14, 83)),
    28: ((0, 84), (3, 79), (6, 76), (10, 74), (12, 72))}


# The tutorial's song. Neighbouring chords share most of their notes, and those are held, not struck again. No two notes of
# a bar lie a half step apart, which would grate.
SLOW = "C Am F G  C Am F Gs  C Em F G  Am F C G  C Am F Gs  C Em F G  Am Em F C  Dm Am F G  C Am F Gs  Am Em F Dm G".split()
VOICES = [int(c) for c in "0000 1111 1111 2222 0000 1111 2222 2222 0000 22222".replace(" ", "")]      # 1: the tune, 2: in octaves
HELD = {"C": (48, (55, 60, 62, 64)), "Am": (45, (55, 57, 60, 64)), "F": (41, (55, 57, 60, 64)), "G": (43, (55, 59, 62, 64)),
        "Gs": (43, (53, 57, 60, 62)), "Em": (40, (55, 59, 62, 64)), "Dm": (50, (55, 57, 60, 62))}
# As (eighth of the bar, note): a climb in one bar and its answer in the next, like the clip's tune.
ASK = {"C": ((0, 67), (2, 72), (4, 76)), "Am": ((0, 69), (2, 72), (4, 76)), "F": ((0, 72), (2, 76), (4, 79)),
       "Dm": ((0, 69), (2, 72), (4, 74)), "G": ((0, 71), (2, 74), (4, 79))}
REPLY = {"Am": ((0, 76), (3, 74), (4, 72)), "G": ((0, 74), (3, 76), (4, 71)), "Gs": ((0, 74), (3, 72), (4, 69)),
         "Em": ((0, 79), (3, 76), (4, 74)), "F": ((0, 76), (3, 74), (4, 72)), "C": ((0, 79), (3, 76), (4, 72)), "Dm": ((0, 76), (3, 72), (4, 74))}


def clock(seconds: float) -> np.ndarray:
    return np.arange(round(seconds * RATE)) / RATE


def pitch(note: float) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def soft(x: np.ndarray, attack: float = 0.002, release: float = 0.01) -> np.ndarray:
    """Without a click at either end."""
    a, r = max(1, round(attack * RATE)), max(1, round(release * RATE))
    x[:a] *= np.linspace(0, 1, a)
    x[-r:] *= np.linspace(1, 0, r)
    return x


def hiss(seconds: float, low: float, high: float, seed: int = 1) -> np.ndarray:
    """Noise between two pitches, the same every time."""
    n = round(seconds * RATE)
    f = np.fft.rfftfreq(n, 1 / RATE)
    x = np.fft.irfft(np.fft.rfft(np.random.default_rng(seed).standard_normal(n)) / (1 + (low / np.maximum(f, 1)) ** 4) / (1 + (f / high) ** 4), n)
    return x / np.abs(x).max()


# -- instruments. Each gives one sound, about as loud as 1 -----------------------------------------------------

@lru_cache(None)
def marimba(note: int) -> np.ndarray:
    f, t = pitch(note), clock(1.3)
    ring = 0.42 * (440 / f) ** 0.45
    return soft(sum(a * np.sin(TAU * m * f * t) * np.exp(-t / (d * ring)) for m, a, d in ((1, 0.8, 1), (3.93, 0.24, 0.28), (9.2, 0.08, 0.08))))


@lru_cache(None)
def bell(note: int) -> np.ndarray:
    f, t = pitch(note), clock(2.6)
    parts = ((1, 1.0, 1.0), (2.0, 0.45, 0.7), (3.01, 0.22, 0.45), (5.4, 0.10, 0.18))
    return soft(0.6 * sum(a * np.sin(TAU * m * f * t) * np.exp(-t / d) for m, a, d in parts), release=0.2)


@lru_cache(None)
def bass(note: int, seconds: float) -> np.ndarray:
    """A plucked string. Round, with little above it, so that it never growls."""
    f, t = pitch(note), clock(seconds)
    return soft(sum(np.sin(TAU * n * f * t) / n ** 1.6 * np.exp(-t * (1.0 + 2.2 * n)) for n in range(1, 6)), 0.005, 0.05)


@lru_cache(None)
def keys(note: int) -> np.ndarray:
    """A soft piano, more felt than hammer."""
    f, t = pitch(note), clock(3.0)
    return soft(sum(a * np.sin(TAU * m * f * t) * np.exp(-t / d) for m, a, d in ((1, 0.8, 1.1), (2, 0.2, 0.6), (3, 0.06, 0.3))), 0.012, 0.5)


@lru_cache(None)
def pad(notes: tuple[int, ...], seconds: float, rise: float = 0.12, fall: float = 0.5) -> np.ndarray:
    """A held chord, in stereo: every note three times, slightly out of tune with itself."""
    t = clock(seconds + fall)
    ears = (sum(np.sin(TAU * n * pitch(note + cents / 100 * side) * t + 1.7 * i + 2.1 * j + 0.9 * side * n) / n ** 2.2
                for i, note in enumerate(notes) for j, cents in enumerate((-6, 1, 7)) for n in range(1, 6)) for side in (-1, 1))
    return np.stack([soft(x / 9, rise, fall) for x in ears])


@lru_cache(None)
def drum(high: float, low: float, drop: float, ring: float) -> np.ndarray:
    """A skin whose pitch falls from `high` to `low`."""
    t = clock(6 * ring)
    return soft(np.sin(TAU * np.cumsum(low + (high - low) * np.exp(-t / drop)) / RATE) * np.exp(-t / ring), 0.001, 0.05)


@lru_cache(None)
def tick(seconds: float, ring: float) -> np.ndarray:
    return soft(hiss(seconds, 6500, 14000) * np.exp(-clock(seconds) / ring), 0.001)


@lru_cache(None)
def clap() -> np.ndarray:
    t = clock(0.28)
    return soft(hiss(0.28, 900, 6500, 2) * sum(np.where(t >= d, np.exp(-np.maximum(t - d, 0) / k), 0)
                                               for d, k in ((0, 0.006), (0.011, 0.006), (0.022, 0.055))))


# -- the band ----------------------------------------------------------------------------------------------

class Mix:
    def __init__(self, seconds: float) -> None:
        self.n = round(seconds * RATE)
        self.dry, self.room = np.zeros((2, self.n)), np.zeros((2, self.n))

    def add(self, x: np.ndarray, at: float, level: float, side: float = 0.0, room: float = 0.0) -> None:
        """`side` is -1 for left to 1 for right, `room` how much of it is heard with an echo."""
        i = max(0, round(at * RATE))
        x = np.atleast_2d(x)[:, :max(0, self.n - i)] * level * 1.414
        x = x * np.array([[np.cos((side + 1) * np.pi / 4)], [np.sin((side + 1) * np.pi / 4)]])
        self.dry[:, i:i + x.shape[1]] += x
        self.room[:, i:i + x.shape[1]] += room * x

    def finish(self) -> np.ndarray:
        t = clock(1.6)
        size, out = 1 << int(np.ceil(np.log2(self.n + len(t)))), []
        for ear in (0, 1):
            walls = hiss(1.6, 250, 5000, 3 + ear) * np.exp(-t / 0.38) * (t > 0.012)
            out.append(np.fft.irfft(np.fft.rfft(self.room[ear], size) * np.fft.rfft(walls / np.sqrt((walls ** 2).sum()), size), size)[:self.n])
        return self.dry + 0.5 * np.stack(out)


def band(seconds: float, words=()) -> np.ndarray:
    """The song without the finish line. `words` are the seconds at which one is struck."""
    m, rng = Mix(seconds), np.random.default_rng(5)
    kick, low = drum(165, 47, 0.028, 0.13), drum(170, 95, 0.05, 0.12)
    human = lambda: 1 + 0.12 * (rng.random() - 0.5)       # nobody strikes twice in quite the same way,
    late = lambda: 0.006 * rng.random()                   # or quite on time
    for b, (name, much) in enumerate(zip(CHORD, PLAYERS)):
        at, parts = b * BAR, name.split("/")
        last = b == len(CHORD) - 1
        for k, chord in enumerate(parts):                 # what lies under everything
            root, notes = NOTES[chord]
            long, start = BAR / len(parts), at + k * BAR / len(parts)
            m.add(pad(notes, long if not last else 1.6), start, 0.20, room=0.3)
            m.add(pad((root + 12,), long if not last else 1.6), start, 0.16)
        if b in CUTS:                                     # a scene begins: a chord, struck from below, and a bell
            root, notes = NOTES[parts[0]]
            for k, note in enumerate((root + 12, *sorted(n + 12 for n in notes[:3]))):
                m.add(marimba(note), at + 0.016 * k, 0.24, -0.3 + 0.2 * k, 0.4)
            m.add(bell(notes[2] + 12), at, 0.07, 0.2, 0.6)
        if b == TITLE:                                    # the climax: everybody, with the bells of the finish line
            for k, note in enumerate((48, 55, 60, 64, 67, 72, 76, 79)):
                m.add(marimba(note), at + 0.010 * k, 0.34, -0.5 + 0.14 * k, 0.5)
            for k, note in enumerate(BELLS):
                m.add(bell(note), at + k * BEAT / 8, 0.20, -0.5 + 0.25 * k, 0.7)
            m.add(bass(48, 0.9), at, 0.35)
            m.add(tick(1.8, 0.42), at, 0.07, 0.1, 0.4)
        lead = 8 if b + 1 == TITLE else 13 if b + 1 in CUTS else 16
        for s in range(lead, 16):                         # hands on a drum lead into every scene
            m.add(low, at + s * BEAT / 4 + late(), (0.10 + 0.20 * (s - lead + 1) / (16 - lead)) * human(), 0.4 if s % 2 else -0.3, 0.25)
        if last:                                          # everybody together, once
            m.add(bass(48, 1.6), at, 0.42)
            m.add(kick, at, 0.45)
            for k, note in enumerate((60, 64, 67, 72, 76, 84)):
                m.add(marimba(note), at + 0.028 * k, 0.40, -0.4 + 0.16 * k, 0.5)
            break
        for s in range(16):                               # in sixteenths
            root, notes = NOTES[parts[s * len(parts) // 16]]
            beat, part, t = s // 4, s % 4, at + s * BEAT / 4
            figure = sorted(n + 12 for n in notes)        # wooden bars, running all the time
            note = figure[(part + 2 * (beat % 2)) % 4]
            m.add(marimba(note), t + late(), (0.13 if s in (0, 3, 6, 8, 11, 14) else 0.085) * human(), 0.55 * (-1) ** s, 0.5)
            if part == 0 and (much >= 2 or beat % 2 == 0):
                m.add(kick, t, 0.62 if much >= 2 else 0.45)
            if part == 2 or part == 0 and much >= 3:      # the bass walks in eighths, and leaps an octave now and then
                m.add(bass(root + (12 if s in (6, 14) else 0), 0.28), t + late() / 2, 0.40 * human())
            elif part == 0:
                m.add(bass(root, 0.28), t, 0.40)
            if part == 2:
                m.add(tick(0.05, 0.012) if much < 3 else tick(0.16, 0.040), t, 0.115 * human(), 0.3)
            if part % 2 and much >= 2:                    # a shaker
                m.add(tick(0.05, 0.009), t + late(), (0.045 + 0.008 * much) * human(), -0.35)
            if part == 0 and beat % 2 and much >= 4:
                m.add(clap(), t, 0.18 * human(), 0.1, 0.3)
            if much >= 5 and s in (3, 6, 11, 14) and s < lead:         # hand drums, between the beats
                m.add(low, t + late(), 0.24 * human(), 0.45 if s % 2 else -0.3, 0.25)
            if much >= 7 and s in (3, 6, 10, 12):         # and the chord on every push
                for k in range(3):
                    m.add(marimba(notes[k] + 12), t + 0.008 * k, 0.14 * human(), -0.4 + 0.4 * k, 0.4)
        tune = SPECIAL.get(b) or (CLIMB if b % 2 == 0 else ANSWER)[name]
        for k, (s, note) in enumerate(tune):
            quick = any(0 < other - s < 1 for other, _ in tune)        # on the way to another note, which is the one that counts
            goal = any(0 < s - other < 1 for other, _ in tune) and not quick
            t = at + s * BEAT / 4 + (0 if quick or goal else late())
            hard = human() * (0.62 if quick else 1.3 if goal else 1.08 if s == 0 else 1)
            m.add(marimba(note), t, 0.36 * hard, min(0.6, max(-0.6, (note - 74) / 20)), 0.35)
            if note > 64:
                m.add(marimba(note - 12), t, 0.44 * hard, -0.1, 0.2)
            if much >= 6:                                 # the brightest part: the tune shines an octave higher
                m.add(marimba(note + 12), t, 0.03 * hard, 0.3, 0.5)
                m.add(bell(note), t, 0.013 * hard, -0.3, 0.6)
    for t in words:                                       # the top of the chord
        name = CHORD[int(t / BAR + 1e-6)].split("/")
        note = NOTES[name[int(t % BAR * len(name) / BAR)]][1][2] + 12
        m.add(marimba(note), t, 0.26, 0.25, 0.5)
        m.add(bell(note), t, 0.06, 0.25, 0.7)
    return darker(m.finish(), 1.7)


def darker(x: np.ndarray, much: float) -> np.ndarray:
    """High notes soon take all the space: turn them down, by up to `much` dB."""
    n = handy(x.shape[1])
    f = np.fft.rfftfreq(n, 1 / RATE)
    return np.fft.irfft(np.fft.rfft(x, n) * 10 ** (-much / 20 * f ** 2 / (f ** 2 + 1000 ** 2)), n)[:, :x.shape[1]]


@lru_cache(None)
def handy(n: int) -> int:
    """The next length that has no prime factor above 5. Transforms of other lengths take up to ten times as long."""
    while True:
        rest = n
        for p in (2, 3, 5):
            while rest % p == 0:
                rest //= p
        if rest == 1:
            return n
        n += 1


def heard(x: np.ndarray) -> np.ndarray:
    """What the ear makes of it, as in ITU-R BS.1770: highs count for more, and the lowest lows for nothing."""
    n = handy(x.shape[1])
    z = np.exp(-1j * TAU * np.fft.rfftfreq(n, 1 / RATE) / RATE)
    shelf = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z ** 2) / (1 - 1.69065929318241 * z + 0.73248077421585 * z ** 2)
    floor = (1 - 2 * z + z ** 2) / (1 - 1.99004745483398 * z + 0.99007225036621 * z ** 2)
    return np.fft.irfft(np.fft.rfft(x, n) * shelf * floor, n)[:, :x.shape[1]]


def loudness(x: np.ndarray) -> float:
    """In LUFS. Silence does not count."""
    power = np.cumsum(np.pad(heard(x) ** 2, ((0, 0), (1, 0))), axis=1).sum(0)
    wide, step = round(0.4 * RATE), round(0.1 * RATE)
    if len(power) <= wide:
        return -99.0
    blocks = (power[wide::step] - power[:-wide:step]) / wide
    level = lambda b: -0.691 + 10 * np.log10(b.mean() + 1e-12)
    blocks = blocks[-0.691 + 10 * np.log10(blocks + 1e-12) > -70]
    return level(blocks[-0.691 + 10 * np.log10(blocks) > level(blocks) - 10]) if len(blocks) else -99.0


def ride(x: np.ndarray, bar: float, wish: np.ndarray) -> np.ndarray:
    """A hand on the volume: every bar gets the level it is wished to have, in dB, however many are playing."""
    size, n = round(bar * RATE), len(wish)
    gain = wish - 10 * np.log10((heard(x)[:, :n * size].reshape(2, n, size) ** 2).mean((0, 2)))
    gain[-1] = gain[-2]                                   # the last chord dies away as it likes
    at = np.arange(n) * size + np.array([[0], [size - 0.25 * RATE]])                       # it moves just before a new bar
    return x * 10 ** (np.interp(np.arange(x.shape[1]), at.T.ravel(), np.repeat(gain, 2)) / 20)


def limit(x: np.ndarray) -> np.ndarray:
    """Turn it down for a moment wherever it would get louder than PEAK."""
    size, reach = RATE // 1000, 24                         # looked at in steps of 1 ms
    n = -(-x.shape[1] // size)
    high = np.pad(np.abs(x).max(0), (0, n * size - x.shape[1])).reshape(n, size).max(1)
    need = np.pad(np.minimum(1, PEAK / np.maximum(high, 1e-9)), 2 * reach + 1, mode="edge")
    least = np.lib.stride_tricks.sliding_window_view(need, 2 * reach + 3).min(1)
    bell = np.hanning(2 * reach + 1)
    gain = np.convolve(least, bell / bell.sum(), "valid")
    middle = (np.arange(len(gain)) - (len(gain) - n) / 2 + 0.5) * size
    return x * np.interp(np.arange(x.shape[1]), middle, gain)


def compose(seconds: float, moments=()) -> np.ndarray:
    """The song for a film in which (second, "word" or "goal") happens. Left and right, -1 to 1."""
    if abs(seconds - len(CHORD) * BAR) > 1e-6 or len(PLAYERS) != len(CHORD):
        raise ValueError(f"the song lasts {len(CHORD) * BAR:.1f} s and the film {seconds:.1f} s")
    n = len(CHORD)                                        # from bar to bar it may only grow a little
    wish = np.interp(np.arange(n), (0, 11, TITLE - 2, TITLE - 1, TITLE, TITLE + 1, n - 2), (-2.5, 0, 0, 0.6, 2.5, 1.5, 0))
    return finished(ride(band(seconds, [t for t, kind in moments if kind == "word"]), BAR, wish), moments, LOUDNESS, 0.17)


def smooth(seconds: float, last: float, moments=()) -> np.ndarray:
    """The song for a film to read along with. It comes to rest at the second `last`, and dies away until the end."""
    m, rng, bar = Mix(seconds), np.random.default_rng(5), last / len(SLOW)
    human = lambda: 1 + 0.12 * (rng.random() - 0.5)
    late = lambda: 0.012 * rng.random()
    chords = [HELD[name] for name in SLOW] + [(48, (55, 60, 64, 67))]
    for note in {n for _, notes in chords for n in notes}:                    # every voice is held for as long as it is needed
        there = [note in notes for _, notes in chords] + [False]
        for a in (b for b, on in enumerate(there) if on and not (b and there[b - 1])):
            z = there.index(False, a)
            end = z == len(there) - 1
            m.add(pad((note,), last - a * bar + 1.5 if end else (z - a) * bar, 1.0 if a else 0.4, 3.0 if end else 1.2),
                  max(0, a * bar - 0.4), 0.16, room=0.4)
    for b, (root, notes) in enumerate(chords[:-1]):
        at, much = b * bar, VOICES[b]
        m.add(pad((root + 12,), bar, 0.3, 0.6), at, 0.10)
        for s, note in ((0, root), (4, root), (7, root + 12)):
            m.add(bass(note, 1.4), at + s * bar / 8 + late(), (0.34 if s == 0 else 0.20) * human())
        figure = sorted(n + 12 for n in notes)            # wooden bars, walking up and down the chord
        for s, k in enumerate((0, 1, 2, 3, 2, 1, 2, 3) if b % 2 == 0 else (1, 2, 3, 2, 1, 0, 1, 2)):
            m.add(marimba(figure[k]), at + s * bar / 8 + late(), (0.13 if s % 4 == 0 else 0.095) * human(), 0.45 * (-1) ** s, 0.6)
        for s, note in (ASK if b % 2 == 0 else REPLY)[SLOW[b]] if much else ():
            t, hard = at + s * bar / 8 + late(), human()
            m.add(marimba(note), t, 0.17 * hard, 0.15, 0.5)
            m.add(keys(note), t, 0.13 * hard, 0.0, 0.5)
            if much > 1:
                m.add(keys(note - 12), t, 0.12 * hard, -0.15, 0.4)
    m.add(bass(48, 2.5), last, 0.24)                      # the last chord, from the bottom up
    for k, note in enumerate((48, 55, 60, 64, 67, 72, 76)):
        for sound, level in ((marimba, 0.09), (keys, 0.07)):
            m.add(sound(note), last + 0.07 * k, level, -0.4 + 0.13 * k, 0.6)
    x = ride(darker(m.finish(), 2.0), bar, np.array([0.0 if much else -1.2 for much in VOICES]))
    return finished(x, moments, QUIET, 0.08, 1.0)


def finished(x: np.ndarray, moments, loud: float, bells: float, fade: float = 0.4) -> np.ndarray:
    """With bells at every finish line, `loud` as a whole, and quiet at the very end."""
    x = x * 10 ** ((loud - loudness(x)) / 20)
    for goal in [t for t, kind in moments if kind == "goal"]:
        m = Mix(x.shape[1] / RATE)
        for k, note in enumerate(BELLS):                  # climbing from left to right
            for sound in (bell, marimba):
                m.add(sound(note), goal + k * BEAT / 8, bells, -0.5 + 0.25 * k, 0.7)
        x += m.finish()
    x *= np.minimum(1, (len(x[0]) - 1 - np.arange(len(x[0]))) / (fade * RATE))
    out, gain = x, 1.0
    for _ in range(4):
        gain *= 10 ** ((loud - loudness(out)) / 20)
        out = limit(x * gain)
    return out


def write(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(x.T, -1, 1) * 32767).astype("<i2").tobytes())
