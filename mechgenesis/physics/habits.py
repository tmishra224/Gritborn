"""How a machine moves, seen from outside: which parts it uses as feet, and how it leaves the ground.

Nothing here is used for scoring, so evolution never learns what is being counted.
"""
from __future__ import annotations

from .world import Trial

EVERY = 4                        # steps between looks
FOOT = 0.03                      # share of the time a part must touch the ground to count as a foot
JUMP = 0.1                       # s in the air that count as a jump


class Habits:
    """Call `watch()` after every step of `trial`."""

    def __init__(self, trial: Trial) -> None:
        self.trial = trial
        self._shapes = [next(iter(b.shapes)) for b in trial.bodies]
        self._touches = [0] * len(trial.bodies)
        self._looks = self._lifted = self._air = self._flight = 0
        self._height = 0.0
        self._long = round(JUMP / (EVERY * trial.dt))      # looks in the air that make a jump
        self.jumps, self.highest = 0, 0.0        # jumps so far, and the clearance of the highest, m

    def watch(self) -> None:
        t = self.trial
        if t.settling or t.done or t.steps % EVERY or t.energy_left <= 0:
            return
        self._looks += 1
        touching = [bool(t.space.shape_query(s)) for s in self._shapes]
        for i, on in enumerate(touching):
            self._touches[i] += on
        self._lifted += not touching[0]
        if not any(touching):
            self._air += 1
            self._flight += 1
            self._height = max(self._height, t.clearance())
            if self._flight == self._long:
                self.jumps += 1
            if self._flight >= self._long:
                self.highest = max(self.highest, self._height)
            return
        self._flight, self._height = 0, 0.0

    def _share(self, count: int) -> float:
        return count / self._looks if self._looks else 0.0

    @property
    def feet(self) -> int:
        """Parts, other than the first body, that keep touching the ground."""
        return sum(self._share(n) >= FOOT for n in self._touches[1:])

    @property
    def lifted(self) -> float:
        """Share of the time the first body is off the ground."""
        return self._share(self._lifted)

    @property
    def airborne(self) -> float:
        """Share of the time nothing touches the ground."""
        return self._share(self._air)
