"""The simple view of one evolution: a stage, a timeline, and plain facts about the machine on show."""
from __future__ import annotations

import math
from collections import Counter

import pygame

from ..core.worlds import amount, endless, measure
from ..storage.library import settled
from .widgets import (ACCENT, BACKGROUND, CRITICAL, GOOD, INK, LINE, MUTED, PANEL, RAISED, STEEL, Button,
                      Canvas, Rect, mix, tray)

PAD, SIDE, WIDE = 14, 300, 1000          # below WIDE, the side panel becomes a strip under the stage
TOP, TIMELINE, STRIP = 60, 150, 62
TOUR_STOPS, TOUR_SPEED, TOUR_SECONDS = 8, 5.0, 7.0

#: What each mutation operator does, in words that need no explanation.
CHANGES = {
    "dimensions": "size of a bar", "material": "material of a bar", "controller": "rhythm of a motor",
    "actuator": "drive of a joint", "component": "bar added or removed", "attachment": "way bars are joined",
    "duplication": "bar copied", "expression": "bar switched on or off", "reflex": "wiring of a sensor",
}


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def ending(trial) -> tuple[bool, str]:
    """How a replay ended, in plain words."""
    d = amount(trial.cfg, trial.displacement())
    if trial.success:
        return True, f"Reached the goal in {trial.time:.1f} seconds"
    if not trial.valid:
        return False, "It broke the laws of physics, so this test does not count"
    if trial.challenge.vertical:
        return False, f"Its best jump: {d}"
    return False, {"left the arena": "It went the wrong way",
                   "fell": f"It fell into a canyon after {d}",
                   "stuck": f"It got stuck after {d}",
                   "energy exhausted": f"Battery empty after {d}"}.get(
                       trial.reason, f"Time is up. It got {d}")


