# How Gritborn works: a guided tour

You set the rules of a small world. Machines that nobody designed evolve in it, by random change and
selection. This guide covers the rules, then the window, then the models behind it, and last what the
program does behind the scenes.

Numbers are the default settings unless the text says otherwise.

## 1. The rules

### Four axioms
1. **One nature.** Gravity, friction and energy work the same for every machine, and nothing comes from nothing.
2. **One kind of body.** A machine is bars joined by hinges, with one battery that is never refilled.
3. **Blind copying.** A child is its parent with random changes. They do not know the goal, and on their own they
   do not make bodies grow.
4. **Further lives on.** Machines that get further have more children. Between those that reach a finish line, energy
   and time decide. Nothing else counts.

The hardship of a world is not one of them. It is the question: we change the world and watch what these four make of
it. Everything below only fills them in, with numbers and with ways to measure fairly.

### The world
- Two dimensions, seen from the side, with Earth's gravity (9.81 m/s²) and ground with a grip of 0.60.
- Each machine is tested **alone**. Machines never meet, fight or share anything.
- A test lasts at most **30 seconds**. The goal is to move the machine's centre of mass **10 m to the
  right**.
- Before the clock starts, the machine lies with its motors off for 1.5 seconds. Falling over at birth
  therefore earns no distance.
- There are two gentle worlds, **flat ground** and an **obstacle course** of slopes, steps, rough ground and
  gaps, and eight demanding ones, described below.

### What a machine may be
- Up to **12 bodies** (bars), joined by hinges into one connected shape.
- Each bar is 8 to 80 cm long and made of wood, polymer, composite or aluminium.
- The whole machine weighs at most 5 kg.
- Each motor is limited to 2 N·m of torque and 10 rad/s.
- The battery holds **100 J** and is never recharged. When it is empty, the motors stop.

A design that breaks these limits is thrown away. It is never repaired, because repairing would be
designing.

### The demanding worlds
These worlds ask one question: **what does hardship do to a body?** Each has one hardship that starts small and
never stops growing. Nobody tells the machines how to deal with it, and nothing rewards a complicated body. They
start with two or three bars, so whatever else they have in the end, they have added to cope.

| World | The hardship |
|---|---|
| **Open plain** | None. The calm world that all others are compared with |
| **Canyons** | Gaps, 3 m deep. The first is 5 cm wide, and they widen by 9 cm with every metre. Falling in ends the test |
| **Boulders** | Blocks. The first are 1 or 2 cm high, and they gain up to 6 cm with every metre |
| **The wild** | Gaps and blocks together |
| **Mountain** | A climb that gets steeper with every metre. After 5 m the ground rises about 40 cm per metre |
| **Caves** | A roof. It hangs 50 cm above the ground at first and comes down by 12 cm with every metre |
| **Earthquake** | The ground shakes, a little harder every second and differently at every start |
| **High jump** | Almost flat ground, but only the height of a jump counts |

Everything else is the same in all of them, except that the high jump is a little shorter and calculated less
finely. So if machines from two worlds differ, the hardship made the difference.

**Nothing in the rules favours a complicated body:**

- **The body rules are the usual ones.** Same bar sizes, same strength, same battery as on flat ground. Up to 20
  bars are allowed, but nobody is asked for them.
- **Machines start simple**, with two or three bars.
- **Parts are lost more easily than gained.** Random changes remove parts twice as often as they add them. If nobody
  were selected, bodies would stay at two or three bars. So a part lasts only if it is worth having.
- **The score is the distance** and nothing else, for simple and complicated machines alike.

They also share these:

- **Muscles instead of motors.** A muscle holds its joint at an angle and gives a little, like a spring. So a
  machine can stand, and can store a push and let it go at once.
- **No finish to rush to.** The course is 60 m long and gets harder all the way. How far a machine gets, on
  average over five starts, is its score. Two of the five are calculated twice as finely, so that no machine can
  live off rounding errors. A test lasts at most 12 seconds (10 for the high jump), and ends early
  if the machine stops getting further for 3 seconds.

### How it is scored

