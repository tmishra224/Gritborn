# Architecture

## Layers

Dependencies point downwards only. Physics knows nothing of evolution, mutation knows nothing of
the challenge, and nothing depends on the visualisation.

| Package | Responsibility |
|---|---|
| `visualization` | `app.py` holds four screens: `home.py` (choose, create), `explore.py` (simple view), `laboratory.py` (every setting). `lab.py` runs evolution on a worker thread and saves it |
| `experiments`, `storage` | Baseline comparison; checkpoints, CSV metrics, and the list of examples and saves (`library.py`) |
| `evolution` | Generational loop, selection, fitness, parallel evaluation |
| `physics` | `Trial`: one organism's life in its own world, motors, muscles, sensors, energy, integrity audit. `habits.py` counts feet and jumps for display only |
| `challenges`, `environments` | Scenarios, targets, terrain |
| `morphology` | Development: genome to phenotype |
| `genetics` | Genome, mutation, validation, lineage |
| `core` | Configuration, the ready-made worlds (`worlds.py`), random streams |

The name and tagline are constants in `mechgenesis/__init__.py`. The folder has the project's first name.
`scripts/film.py` films the tutorial with the window's own renderer, so it shows only what the program really does.

Changes from the proposed layout: actuators, energy and collisions live together in
`physics/world.py`, because they share one timestep; the oscillator is one line there. There are
no empty modules for planned features.

## Genome

A rooted tree. Body genes hold length, width, thickness and material. Joint genes hold the
attachment points, rest angle, limits, stiffness, motor and oscillator parameters. Every gene has
an id that is never reused; copies made by duplication record their `origin`. Aligned ids are what
genetic distance uses now, and what homologous crossover will need.

Reflex genes wire one sensor to one motor. They hold the sensor's kind, the body or joint that carries
it, its position and direction, and the weight, gain and threshold of its signal. A reflex works only
while both its sensor's site and its motor are built. Genomes saved before sensors (schema 1) load
without any.

A disabled joint silences everything below it. Silent genes are inherited and mutate unseen.

Development is a pure function: the same genome always builds the same machine. Validation rejects
invalid genomes and never repairs them. A mutation that yields an invalid genome is discarded and
redrawn up to 8 times.

Mutation operators receive the genome, the limits and a random stream, and nothing else. The
specified weights sum to 1 without material and expression mutations, so those take 3% from
dimensions and 2% from actuators. Reflex mutations come on top, and only when sensors are allowed, so
blind experiments draw exactly the same random numbers as before sensors existed.

A child gets 4 mutations on average, twice the size the operators were written for (`mutation_mean`, `mutation_scale`).
That was the quickest of the settings tested, over all worlds together. No world clearly needs its own, so they all share it.
From generation 20 on both are halved (`fine_from`, `EvolutionConfig.at`): bold while machines find out how to move, then
fine. Only the number of the generation decides that, never the score. In 300 pairs of runs it scored 3.6% higher than staying bold.
Bodies did not grow from either. Saves store their own settings, and those from before go on as they began, without the switch.

Structural mutations remove parts twice as often as they add them (`evolution.lean`). Copying a limb was once
balanced by nothing, so bodies grew without any selection. Even adding and removing in equal shares makes them grow,
because nothing can shrink below two parts. Older saves continue with the old operators.

## Physics

Chipmunk (through Pymunk) at 1/240 s (1/480 s on the demanding courses), SI units.

- **Motors.** The command is `A sin(2 pi f t + phase)`. It is applied as a velocity motor whose
  torque is capped at |command| and whose target is the speed limit. Applying raw torque to a 40 g
  link would diverge in one step; this form is stable and enforces both limits. The solver lets
  speed overshoot by a few percent.
- **Speed.** The inner loop calls Chipmunk's functions directly instead of through Pymunk's wrappers.
  Results are bit-identical and a step takes 4.6 us instead of 7.2. This ties the code to Pymunk 7.
- **Settling.** Machines first rest unpowered for 1.5 s. Displacement counts from there, so falling
  over at birth earns nothing.
- **Self-collision is off.** Links are taken to lie in parallel planes, like a planar linkage, so
  overlapping links are legal and limbs may rotate past each other.
- **Displacement** is that of the whole machine's centre of mass. A separated joint voids a trial.

### Demanding worlds

`core/worlds.py` lists the worlds. A world is a challenge together with the settings that suit it, and says
nothing about bodies or movement. All demanding worlds share one set of rules (`worlds.SHARED`),
so that a difference between their machines can only come from the hardship. The open plain has the rules and no
hardship. It is the control.

