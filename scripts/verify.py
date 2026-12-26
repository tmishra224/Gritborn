"""Check the whole project end to end: tests, a headless round trip, and the real window.

    python scripts/verify.py            everything (parts run side by side)
    python scripts/verify.py --quick    tests only

Exits non-zero if anything fails. Leaves screenshots in runs/_verify/ to be looked at.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "_verify"


def run(name: str, *steps: list[str]) -> tuple[str, bool, float, str]:
    """Run commands one after another; stop at the first failure."""
    started, output = time.perf_counter(), ""
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy", "PYTHONUTF8": "1"}
    for step in steps:
        p = subprocess.run([sys.executable, *step], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=300)
        output += p.stdout + p.stderr
        if p.returncode:
            return name, False, time.perf_counter() - started, output
    return name, True, time.perf_counter() - started, output


def screenshots() -> None:
    """Walk through every screen of the real window and save what it shows."""
    import pygame

    sys.path.insert(0, str(ROOT))
    from mechgenesis.core.config import ExperimentConfig
    from mechgenesis.visualization.app import App
    cfg = ExperimentConfig()
    cfg.evolution.population, cfg.challenge.name = 20, "obstacles"
    cfg.body.sensors, cfg.body.initial_reflexes = True, (2, 4)
    app = App(cfg, workers=1, size=(1480, 900), runs=str(OUT / "gui"))

    def shoot(name: str, frames: int = 60) -> None:
        for _ in range(frames):
            app.frame(1 / 60)
        pygame.image.save(app.window.get_surface(), str(OUT / f"{name}.png"))

    def wait_for_a_machine() -> None:
        deadline = time.time() + 120
        while not app.viewer.trials or app.opening:
            if app.lab.failed or time.time() > deadline:
                raise SystemExit(f"the window did not show a machine: {app.lab.message}")
            app.frame(0.02)
            time.sleep(0.01)
    app.lab.step()
    wait_for_a_machine()
    for tab in ("Overview", "Genome", "Graph", "Ancestry"):
        app.laboratory.inspector._open(tab)
        shoot(f"lab-{tab.lower()}")
    app.library.wait()
    if not app.library.examples or any(e.broken for e in app.library.examples):
        raise SystemExit("the ready-made evolutions are missing or damaged")
    app.go(app.home)
    shoot("home")
    app.go(app.create)
    shoot("create")
    app.open(app.library.examples[0])
    app.frame(0.01)
    wait_for_a_machine()
    shoot("explore", 180)
    for screen in (app.home, app.create, app.explore, app.laboratory):       # half a laptop screen
        app.screen, app.window.size = screen, (768, 780)
        shoot(f"narrow-{type(screen).__name__.lower()}", 2)
    app.close()


def main() -> None:
    if "--screenshots" in sys.argv:
        return screenshots()
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    jobs = [(p.stem, ["-m", "pytest", "-q", "-p", "no:cacheprovider", str(p)])
            for p in sorted((ROOT / "tests").glob("test_*.py"))]
    if "--quick" not in sys.argv:
        small = ["--population", "12", "--duration", "4", "--workers", "2"]
        save = str(OUT / "cli" / "checkpoint.json.gz")
        jobs += [
            ("headless run, resume, retest",
             ["main.py", "run", "--challenge", "obstacles", "--sensors", "--generations", "2",
              "--out", str(OUT / "cli"), *small],
             ["main.py", "run", "--resume", save, "--generations", "1", "--workers", "2",
              "--out", str(OUT / "cli")],
             ["main.py", "verify", save]),
            ("comparison", ["main.py", "compare", "--generations", "2", "--seeds", "1",
                            "--conditions", "evolution", "random",
                            "--out", str(OUT / "compare.json"), *small]),
            ("window", ["scripts/verify.py", "--screenshots"]),
        ]
    with ThreadPoolExecutor(len(jobs)) as pool:
        results = list(pool.map(lambda job: run(*job), jobs))
    for name, ok, seconds, output in results:
        print(f"{'ok  ' if ok else 'FAIL'} {name:32} {seconds:5.1f} s")
        if not ok:
            print("\n".join("     " + line for line in output.splitlines()[-40:]))
    if "--quick" not in sys.argv:
        print(f"Look at the screenshots in {OUT.relative_to(ROOT).as_posix()}/")
    raise SystemExit(not all(ok for _, ok, _, _ in results))


if __name__ == "__main__":
    main()