| What happened | Score |
|---|---|
| The test broke the laws of physics | −2 |
| It did not reach 10 m | the share of the way it got: 4 m scores 0.4, going backwards is below 0 |
| It reached 10 m | between 1 and 2 |

Only machines that arrive are compared on energy and time. Weight and number of parts do not count: the score
judges what a machine does, never what it is. Extra parts have their price anyway, because the battery has to
move them. A machine that lies still and saves energy scores 0.

On the obstacle course, one lucky footstep can decide a test. So the top fifth must also pass from **five
starting points** up to 10 cm to either side, and the very best one from **20 more**. Failing any of them
keeps a machine below 1. Before the 20 were added, 10 of 12 "solutions" turned out to be unreliable. Since
then it has been 1 of 4.

### How evolution works
1. Generation 0 is **100 random machines**.
2. The **best 5** survive unchanged.
3. The other 95 places go to children. For each one, three machines are drawn at random and the best of
   the three becomes the parent.
4. A child is a copy of its parent with about **four random changes**. From generation 20 on it is about two, half as
   large: bold while machines still have to find out how to move, then finer to get better at it. The ready-made
   evolutions were made with the finer ones all along, and keep them when you evolve them further.
5. All children are tested and scored, and the loop repeats.

The changes are blind. The code that makes them is never told the goal or the score.

## 2. The window

### A first visit
Nothing has to be computed first. The program opens on a page of **ready-made evolutions**. Below them, **Shaped by
hardship** shows a typical machine from each demanding world. Once you have evolutions of your own, **Your evolutions**
at the top takes you straight to them.

1. Click one. The best machine it ever produced starts to move.
2. Press **Watch it evolve**. You see the best machine of the first generation, then better and better
   ones, up to the newest.
3. Drag along the line at the bottom to travel through time yourself, or step from winner to winner with
   the arrows. **From here**, joined to **Watch it evolve**, plays on from the generation you are looking at, and
   pauses there when you press it again.
4. Press **See its parent** to find out what a machine was before its last change.
5. Press **Evolve further** to let evolution go on from there. Press **Pause** whenever you like.

### Make your own
Press **Make your own**, choose the ground, gravity, grip and number of machines, and press **Start evolving**. The
preview shows one of the random machines you would begin with. Click the number after **Seed** to type your own, or let
**Shuffle** pick one. The same choices and the same seed always give the same evolution, so you can send yours to a
friend as a few words and a number. **All settings** takes your choices to the Lab, where you can change
everything else before the first generation. The worlds next to **Hardship** are the demanding ones. They need
patience: their machines keep improving for 100 generations and more.

### You cannot break anything
- **Ready-made evolutions never change.** Evolving one further makes your own copy first.
- **Your evolutions save themselves**: when you pause, when you leave, when you close the window, and
  every 25 generations. A new one never takes the name of an old one.
- **Continuing an old save keeps a copy of it** as it was when you opened it, in the same folder:
  `checkpoint.before.json.gz`.
- **A damaged file is only marked as damaged.** Everything else keeps working.

### What the simple view shows

| Area | What it is for |
|---|---|
| Stage | One machine's test, replayed. The silver bars are its body. An orange dot is a motor and a dark dot is a free hinge |
| Line above the machine | How far it has come, or how high it has jumped. In the demanding worlds the line ends just past the best result so far |
| Timeline | How far the best machine of each generation got. A white dot marks a new winner |
| Battery, top right | What is left in the battery at this moment of the replay |
| Facts, on the right | Whether this machine reaches the goal, what it used, how it moves, and what changed from its parent. **Battery used** fills up with the replay, and its dim part shows where the run will end. **Feet** are the parts, besides the first bar, that keep touching the ground. **Jumps** are the times nothing touched it for a tenth of a second or more |
| Bars, bottom right | Every machine alive now, best on the left. Click one to see it |

Silver is the machine, green is nature and growth, orange is energy. The sky shows the gravity: starry black for
the Moon, rust for Mars, blue for Earth, violet for Heavy. Green ground has grip, and pale ground is slippery. In a narrow window the facts move under the stage.

### The Lab
**All settings** opens the same evolution in the Lab, with every setting and measurement.