| Setting | Effect |
|---|---|
| `challenge.name` | The hardship: chasms and blocks (`terrain.growing`), a climb (`mountain`), a roof (`caves`) or shaking ground (`quake`). Falling into a chasm ends the trial |
| `body.initial_bodies` | 2 or 3. Every further part has been added by evolution |
| `challenge.patience`, `stride` | A trial ends when the machine has not got `stride` further in `patience` seconds |
| `body.muscles` | Motors become elastic, see below |
| `physics.timestep` | Half the usual, except in the high jump. It allows muscles on light parts to be up to four times as stiff. Without it they sag and machines drag their bodies |

No shared rule may favour a complex body. Bar sizes, strength and battery are those of the gentle worlds.
`body.load` (a mass on the first body) and `energy.ground_drain` (battery lost while that body touches the ground)
still exist as settings, but no world uses them: they made legs pay even where nothing was in the way.
`tests/test_worlds.py` checks this for every world.

The target is out of reach on purpose: 60 m on the courses, 2 m up in the high jump. So fitness stays the mean
progress over five starts, and mass, energy and part count cost nothing in themselves.

Obstacles start tiny and grow with distance, so a slightly better machine always gets slightly further. When they
started at 9 cm, whole populations stopped at the same wall and small improvements earned nothing.

**The earthquake** is a gravity that sways, as everything on shaking ground feels the same push at the same moment.
Its work, force times the way of the centre of mass, is booked in the energy audit. Each wave starts from rest:
otherwise the ground has a steady drift and carries machines along that do nothing. Each start gets its own waves.

**Comparing answers.** `scripts/answers.py` evolves the same seeds in every world. It then describes the winners and
places each one in all the other worlds. A real answer to a hardship should beat machines from the plain there.

**The high jump** scores the greatest value of *clearance + v² / 2g*, where clearance is the height of the lowest
corner above the ground and v the upward speed of the centre of mass. In the air this is the height the jump will
reach. On the ground it rewards a weak push a little; without that, none of 300 random machines scored anything.
Its ground has bumps of up to 1 cm, because on level ground there is only one start, and 3 of 10 jumpers
depended on one exact way of falling first.

### Muscles

With `body.muscles`, a motor turns one end of a spring whose other end turns the joint. The oscillator sets the
angle it aims for, between the joint's limits, no faster than its speed limit.

- The spring yields `physics.muscle_give` under the motor's full torque. The torque can never exceed that.
- A muscle therefore holds a pose, which a plain motor cannot, and a stretched one can release its energy
  faster than the motor could deliver it. That is what makes a jump possible.
- All work the motor does goes into the spring, so it is known exactly, and the audit counts the spring's
  energy. Only positive work is charged. **Holding still costs nothing**, unlike in an animal.
- A muscle on light parts is made softer, because a stiffer spring could not be simulated accurately at this
  timestep. At twice the limit (`STIFFEST`) machines gained distance from the error.
- In the demanding worlds two of the five starts run at half that world's timestep, so no machine can live off the
  errors of one.
- With an empty battery muscles go limp.

### Sensors

`physics/senses.py`. Off by default, because it did not improve results in testing (see
DEVELOPMENT_LOG.md). Set `body.sensors`, `--sensors`, or the Sensors setting in the Lab; it applies to a new
experiment.

| Sensor | Sits on | Reads |
|---|---|---|
| angle | joint | angle from rest, in half turns |
| speed | joint | joint speed, as a share of the fastest motor allowed |
| tilt | body | 1 when its axis points up, -1 when down |
| contact | body | 1 while the body touches the ground, else 0 |
| range | body | 1 with ground at the lens, 0 with none within 0.5 m along its beam |
| battery | body | share of the energy left |

Each reflex sends `weight x tanh(gain x (reading - threshold))` to its motor. It either adds to the
torque command, which stays capped at the motor's own limit, or changes the speed of the rhythm, from
stopped to double. There is no hidden layer: a machine's "nervous system" is the sum of its reflexes.

- **Nothing is given away.** A sensor reads only what a real one in that place could. None of them can
  see the target, the distance covered or the course ahead, and a test checks this.
- **Readings are taken 60 times a second** whatever the timestep, and held in between.
- **Sensing costs** 0.02 W for each sensor in use.

### Integrity audit

Every 12 steps a trial is voided for: non-finite state, speed above 25 m/s, a joint open by more
than 5 cm, a corner more than 5 cm underground, or more than 1 J of unexplained energy. For the
last, mechanical energy minus net motor work can only fall in reality; any rise above its running
minimum was invented by the solver. None of 3,000 random machines failed the audit.

