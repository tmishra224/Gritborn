"""The laboratory: the same evolution as the simple view, with every setting and measurement."""
from __future__ import annotations

import pygame

from ..core.config import CHALLENGES, DIVERSITY, MODES
from ..core.worlds import amount, enter, measure
from ..storage.library import name_of
from .inspector import Inspector
from .renderer import MATERIAL_COLORS
from .widgets import (ACCENT, BACKGROUND, CRITICAL, GOOD, INK, LINE, MUTED, RAISED, SENSE, SILVER, STEEL, Button, Rect, Series,
                      Slider, bar_list, line_chart, scrollbar, short_number, tray)

LEFT, RIGHT, GAP = 250, 330, 8
SIDE = 300                         # the one side column of a narrow window
THREE_COLUMNS = 1170               # below this width, controls and inspector share a column
ROOMY = 640                        # below this width, the middle column folds its rows
POPULATION, CHARTS, MIN_VIEW = 118, 160, 230


class Laboratory:
    def __init__(self, app) -> None:
        self.app = app
        self.inspector = Inspector(app.select)
        self.draft = app.evo.cfg.copy()                 # settings shown on the sliders
        self.narrow, self.side = False, "Controls"          # which side panel a narrow window shows
        self.settings_area, self.settings_scroll, self.settings_hidden = Rect(0, 0, 0, 0), 0, 0
        self.side_buttons = [Button(s, lambda s=s: setattr(self, "side", s),
                                    active=lambda s=s: self.side == s)
                             for s in ("Controls", "Inspector")]
        self.panning = self.scrubbing = False
        self.viewport = self.strip = self.timeline = Rect(0, 0, 0, 0)
        self._build_controls()

    def renew(self) -> None:
        """Show the settings of a newly opened experiment."""
        pending = dict(self.app.lab.pending)
        self.draft = self.app.evo.cfg.copy()
        self.inspector.selection = None
        self._build_controls()
        self.app.lab.pending.update(pending)

    # -- controls ---------------------------------------------------------------------

    def _build_controls(self) -> None:
        app, lab, d, v = self.app, self.app.lab, self.draft, self.app.viewer

        def setting(label, section, name, lo, hi, step, unit="", zero="") -> Slider:
            def changed(value) -> None:
                setattr(getattr(d, section), name, value)
                lab.set(section, name, value)
            return Slider(label, lo, hi, getattr(getattr(d, section), name), step, changed, unit,
                          home=lambda: lab.in_effect(section, name), zero=zero)

        def cycle(section: str, name: str, options: list[str]) -> None:
            target = getattr(d, section)
            setattr(target, name, options[(options.index(getattr(target, name)) + 1) % len(options)])

        self.run_buttons = [
            Button(lambda: "Pause" if lab.running else "Start" if app.evo.generation < 0 else "Resume",
                   self._run, "primary"),
            Button("One generation", lab.step),
            Button("Simple view", lambda: app.go(app.explore)),
            Button("Save", lab.save),
            Button("Copy", lab.branch),
        ]
        self.speed = Slider("Playback speed", 0.25, 8, v.speed, 0.25, lambda x: setattr(v, "speed", x), "×")
        self.halving = setting("Halve both from generation", "evolution", "fine_from", 0, 100, 5, zero="never")
        self.next_sliders = [
            setting("Mutations per offspring", "evolution", "mutation_mean", 0, 6, 0.1),
            setting("Mutation size", "evolution", "mutation_scale", 0.2, 3, 0.1, "×"),
            self.halving,
            setting("Selection pressure", "evolution", "tournament_size", 1, 10, 1),
            setting("Gravity", "physics", "gravity", 1, 20, 0.1, " m/s²"),
            setting("Ground friction", "physics", "friction", 0.05, 1.2, 0.05),
            setting("Weight: energy", "fitness", "energy", 0, 0.6, 0.05),
            setting("Weight: time", "fitness", "time", 0, 0.6, 0.05),
        ]
        self.new_sliders = [
            Slider("Population", 20, 300, d.evolution.population, 10,
                   lambda x: setattr(d.evolution, "population", x)),
            Slider("Seed", 1, 999, d.seed, 1, lambda x: setattr(d, "seed", x)),
        ]
        self.new_buttons = [
            Button(lambda: f"Challenge: {d.challenge.name}",
                   lambda: enter(d, CHALLENGES[(CHALLENGES.index(d.challenge.name) + 1) % len(CHALLENGES)])),
            Button(lambda: f"Mode: {d.evolution.mode.replace('_', ' ')}",
                   lambda: cycle("evolution", "mode", list(MODES))),
            Button(lambda: f"Diversity: {d.evolution.diversity}",
                   lambda: cycle("evolution", "diversity", list(DIVERSITY))),
            Button(lambda: f"Sensors: {'on' if d.body.sensors else 'off'}",
                   lambda: cycle("body", "sensors", [False, True])),
            Button(lambda: f"Muscles: {'on' if d.body.muscles else 'off'}",
                   lambda: cycle("body", "muscles", [False, True])),
            Button(lambda: f"Load: {d.body.load:g} kg",
                   lambda: cycle("body", "load", sorted({0.0, 0.5, 1.0, 2.0, d.body.load}))),
            Button("Restart with these settings", self._restart),
        ]
        for b in self.new_buttons[:-1]:
            b.kind = "row"

        def toggle(name):
            return lambda: setattr(v, name, not getattr(v, name))
        self.view_buttons = [
            Button(lambda: "Freeze" if v.playing else "Play", toggle("playing")),
            Button("Replay", v.replay),
            Button("Champion", app.show_best, active=lambda: app.auto and not app.swarm),
            Button("Top 10", app.show_swarm, active=lambda: app.swarm),
            Button("Follow", toggle("follow"), active=lambda: v.follow),
            Button("Trail", toggle("show_trail"), active=lambda: v.show_trail),
            Button("Torque", toggle("show_forces"), active=lambda: v.show_forces),
            Button("Outline", toggle("show_collision"), active=lambda: v.show_collision),
        ]

    def _restart(self) -> None:
        self.draft.name = name_of(self.draft)                # it may be another world now
        self.app.begin(self.draft, run=False)

    def _run(self) -> None:
        lab = self.app.lab
        lab.pause() if lab.running else lab.start()

    def update(self, seconds: float) -> None:
        self.speed.value = self.app.viewer.speed             # the simple view can change it too
        self.app.viewer.update(seconds)

    # -- events -----------------------------------------------------------------------

    def handle(self, event: pygame.event.Event) -> None:
        app, mouse = self.app, self.app.mouse()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self._run()
            elif event.key == pygame.K_n:
                app.lab.step()
            return
        settings = [self.speed, *self.next_sliders, *self.new_sliders, *self.new_buttons]
        buttons = [*self.run_buttons, *self.view_buttons, *(self.side_buttons if self.narrow else [])]
        if any(w.handle(event) for w in buttons):
            return
        if self._shows("Controls"):
            if event.type == pygame.MOUSEWHEEL and self.settings_area.collidepoint(mouse):
                self.settings_scroll = min(self.settings_hidden,
                                           max(0, self.settings_scroll - 40 * event.y))
                return
            # A setting scrolled out of sight must not be clickable.
            hidden = (event.type == pygame.MOUSEBUTTONDOWN
                      and not self.settings_area.collidepoint(event.pos))
            if not hidden and any(w.handle(event) for w in settings):
                return
        if self._shows("Inspector") and self.inspector.handle(event, mouse):
            return
        if event.type == pygame.MOUSEWHEEL and self.viewport.collidepoint(mouse):
            app.viewer.zoom(1.15 ** event.y)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            population = app.evo.population
            if self.strip.collidepoint(event.pos) and population:
                i = int((event.pos[0] - self.strip.x) / self.strip.width * len(population))
                app.select(population[min(i, len(population) - 1)].id)
                self.side = "Inspector"
            elif self.timeline.collidepoint(event.pos):
                self.scrubbing = True
                self._scrub(event.pos[0])
            elif self.viewport.collidepoint(event.pos):
                self.panning = True
        elif event.type == pygame.MOUSEBUTTONUP:
            self.panning = self.scrubbing = False
        elif event.type == pygame.MOUSEMOTION:
            if self.panning:
                app.viewer.pan(*event.rel)
            elif self.scrubbing:
                self._scrub(event.pos[0])

    def _scrub(self, x: float) -> None:
        t = (x - self.timeline.x) / max(1, self.timeline.width)
        self.app.select_generation(int(t * len(self.app.evo.champions)))

    # -- drawing ----------------------------------------------------------------------

    def draw(self, c, mouse) -> None:
        """Three columns, or two in a narrow window, where controls and inspector take turns."""
        app, (w, h) = self.app, c.size
        self.narrow = w < THREE_COLUMNS
        left = Rect(GAP, GAP, SIDE if self.narrow else LEFT, h - 2 * GAP)
        right = Rect(w - RIGHT - GAP, GAP, RIGHT, h - 2 * GAP)
        x = left.right + GAP
        middle = Rect(x, GAP, (w if self.narrow else right.x) - GAP - x, h - 2 * GAP)

        below = self._draw_run_controls(left, mouse)
        if self.narrow:
            tray(c, Rect(left.x + 12, below, left.width - 24, 28), self.side_buttons, mouse)
            below += 36
            right = Rect(left.x, below, left.width, left.bottom - below)
        if self._shows("Controls"):
            self._draw_settings(Rect(left.x, below, left.width, left.bottom - below - 6), mouse)
        if self._shows("Inspector"):
            self.inspector.draw(c, right, app.evo.cfg, app.evo.lineage, app.viewer, mouse)

        # Rows of buttons and numbers fold in two when there is no room for one.
        rows = 1 if middle.width >= ROOMY else 2
        buttons, tiles = 34 * rows, 46 * rows + 2
        view = middle.height - buttons - POPULATION - tiles - CHARTS
        charts = CHARTS if view >= MIN_VIEW else 0
        self.viewport = Rect(middle.x, middle.y + buttons, middle.width, view + CHARTS - charts)
        self._middle, self._rows = middle, rows
        self._draw_viewport(middle, rows, mouse)
        self._draw_population(middle, self.viewport.bottom + GAP, mouse)
        self._draw_numbers(Rect(middle.x, middle.bottom - charts - tiles, middle.width, tiles), rows)
        if charts:
            self._draw_charts(Rect(middle.x, middle.bottom - charts, middle.width, charts), mouse)

    def draw_moving(self, c, mouse) -> None:
        """Only what changes with every picture."""
        m = self._middle
        c.fill(BACKGROUND, Rect(m.x, m.y, m.width, self.viewport.bottom - m.y))
        self._draw_viewport(m, self._rows, mouse)

    def _shows(self, side: str) -> bool:
        return not self.narrow or self.side == side

    def _draw_run_controls(self, r: Rect, mouse) -> int:
        """Title, run buttons and status. Returns the y below them."""
        c, lab, x, width = self.app.canvas, self.app.lab, r.x + 12, r.width - 24
        c.panel(r)
        c.name(self.app.title, (x, r.y + 11), "strong", width)
        y = r.y + 44
        half, small = (width - 6) // 2, (width - 12 - 40) // 3
        self.run_buttons[0].rect = Rect(x, y, half - 10, 32)
        self.run_buttons[1].rect = Rect(x + half - 4, y, half + 10, 32)
        edge = x
        for b, room in zip(self.run_buttons[2:], (small + 40, small, small)):
            b.rect = Rect(edge, y + 38, room, 26)
            edge += room + 6
        for b in self.run_buttons:
            b.draw(c, mouse)
        text = "Evaluating generation…" if lab.running or (lab.busy and not lab.failed) else lab.message
        c.text(text, (x, y + 74), color=CRITICAL if lab.failed else MUTED, width=width)
        return y + 100

    def _draw_settings(self, area: Rect, mouse) -> None:
        """Every setting, under when it takes effect. Scrolls if the window is too short."""
        c, x, width = self.app.canvas, area.x + 12, area.width - 24
        # The two sliders above it keep the full values, so it has to say when only half of them counts.
        begun = 0 < self.halving.value <= self.app.evo.generation
        self.halving.label = "Both halved since generation" if begun else "Halve both from generation"
        fixed, count = 3 * 32 + 8 + 30 * len(self.new_buttons), 1 + len(self.next_sliders) + len(self.new_sliders)
        pitch = min(36, max(27, (area.height - fixed) // count))
        self.settings_area = area
        self.settings_hidden = max(0, fixed + count * pitch - area.height)
        self.settings_scroll = min(self.settings_scroll, self.settings_hidden)
        c.clip(area)

        def section(title: str, sliders: list[Slider], y: int) -> int:
            c.line(LINE, (x, y), (x + width, y))
            c.text(title, (x, y + 7), "bold")
            y += 32
            for s in sliders:
                s.rect = Rect(x, y, width, min(30, pitch))
                s.draw(c, mouse)
                y += pitch
            return y
        y = section("Applies immediately", [self.speed], area.y - self.settings_scroll)
        y = section("Applies next generation" + (" (queued)" if self.app.lab.pending else ""),
                    self.next_sliders, y + 4)
        y = section("Applies on restart", self.new_sliders, y + 4)
        for b in self.new_buttons:
            b.rect = Rect(x, y, width, 26)
            b.draw(c, mouse)
            y += 30
        c.clip(None)
        scrollbar(c, area, self.settings_hidden, self.settings_scroll)

    def _legend(self, r: Rect, y: int) -> tuple[list[tuple[int, int, str, tuple | None]], int]:
        """Places the legend's entries in as many rows as they need. Returns them and the y below."""
        entries = [*MATERIAL_COLORS.items(), ("motor", None), ("passive joint", None)]
        if self.app.viewer.leader and self.app.viewer.leader.senses:
            entries.append(("sensor", SENSE))
        x, placed = r.x + 12, []
        for name, color in entries:
            w = 14 + int(self.app.canvas.width(name))
            if x + w > r.right - 10:
                x, y = r.x + 12, y + 18
            placed.append((x, y, name, color))
            x += w + 12
        return placed, y + 20

    def _draw_viewport(self, middle: Rect, rows: int, mouse) -> None:
        app = self.app
        c, r, t = app.canvas, self.viewport, app.viewer.leader
        # Playing, whom to show, and what to draw: one tray for each question.
        play, whom, what = self.view_buttons[:2], self.view_buttons[2:4], self.view_buttons[4:]
        x, y, w = middle.x, middle.y, (middle.width - 8 * (3 - rows)) // (8 // rows)
        for i, group in enumerate((play, whom, what)):
            if rows == 2 and i == 2:
                x, y = middle.x, y + 34
            last = i == 2 or (rows == 2 and i == 1)
            frame = Rect(x, y, middle.right - x if last else w * len(group), 28)
            tray(c, frame, group, mouse)
            x = frame.right + 8
        roomy = rows == 1
        legend, bottom = self._legend(r, r.y + (51 if roomy else 74))
        app.viewer.draw(c, r, header=bottom - r.y, instruments=True)
        for x, y, name, color in legend:
            if color:
                c.fill(color, Rect(x, y + 5, 10, 10), 2)
            else:                                   # orange dot: motor; hollow: passive
                c.circle(ACCENT if name == "motor" else MUTED, (x + 5, y + 10), 4, 0 if name == "motor" else 1.5)
            c.text(name, (x + 14, y), color=MUTED)
        if not t:
            c.label(r, "Press Start. The first generation is built from random genes.", "note", MUTED)
            return
        if app.swarm:
            title = f"Top {len(app.viewer.trials)}, leader highlighted"
        else:
            title = f"Organism #{app.selection.record.id}"
        if app.selected_generation is not None:
            title = f"Best of generation {app.selected_generation}: {title}"
        state = t.reason if t.done else "settling, motors off" if t.settling else "alive"
        readings = [("time", f"{t.time:.1f} s"),
                    (measure(t.cfg), f"{0.0 if t.settling else round(t.displacement(), 2) + 0.0:.2f} m"),
                    ("energy left", f"{t.energy_left:.1f} J")]
        if roomy:
            c.text(title, (r.x + 12, r.y + 8), "bold", width=r.width - 104 * len(readings) - 36)
            c.text(state, (r.x + 12, r.y + 28), color=MUTED)
        else:
            edge = c.text(state, (r.right - 12, r.y + 8), color=MUTED, align="right").left
            c.text(title, (r.x + 12, r.y + 6), "bold", width=edge - r.x - 22)
        for i, (name, value) in enumerate(readings):
            if roomy:
                x, y, align = r.right - 12 - 104 * (len(readings) - 1 - i), r.y + 6, "right"
            else:
                x, y, align = r.x + 12 + i * (r.width - 24) // len(readings), r.y + 27, "left"
            c.text(value, (x, y), "number", align=align)
            c.text(name, (x, y + 25), color=MUTED, align=align)

    def _draw_population(self, middle: Rect, y: int, mouse) -> None:
        """Every living organism as a bar (best first), and the timeline of champions."""
        app, c, evo = self.app, self.app.canvas, self.app.evo
        population, history = evo.population, evo.history
        c.panel(Rect(middle.x, y, middle.width, 102))
        c.text("Population, best to worst", (middle.x + 10, y + 5), "bold")
        hint = ("click a bar to inspect", MUTED)
        self.strip = Rect(middle.x + 10, y + 26, middle.width - 20, 30)
        self.timeline = Rect(middle.x + 10, y + 78, middle.width - 20, 16)
        selected = app.selection.record.id if app.selection else None
        if population:
            w = self.strip.width / len(population)
            peak = max(0.05, population[0].fitness)      # heights are relative to the best
            for i, ind in enumerate(population):
                level = min(1.0, max(0.0, ind.fitness / peak))
                h = 3 + int(level * (self.strip.height - 3))
                bar = Rect(int(self.strip.x + i * w), self.strip.bottom - h, max(1, int(w) - 2), h)
                color = CRITICAL if ind.fitness <= -2 else ACCENT if ind.id == selected else STEEL
                c.fill(color, bar)
            if self.strip.collidepoint(mouse):
                i = min(len(population) - 1, int((mouse[0] - self.strip.x) / w))
                p = population[i]
                note = ("broke physics limits" if p.fitness <= -2 else
                        f"fitness {p.fitness:.3f}, {p.evaluation.displacement:.2f} m")
                hint = (f"#{p.id}  {note}", INK)
        c.text(hint[0], (middle.right - 10, y + 6), color=hint[1], align="right")
        c.text("Timeline: drag to replay" + (" the best of any generation"
                                             if middle.width >= ROOMY else ""),
               (middle.x + 10, y + 59), color=MUTED)
        c.fill(RAISED, self.timeline, 3)
        if history:
            n = len(history)
            w = self.timeline.width / n
            for g in range(1, n):            # a tick wherever a new champion took over
                if evo.champions[g] != evo.champions[g - 1]:
                    x = self.timeline.x + g * w
                    c.line(GOOD, (x, self.timeline.y), (x, self.timeline.bottom - 1))
            g = min(n - 1, app.generation)
            x = self.timeline.x + (g + 0.5) * w
            c.fill(INK, Rect(int(x) - 2, self.timeline.y - 3, 4, 22), 2)
            c.text(f"generation {g} of {n - 1}", (middle.right - 10, y + 59), color=MUTED, align="right")

    def _draw_numbers(self, r: Rect, rows: int) -> None:
        c, h = self.app.canvas, self.app.evo.history
        last = h[-1] if h else None
        # Where one machine is tested from several starts, how many it passed says more than a share.
        solved = (("solved task", f"{last['success_rate']:.0%}" if h else "-")
                  if not h or (last["best_starts"] or 1) == 1 else
                  ("tests passed", f"{last['best_passed']}/{last['best_starts']}"))
        tiles = [("generation", f"{last['generation']}" if h else "-"),
                 (f"best {measure(self.app.evo.cfg)}",
                  amount(self.app.evo.cfg, last["best_displacement"]) if h else "-"),
                 ("best energy", f"{last['best_energy']:.0f} J" if h else "-"),
                 solved,
                 ("species", f"{last['species'] or '-'}" if h else "-"),
                 ("founder lines", f"{last['founders_alive']}" if h else "-"),
                 ("evaluations", short_number(last["evaluations"]) if h else "-"),
                 ("machines/s", f"{last['evaluations_per_second']:.0f}" if h else "-")]
        n = len(tiles) // rows
        for i, (name, value) in enumerate(tiles):
            x, y = r.x + i % n * r.width / n + 4, r.y + 46 * (i // n)
            c.text(value, (x, y), "number")
            c.text(name, (x, y + 24), color=MUTED)

    def _draw_charts(self, r: Rect, mouse) -> None:
        c, h = self.app.canvas, list(self.app.evo.history)
        last = h[-1] if h else None
        # The fitness chart is wider, for its legend. Narrow windows drop charts from the right.
        n = min(5, max(1, int((r.width + GAP - 0.6 * 135) // (135 + GAP))))
        w = int((r.width - GAP * (n - 1)) / (n + 0.6))
        box = [Rect(r.x, r.y, int(1.6 * w), r.height)]
        while len(box) < n:
            box.append(Rect(box[-1].right + GAP, r.y, w, r.height))

        def column(name: str) -> list[float]:
            return [x[name] for x in h]
        charts = [
            lambda b: line_chart(c, b, "Fitness", [
                Series("best", column("best_fitness"), GOOD),
                Series("mean", column("mean_fitness"), SILVER),
                Series("median", column("median_fitness"), STEEL)], mouse),
            lambda b: line_chart(c, b, f"Best {measure(self.app.evo.cfg)} (m)",
                                 [Series(measure(self.app.evo.cfg), column("best_displacement"), GOOD)], mouse),
            lambda b: line_chart(c, b, "Genetic diversity",
                                 [Series("diversity", column("diversity"), GOOD)], mouse, (0, 1)),
            lambda b: bar_list(c, b, "Body count", [
                (str(k), v) for k, v in last["components"].items()] if h else [], 22),
            lambda b: bar_list(c, b, "New mutations", sorted(
                last["mutations"].items(), key=lambda kv: -kv[1]) if h else [], 74),
        ]
        for chart, b in zip(charts, box):
            chart(b)
