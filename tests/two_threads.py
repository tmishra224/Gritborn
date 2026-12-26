"""Replays come and go in one thread while another keeps Python tidying up, as in the window. Run by test_safety.py
in a process of its own, because Chipmunk ends the whole program when something goes wrong.

    python tests/two_threads.py SECONDS
"""
import gc
import sys
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]

from helpers import make_trial, small_config, valid_genome

from mechgenesis.core.worlds import enter


def tidy(end: float) -> None:
    while time.monotonic() < end:
        gc.collect()
        time.sleep(0.002)


def main(seconds: float) -> None:
    sys.setswitchinterval(1e-5)                          # let the threads take turns as often as possible
    cfg = small_config()
    enter(cfg, "caves")
    genomes = [valid_genome(seed, cfg) for seed in range(10)]
    cfg.body.sensors, cfg.body.initial_reflexes = True, (2, 4)          # a sensor and its trial refer to each other
    genomes += [valid_genome(seed, cfg) for seed in range(10)]
    end, replays = time.monotonic() + seconds, 0
    threading.Thread(target=tidy, args=(end,), daemon=True).start()
    while time.monotonic() < end:
        trial = make_trial(genomes[replays % 20], cfg)
        for _ in range(5):
            trial.step()
            trial.space.shape_query(trial._first)
        replays += 1
    print("replays", replays)


if __name__ == "__main__":
    main(float(sys.argv[1]))