- **Settings** are grouped by when they take effect: immediately, next generation, or on restart. Lower
  **Gravity** and press **Resume**, and even the best machines are tested again in the new world.
  A small orange mark shows the value still in effect. Bring the slider back to it and the change is off the queue.
- **Halve both from generation** halves the two mutation settings above it from then on. Their sliders keep showing the
  full values. At the far left it says "never".
- **Challenge** switches the world together with its rules. **Muscles** and **Load** change those two rules
  alone, so you can try muscles on flat ground, or canyons without a load.
- The **inspector** shows the selected machine: scores, genes, body plan and ancestors.
- The **charts** show how the whole population is doing.
- The **stage** adds what only the Lab needs: every joint in full view, a crosshair at the centre of mass, the
  start, and the four materials as four tones of silver.
- **Copy** continues under a new name and leaves the original as it is.
- **Simple view**, or the Esc key, takes you back.

### Good to know
- **Playback is only a replay.** Slowing or freezing it does not change evolution.
- **Luck** picks the seed, which stands for one set of random numbers.
- **Keys:** Space plays or pauses the replay, and in the Lab evolution itself. The left and right arrows
  step through the winners. Esc goes back.

## 3. The models

A model here is a simplified, calculated version of something real. There is **no AI model** in
Gritborn: nothing is trained, and the machines have no brain.

| Model | How it works |
|---|---|
| **Machine** | A list of genes. Body genes hold size and material; joint genes hold where bars attach, how far they bend, and the motor. The same genes always build the same machine |
| **Motor** | Pushes back and forth in a steady rhythm. Genes set its strength, speed and timing |
| **Muscle** (demanding worlds) | A motor that pulls its joint toward an angle through a spring. It is as strong as a motor but no stronger, holding still costs it nothing, and an empty battery makes it go limp |
| **Battery** | Pays for motor work, with 20% lost as heat, plus 0.5 J every second for being switched on. Braking gives nothing back |
| **Physics** | Rigid bars, hinges, gravity, contact and friction, worked out 240 times per simulated second, and 480 times in the demanding worlds except the high jump |
| **Sensors** (off by default) | Joint angle, joint speed, tilt, ground contact, distance to the ground, and battery. Each one directly nudges one motor |

### The physics referee
Simulations can make mistakes, and evolution is good at exploiting them. So 20 times per simulated
second a referee checks that no joint has come apart, nothing has sunk into the ground, nothing moves
faster than 25 m/s, and no energy has appeared from nowhere. Any of these voids the test.

### What is left out
Bars never bend, break or wear out. A machine's own parts can pass each other, as if they lay side by
side. Without sensors, a machine is blind and simply repeats its rhythm.

## 4. Behind the scenes

### Who does what
Three parts work at the same time, which is why the window stays smooth while machines are tested:

```
 Window                 Evolution                 Test workers
 draws the screen       runs the loop, one        separate processes, each
 60 times a second      generation at a time      simulating one machine at a time
        |                       |                          |
        |  "Start", "Pause"     |   95 lists of genes      |
        | --------------------> | -----------------------> |
        |                       |                          |
        |  new generation       |   95 results             |
        | <-------------------- | <----------------------- |
```

By default, two thirds of the computer's processor threads run tests. They step back whenever the window or another
program needs the processor. On battery, Windows slows the processor down, so generations take longer there.

### One generation, step by step
1. **Settings:** changes you made in the Lab under "Applies next generation" take effect now.
2. **Breed:** parents are chosen, and their genes copied and changed. A change that gives an impossible
   machine is dropped and another is tried, up to 8 times.
3. **Hand out:** the genes are divided among the test workers.
4. **Build and test:** each worker builds the machine and simulates up to 30 seconds in small steps, about
   7,500 at most. That takes a small fraction of a real second.
5. **Score and sort:** results come back, and the machines are ranked. On obstacles, the leaders are tested
   from more starts first.
6. **Record:** the winner, the statistics and every machine's parents and changes are stored.
7. **Show:** the window moves on to the new best machine once the current replay has finished, unless you
   picked a machine yourself.

