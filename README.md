# Gritborn

**No blueprints. Only survivors.**

You set the rules of a small world. Machines that nobody designed evolve in it, by random change and selection.
There is no AI model in it and nothing is trained: only physics, chance and time.

[![The best machines of generations 0, 2, 4, 5 and 49 on the same course, each further than the one before](docs/generations.png)](docs/tutorial.mp4)

**[Watch the tutorial](docs/tutorial.mp4)** (two minutes, captions, soft music)

## Start it

You need [Python](https://www.python.org/downloads/) 3.11 or newer.

**Windows:** download this project (**Code**, then **Download ZIP**), unpack it, and double-click
**Start Gritborn.bat**. The first time, it sets itself up inside its own folder, which takes a minute or two.

**macOS and Linux** (not tried yet, it was developed on Windows):

```
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python main.py
```

## Run your own evolution

1. Press **Make your own**.
2. Pick a world, its gravity and grip, and how many machines live in it.
3. Type a seed, any number you like. It stands for your luck: the same choices and the same seed always give the same
   evolution, on any day and with any number of processor threads.
4. Press **Start evolving**. Your own computer works everything out. Nothing is sent anywhere.

**Your evolutions** is empty when you start. What you make appears there and saves itself, in the folder `runs`.
**All settings** opens the Lab, where everything else can be changed.

## What you can do

The window opens with ready-made evolutions. Click one, then press **Watch it evolve**. Nothing you do can
change them.

| To | Do this |
|---|---|
| See machines improve | Open an evolution, then Watch it evolve |
| Travel through time | Drag the timeline, or use the left and right arrow keys |
| Look at any living machine | Click its bar |
| Trace where it came from | See its parent |
| Let it go on | Evolve further. A ready-made evolution is copied first |
| Choose your own world, seed and number of machines | Make your own, then Start evolving |
| Change every setting, read every number | All settings, which opens the Lab |
| Zoom, pan | Wheel, drag |

Your evolutions save themselves to `runs/<name>-s<seed>/`.

## Without graphics

```
python main.py run --generations 50 --seed 3
python main.py run --resume runs/genesis-s3/checkpoint.json.gz --generations 50
python main.py run --resume runs/genesis-s3/checkpoint.json.gz --branch configs/low_gravity.json --generations 30
python main.py run --challenge obstacles --environments 3 --out runs/robust
python main.py compare --seeds 1 2 3 4 5 --generations 15
python main.py compare --conditions evolution species niches --seeds 1 2 3
python main.py run --diversity species --seed 3
python main.py run --challenge obstacles --sensors --seed 3
python main.py run --challenge wild --generations 100     # or plain, canyons, boulders, mountain, caves, quake, leap
python main.py verify runs/genesis-s3/checkpoint.json.gz   # finer timesteps, unseen starts
python scripts/answers.py evolve runs/answers --seeds 1 2 3  # the same start in every demanding world
python scripts/answers.py compare runs/answers               # how machines answered each hardship
```

`--config file.json` accepts any subset of the settings in `mechgenesis/core/config.py`.
A run is fully determined by its configuration, whatever the number of worker processes.

Check everything (tests, headless run, window) in one go: `python scripts/verify.py`. The tests need
`pip install -e .[test]`. The films and pictures are made by `python scripts/film.py`, from real evolutions.

## Status

| Milestone | State |
|---|---|
| 1 Physical universe | Implemented |
| 2 Natural selection | Implemented |
| 3 Morphological evolution | Implemented |
| 4 Interactive laboratory | Implemented |
| 5 Environmental adaptation | Partial: obstacle course, seven worlds with one growing hardship each and a calm one to compare with, multi-environment trials, branching |
| 6 Diploid genetics, sexual reproduction | Planned |
| 7 Sensors, neural controllers | Partial: six kinds of sensor wired straight to motors (optional). No hidden neurons |
| 8 Mechanical biodiversity | Partial: optional speciation and niche archive (off by default), genetic distance, extinction records. No NSGA-II or migration |
| 9 Ecosystem (Universe mode) | Planned |
| 10 3D, CAD, challenges 003-007 | Planned |

New here? Start with the [guided tour](docs/GUIDE.md). Principles are in [docs/](docs/). See
[ARCHITECTURE.md](ARCHITECTURE.md) for the science and its limits, and
[DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) for results and decisions.

## Licence

[MIT](LICENSE): use it, change it, share it.

It builds on NumPy (BSD-3-Clause), Pymunk and Chipmunk2D (MIT), pygame-ce (LGPL-2.1), pytest (MIT, tests only).
