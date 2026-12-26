"""Show that a change to the simulator leaves every result bit-identical, and time it.

    python scripts/exact.py save     before the change
    python scripts/exact.py check    after it

The reference stays in runs/ and is only valid on the machine that made it.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mechgenesis.challenges.base import make_challenge
from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.randomness import stream
from mechgenesis.genetics.genome import IdAllocator, random_genome
from mechgenesis.genetics.validation import is_valid
from mechgenesis.physics.world import Trial

REFERENCE = ROOT / "runs" / "_exact.json"


def fingerprint(job: tuple[int, str, int]) -> list[str]:
    """Final state of one random machine, to the last bit."""
    seed, name, divisor = job
    cfg = ExperimentConfig()
    cfg.challenge.name = name
    cfg.challenge.proof_starts = 0          # keeps the last scenario the one the reference was made with
    rng, ids = stream(seed, "exact"), IdAllocator()
    genome = random_genome(rng, ids, cfg.body)
    while not is_valid(genome, cfg.body):
        genome = random_genome(rng, ids, cfg.body)
    challenge = make_challenge(cfg)
    trial = Trial(genome, cfg, challenge, challenge.scenarios()[-1],
                  cfg.physics.timestep / divisor)
    result = trial.run()
    state = [(*b.position, b.angle, *b.velocity, b.angular_velocity) for b in trial.bodies]
    return [repr(result), repr(state), str(trial.steps)]


def microseconds_per_step() -> float:
    """Best of three on one core. Meaningful only when nothing else is running."""
    best = float("inf")
    for _ in range(3):
        started = time.perf_counter()
        steps = sum(int(fingerprint((s, "obstacles", 1))[2]) for s in range(8))
        best = min(best, (time.perf_counter() - started) / steps * 1e6)
    return best


def main() -> None:
    if sys.argv[1:] not in (["save"], ["check"]):
        raise SystemExit(__doc__)
    jobs = [(s, name, 2 if s % 5 == 0 else 1)
            for s in range(60) for name in ("locomotion", "obstacles")]
    speed = microseconds_per_step()
    with ProcessPoolExecutor(8) as pool:
        now = list(pool.map(fingerprint, jobs, chunksize=4))
    if sys.argv[1] == "save":
        REFERENCE.parent.mkdir(exist_ok=True)
        REFERENCE.write_text(json.dumps({"speed": speed, "results": now}), encoding="utf-8")
        print(f"saved {len(now)} results, {speed:.1f} us/step")
        return
    before = json.loads(REFERENCE.read_text(encoding="utf-8"))
    changed = sum(a != b for a, b in zip(now, before["results"]))
    print(f"{changed} of {len(now)} results changed; {before['speed']:.1f} -> {speed:.1f} us/step")
    raise SystemExit(changed > 0)


if __name__ == "__main__":
    main()