### Follow one machine
Machine **#2348** is the best of generation 24 in the ready-made evolution **First steps** (flat
ground, seed 1). To see it, drag the timeline to generation 24.

- **Genes:** two bars, 31.2 cm of polymer and 13.9 cm of wood, and one motor that swings about 2.7 times a second.
- **Family:** 19 ancestors, back to machine #73, one of the first 100. #73 managed 0.9 m.
- **Test:** it reached 10 m in 17.3 seconds.
- **Energy:** the motor did 30.3 J of work. With heat loss that costs 37.9 J, and 17.3 seconds switched on
  costs 8.7 J. Total: **46.5 J**.
- **Score:** it starts from 2 and loses points for what it used:

| | Used | Of the limit | Weight | Points lost |
|---|---|---|---|---|
| Energy | 46.5 J | 46.5% of 100 J | 0.176 | 0.082 |
| Time | 17.3 s | 57.7% of 30 s | 0.118 | 0.068 |
| **Score** | | | | **2 − 0.150 = 1.850** |

The Lab shows these weights as 0.15 and 0.10. All weights are divided by their sum of 0.85, which includes 0.60 for the way
to the goal. A machine that arrives loses nothing on that.

### Chance, but repeatable
Every random choice comes from the seed, the generation and the machine's place in line. It never depends
on the clock or on which worker finishes first. That is why a run can be repeated exactly, or paused, saved
and continued without changing its outcome.

### Saving and privacy
Each evolution is named after its world and seed, as in "Caves on ice, seed 205". If you run the same one again, it
becomes "Caves on ice, seed 205 (2)".

Your evolutions are kept in `runs/<name>-s<seed>/`, each as two files: the whole experiment, and a table of
statistics you can open in a spreadsheet. The program contains no code that uses the internet, so everything stays on your
computer.

### Where to find it in the code

| Folder in `mechgenesis/` | What it holds |
|---|---|
| `core` | Every setting and limit, and the random numbers |
| `genetics` | Genes, random changes, validity rules, family records |
| `morphology` | Building a machine from its genes |
| `physics` | The simulation, motors, battery, sensors and referee |
| `challenges`, `environments` | The goals and the ground |
| `evolution` | Choosing parents, scoring, and the generation loop |
| `visualization` | The window |
| `storage`, `experiments` | Saving, and comparing methods |

## 5. What to expect

- **Luck matters.** The default, seed 1, is a lucky one: it reaches 10 m by generation 4. In the logged
  tests on flat ground, 11 of 20 runs got there within 15 generations. If a run is stuck, let it go on
  longer or try another seed.
- **The mutation settings are a compromise.** Bold changes for 20 generations and finer ones after that got further than
  the other ways tested, over all worlds together. In a single evolution luck matters more, so try the three mutation
  sliders in the Lab when one is stuck.
- **Simple can be enough.** Machine #2348 has two bars and one motor.
- **Hardship changes machines, but rarely makes them complicated.** In a test with 8 seeds per world, winners were
  better at their own hardship than machines from the open plain. Only the high jump clearly gave them more parts, and
  even there the highest jumper had two bars and one motor.
- **Obstacles are hard.** Of 30 logged runs with the current settings, 60 generations each, 14 were scored as
  solved. Eleven of those winners are reliable: they reach the goal from at least 90 of 100 new starts. That was
  measured just before weight and parts left the score.
- **The first six ready-made evolutions are not typical.** They were picked from 17 because they are worth watching.
  Those under **Shaped by hardship** are typical: the middle one of 8, measured by distance.
- **"Solved" is a measurement, not a promise.** The winner of the ready-made **Obstacle course** passed all 25
  starts, and reaches the goal from 95 of 100 new ones. The older save `obstacles-s1` was tested from one
  start only and reaches it from 10% of 20 new ones. To test any saved winner this way, run
  `.venv\Scripts\python main.py verify runs\<folder>\checkpoint.json.gz`.

For the reasoning and the known limits, see [ARCHITECTURE.md](../ARCHITECTURE.md). For every experiment
and its result, see [DEVELOPMENT_LOG.md](../DEVELOPMENT_LOG.md).
