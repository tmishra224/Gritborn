"""How do machines answer a hardship? Evolve them in several worlds, then compare the winners.

    python scripts/answers.py evolve FOLDER --seeds 401 402 --generations 60 --workers 12
    python scripts/answers.py compare FOLDER

Every demanding world has the same body rules, and the plain has no hardship, so what differs from the plain is
an answer. `compare` prints what the winners are like in their own world, and how far each gets in all the others:
a real answer to a hardship should do best against that hardship.

`evolve` saves as it goes and carries on where it stopped.
"""
from __future__ import annotations

import argparse
import copy
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mechgenesis.challenges.base import make_challenge
from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.worlds import WORLDS, enter
from mechgenesis.evolution.engine import Evolution
from mechgenesis.evolution.evaluation import begin_worker
from mechgenesis.physics.habits import Habits
from mechgenesis.physics.world import Trial
from mechgenesis.storage import checkpoints

TITLES = {w.challenge: w.title for w in WORLDS if w.settings}
SAVE_EVERY = 20
RARE = 0.01                      # a trait differs if luck alone would do it less often than this


def grow(folder: str, world: str, seed: int, generations: int) -> str:
    path, start = Path(folder) / f"{world}-{seed}.json.gz", time.time()
    if path.exists():
        evo = checkpoints.load(path)
    else:
        cfg = ExperimentConfig(name=world, seed=seed)
        enter(cfg, world)
        # The usual ones until 2026-12-25. The results in the log and the machines in the film need them.
        cfg.evolution.mutation_mean, cfg.evolution.mutation_scale, cfg.evolution.fine_from = 2.0, 1.0, 0
        evo = Evolution(cfg)
    while evo.generation + 1 < generations:
        evo.advance()
        if (evo.generation + 1) % SAVE_EVERY == 0:
            checkpoints.save(evo, path)
    checkpoints.save(evo, path)
    best = evo.history[-1]["best_displacement"]
    return f"{world:9} seed {seed}: {best:.2f} m after {generations} generations, {(time.time() - start) / 60:.0f} min"


def reach(genome, cfg: ExperimentConfig) -> float:
    """Metres on average, over the five normal starts."""
    challenge = make_challenge(cfg)
    starts = challenge.scenarios()[:cfg.challenge.starts]
    return sum(max(0.0, Trial(genome, cfg, challenge, s).run().displacement) for s in starts) / len(starts)


def needed(genome, cfg: ExperimentConfig) -> tuple[int, int]:
    """Bars and motors without which the machine gets less than 90% as far."""
    whole, (_, joints) = reach(genome, cfg), genome.expressed()

    def matters(i: int, **change) -> bool:
        hurt = copy.deepcopy(genome)
        hurt.joints[i] = replace(hurt.joints[i], **change)
        return reach(hurt, cfg) < 0.9 * whole
    return (1 + sum(matters(j.id, enabled=False) for j in joints),
            sum(matters(j.id, amplitude=0.0) for j in joints if j.motor))


def portrait(path: str) -> dict:
    """What a winner is like in its own world, and how far it gets in every other one."""
    evo = checkpoints.load(path)
    cfg, genome = evo.cfg, evo.champion().genome
    challenge = make_challenge(cfg)
    trial = Trial(genome, cfg, challenge, challenge.scenarios()[0])
    habits, heights, stances = Habits(trial), [], []
    while not trial.done:
        trial.step()
        habits.watch()
        if not trial.settling and trial.steps % 24 == 0 and trial.energy_left > 0:
            corners = [b.local_to_world(p) for b, s in zip(trial.bodies, habits._shapes) for p in s.get_vertices()]
            above = [p.y - max(-0.3, trial.scenario.terrain.height(p.x)) for p in corners]
            heights.append(max(above))
            low = [p.x for p, h in zip(corners, above) if h < 0.03]
            stances.append(max(low) - min(low) if low else 0.0)
    visits = {}
    for world in TITLES:
        other = cfg.copy()
        enter(other, world)
        visits[world] = reach(genome, other)
    parts = trial.phenotype.parts
    bars, motors = needed(genome, cfg)
    return {"world": cfg.challenge.name, "seed": cfg.seed, "generations": len(evo.champions),
            "visits": visits, "bars": bars, "of": len(parts), "motors": motors,
            "feet": habits.feet, "load up": 100 * habits.lifted, "in the air": 100 * habits.airborne,
            "tall": 100 * median(heights), "stance": 100 * median(stances),
            "weight": trial.mass - cfg.body.load,
            "bar": 100 * sum(p.gene.length for p in parts) / len(parts)}


