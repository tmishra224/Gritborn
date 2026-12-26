"""Runs an experiment on a background thread, so the interface never blocks evolution.

The thread is the only writer of the Evolution object. The interface sends commands, which are
carried out between generations, and reads lists that are only ever replaced or appended to.

It also keeps experiments safe: they save themselves, a new one never takes the name of a saved one, a
ready-made example is copied before it changes, and the first overwrite of an opened save keeps the old file.
"""
from __future__ import annotations

import queue
import shutil
import threading
from pathlib import Path
from typing import Any, Callable

from ..core.config import ExperimentConfig
from ..evolution.engine import Evolution
from ..evolution.evaluation import Evaluator
from ..storage import checkpoints
from ..storage.library import folder_title

#: Changing any of these sections alters what a fitness value means.
_AFFECTS_FITNESS = {"physics", "energy", "challenge", "fitness"}
SAVE_EVERY = 25                          # generations between automatic saves while running
KEPT = "checkpoint.before.json.gz"       # an opened save as it was, once it is first overwritten


class Lab:
    def __init__(self, cfg: ExperimentConfig, workers: int | None = None,
                 runs: str | Path = "runs") -> None:
        self.evaluator = Evaluator(workers)
        self.evo = Evolution(cfg, self.evaluator)
        self.runs = Path(runs)
        self.running = False
        self.busy = False
        self.message = "Ready. Press Start to begin evolution."
        self.failed = False
        self.example = False             # showing a ready-made evolution, which must not change
        self.unsaved = 0                 # generations not yet saved
        self.copied = ""                 # name given to the latest automatic copy
        self.pending: dict[tuple[str, str], Any] = {}
        self._settings = threading.Lock()   # held while settings are queued or put into effect
        self._written: set[Path] = set()
        self._opened: Path | None = None # the save this experiment was loaded from
        self._commands: queue.Queue[Callable[[], None] | None] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # -- interface side ---------------------------------------------------------------

    def start(self) -> None:
        self.running = True
        self._commands.put(lambda: None)

    def pause(self) -> None:
        self.running = False
        self._commands.put(self._keep)

    def step(self) -> None:
        self.running = False
        self._commands.put(self._advance)

    def set(self, section: str, name: str, value: Any) -> None:
        """Queue a setting; it takes effect when the next generation begins. Going back to the value in effect
        leaves nothing to do."""
        with self._settings:
            if value == self.in_effect(section, name):
                self.pending.pop((section, name), None)
            else:
                self.pending[section, name] = value

    def in_effect(self, section: str, name: str) -> Any:
        return getattr(getattr(self.evo.cfg, section), name)

    def restart(self, cfg: ExperimentConfig, run: bool = False) -> None:
        def work() -> None:
            self._keep()
            self.evo, self.example, self.unsaved = Evolution(cfg, self.evaluator), False, 0
            self.pending.clear()
            self.message = f"New experiment, seed {cfg.seed}."
            self.running = run
        self.running = False
        self._commands.put(work)

    def save(self) -> None:
        def work() -> None:
            if self.evo.generation < 0:
                self.message = "Nothing to save yet."
            elif self.example:
                self.message = "Ready-made evolutions are already saved."
            else:
                self.message = f"Saved {self._store()}"
        self._commands.put(work)

    def load(self, path: Path, example: bool = False) -> None:
        def work() -> None:
            self._keep()
            evo = checkpoints.load(path, self.evaluator)
            self.evo, self.example, self.unsaved = evo, example, 0
            self._opened = path.resolve()
            self.pending.clear()
            self.message = f"Loaded. It is at generation {evo.generation}."
        self.running = False
        self._commands.put(work)

    def branch(self) -> None:
        """Carry on under a new name, so that the saved original is not replaced."""
        def work() -> None:
            self._keep()
            self._copy()
            self.message = "A copy. The original is untouched."
        self._commands.put(work)

    def close(self) -> None:
        self.running = False
        self._commands.put(self._keep)
        self._commands.put(None)
        self._thread.join(timeout=30)
        self.evaluator.close()

    # -- worker side ------------------------------------------------------------------

    def _folder(self, name: str) -> Path:
        return self.runs / f"{name}-s{self.evo.cfg.seed}"

    def _rename(self, base: str) -> None:
        """Take `base` as name, or `base 2`, `base 3` and so on if that is already saved."""
        name, n = base, 1
        taken = {folder_title(p.name).casefold() for p in self.runs.glob("*")}
        while folder_title(self._folder(name).name).casefold() in taken:
            n += 1
            name = f"{base} {n}"
        cfg = self.evo.cfg.copy()
        cfg.name = name
        self.evo.cfg = cfg

    def _copy(self) -> None:
        base, _, number = self.evo.cfg.name.rpartition(" ")
        self._rename(base if base and number.isdigit() else self.evo.cfg.name)
        self.example, self.unsaved = False, self.evo.generation + 1
        self.copied = self.evo.cfg.name

    def _store(self) -> Path:
        path = self._folder(self.evo.cfg.name) / "checkpoint.json.gz"
        if path.exists() and path not in self._written:
            if path.resolve() == self._opened:
                shutil.copy2(path, path.with_name(KEPT))
            else:                        # not ours: from another window, or a save in a renamed folder
                self._copy()
                path = self._folder(self.evo.cfg.name) / "checkpoint.json.gz"
        checkpoints.save(self.evo, path)
        checkpoints.write_metrics(self.evo.history, path.with_name("metrics.csv"))
        self._written.add(path)
        self.unsaved = 0
        return path

    def _keep(self) -> None:
        """Save whatever would otherwise be lost."""
        if self.unsaved and not self.example:
            self.message = f"Saved {self._store()}"

    def _advance(self) -> None:
        if self.example:
            self._copy()
        elif self.evo.generation < 0:
            self._rename(self.evo.cfg.name)
        with self._settings:
            if self.pending:
                changes, self.pending = self.pending, {}
                cfg = self.evo.cfg.copy()
                for (section, name), value in changes.items():
                    setattr(getattr(cfg, section), name, value)
                cfg.validate()
                self.evo.cfg = cfg
                if any(section in _AFFECTS_FITNESS for section, _ in changes):
                    self.evo.must_reevaluate = True
        self.evo.advance()
        self.unsaved += 1
        self.message = f"Generation {self.evo.generation} complete."
        if self.unsaved >= SAVE_EVERY:
            self._store()

    def _loop(self) -> None:
        while True:
            try:
                command = self._commands.get(block=not self.running)
            except queue.Empty:
                command = self._advance
            if command is None:
                return
            self.busy = True
            try:
                command()
                self.failed = False
            except Exception as error:      # shown to the user; the thread must survive
                self.running, self.failed = False, True
                self.message = f"{type(error).__name__}: {error}"
            self.busy = False
