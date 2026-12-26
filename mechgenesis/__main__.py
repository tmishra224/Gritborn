"""Command line: gui (default), run, compare, verify."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import NAME
from .core.config import CHALLENGES, DIVERSITY, MODES, ExperimentConfig
from .core.worlds import amount, endless, enter, measure
from .evolution.engine import Evolution
from .evolution.evaluation import Evaluator, evaluate, reliability, unseen_starts
from .experiments.compare import CONDITIONS, compare, summary
from .storage import checkpoints


def _config(a: argparse.Namespace) -> ExperimentConfig:
    cfg = ExperimentConfig.load(a.config) if a.config else ExperimentConfig()
    if a.challenge and a.challenge != cfg.challenge.name:
        enter(cfg, a.challenge)
    for section, name, value in (
            (cfg, "seed", a.seed), (cfg.evolution, "population", a.population),
            (cfg.evolution, "mode", a.mode), (cfg.evolution, "diversity", a.diversity),
            (cfg.body, "sensors", a.sensors),
            (cfg.challenge, "duration", a.duration),
            (cfg.challenge, "environments", a.environments)):
        if value is not None:
            setattr(section, name, value)
    cfg.validate()
    return cfg


def cmd_gui(a: argparse.Namespace) -> None:
    from .visualization.app import App
    App(_config(a), a.resume, a.workers).run()


def cmd_run(a: argparse.Namespace) -> None:
    with Evaluator(a.workers) as pool:
        if a.resume:
            evo = checkpoints.load(a.resume, pool)
            if a.branch:        # new conditions, starting from the saved population
                evo.cfg = ExperimentConfig.load(a.branch)
                evo.must_reevaluate = True
        else:
            evo = Evolution(_config(a), pool)
        out = Path(a.out or f"runs/{evo.cfg.name}-s{evo.cfg.seed}")
        for n in range(a.generations or evo.cfg.evolution.generations):
            s = evo.advance()
            print(f"gen {s['generation']:4}  best {s['best_fitness']:6.3f}  "
                  f"mean {s['mean_fitness']:6.3f}  {s['best_displacement']:6.2f} m  "
                  f"starts {s['best_passed']}/{s['best_starts']}  "
                  f"solved {s['success_rate']:4.0%}  diversity {s['diversity']:.2f}  "
                  f"{s['evaluations_per_second']:4.0f} evals/s", flush=True)
            if (n + 1) % 25 == 0:
                checkpoints.save(evo, out / "checkpoint.json.gz")
        path = checkpoints.save(evo, out / "checkpoint.json.gz")
        checkpoints.write_metrics(evo.history, out / "metrics.csv")
        print(f"saved {path}")


def cmd_compare(a: argparse.Namespace) -> None:
    report = compare(_config(a), a.seeds, a.generations or 15, a.workers, a.conditions,
                     a.out or "runs/compare.json", a.trials)
    print("\n" + summary(report))


def cmd_verify(a: argparse.Namespace) -> None:
    """Retest the best organism at smaller timesteps and from unseen starts."""
    evo = checkpoints.load(a.checkpoint)
    best = evo.champion()
    print(f"organism #{best.id}, born in generation {best.born}")
    for divisor in (1, 2, 4):
        dt = evo.cfg.physics.timestep / divisor
        r = evaluate(best.genome, evo.cfg, dt)
        print(json.dumps({"timestep": f"1/{round(1 / dt)}", "valid": r.main.valid,
                          "displacement": round(r.displacement, 3), "energy": round(r.energy, 2),
                          "energy_excess": round(max(t.energy_excess for t in r.trials), 3)}))
    if endless(evo.cfg):                 # the goal is out of reach on purpose
        results = [max(0.0, t.displacement) for ts in unseen_starts(best.genome, evo.cfg) for t in ts]
        low, mean, high = (amount(evo.cfg, x) for x in (min(results), sum(results) / len(results), max(results)))
        print(f"{measure(evo.cfg)} from 20 unseen starts: {mean} on average, {low} to {high}")
    else:
        print(f"solved from {reliability(best.genome, evo.cfg):.0%} of 20 unseen starts")


def main() -> None:
    parser = argparse.ArgumentParser(prog=NAME.lower(), description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="experiment JSON; omitted settings keep defaults")
    common.add_argument("--seed", type=int)
    common.add_argument("--population", type=int)
    common.add_argument("--mode", choices=list(MODES))
    common.add_argument("--diversity", choices=DIVERSITY, help="diversity protection")
    common.add_argument("--sensors", action=argparse.BooleanOptionalAction,
                        help="let genomes carry sensors")
    common.add_argument("--challenge", choices=CHALLENGES)
    common.add_argument("--duration", type=float, help="trial length, s")
    common.add_argument("--environments", type=int, help="trials per organism")
    common.add_argument("--workers", type=int, help="processes (default: two thirds of CPU threads)")
    common.add_argument("--generations", type=int)
    common.add_argument("--out")
    sub = parser.add_subparsers(dest="command")
    gui = sub.add_parser("gui", parents=[common], help="graphical laboratory")
    gui.add_argument("--resume", help="checkpoint to open")
    run = sub.add_parser("run", parents=[common], help="headless evolution")
    run.add_argument("--resume", help="checkpoint to continue")
    run.add_argument("--branch", help="with --resume: config JSON for the new branch")
    comp = sub.add_parser("compare", parents=[common], help="evolution against baselines")
    comp.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    comp.add_argument("--trials", type=int, help="stop at this many physics trials instead")
    comp.add_argument("--conditions", nargs="+", choices=list(CONDITIONS))
    verify = sub.add_parser("verify", help="retest a champion at finer timesteps")
    verify.add_argument("checkpoint")
    a = parser.parse_args()
    if a.command is None:
        a = parser.parse_args(["gui"])
    {"gui": cmd_gui, "run": cmd_run, "compare": cmd_compare, "verify": cmd_verify}[a.command](a)


if __name__ == "__main__":
    main()
