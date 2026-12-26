import json
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]

from gui import launch
from helpers import small_config

from mechgenesis.evolution.engine import Evolution
from mechgenesis.storage import checkpoints


@pytest.fixture(scope="module")
def examples(tmp_path_factory):
    """Two small ready-made evolutions, one on each kind of ground."""
    folder = tmp_path_factory.mktemp("examples")
    index = []
    for i, ground in enumerate(("locomotion", "obstacles")):
        cfg = small_config()
        cfg.name, cfg.challenge.name = f"Example {i}", ground
        evo = Evolution(cfg)
        evo.run(6)
        checkpoints.save(evo, folder / f"{i}.json.gz")
        index.append({"file": f"{i}.json.gz", "title": f"Example {i}",
                      "about": "A few generations of small machines, made for these tests."})
    (folder / "index.json").write_text(json.dumps(index))
    return folder


@pytest.fixture
def app(tmp_path, examples):
    """Opened with a small configuration, so in the laboratory."""
    a = launch(tmp_path, examples, small_config())
    yield a
    a.close()


@pytest.fixture
def visitor(tmp_path, examples):
    """Opened with nothing, as a person would. New experiments are kept small and quick."""
    a = launch(tmp_path, examples)
    a.base = small_config()
    a.library.wait()
    a.frame(0.01)
    yield a
    a.close()