COLUMNS = (("of", "bars", ".0f"), ("bars", "bars needed", ".0f"), ("motors", "motors needed", ".0f"),
           ("feet", "feet", ".0f"),
           ("load up", "load up %", ".0f"), ("in the air", "airborne %", ".0f"), ("tall", "height cm", ".0f"),
           ("stance", "stance cm", ".0f"), ("bar", "bar cm", ".0f"), ("weight", "weight kg", ".2f"))


def compare(folder: str, workers: int) -> None:
    with ProcessPoolExecutor(workers, initializer=begin_worker) as pool:
        found = list(pool.map(portrait, [str(p) for p in sorted(Path(folder).glob("*.json.gz"))]))
    worlds = [w for w in TITLES if any(f["world"] == w for f in found)]
    print("Each winner in its own world")
    print(f"{'':16}" + "".join(f"{name:>14}" for _, name, _ in COLUMNS))
    for w in worlds:
        for f in (f for f in found if f["world"] == w):
            print(f"{TITLES[w]:11}{f['seed']:4} " + "".join(f"{f[key]:14{form}}" for key, _, form in COLUMNS))
    print("\nHow far winners get in every world, m (median over seeds; * is home)")
    print(f"{'winners from':16}" + "".join(f"{TITLES[w]:>12}" for w in TITLES))
    table = {w: {v: median(f["visits"][v] for f in found if f["world"] == w) for v in TITLES} for w in worlds}
    for w in worlds:
        print(f"{TITLES[w]:16}" + "".join(f"{table[w][v]:11.2f}" + ("*" if v == w else " ") for v in TITLES))
    if "plain" in worlds:
        print("\nIs the hardship answered? (natives get 20% further in it than creatures of the plain, "
              "and differ in body)")
        calm = [f for f in found if f["world"] == "plain"]
        for w in worlds[1:]:
            natives = [f for f in found if f["world"] == w]
            ours, theirs = table[w][w], table["plain"][w]
            odds = {key: chance([f[key] for f in natives], [f[key] for f in calm]) for key, *_ in COLUMNS[1:]}
            differ = [f"{'more' if odds[key] > 0 else 'less'} {name}" for key, name, _ in COLUMNS[1:]
                      if abs(odds[key]) < RARE]
            yes = ours >= 1.2 * theirs and bool(differ)
            print(f"{TITLES[w]:11} {'YES' if yes else 'no ':3}  natives {ours:.2f} m, from the plain {theirs:.2f} m   "
                  f"{', '.join(differ) or 'no trait differs'}")
            print(f"{'':15}needed bars {median(f['bars'] for f in natives):g}, in the plain "
                  f"{median(f['bars'] for f in calm):g}; by luck alone in {abs(odds['bars']):.1%} of cases")


def chance(a: list[float], b: list[float]) -> float:
    """How often luck alone would set two groups this far apart; negative if `a` has the smaller values.

    Exact rank-sum test: every way of dealing the pooled values out to the two groups is tried.
    """
    pool = sorted(a + b)
    rank = {v: (2 * pool.index(v) + pool.count(v) + 1) / 2 for v in pool}          # equal values share a rank
    ranks, middle = [rank[v] for v in a + b], len(a) * (len(pool) + 1) / 2
    seen = sum(ranks[:len(a)]) - middle
    splits = [abs(sum(c) - middle) for c in combinations(ranks, len(a))]
    return math.copysign(sum(s >= abs(seen) - 1e-9 for s in splits) / len(splits), seen or 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("evolve", "compare"))
    parser.add_argument("folder")
    parser.add_argument("--worlds", nargs="+", choices=tuple(TITLES), default=list(TITLES))
    parser.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    parser.add_argument("--generations", type=int, default=60)
    parser.add_argument("--workers", type=int, default=8)
    a = parser.parse_args()
    if a.what == "compare":
        return compare(a.folder, a.workers)
    Path(a.folder).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(a.workers, initializer=begin_worker) as pool:
        for done in as_completed([pool.submit(grow, a.folder, w, s, a.generations)
                                  for s in a.seeds for w in a.worlds]):
            print(done.result(), flush=True)


if __name__ == "__main__":
    main()
