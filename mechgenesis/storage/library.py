"""The evolutions a person can open: ready-made examples and their own saved runs."""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..core.config import ExperimentConfig
from ..core.worlds import WORLDS
from ..evolution.engine import Evolution
from . import checkpoints

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@dataclass
class Entry:
    path: Path
    title: str
    about: str = ""
    example: bool = False
    hardship: bool = False           # an example that shows what one hardship did to a body
    evo: Evolution | None = field(default=None, repr=False)      # filled in by the background reader
    broken: bool = False


def name_of(cfg: ExperimentConfig) -> str:
    """The name of a new experiment, after its world: "Caves on ice on the Moon", "Caves with gravity 7.4".

    It becomes a folder, so it may only use what `ExperimentConfig.validate` allows: no commas.
    """
    ground = next(w.title for w in WORLDS if w.challenge == cfg.challenge.name)
    grips = {0.1: " on ice", 0.6: "", 1.0: " on rubber"}
    gravities = {1.62: " on the Moon", 3.72: " on Mars", 9.81: "", 20.0: " under heavy gravity"}
    g, grip = cfg.physics.gravity, cfg.physics.friction
    odd = [f"{what} {value}" for what, value, usual in (("grip", f"{grip:.2f}", grip in grips),
                                                        ("gravity", f"{g:.1f}", g in gravities)) if not usual]
    return ground + grips.get(grip, "") + gravities.get(g, "") + (f" with {' and '.join(odd)}" if odd else "")


def title_of(name: str, seed: int | str | None) -> str:
    """What people see: "Caves on ice, seed 205", or "Caves on ice, seed 205 (2)" for the experiment "Caves on ice 2"."""
    name, number = re.fullmatch(r"(.+?)(?: (\d+))?", name).groups()
    name = name.replace(" - ", " on ").replace("-", " ").replace("_", " ")       # "Caves - ice" is an older name
    return (name[:1].upper() + name[1:] + (f", seed {seed}" if seed is not None else "")
            + (f" ({number})" if number else ""))


def folder_title(folder: str, seed: int | None = None) -> str:
    """The title of a save, from its folder, so that no two saves share one. `seed` is used if the folder has none."""
    name, _, last = folder.rpartition("-s")
    return title_of(name, last) if name and last.isdigit() else title_of(folder, seed)


def settled(cfg: ExperimentConfig) -> bool:
    """Whether "solved" can be trusted: on obstacles, only if the best machine had to pass proof starts."""
    return cfg.challenge.name == "locomotion" or cfg.challenge.proof_starts > 0


def describe(cfg: ExperimentConfig) -> str:
    ground = next(w.title for w in WORLDS if w.challenge == cfg.challenge.name)
    g, grip = cfg.physics.gravity, cfg.physics.friction
    return (ground + ("" if g == 9.81 else f", gravity {g:.1f}") + (", slippery" if grip < 0.3 else "")
            + (", with senses" if cfg.body.sensors else ""))


class Library:
    """Lists entries at once and reads the files in the background. An unreadable file is only marked."""

    def __init__(self, runs: str | Path, examples: Path = EXAMPLES) -> None:
        self.runs, self.folder = Path(runs), examples
        self.examples: list[Entry] = []
        index = examples / "index.json"
        if index.exists():
            for e in json.loads(index.read_text(encoding="utf-8")):
                self.examples.append(Entry(examples / e["file"], e["title"], e["about"], True, e.get("hardship", False)))
        self.saved: list[Entry] = []
        self._read: dict[tuple[Path, float], Entry] = {}
        self._reader: threading.Thread | None = None
        self.refresh()

    def refresh(self) -> None:
        """Look again at what is saved, newest first. Files already read and unchanged are not reread."""
        found = []
        for path in self.runs.glob("*/checkpoint.json.gz"):
            try:
                found.append((path.stat().st_mtime, path))
            except OSError:              # removed while we were looking
                continue
        saved = []
        for modified, path in sorted(found, reverse=True):
            if (path, modified) not in self._read:
                self._read[path, modified] = Entry(path, folder_title(path.parent.name))
            saved.append(self._read[path, modified])
        self.saved = saved
        todo = [e for e in self.examples + saved if not e.evo and not e.broken]
        if todo:
            self._reader = threading.Thread(target=self._load, args=(todo, self._reader), daemon=True)
            self._reader.start()

    @staticmethod
    def _load(entries: list[Entry], earlier: threading.Thread | None) -> None:
        if earlier:
            earlier.join()
        for e in entries:
            if e.evo or e.broken:
                continue
            try:
                evo = checkpoints.load(e.path)
                evo.champion()                       # raises if the file holds no generations
                if not e.example:
                    e.title = folder_title(e.path.parent.name, evo.cfg.seed)
                    n, saved = len(evo.history), datetime.fromtimestamp(e.path.stat().st_mtime)
                    e.about = (f"{describe(evo.cfg)}. {n} generation{'s' * (n != 1)}, "
                               f"saved {saved.day} {saved:%B}")
                e.evo = evo
            except Exception:                        # any damage at all: show it as unreadable
                e.broken = True

    def wait(self) -> None:
        """Until everything listed has been read."""
        if self._reader:
            self._reader.join()