## Energy

The battery pays `positive motor work / efficiency + idle power x time`. Braking returns nothing.
At zero the motors stop, and the trial continues until the machine is still. Work per step uses
delivered torque and mean relative angular velocity over the step.

Energy is separate from reproduction. Construction costs nothing, but every part has to be moved.

## Fitness

| Outcome | Fitness |
|---|---|
| Broke physics limits | -2 |
| Did not reach the target | progress, from -1 to below 1 |
| Reached the target | 2 - J, from 1 to 2 |

J is the weighted mean of task, energy and time errors, each scaled to [0, 1] by its own limit. Mass, number of parts and
robustness can be weighed too, but usually have no weight: the score judges what a machine does, never what it is. Evolutions
from before 2026-12-25 keep a weight of 0.10 for mass and 0.05 for parts. Consequently **the weights act only between machines
that solve the task**; until then only progress counts. With several trials, fitness is the mean, a physics
violation in any of them voids the organism, and robustness error is the spread in progress. A machine
that fails any trial stays below 1, however good its successes.

### Several starts

On obstacles, where a foot lands relative to a gap can decide a trial, and moving the start by 1 mm
can change the outcome. So a machine must succeed from 5 starts spread over 20 cm
(`challenge.starts`, `start_spread`). To save time each new machine gets one trial, and the rest are run
only for those ranking in the top fifth (`evolution.tested_fraction`). A leader that drops back is
replaced by the next, who is tested in turn, until the whole top fifth has been. Machines below that
may hold a single, untested score.

Five starts still let lucky machines through, so the best of a generation must also pass 20 further,
evenly spaced starts (`challenge.proof_starts`), 25 in all, before it can score as solved. One that fails
any drops below 1 and the next is tested. Over 32 seeds this cut false claims from 10 to 1. It does not
make a winner infallible: those seen so far solve 78 to 100% of 100 unseen starts. Saves made before
this rule keep the check they started with.

`reliability` is the share of trials solved from 20 random starts that evolution never used, half of
them at half the timestep. On level ground one start is enough, since every place is alike.

## Diversity protection

Off by default, because it did not improve results in testing (see DEVELOPMENT_LOG.md). Set
`evolution.diversity`, `--diversity`, or the Diversity setting in the Lab; it applies to a new experiment.

- **species**: genomes within `species_threshold` genetic distance form a species. Parents are drawn
  by picking a species in proportion to its mean fitness, then a tournament inside it, so numbers
  give no advantage. Elites are the champions of the best species.
- **niches**: a MAP-Elites style archive keeps the best machine for each combination of body count,
  motor count and whole kilograms. Every niche breeds equally often.

Neither changes the number of evaluations per generation.

## Lifecycle and reproducibility

Each generation: elites survive with their measurements, tournaments pick parents, offspring are
mutated copies, new machines are evaluated in separate worlds. If the environment or the weights
change, elites are retested.

Random numbers come from streams keyed by (seed, purpose, generation, index), so worker count,
interruption and resumption do not alter a run. Tests check this. Results may differ between
machines or library versions, because floating-point arithmetic does.

The window steps the same `Trial` class as the headless evaluator, at the same fixed timestep. If
drawing falls behind, playback catches up or slows; the physics does not change.

Every organism's parentage, mutations and fitness are kept for good. Genomes are kept only for
living organisms, generation champions and all their ancestors.

## Staying smooth

Evolution and drawing share one computer, often a laptop on battery. Four things keep the animation going:

- **No trial runs in the window's process** (`Evaluator`), not even a single one that is left over. Python runs one thread
  at a time there, so a trial and the drawing would hold each other up. Leaders' remaining trials are shared among the workers.
- **Workers have a lower priority** than the window (`begin_worker`).
- **What has not changed is rarely drawn.** `App.turn` draws the whole window for half a second after any change and otherwise
  10 times a second. In between, only the part with the machine is drawn (`draw_moving`). `App.frame` alone always draws all.
- **Terrain is built once** per process and kept (`environments/terrain.py`).

## Known limitations

- 2D rigid bodies only: no stress, deflection, wear, or slip-dependent friction.
- Reflexes connect sensors straight to motors. There are no hidden neurons and no memory.
- Asexual reproduction with strong elitism lets one founder's descendants take over early.
  Diversity protection is optional and has not been shown to help.
- Machines always start in the same pose, on one obstacle course per experiment. A machine may be
  fitted to that course; use `--environments` to select for breadth.