class Explore:
    def __init__(self, app) -> None:
        self.app, v = app, app.viewer
        self.stage = self.plot = self.strip = Rect(0, 0, 0, 0)
        self.scrubbing = self.panning = False
        self.tour: list[int] = []                     # generations still to be shown
        self.tour_time = 0.0
        self.back = Button("All evolutions", lambda: app.go(app.home), "quiet", icon="back", font="strong")
        self.lab = Button("All settings", lambda: app.go(app.laboratory))
        self.evolve = Button(lambda: "Pause" if app.lab.running else "Start" if app.evo.generation < 0
                             else "Evolve further", self._evolve, "primary",
                             icon=lambda: "pause" if app.lab.running else "play")
        self.pause = Button("", self._toggle, icon=lambda: "pause" if v.playing else "play")
        self.speeds = [Button(f"{s}×", lambda s=s: setattr(v, "speed", float(s)),
                              active=lambda s=s: v.speed == s) for s in (1, 2, 5)]
        # Joined into one: from the very beginning, or on from the generation on show.
        self.watch = Button("Watch it evolve", lambda: self._start_tour(0), icon="play", corners="left")
        self.carry_on = Button(self._carry_on_label, self._toggle_tour, corners="right",
                               icon=lambda: "pause" if self.tour else "play",
                               enabled=lambda: bool(self.tour or self._ahead()))
        self.roomy = True                             # whether that second button has room for words
        self.previous = Button("", lambda: self._winner(-1), "segment", icon="back")
        self.next = Button("", lambda: self._winner(1), "segment", icon="next")
        self.parent = Button("See its parent", self._show_parent, icon="next")
        self.best = Button("Back to best", self._show_best)

    # -- actions ------------------------------------------------------------------------

    def _evolve(self) -> None:
        self.stop_tour()
        lab = self.app.lab
        if lab.running:
            lab.pause()
        else:
            self.app.auto, self.app.selected_generation = True, None
            lab.start()

    def _toggle(self) -> None:
        self.app.viewer.playing = not self.app.viewer.playing

    def _show_best(self) -> None:
        self.stop_tour()
        self.app.show_best()

    def _show_parent(self) -> None:
        self.stop_tour()
        s = self.app.selection
        if s and s.record.parents:
            self.app.select(s.record.parents[0])

    def _winners(self) -> list[int]:
        """Generations in which a new machine took the lead, the first included."""
        champions = self.app.evo.champions
        return [g for g in range(len(champions)) if g == 0 or champions[g] != champions[g - 1]]

    def _winner(self, step: int) -> None:
        self.stop_tour()
        now, winners = self.app.generation, self._winners()
        found = [g for g in winners if (g < now if step < 0 else g > now)]
        if found:
            self.app.select_generation(found[-1] if step < 0 else found[0])

    def _carry_on_label(self) -> str:
        return "" if not self.roomy else "Pause" if self.tour else "From here"

    def _ahead(self) -> bool:
        """Whether a later generation has a better machine than the one on show."""
        winners = self._winners()
        return bool(winners) and winners[-1] > self.app.generation

    def _toggle_tour(self) -> None:
        if self.tour:
            self.stop_tour()                          # stays at the generation on show
        else:
            self._start_tour(self.app.generation)

    def _start_tour(self, start: int) -> None:
        """Show the best of generation `start`, the biggest steps forward after it, and the newest best."""
        history, winners = self.app.evo.history, self._winners()
        if not winners:
            return
        gain = {b: history[b]["best_fitness"] - history[a]["best_fitness"]
                for a, b in zip(winners, winners[1:-1]) if b > start}
        steps = sorted(gain, key=lambda g: -gain[g])[:TOUR_STOPS - 2]
        self.tour = sorted({start, *steps, max(start, winners[-1])})
        self.app.viewer.speed, self.app.viewer.playing, self.tour_time = TOUR_SPEED, True, 0.0
        self.app.select_generation(self.tour[0])

    def stop_tour(self) -> None:
        if self.tour:
            self.tour, self.app.viewer.speed = [], 1.0

    def update(self, seconds: float) -> None:
        viewer = self.app.viewer
        viewer.update(seconds)
        if not self.tour or not viewer.playing:       # a frozen machine is not left behind
            return
        self.tour_time += seconds
        ended = viewer.leader and viewer.leader.done and viewer._held > 1.0
        if ended or viewer.plays or self.tour_time > TOUR_SECONDS:
            self.tour_time = 0.0
            if len(self.tour) == 1:
                self.stop_tour()
            else:
                self.tour.pop(0)
                self.app.select_generation(self.tour[0])

    # -- events -------------------------------------------------------------------------

    def _controls(self) -> list[Button]:
        s = self.app.selection
        return [self.back, self.lab, self.evolve, self.pause, *self.speeds, self.watch, self.carry_on,
                self.previous, self.next, *([self.parent] if s and s.record.parents else []),
                *([self.best] if self._elsewhere() else [])]

    def _elsewhere(self) -> bool:
        """Whether something other than the newest best machine is on show."""
        s, champions = self.app.selection, self.app.evo.champions
        return bool(s and champions and s.record.id != champions[-1])

    def handle(self, event) -> None:
        app = self.app
        if any(b.handle(event) for b in self._controls()):
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self._toggle()
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                self._winner(-1 if event.key == pygame.K_LEFT else 1)
        elif event.type == pygame.MOUSEWHEEL and self.stage.collidepoint(app.mouse()):
            app.viewer.zoom(1.15 ** event.y)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            population = app.evo.population
            if self.plot.inflate(16, 24).collidepoint(event.pos):
                self.stop_tour()
                self.scrubbing = True
                self._scrub(event.pos[0])
            elif self.strip.collidepoint(event.pos) and population:
                self.stop_tour()
                app.select(population[self._bar(event.pos[0], len(population))].id)
            elif self.stage.collidepoint(event.pos):
                self.panning = True
        elif event.type == pygame.MOUSEBUTTONUP:
            if self.panning:
                app.viewer.follow = True             # the view springs back to the machine
            self.scrubbing = self.panning = False
        elif event.type == pygame.MOUSEMOTION:
            if self.scrubbing:
                self._scrub(event.pos[0])
            elif self.panning:
                app.viewer.pan(*event.rel)

    def _scrub(self, x: float) -> None:
        n = len(self.app.evo.champions)
        if n:
            self.app.select_generation(round((x - self.plot.x) / max(1, self.plot.width) * (n - 1)))

    def _bar(self, x: float, n: int) -> int:
        return min(n - 1, max(0, int((x - self.strip.x) / self.strip.width * n)))

    # -- drawing --------------------------------------------------------------------------

    def draw(self, c: Canvas, mouse) -> None:
        w, h = c.size
        wide = w >= WIDE
        self.back.rect = Rect(0, 12, self.back.wanted(c), 36)
        self.evolve.rect = Rect(w - PAD - 164, 11, 164, 38)
        room = self.lab.wanted(c)
        self.lab.rect = Rect(self.evolve.rect.x - 10 - room, 11, room, 38)
        # What most people want next: to watch a ready-made evolution, or to go on with their own.
        watching = self.app.lab.example and not self.app.lab.running
        self.watch.kind, self.evolve.kind = ("primary", "plain") if watching else ("plain", "primary")
        self.carry_on.kind = self.watch.kind
        for b in (self.back, self.lab, self.evolve):
            b.draw(c, mouse)
        # The way back and the name of this place are one line, as in a path.
        y, x = self.back.rect.centery - c.height("strong") / 2, self.back.rect.right - 4
        c.text("/", (x, y), "strong", LINE)
        c.name(self.app.title, (x + 16, y), "strong", self.lab.rect.x - x - 30)

        width = w - 2 * PAD - (SIDE + PAD if wide else 0)
        timeline = Rect(PAD, h - PAD - TIMELINE, width, TIMELINE)
        bottom = timeline.y - 10 - (0 if wide else STRIP + 10)
        self.stage = Rect(PAD, TOP, width, bottom - TOP)
        self._draw_stage(c, mouse)
        self._draw_timeline(c, timeline, mouse, wide)
        if wide:
            self._draw_side(c, Rect(w - PAD - SIDE, TOP, SIDE, h - PAD - TOP), mouse)
        else:
            self.strip = Rect(0, 0, 0, 0)
            self._draw_strip(c, Rect(PAD, bottom + 10, width, STRIP))

    def draw_moving(self, c: Canvas, mouse) -> None:
        """Only what changes with every picture."""
        self._draw_stage(c, mouse)

    def _draw_stage(self, c: Canvas, mouse) -> None:
        app, r, t = self.app, self.stage, self.app.viewer.leader
        app.viewer.draw(c, r, header=92)
        if not t:
            text = ("Opening…" if app.opening else "Building the first random machines…"
                    if app.lab.running or app.lab.busy else "Press Start to build the first random machines.")
            c.label(r, text, "body", MUTED)
            return
        x = r.right - 12 - 4 * 38
        tray(c, Rect(x, r.y + 12, 4 * 38, 32), [self.pause, *self.speeds], mouse)
        x -= 6
        left = max(0.0, t.energy_left / app.viewer.cfg.energy.budget)
        for value, name in ((f"{left:.0%}", "battery"), (f"{t.time:.1f} s", "time")):
            c.text(value, (x - 10, r.y + 10), "bold", align="right")
            c.text(name, (x - 10, r.y + 29), "small", MUTED, "right")
            if name == "battery":
                x -= 82
                c.battery(Rect(x, r.y + 15, 24, 11), left)
            else:
                x -= 60
        s = app.selection
        g = next((g for g in (app.generation,) if app.evo.champions[g] == s.record.id), None)
        title = f"Best of generation {g}" if g is not None else f"Machine #{s.record.id}"
        c.fresh("title", title, (r.x + 16, r.y + 9), "title", width=x - r.x - 20)
        c.text("Motors still off" if t.settling else f"Machine #{s.record.id}" if g is not None else
               f"From generation {s.record.born}", (r.x + 16, r.y + 37), "note", MUTED)

        # The whole way at a glance: how far the machine is between start and goal.
        target, goal = self.scale(), not endless(app.viewer.cfg)
        moved = 0.0 if t.settling else t.displacement()
        y = r.y + 74
        c.text(amount(t.cfg, moved), (r.x + 16, y - 12), "bold")
        end = c.text(f"goal {target:g} m" if goal else self.scale_label(), (r.right - 16, y - 10), "note",
                     GOOD if goal else MUTED, "right").x - 12
        start = r.x + 76
        dot = start + (end - start) * min(1.0, max(0.0, moved / target))
        c.line(mix(BACKGROUND, INK, 0.3), (start, y), (end, y), 3)
        c.line(GOOD, (start, y), (dot, y), 3)
        c.fill(INK, Rect(round(dot) - 2, y - 7, 4, 15))

        if t.done:
            good, text = ending(t)
            width = min(r.width - 40, int(c.width(text, "strong")) + 64)
            box = Rect(r.centerx - width // 2, r.y + 100, width, 42)
            c.panel(box, BACKGROUND, GOOD if good else LINE)
            if good:
                c.icon("check", (box.x + 22, box.centery), 14, GOOD)
            c.label(Rect(box.x + (28 if good else 0), box.y, box.width - (28 if good else 0), box.height),
                    text, "strong", INK, pad=8)

    def _draw_timeline(self, c: Canvas, r: Rect, mouse, wide: bool) -> None:
        app, evo = self.app, self.app.evo
        history, champions = list(evo.history), evo.champions
        c.panel(r)
        n = min(len(history), len(champions))
        self.roomy = r.width >= 780
        self.watch.rect = Rect(r.x + 12, r.y + 12, 144, 34)
        self.carry_on.rect = Rect(self.watch.rect.right + 2, r.y + 12, 108 if self.roomy else 32, 34)
        g = min(app.generation, n - 1)
        label = f"Generation {g} of {n - 1}" if n else "No generations yet"
        room = max(150, int(c.width(label, "press")) + 20)
        stepper = Rect(r.right - 12 - room - 68, r.y + 12, room + 68, 34)
        c.panel(stepper, BACKGROUND, LINE)
        self.previous.rect = Rect(stepper.x, stepper.y, 34, 34)
        self.next.rect = Rect(stepper.right - 34, stepper.y, 34, 34)
        for b in (self.watch, self.carry_on, self.previous, self.next):
            b.draw(c, mouse)
        c.fresh("generation", label, (stepper.centerx, stepper.centery - c.height("press") / 2), "press",
                align="center")
        x = self.carry_on.rect.right + 10
        room = self.previous.rect.x - x - 10
        if app.lab.running:
            text = f"Building generation {evo.generation + 1}…"
            if c.width(text, "note") <= room - 18:              # a pulse, for as long as something is growing
                c.circle(mix(PANEL, GOOD, 0.65 + 0.35 * math.sin(4 * c.clock)), (x + 5, r.y + 29), 4)
                x, room = x + 18, room - 18
        elif self.tour:
            text = f"{len(self.tour)} to go"
        else:
            text = "Drag the line to travel through time" if wide else ""
        if not wide and not text:
            self._draw_family_buttons(c, Rect(x, r.y + 12, room, 34), mouse)
        elif c.width(text, "note") <= room:
            c.label(Rect(x, r.y + 12, room, 34), text, "note", MUTED, "left")

        self.plot = plot = Rect(r.x + 58, r.y + 62, r.width - 82, r.height - 82)
        target = self.scale()
        if not n:
            c.label(plot, f"The {measure(evo.cfg)} of each generation's best machine will appear here.", "note", MUTED)
            return
        top = max(target, max(h["best_displacement"] for h in history))

        def point(i: int) -> tuple[float, float]:
            d = min(top, max(0.0, history[i]["best_displacement"]))
            return plot.x + plot.width * i / max(1, n - 1), plot.bottom - plot.height * d / top
        points = [point(i) for i in range(n)]
        goal = plot.bottom - plot.height * target / top
        if n > 1:
            c.polygon(mix(PANEL, GOOD, 0.18), [(plot.x, plot.bottom), *points, (plot.right, plot.bottom)])
        aim = MUTED if endless(evo.cfg) else GOOD
        for x in range(plot.x, plot.right, 10):
            c.line(mix(PANEL, aim, 0.6), (x, goal), (min(plot.right, x + 5), goal))
        if n > 1:
            c.lines(GOOD, points, 2)
        c.text(self.scale_label(), (plot.x - 10, goal - 9), color=aim, align="right")
        c.text("0", (plot.x - 10, plot.bottom - 11), color=MUTED, align="right")
        winners = self._winners()
        if plot.width / max(1, n) >= 5:
            for w in winners:
                if w < n:
                    c.circle(PANEL, points[w], 4)
                    c.circle(INK, points[w], 2.5)
        x, y = points[max(0, g)]
        c.line(ACCENT, (x, plot.y - 6), (x, plot.bottom + 4), 2)
        c.circle(BACKGROUND, (x, y), 9)
        c.circle(ACCENT, (x, y), 6)
        if c.over(plot.inflate(16, 24), mouse) and not self.scrubbing and n > 1:
            i = min(n - 1, max(0, round((mouse[0] - plot.x) / plot.width * (n - 1))))
            text = f"Generation {i}: {amount(evo.cfg, history[i]['best_displacement'])}"
            width = int(c.width(text, "note")) + 20
            box = Rect(min(plot.right - width, max(plot.x, int(points[i][0]) - width // 2)),
                       plot.bottom - 34, width, 26)
            c.panel(box, RAISED, LINE)
            c.label(box, text, "note")

    def _draw_family_buttons(self, c: Canvas, r: Rect, mouse) -> None:
        """Parent and best, side by side in `r`, each only when it leads somewhere."""
        shown = [b for b in (self.parent, self.best) if b in self._controls()]
        x = r.x
        for b in (self.parent, self.best):
            b.rect = Rect(0, 0, 0, 0)
        self.parent.icon = "next"
        if sum(b.wanted(c) for b in shown) + 8 > r.width:
            self.parent.icon = ""                     # its words need the room
        for b in shown:
            width = min(b.wanted(c), (r.width - 8 * (len(shown) - 1)) // len(shown))
            b.rect = Rect(x, r.y, width, r.height)
            b.draw(c, mouse)
            x += width + 8

    def scale(self) -> float:
        """Metres at the end of every scale: the goal or, where nobody arrives, just past the best so far."""
        evo = self.app.evo
        target = evo.cfg.challenge.target_distance
        if not endless(evo.cfg):
            return target
        best = max((h["best_displacement"] for h in list(evo.history)), default=0.0)
        steps = [f * m for f in (0.01, 0.1, 1, 10) for m in (1, 2, 3, 5, 8)]
        least = 0.05 if evo.cfg.challenge.name == "leap" else 1
        return next((m for m in steps if least <= m < target and m >= best), target)

    def scale_label(self) -> str:
        return amount(self.app.evo.cfg, self.scale()).replace(".0 m", " m")

    def facts(self) -> tuple[bool, str, str, list[tuple[str, str]]]:
        """Good news or not, headline, note on reliability, and rows about the machine on show."""
        app, s, m = self.app, self.app.selection, self.app.measured()
        cfg, history = app.evo.cfg, app.evo.history
        g, target = app.generation, cfg.challenge.target_distance
        passed = tried = 0
        untested = False
        if s.evaluation:
            passed, tried = s.evaluation.passed, len(s.evaluation.trials)
            untested = passed == tried and not s.evaluation.proven
        elif app.evo.champions[g] == s.record.id and history[g].get("best_starts"):
            passed, tried = history[g]["best_passed"], history[g]["best_starts"]
        note = ""
        if tried > 1 or untested:
            note = (f"Passed {passed} of {plural(tried, 'test')} so far" if untested else
                    f"Passed all {tried} tests, each from a different start" if passed == tried else
                    f"Passed {passed} of {tried} tests, each from a different start")
        good = m.success and passed == tried and settled(cfg)
        if good:
            headline = "Reaches the goal"
        elif m.success and not settled(cfg):
            headline = "Reached the goal here"
            note = "An older run, tested from too few starts to call it reliable."
        elif m.success:
            headline = "Reaches it only sometimes"
        elif endless(cfg):
            headline = f"{'Jumps' if cfg.challenge.name == 'leap' else 'Gets'} {amount(cfg, m.displacement)}"
            score = s.evaluation.fitness if s.evaluation else history[g]["best_fitness"] if tried else 0.0
            note = ""
            if tried > 1:
                note = f"On average {amount(cfg, score * target)}, over {plural(tried, 'different start')}"
        else:
            headline = f"Gets {max(0.0, m.displacement):.1f} m of {target:g} m"
        built = f"{plural(m.components, 'bar')}, {plural(m.motors, 'motor')}"
        used, whole = self.battery_used()
        rows = [("Time", f"{m.time:.1f} s"), ("Battery used", f"{used:.0%}" + (" so far" if used < whole else "")),
                ("Weight", f"{m.mass:.2f} kg"), ("Built from", built)]
        if cfg.body.load:
            rows[2] = ("Weight", f"{m.mass - cfg.body.load:.2f} kg + {cfg.body.load:g} kg load")
        habits = app.viewer.habits
        if habits:
            rows.append(("Feet", plural(habits.feet, "part") if habits.feet else "none"))
            rows.append(("Jumps", f"{habits.jumps}, up to {max(1, round(100 * habits.highest))} cm high"
                         if habits.jumps else "none"))
        senses = len(s.genome.active_reflexes())
        if senses:
            rows.append(("Senses", plural(senses, "sensor")))
        return good, headline, note, rows

    def battery_used(self) -> tuple[float, float]:
        """The share spent so far in the replay on the stage, and in the whole run."""
        budget, t = self.app.evo.cfg.energy.budget, self.app.viewer.leader
        whole = min(1.0, self.app.measured().energy_used / budget)
        if not t or t.done:
            return whole, whole
        return min(whole, max(0.0, 1 - t.energy_left / budget)), whole

    def _draw_strip(self, c: Canvas, r: Rect) -> None:
        c.panel(r)
        if not self.app.selection:
            return
        good, headline, note, rows = self.facts()
        c.text(headline, (r.x + 14, r.y + 10), "strong", GOOD if good else INK, width=226)
        c.text(note.split(",")[0] or "In this world", (r.x + 14, r.y + 34), "small", MUTED, width=226)
        rows = [(name, value.split(" + ")[0]) for name, value in rows[:4]]       # no room for the load
        x = r.x + 236
        each = (r.right - 14 - x - int(c.width(rows[3][1], "note"))) // 3        # the last ends at the edge
        for i, (name, value) in enumerate(rows):
            c.text(value, (x + i * each, r.y + 12), "note")
            c.text(name, (x + i * each, r.y + 34), "small", MUTED)

    def _draw_side(self, c: Canvas, r: Rect, mouse) -> None:
        app, s = self.app, self.app.selection
        self.strip = Rect(0, 0, 0, 0)
        c.panel(r)
        if not s:
            c.paragraph("Facts about the machine on the stage will appear here.",
                        (r.x + 18, r.y + 18), r.width - 36, "note", leading=20)
            return
        x, width, y = r.x + 18, r.width - 36, r.y + 16
        good, headline, note, rows = self.facts()
        if good:
            c.icon("check", (x + 8, y + 13), 15, GOOD)
        c.fresh("headline", headline, (x + (26 if good else 0), y), "strong", GOOD if good else INK)
        y += 30
        for line in c.wrap(note, width, "note"):
            c.text(line, (x, y), "note", MUTED)
            y += 19
        y += 8
        for name, value in rows:
            c.text(name, (x, y), "note", MUTED)
            c.text(value, (r.right - 18, y), "note", align="right")
            y += 27
            if name == "Battery used":
                used, whole = self.battery_used()           # bright: spent so far, dim: by the end of the run
                c.fill(RAISED, Rect(x, y - 5, width, 5))
                c.fill(mix(RAISED, ACCENT, 0.35), (x, y - 5, width * whole, 5))
                if used:
                    c.fill(ACCENT, (x, y - 5, width * used, 5))
                y += 10

        y += 6
        c.line(LINE, (x, y), (r.right - 18, y))
        y += 12
        c.text("Where it came from", (x, y), "bold")
        y += 26
        ancestors = len(app.evo.lineage.ancestry(s.record.id)) - 1
        if s.record.parents:
            c.text(f"{plural(ancestors, 'ancestor')}. Changed from its parent:", (x, y), "note", MUTED)
            changes = Counter(CHANGES.get(name, name) for name, _ in s.record.mutations)
            lines = [text + (f" ({n} times)" if n > 1 else "") for text, n in changes.items()]
            lines = lines or ["nothing, an exact copy"]
            if len(lines) > 3:
                lines = [*lines[:2], f"and {len(lines) - 2} more"]
            for line in lines:
                y += 20
                c.circle(ACCENT, (x + 5, y + 10), 2.5)
                c.text(line, (x + 16, y), "note")
            y += 30
        else:
            c.text("One of the first random machines.", (x, y), "note", MUTED)
            y += 30
        self._draw_family_buttons(c, Rect(x, y, width, 32), mouse)
        y += 46

        population = app.evo.population
        if r.bottom - y < 118 or not population:
            return
        c.line(LINE, (x, y), (r.right - 18, y))
        c.text(f"All {len(population)} machines alive now", (x, y + 12), "bold")
        self.strip = Rect(x, y + 40, width, min(70, r.bottom - y - 74))
        self._draw_population(c, mouse, population, s.record.id)

    def _draw_population(self, c: Canvas, mouse, population, selected: int) -> None:
        r, target = self.strip, self.scale()
        n, hint = len(population), "Best on the left. Click one to see it."
        hot = self._bar(mouse[0], n) if c.over(r, mouse) else None
        each = r.width / n
        for i, ind in enumerate(population):
            bad = ind.fitness <= -2
            tall = 0.0 if bad else min(1.0, max(0.0, ind.evaluation.displacement / target))
            height = max(3, tall * r.height)
            color = CRITICAL if bad else ACCENT if ind.id == selected else INK if i == hot else STEEL
            c.fill(color, (r.x + i * each, r.bottom - height, each * (0.72 if n <= 150 else 1), height))
        if hot is not None:
            p = population[hot]
            hint = (f"#{p.id} broke the laws of physics" if p.fitness <= -2 else
                    f"#{p.id} got {amount(self.app.evo.cfg, p.evaluation.displacement)}")
        c.text(hint, (r.x, r.bottom + 8), "small", MUTED if hot is None else INK, width=r.width)
