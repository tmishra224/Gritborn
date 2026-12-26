"""Organism inspector: overview, genome, component graph and ancestry of one organism."""
from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from ..core.config import ExperimentConfig
from ..core.worlds import measure
from ..evolution.evaluation import Evaluation
from ..evolution.fitness import error_vector, fitness, objective
from ..genetics.genome import JOINT_SENSORS, Genome
from ..genetics.lineage import Lineage, Record
from .renderer import MATERIAL_COLORS, Viewer
from .widgets import INK, LINE, MUTED, PANEL, RAISED, SENSE, STEEL, Button, Canvas, Rect, scrollbar, tray

TABS = ("Overview", "Genome", "Graph", "Ancestry")


@dataclass
class Selection:
    record: Record
    genome: Genome                    # own reference: pruning cannot take it away
    evaluation: Evaluation | None


class Inspector:
    def __init__(self, choose) -> None:
        self.tab, self.scroll, self.content = "Overview", 0, 0
        self.selection: Selection | None = None
        self.choose = choose          # called with an organism id when an ancestor is clicked
        self.rect = Rect(0, 0, 0, 0)
        self.buttons = [Button(t, lambda t=t: self._open(t), active=lambda t=t: self.tab == t)
                        for t in TABS]
        self._links: list[tuple[Rect, int]] = []
        self.mouse = (0, 0)

    def _open(self, tab: str) -> None:
        self.tab, self.scroll = tab, 0

    def select(self, selection: Selection) -> None:
        self.selection, self.scroll = selection, 0

    def handle(self, event: pygame.event.Event, mouse) -> bool:
        if any(b.handle(event) for b in self.buttons):
            return True
        if event.type == pygame.MOUSEWHEEL and self.rect.collidepoint(mouse):
            limit = max(0, self.content - (self.rect.height - 90))
            self.scroll = min(limit, max(0, self.scroll - 40 * event.y))
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for r, organism in self._links:
                if r.collidepoint(event.pos):
                    self.choose(organism)
                    return True
        return False

    def draw(self, c: Canvas, r: Rect, cfg: ExperimentConfig, lineage: Lineage, viewer: Viewer,
             mouse) -> None:
        self.rect, self._links, self.mouse = r, [], mouse
        c.panel(r)
        s = self.selection
        c.text(f"Organism #{s.record.id}" if s else "Organism inspector", (r.x + 12, r.y + 10), "bold")
        if s:
            c.text(f"born in generation {s.record.born}", (r.right - 12, r.y + 12), color=MUTED,
                   align="right")
        tray(c, Rect(r.x + 12, r.y + 38, r.width - 24, 28), self.buttons, mouse)
        area = Rect(r.x + 12, r.y + 76, r.width - 24, r.height - 84)
        if not s:
            c.text("Select an organism in the population strip", area.topleft, color=MUTED)
            c.text("or a generation on the timeline.", (area.x, area.y + 18), color=MUTED)
            return
        c.clip(area)
        y = area.y - self.scroll
        end = getattr(self, f"_{self.tab.lower()}")(c, area, y, s, cfg, lineage, viewer)
        c.clip(None)
        self.content = end - y
        hidden = max(0, self.content - area.height)
        self.scroll = min(self.scroll, hidden)
        scrollbar(c, Rect(area.x, area.y, area.width + 10, area.height), hidden, self.scroll)

    @staticmethod
    def _row(c: Canvas, area: Rect, y: int, name: str, value: str) -> int:
        c.text(name, (area.x, y), color=MUTED)
        c.text(value, (area.right, y), align="right")
        return y + 20

    def _overview(self, c, area, y, s, cfg, lineage, viewer) -> int:
        parts, joints = s.genome.expressed()
        rows = [("Fitness", "-" if s.record.fitness is None else f"{s.record.fitness:.3f}"),
                (measure(cfg).capitalize(), "-" if s.record.displacement is None else f"{s.record.displacement:.2f} m"),
                ("Mass", f"{sum(s.genome.bodies[b].mass for b in parts):.2f} kg"),
                ("Bodies", f"{len(parts)}"),
                ("Joints", f"{len(joints)}, {sum(j.motor for j in joints)} motorised"),
                ("Silent genes", f"{len(s.genome.bodies) + len(s.genome.joints) - len(parts) - len(joints)}"),
                ("Energy budget", f"{cfg.energy.budget:.0f} J")]
        if cfg.body.sensors:
            rows.insert(5, ("Sensors in use", f"{len(s.genome.active_reflexes())}"))
        for name, value in rows:
            y = self._row(c, area, y, name, value)
        ev = s.evaluation
        if ev and (len(ev.trials) > 1 or not ev.complete):
            # More tests can only matter to a machine that has not failed one yet.
            waiting = not ev.proven and ev.passed == len(ev.trials) or not ev.complete
            y = self._row(c, area, y, "Tests passed", f"{ev.passed} of {len(ev.trials)}"
                          + (", not fully tested" if waiting else ""))
        y += 10
        c.text("Engineering error", (area.x, y), "bold")
        y += 26
        # Population members carry their measurements; for ancestors the replay supplies them.
        result, spread = None, 0.0
        if s.evaluation:
            result, spread = s.evaluation.main, s.evaluation.spread
        elif viewer.leader and viewer.leader.done and viewer.genomes[0] is s.genome:
            result = viewer.leader.result()
        if result is None:
            c.text("Measured when the current replay ends.", (area.x, y), color=MUTED)
            return y + 20
        errors = error_vector(result, cfg, spread)
        for name, value in errors.items():
            weight = getattr(cfg.fitness, name)
            if not weight:                       # does not count in this evolution
                continue
            c.text(f"{name}  ×{weight:.2f}", (area.x, y), color=MUTED)
            c.text(f"{value:.2f}", (area.right, y), align="right")
            track = Rect(area.x, y + 19, area.width, 5)
            c.fill(RAISED, track, 2)
            if value > 0:
                c.fill(STEEL, Rect(track.x, track.y, max(2, int(track.width * value)), 5), 2)
            y += 32
        y = self._row(c, area, y, "Weighted error J", f"{objective(errors, cfg):.3f}")
        y = self._row(c, area, y, "Fitness, this start", f"{fitness(result, cfg, spread):.3f}")
        y = self._row(c, area, y, "Energy used", f"{result.energy_used:.1f} J")
        y = self._row(c, area, y, "Time", f"{result.time:.1f} s")
        y = self._row(c, area, y, "Trial ended", result.reason)
        return y

    def _genome(self, c, area, y, s, cfg, lineage, viewer) -> int:
        built, _ = s.genome.expressed()
        for b in s.genome.bodies.values():
            c.fill(MATERIAL_COLORS[b.material], Rect(area.x, y + 4, 10, 10), 2)
            tag = " (root)" if b.id == s.genome.root else "" if b.id in built else " (silent)"
            c.text(f"Body {b.id}{tag}", (area.x + 16, y), "bold")
            c.text(b.material, (area.right, y + 1), color=MUTED, align="right")
            c.text(f"{b.length * 100:.1f} × {b.width * 100:.1f} × {b.thickness * 100:.1f} cm, "
                   f"{b.mass:.2f} kg", (area.x + 16, y + 20), color=MUTED)
            if b.origin is not None:
                c.text(f"copy of {b.origin}", (area.right, y + 20), color=MUTED, align="right")
            y += 46
        for j in s.genome.joints.values():
            c.text(f"Joint {j.id}: {j.parent} to {j.child}", (area.x, y), "bold")
            c.text("silenced" if not j.enabled else "motor" if j.motor else "passive",
                   (area.right, y + 1), color=MUTED, align="right")
            lines = [f"angle {math.degrees(j.angle):.0f}°, limits {math.degrees(j.lower):.0f}° to "
                     f"{math.degrees(j.upper):.0f}°", f"stiffness {j.stiffness:.2f} N·m/rad"]
            if j.motor:
                lines += [f"motor {j.max_torque:.2f} N·m, {j.max_speed:.1f} rad/s",
                          f"drive {j.amplitude:.0%}, {j.frequency:.2f} Hz, phase "
                          f"{math.degrees(j.phase):.0f}°"]
            for i, line in enumerate(lines):
                c.text(line, (area.x, y + 20 + 18 * i), color=MUTED)
            y += 30 + 18 * len(lines)
        # Live readings come from the replay, when it is showing this organism.
        live = viewer.leader if viewer.genomes and viewer.genomes[0] is s.genome else None
        readings = {x.gene.id: x.reading for x in live.senses} if live else {}
        in_use = {x.id for x in s.genome.active_reflexes()}
        for x in s.genome.reflexes.values():
            c.fill(SENSE, Rect(area.x, y + 4, 10, 10), 2)
            if x.id not in in_use:              # hollow: inherited but not wired to a working motor
                c.fill(PANEL, Rect(area.x + 1, y + 5, 8, 8), 1)
            c.text(f"Sensor {x.id}: {x.kind}", (area.x + 16, y), "bold")
            c.text(f"reads {readings[x.id]:.2f}" if x.id in readings else
                   "" if x.id in in_use else "not in use",
                   (area.right, y + 1), color=MUTED, align="right")
            part = "joint" if x.kind in JOINT_SENSORS else "body"
            lines = [f"on {part} {x.site}, drives {x.drive} of joint {x.motor}",
                     f"weight {x.weight:+.2f}, gain {x.gain:.1f}, threshold {x.threshold:+.2f}"]
            for i, line in enumerate(lines):
                c.text(line, (area.x + 16, y + 20 + 18 * i), color=MUTED)
            y += 30 + 18 * len(lines)
        return y

    def _graph(self, c, area, y, s, cfg, lineage, viewer) -> int:
        """Bodies as nodes by depth; solid edges are motors, thin ones passive."""
        g, levels, depth = s.genome, [], {s.genome.root: 0}
        for b in g.subtree(g.root):
            for j in g.children(b):
                depth[j.child] = depth[b] + 1
        for b, d in depth.items():
            while len(levels) <= d:
                levels.append([])
            levels[d].append(b)
        spot = {}
        for row in levels:
            lines = math.ceil(len(row) / (area.width // 48))      # crowded levels are staggered
            for i, b in enumerate(row):
                spot[b] = (area.x + area.width * (i + 1) / (len(row) + 1), y + 24 + 40 * (i % lines))
            y += 74 + 40 * (lines - 1)
        built, _ = g.expressed()
        for j in g.joints.values():
            a, b = spot[j.parent], spot[j.child]
            live = j.child in built
            c.line(INK if live else LINE, a, b, 4 if j.motor else 1)
        for b, p in spot.items():
            color = MATERIAL_COLORS[g.bodies[b].material] if b in built else LINE
            c.circle(color, p, 18)
            c.circle(RAISED, p, 15)
            c.text(str(b), (p[0], p[1] - 9), align="center")
        c.text("Thick line: motor. Thin line: passive.", (area.x, y + 10), color=MUTED)
        c.text("Grey: silent, inherited but not built.", (area.x, y + 28), color=MUTED)
        return y + 52

    def _ancestry(self, c, area, y, s, cfg, lineage, viewer) -> int:
        if s.record.id not in lineage.records:
            return y
        chain = lineage.ancestry(s.record.id)
        c.text(f"{len(chain) - 1} ancestors, founder #{chain[-1].id}", (area.x, y), "bold")
        y += 26
        for r in chain:
            row = Rect(area.x, y, area.width, 20)
            if area.contains(row) and r.genome is not None:
                self._links.append((row, r.id))
                if row.collidepoint(self.mouse):
                    c.fill(RAISED, row, 3)
            c.text(f"Gen {r.born}  #{r.id}", (area.x + 4, y + 1))
            c.text("" if r.fitness is None else f"fitness {r.fitness:.3f}", (area.right - 4, y + 1),
                   color=MUTED, align="right")
            y += 21
            notes = [text for _, text in r.mutations] or ["random founder" if not r.parents else "exact copy"]
            for text in notes:
                c.text(text, (area.x + 16, y), color=MUTED, width=area.width - 20)
                y += 17
            y += 5
        return y
