# Gritborn

"No blueprints. Only survivors." First called MechGenesis; the package folder still is. The name people see is set
once, in `mechgenesis/__init__.py`.

2D artificial life: machines evolve to solve engineering problems. Python, Pymunk, pygame-ce.

- Python is `.venv/Scripts/python`. Launch: `main.py`. Check any change: the `verify` skill.
- What it is for: docs/PRODUCT.md. How it should look and be written: docs/DESIGN.md.
  What to guard against: docs/SECURITY.md. How it works: ARCHITECTURE.md.
- DEVELOPMENT_LOG.md records results, decisions and used seeds. Add to it when either changes.
- `runs/` holds the user's saved experiments and is not reproducible quickly. Never clear it; delete
  only what you made in the same session.
- `scripts/film.py` makes the tutorial (`docs/tutorial.mp4`), and an upright clip and pictures in `runs/film`.
  `scripts/lettering.py` moves the clip's words, `scripts/music.py` computes the music of both.
- Public on GitHub: tmishra224/Gritborn, branch `main` only. Push only when the user asks, and never the older local
  branches. Commit with the noreply address set in this repository. `runs/` is not in Git.

## Things that are easy to break

- Results must depend only on the configuration. Take randomness from `core/randomness.stream`,
  never from global state, time, or worker order.
- Mutation must not see the challenge or fitness. Never repair an invalid genome; reject it.
- The window and the headless evaluator must drive the same `Trial`.
- Old checkpoints must load and keep the rules they started with: when adding a setting that changes
  behaviour, give it its old value in `storage/checkpoints.load`.
- `mechgenesis/examples/` holds the ready-made evolutions people see first. The window must never write there.
- `physics/world.py` calls Chipmunk directly for speed, which ties it to pymunk 7.
