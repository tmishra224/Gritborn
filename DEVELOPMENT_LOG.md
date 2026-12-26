# Development log

## 2026-12-24: first version (0.1.0)

Milestones 1-4 complete, milestone 5 partial. See the status table in README.md.

### Do machines evolve to move?

Yes. With seed 1 the first generation's best covered 0.9 m; by generation 6 a descendant reached the
10 m target. It is two hinged bars that shuffle along by friction. Nothing in the code describes
that gait. Retested at 1/480 s and 1/960 s it still travels 10.0 m, with no unexplained energy.

### Against baselines

Default settings, population 100, seeds 1-5, equal evaluations within each table.

Flat ground, 15 generations:

| condition | seeds | median best (m) | min - max (m) | solved | evaluations/run |
|---|---|---|---|---|---|
| evolution | 5 | 6.22 | 4.62 - 10.02 | 2/5 | 1430 |
| random | 5 | 3.67 | 2.90 - 7.25 | 0/5 | 1430 |
| fixed_topology | 5 | 10.00 | 4.76 - 10.02 | 3/5 | 1430 |
| no_controller | 5 | 7.03 | 4.64 - 10.01 | 1/5 | 1430 |

Obstacle course (difficulty 0.5), 25 generations:

| condition | seeds | median best (m) | min - max (m) | solved | evaluations/run |
|---|---|---|---|---|---|
| evolution | 5 | 5.79 | 3.66 - 10.00 | 1/5 | 2380 |
| random | 5 | 2.54 | 1.93 - 6.41 | 0/5 | 2380 |

Total computing time 21 minutes, two comparisons sharing one 24-thread machine.

What this supports:

- Evolution beat random search on median distance in both challenges, and only runs with inheritance
  solved either task. The ranges overlap, though: random search's best seed beat evolution's worst.
- On flat ground there is **no sign that evolving the body plan helps**. Fixed topology did at
  least as well as full evolution. Two-bar machines suffice there, so structural mutation may
  mostly be a cost. Obstacles have not been tested this way.
- Results vary a lot by seed. Five seeds are too few for finer claims.

### The obstacle solution is numerically fragile

The seed 1 obstacle champion reaches 10.0 m at 1/240 s, but stops at 8.1 m at both 1/480 s and
1/960 s. No energy was gained; contact with step and gap edges is sensitive to the timestep. Treat
"solved" on obstacles as provisional until `verify` agrees. Only the two champions named here have
been retested; those in the tables were not saved.

### Problems found and fixed

- Joint speed overshoots its limit by about 3%. The energy meter read that as braking and would
  have undercharged. It now assumes driving within 5% of the limit.
- Raw motor torque would diverge on light links, so motors are torque-capped velocity constraints.

### Next

1. Diversity protection, thought at the time to be the cure for stalled seeds. Done below; it was
   not.
2. Selection against timestep-sensitive gaits, for example by retesting elites at a finer step.
3. Fixed topology against full evolution on obstacles, with more seeds.
4. Milestone 6 (sexual inheritance), then 7 (sensors and neural control).

## 2026-12-24: diversity protection

Added speciation and a niche archive. `compare` now runs one whole experiment per process, which
avoids waiting for the slowest trial of each generation, and retests each champion at half the
timestep.

### Result: neither method is worth switching on by default

First look, seeds 11-20. Flat ground, 15 generations:

| condition | seeds | median best (m) | min - max (m) | solved | solved at half step | median species | evaluations/run |
|---|---|---|---|---|---|---|---|
| evolution | 10 | 4.95 | 1.80 - 8.10 | 0/10 | 0/10 | 12 | 1430 |
| species | 10 | 6.35 | 2.87 - 10.03 | 1/10 | 0/10 | 24 | 1430 |
| niches | 10 | 2.82 | 1.20 - 7.29 | 0/10 | 0/10 | 45 | 1430 |

Obstacles, 25 generations:

| condition | seeds | median best (m) | min - max (m) | solved | solved at half step | median species | evaluations/run |
|---|---|---|---|---|---|---|---|
| evolution | 10 | 4.20 | 1.94 - 10.02 | 1/10 | 0/10 | 13 | 2380 |
| species | 10 | 5.35 | 2.10 - 10.04 | 2/10 | 2/10 | 26 | 2380 |
| niches | 10 | 2.21 | 1.29 - 4.34 | 0/10 | 0/10 | 43 | 2380 |

The niche archive was worse than plain evolution on both. Speciation looked better, winning 7 of 10
seeds on each, but not beyond chance (paired sign-flip tests on fitness, p = 0.22 and 0.39). It was
therefore tested again on new seeds, analysed alone.

Confirmation, seeds 21-40. Flat ground:

| condition | seeds | median best (m) | min - max (m) | solved | solved at half step | median species | evaluations/run |
|---|---|---|---|---|---|---|---|
| evolution | 20 | 7.20 | 2.87 - 10.04 | 5/20 | 5/20 | 13 | 1430 |
| species | 20 | 6.68 | 2.37 - 10.03 | 6/20 | 6/20 | 25 | 1430 |

Obstacles:

| condition | seeds | median best (m) | min - max (m) | solved | solved at half step | median species | evaluations/run |
|---|---|---|---|---|---|---|---|
| evolution | 20 | 6.94 | 1.90 - 10.02 | 5/20 | 1/20 | 12 | 2380 |
| species | 20 | 4.23 | 2.38 - 9.49 | 0/20 | 0/20 | 26 | 2380 |

The advantage did not repeat. On flat ground there was no difference (p = 0.95). On obstacles
speciation was worse in fitness (p = 0.008), winning 5 of 20 seeds.

- Both methods do preserve variety: about twice the species, and 3 founder lines instead of 1.
- So the earlier guess that founder takeover causes stalled runs is not supported at these budgets.
  With 1,400-2,400 evaluations, spreading effort over more lines leaves less for improving any one.
  Longer runs, where variety has more time to pay off, have not been tested.
- **Fragility matters more.** Plain evolution solved obstacles on 5 of 20 seeds, but only 1 of those
  5 still succeeds at half the timestep. On flat ground all 5 of 5 do.

### Next

Select against timestep-sensitive gaits on obstacles before trusting any result there. Done below.

## 2026-12-24: fragile obstacle solutions

### Cause

Not the simulator. All six champions examined fail at the same place, the 9 cm gap at 8.1 m, and
shifting the start by 1 mm breaks them as readily as a finer timestep. They cleared the gap by where a
foot happened to land. One start per machine rewarded that luck.

### Change

Leaders must now prove themselves from 5 starts (see ARCHITECTURE.md), a machine that fails any of them
cannot score as solved, and `reliability` measures success from unseen starts. Obstacle results from
before this change are not comparable.

### Result: honest scores, but no proven gain in reliable machines

Both conditions get the same number of physics trials. "one_start" is the old rule.

4,000 trials, seeds 41-51:

| condition | seeds | median best (m) | min - max (m) | solved | reliable | mean reliability | trials/run |
|---|---|---|---|---|---|---|---|
| one_start | 11 | 8.17 | 3.49 - 10.00 | 2/11 | 0/11 | 6% | 4090 |
| evolution | 11 | 5.96 | 2.31 - 9.43 | 0/11 | 0/11 | 0% | 4088 |

8,000 trials, seeds 61-70:

| condition | seeds | median best (m) | min - max (m) | solved | reliable | mean reliability | trials/run |
|---|---|---|---|---|---|---|---|
| one_start | 10 | 10.00 | 7.70 - 10.03 | 6/10 | 1/10 | 30% | 8080 |
| evolution | 10 | 9.85 | 3.96 - 10.02 | 3/10 | 2/10 | 40% | 8086 |

- **"Solved" now means more.** Over both batches the old rule claimed 8 solutions, 1 of them reliable.
  The new rule claimed 3, of which 2 are reliable (95% and 100%) and one is not (55%).
- **No proof that it breeds better machines.** In the longer batch mean reliability was 40% against
  30%: 5 seeds better, 3 worse, 2 equal, p = 0.63. In the shorter one neither rule produced a reliable
  machine. Real distance did not differ in either.
- Continuing five lucky populations for 3,000 trials favoured the new rule in 5 of 5 pairs (58% against
  33%), but those populations were chosen because they had been lucky.
- Budget matters more than the rule: doubling it is what produced the first reliable machines.

Kept as the default because it costs nothing extra and stops false claims.

### Speed and workflow

- The simulator's inner loop now calls Chipmunk directly: 7.2 to 4.6 us per step on one core, 1.55x,
  with 180 reference trials bit-identical. The target was 2x.
- Default workers are two thirds of the CPU threads: about 95% of peak speed on the 16-core laptop used.
- Added `scripts/verify.py`, `scripts/exact.py`, the `verify` skill, CLAUDE.md and docs/.
- A checkpoint's experiment name can no longer point outside `runs/`. The Load list scrolls.

### Seeds already looked at

Flat ground 1-5, 11-40. Obstacles 1-5, 11-51, 61-70. Use others for new claims.

### Next

1. Test the champion from more starts than 5; one false "solved" still got through.
2. Longer runs on obstacles.
3. Sensors (milestone 7). These machines are blind, so they can only cross a gap by a gait that works
   wherever the foot lands.

## 2026-12-24: sensors

### Plan, written before the results

Obstacles, "sensors" against "blind", both tested from 5 starts, seeds 71-86, 8,000 trials each. Main
measure: `reliability` (unseen starts), paired sign-flip test over the 16 seeds. Sensors become the
default only if they are better with p < 0.05. Real distance from unseen starts is secondary.

### Result: no benefit at this budget, so sensors stay off by default

| condition | seeds | median best (m) | min - max (m) | solved | reliable | mean reliability | trials/run |
|---|---|---|---|---|---|---|---|
| blind | 16 | 7.59 | 2.32 - 10.02 | 4/16 | 1/16 | 20% | 8110 |
| sensors | 16 | 7.43 | 2.16 - 10.01 | 4/16 | 1/16 | 18% | 8122 |

- **Reliability** 18% with sensors, 20% without: 3 seeds better, 4 worse, 9 equal, p = 0.91. The spread
  between seeds is wide, so this rules out a gain of more than about 20 points, not a small one.
- **Real distance** from unseen starts 6.6 m against 7.0 m: 6 seeds better, 10 worse, p = 0.54.
- 9 of the 16 pairs are equal because both machines failed every unseen start. A budget at which more
  seeds succeed would separate the conditions better.

### Do the machines use their senses?

Mostly not. Each final machine was tried from 40 unseen starts as evolved, with every reading held at its
average, and with its reflexes removed.

- 12 of 16 kept working sensors. Removing them hurt all 12, but holding them still cost more than a tenth
  of the distance in only 2. The other 10 use reflexes largely as a constant push or a changed tempo.
- Seed 75 is the exception. It covers 8.2 m, but 0.1 m with its tilt reading held still. Its rhythm alone
  or its sensor alone also gets nowhere: the gait is a rhythm corrected by balance.
- Only 3 machines kept a range sensor in use, the kind that could warn of a gap.

### Decisions

- `body.sensors` stays off by default. It is available from the Sensors button and `--sensors`.
- Without sensors, runs are identical to earlier versions (whole evolutions compared, 4 settings).

### Seeds already looked at

Flat ground 1-5, 11-40. Obstacles 1-5, 11-51, 61-86. Use others for new claims.

### Next

1. The same comparison with several times the budget. Sensors enlarge the search, so they may need longer.
2. If that shows nothing either, a course that cannot be crossed by rhythm alone.

## 2026-12-24: window layout

- In a window snapped to half the screen (768 wide) the three columns overlapped. The side columns had
  fixed widths and only wide windows had been checked. Below 1170 pixels the controls and the inspector
  now share one column as tabs, and the middle folds its rows. The smallest size is 700 x 600.
- Settings scroll when the window is short. Before, adding the Sensors button had pushed Restart off the
  bottom at 680 pixels high.
- `test_gui.py` draws every panel at nine sizes and fails if texts overlap or are cut short. Put back the
  old layout and it reports over 500 overlaps.
- The window uses `pygame.Window`, because the call that set a minimum size is deprecated.

### An old save that does not re-run identically

`runs/genesis-s1` was saved before the energy meter fix (first entry), when the audit wrongly voided 1-2%
of machines. It loads and replays, but a new run from its settings departs from it at the first
generation. `obstacles-s1`, saved after the fix, re-runs exactly, down to every gene.

## 2026-12-24: a stricter "solved" on obstacles

### Why

Of 26 logged runs that tested leaders from 5 starts, 7 scored as solved and only 3 of those winners were
reliable. Replaying the 7 from 41 evenly spaced starts, the 4 false ones failed 7 to 18 of them and the 3
reliable ones none or one.

### Change

The best machine of a generation must also pass 20 further starts (`challenge.proof_starts`), 25 in all,
before it can score as solved. If it fails any, it drops below 1 and the next in line is tested.

### Plan, written before the results

Obstacles, "five_starts" (the old check) against "evolution" (the new one), seeds 87-118, 8,000 trials
each. Both histories are identical until a machine first passes 5 starts, so seeds where the old check
never sees one count as equal and are not run twice.

Reliability is measured from 100 unseen starts. A false claim is a winner scored as solved with
reliability below 90%. The new check stays the default only if all three hold:

1. it makes fewer false claims than the old one;
2. it yields at most one reliable winner fewer;
3. mean reliability is not worse with p < 0.05 (paired sign-flip test over the 32 seeds).

### Result

The old check saw a machine pass 5 starts on 12 of the 32 seeds. Only those were run again with the new one.

| | Old check | New check |
|---|---|---|
| Scored as solved | 12/32 | 4/32 |
| False claims (reliability below 90%) | 10 | 1 |
| Reliable winners, claimed or not | 2 | 4 |
| Mean reliability | 31.2% | 32.9% |

- **Seed by seed**, reliability is better in 7, worse in 3 and equal in 22 (20 of them identical by
  construction), p = 0.24.
- **Claims under the new check:** seeds 91, 107 and 116 with 100%, 97% and 98%, and one false one, seed 114,
  with 86%. Seed 109 is reliable (95%) but was not claimed: it failed one of its starts.

### Decision

All three conditions hold, so `challenge.proof_starts = 20` stays the default. **It makes the word "solved"
honest; it has not been shown to evolve better machines.** Old saves keep the check they started with.

### Seeds already looked at

Flat ground 1-5, 11-40. Obstacles 1-5, 11-51, 61-118. Moon, ice and heavy worlds 1-4. Use others for new claims.

## 2026-12-24: a simpler window that is hard to break

The window used to open on an empty laboratory with some thirty controls. Now it opens on finished evolutions.

- **Four screens.** Choose, make your own, a simple view without settings, and the Lab with everything there
  was before.
- **Work saves itself**, on pause, on leaving, on closing and every 25 generations. Before, closing the
  window lost everything since the last save.
- **Nothing is overwritten by accident.** Examples are copied before they change, names are never reused,
  and an opened save is kept as it was when opened.
- **Honest wording.** "Reaches the goal" needs every test passed, and on obstacles enough starts. The old
  save `obstacles-s1` therefore reads "tested from only 1 start".
- Text was thin because asking Windows for "Segoe UI" by name returned its Light variant, and blurry because
  Windows stretched the window at 125% scaling. The font is now loaded by file and drawing is done in
  logical pixels.

### Found by random use

`test_safety.py` plays random sessions: clicks, keys, wheel and resizing. It found two crashes that ordinary
tests had missed:

- The evolution thread could swap the experiment in the middle of a frame. The interface now switches only
  between frames.
- Replay was pressed before any machine existed.

After the fixes, 16 sessions of 500 actions each ran without a fault.

### Checks

- Texts, buttons and edges at eleven window sizes and four scalings; the real Windows driver at 125% draws a
  frame in 4 to 12 ms.
- `scripts/exact.py` tested the last start in the list, which the new proof starts had moved. It is now pinned to
  the original starts: 0 of 120 results changed.

### The ready-made evolutions

`mechgenesis/examples/` holds six runs of 50 generations with default settings except for the world. They were
**chosen to be worth watching**, so they say nothing about how often evolution succeeds. All 17 candidates, with
the final winner tried from 100 unseen starts:

| World | Seed: share of unseen starts solved | Chosen |
|---|---|---|
| Flat | 1: 100% | 1 |
| Moon (gravity 1.62) | 1, 2, 3, 4: 100% | 2 |
| Ice (friction 0.1) | 1, 2, 3: 100%; 4: 0% | 1 |
| Heavy (gravity 20) | 2, 3: 100%; 1, 4: 0% | 2 |
| Obstacles | 66: 78%; 70: 94%; 84: 80% | 70 |
| Obstacles with sensors | 75: 0% | 75 |

Obstacle seeds 66, 70, 84 and 75 were picked because earlier runs with them had gone well.

- **Passing 25 starts is not the same as never failing.** All three obstacle winners passed the new check. From 60
  evenly spaced starts within the same 10 cm they solve 90%, 93% and 97%. The figures above are lower because
  they also use starts up to 15 cm away and, half the time, a finer timestep. Seed 84 loses most to the
  timestep: 97% becomes 73%.
- **Seed 75 depends on its sense of tilt.** Over 40 starts it averages 8.75 m, but 0.12 m with that reading held at
  its average. It never reaches the goal, and its card says so.

## 2026-12-24: demanding worlds, so that complexity pays

### Why machines stopped at two bars

Measured on 17 earlier evolutions of 50 generations: the average machine shrank from 3.5 bars to about 2.2, and
winners usually had two bars and one motor. Four causes:

- Obstacles were smaller than a bar: steps up to 8 cm and gaps up to 15 cm, against bars of up to 80 cm.
- There was a finish line at 10 m. Once it is reached, every extra part, gram and joule only costs score.
- One 2 N m motor was enough to throw an unloaded machine forward.
- Dragging along the ground cost nothing.

### Change

Four new worlds (`core/worlds.py`): canyons, boulders, the wild, high jump. They ask for reach, strength and
staying off the ground, and never say how. No leg, gait or symmetry is written anywhere, and mutation is unchanged.
Every new rule is off in the old worlds; `scripts/exact.py` finds 0 of 120 results changed.

### Trials that shaped them (exploration, one core and 9 minutes per evolution)

| Trial | Seeds | What was tried | What happened |
|---|---|---|---|
| 1 | 201, 202 | Growing obstacles, 1 kg load, battery drain, plain motors | Winners kept 3 to 17 bars but crept 1 to 4 m. Plain motors cannot hold a pose, so machines sagged |
| 2 | 201, 202 | Muscles added, creeping cut off; also half the load, triple drain, species, niches | The average machine grew from 5.8 to as many as 11 bars. Load held up 80 to 100% of the time. Half the load went furthest (4.1 m). No jumps. Neither species nor niches went further |
| 3 | 203 to 205 | Bars at most 6 cm wide, 0.5 kg load, and the high jump | Every walker needs 4 to 11 parts and stands on 2 to 7 feet, but covers only 2 to 3 m. Jumps of 11 to 40 cm; with 4 N m muscles, 36 and 82 cm. The best jumper grew 3, 6, 8, 10, 14 bars as its jump rose from 0 to 82 cm |
| 4 | 206 to 208 | 4 N m muscles, 12 s tests, and courses meant to be steeper | 1.3 to 4.1 m, 4 to 11 parts needed, up to 9 feet. **The steeper courses changed nothing**, see below |
| 5 | 209 to 211; jump 206 to 208 | Obstacles that grow from the first step, starting at 9 cm | Bodies grew most of all: up to 14 bars, 11 motors and 12 feet, all needed. But everyone stopped at the first real wall, 0.7 to 1.4 m. High jump: species 15, 42 and 27 cm (the 42 cm one needs all its 20 bars), niches 4 to 8 cm |
| 6 | 212, 213; jump 212 to 214 | Obstacles as a ramp from 5 cm, accurate muscles, tests at two time steps, uneven ground for the high jump; also species | 15 of 18 winners are real. Walkers get 1.4 to 2.6 m, 1.6 to 2.4 m with species. Jumps of 42, 14 and 68 cm; with species 35, 19 and 33 cm. But only 3 of 12 walkers keep the load off the ground, and the median winner needs 2 motors |
| 7 | 212, 213 (as in trial 6) | Three remedies against dragging the body: a drain of 25 or 50 J/s instead of 10, or 25 J/s with half the time step, which allows muscles on light parts to be up to four times as stiff | Load held up at least 75% of the time: 3 of 6, **6 of 6 and 6 of 6**, against 3 of 12 before. Median motors needed: 2, 4 and 4. Average distance 2.4, 2.1 and 2.2 m, the last in 17 to 23 generations instead of 29 to 51. Real by the check below: 4, 5 and 4 of 6 |
| 8 | 212 to 214 | The high jump with the rules of trial 7, at both time steps | At generation 20 the finer step gives 17, 7 and 10 cm, the normal one 29, 8 and 18 cm, in half the time. So the high jump keeps the normal step. After 9 minutes: 43, 12 and 70 cm, of which only the last held up from unseen starts |

"Needs" is measured: each joint is cut in turn, with everything beyond it, and the part counts if the machine then
gets less than 90% as far. By the same test, winners in the old worlds need 2 to 4 parts.

**The obstacles were still too easy.** In trial 4 the steeper and the normal wild gave identical results for all three
seeds. The two courses only differed beyond 4 m, where nobody had been; before that, blocks stayed under 4 cm. So up
to here the load and the drain had done all the work, not the obstacles.

Obstacles that grow from the first step stopped a trial 4 machine after 1.3 m instead of 4.0. Trial 5 then showed the
opposite fault: with 9 cm at the start, nearly everyone hit the same wall, and small improvements earned nothing. The
course is now a ramp. Gaps start at 5 cm and widen 9 cm with every metre; blocks start at 2 cm and gain up to 6 cm.
Distances from different trials do not compare.

**Muscles on light parts were simulated too coarsely.** The most impressive walker of trial 5, on 12 feet, walked 1.08 m at
the normal time step but slid backwards at steps 3 to 6 times finer. Its muscles swung their light legs faster than
the step could follow. Over 60 machines the coarse step gave 0.77 m where fine steps gave 0.57. With half the
stiffness allowed on light parts, both give 0.51 m, so the bias is gone and only ordinary chaos is left. Besides, two
of the five test starts in the demanding worlds now run at half the time step, so evolution cannot live off such
errors. Jumps and distances from trials 1 to 5 were made with the flawed muscles.

**The high jump first gave evolution nothing to work with**: none of 300 random machines ever left the ground. Its
score is now the clearance plus the height the centre of mass must still gain from its upward speed, v²/2g. That is
0 for a machine at rest, positive for any push, and equals the clearance reached in a real jump (82.3 cm scored,
82 cm seen).

**They did not learn one course by heart.** All evolutions of a world share one course. The 12 walkers of trial 6 were
tried on 12 other courses each: 1.70 m on average against 2.12 m on their own (54% to 99% of it). The best machines
of their first generation get 0.69 m there. The wild transfers worst, canyons and boulders well.

**A damaged file could freeze or crash the window.** Trying extreme values for every new setting turned up an endless
course (12 s of waiting) and crashes on infinite numbers. Settings now refuse those; all 28 saved evolutions still load.

### Plan for the test, written before its results

Baseline: the 17 candidates for ready-made evolutions (old worlds, 50 generations). Their final winners need 2 to 4
bars, median 3, and in all 17 exactly **one** motor is needed to move. A motor is needed if holding it still costs
more than 10% of the result.

After trial 7 the last variant was adopted (25 J/s, time step 1/480 s): machines stand higher and each generation gains
more, though it takes about twice as long. After trial 8 the high jump alone went back to 1/240 s. The criteria below were
written before that and have not been changed.

Test: canyons, boulders, the wild and the high jump, seeds 301 to 304, none of which has been run. Settings exactly as in
`core/worlds.py`. 100 generations for the three courses and 200 for the high jump. The last winner of each is judged:

1. **Complexity pays**: the median winner needs at least 5 bars and at least 3 motors.
2. **It keeps growing**: the winner needs more bars at the end than at generation 10 in most runs.
3. **Legs**: on the courses, at least 9 of 12 winners keep the load off the ground 75% of the time or more, on two or
   more feet.
4. **Jumpers**: at least 3 of 4 high jump winners clear 20 cm.
5. **It is real**: at least 12 of 16 winners keep 80% of their result from 20 unseen starts, and again with those starts
   at half the time step.

The fifth point comes from checking the trials that way. Of 10 jumpers from trials 3 and 4, 7 jumped as high at 2, 4 and
8 times finer steps; the 82 cm one gave 82 to 88 cm. The other 3 fell to a fraction: their jump hung on one exact way
of falling first. The high jump had a single start. It now takes place on ground with bumps of up to 1 cm and uses
five starts, like the courses. Of 6 walkers from trial 4, all held from unseen starts, and 4 of 6 at half the step.

### Result of the test, seeds 301 to 304

All 16 runs, judged together by a script written before any result existed. All five points hold, two of them exactly
at their limit.

| | Wanted | Found |
|---|---|---|
| 1 Complexity pays | 5 needed bars, 3 needed motors | median 7.5 and 3 (old worlds: 3 and 1) |
| 2 It keeps growing | more than half | 11 of 16 need more bars at the end than at generation 10 |
| 3 Legs | 9 of 12 | 9 of 12 |
| 4 Jumpers | 3 of 4 above 20 cm | 4 of 4: 25, 42, 47 and 90 cm |
| 5 It is real | 12 of 16 | 12 of 16 |

- The largest are canyons-304 (16 bars, all needed, 5 motors, 9 feet) and canyons-301 (14 of 15 bars needed).
- Three winners stayed at 3 bars: boulders-302, wild-302 and leap-302. Simple was enough for them.
- Fragile: canyons-303 and three of four in the wild. They get 69 to 79% as far from unseen starts.
- On 12 courses they never saw, walkers keep 67 to 83% of their distance in canyons and boulders, and 54 to 69% in the
  wild. Winners of the first generation get 0.4 to 0.9 m there, these 1.7 to 2.8 m.

**What it does not show.** These machines started with 3 to 8 bars, and there was no calm world beside them. So the test
shows that complex bodies work and are needed, not that hardship caused them. That is the question of the next test, see
"hardship first, complexity observed".

## 2026-12-24: a new look

At the user's request, in three steps. Only drawing changed, not physics or evolution.

1. **Cleaner machines.** Silver bars with the main body in front, a thin gap where bars overlap, and small pins as
   joints. The crosshair and the start post moved to the Lab. Materials are four tones of silver instead of four hues.
2. **Contrast.** A first version tinted everything green, which the user found dull. Now the interface is black and
   silver, and colour is kept for meaning: green for nature and growth, orange for energy and action. Each gravity has
   its own sky again. Ideas borrowed: neutral surfaces with one accent (Linear), silver and black with signal orange
   (Teenage Engineering), hairlines and high contrast (Vercel).
3. **Buttons and text as one system.** They looked like separate entities: two typefaces on buttons, related controls
   in separate boxes, and no answer to the mouse. Now there is one lettering, one frame per question with a sliding
   light, settings as rows, and short soft motion on hover, press and change (`Canvas.glide`, `tray`).

## 2026-12-24: two misleading displays, reported by the user

- **Battery.** The bar beside the stage showed the total of the whole run, so it stood at 100% while the machine was
  still at 32%. It now fills with the replay, over a dim bar for the total, and the stage shows a battery that empties.
- **Queued settings.** A slider that was put back still counted as a change. `Lab.set` now drops a setting that equals
  the one in effect. Gravity could not even be put back: its steps never meet 9.81. Sliders now catch at the value in
  effect, mark it, and no longer jump when only touched. A lock closes a gap in which a change could have been lost
  just as a generation began.

## 2026-12-24: watching from the middle

Asked for by the user: **Watch it evolve** always went back to the first generation. A second button is now joined to
it. **From here** plays on from the generation on show and becomes **Pause**, which stays where it is. It is dim when
nothing newer lies ahead. Freezing the machine on the stage now also holds the tour, which used to move on without it.

## 2026-12-24: hardship first, complexity observed

The user changed the goal: build adverse environments and see how machines make themselves complex to counter
them. Complexity is no longer a target. What this changed:

- **A rule that pushed complexity by itself is gone.** Demanding worlds used to start with bodies of 3 to 8 bars.
  They now start with 2 or 3, so every further part was added by evolution. Nothing else rewarded complexity: the
  score contains only a small penalty for it, and mutation knows nothing about the world.
- **A calm world to compare with.** The open plain has the body rules of all demanding worlds and no hardship.
- **Three new hardships:** the mountain (about 10 cm per metre steeper with every metre), caves (a roof 50 cm up
  that comes down 12 cm per metre) and the earthquake (0.15 g more every second).
- **Two earthquakes discarded before the test.** One was too weak: four earlier machines did not notice it. The
  other started in the middle of a swing, so the ground had a steady drift and carried a switched-off machine
  0.55 m on average. Now every wave starts from rest: switched-off machines stay within 3 cm on average, and
  working ones lose 10 to 47% of their distance.
- An earthquake is a swaying gravity. Its work is booked in the energy audit. The unexplained rest is at most
  0.03 J, with up to 260 J booked, in 85 machines and shrinks with the timestep, so it is rounding and not a wrong sum.

**Test planned before any result was seen.** `scripts/answers.py`, 8 worlds, seeds 401 to 404, 60 generations.
A hardship counts as *answered* if both hold:

1. In the median, its natives get at least 20% further in it than creatures of the plain do.
2. At least one trait (needed bars, needed motors, feet, load up, airborne, height, stance, bar length, weight)
   lies outside the range of the plain in all four natives, on the same side.

Point 2 happens by luck in 1 of 35 comparisons, so about 2 of the 63 traits compared will be false alarms. Traits
are therefore reported as a description, and point 1 carries the claim. If machines stay simple, that is the result.

**This test was stopped after 2 of 32 runs** (see the next section): its rules pushed bodies toward complexity.

## 2026-12-24: rules that pushed toward complexity

The user asked that the rules must not encourage complexity. An audit found that they did.

- **Mutation.** Copying a limb was balanced by nothing. With nobody selected, bodies grew from 2.5 to 7.8 bars in 60
  generations (400 lineages, body rules of the demanding worlds). Equal shares of adding and removing still gave 5.1,
  because no body can go below two parts. Now a third of structural changes add and two thirds remove
  (`evolution.lean`): 2.65 bars with the usual bar sizes. Older saves keep the old rule.
- **World rules.** Short bars, a load, ground that drains the belly, and extra strength and battery applied in every
  demanding world, the calm one included. All are gone (`worlds.SHARED`).
- **Scoring and selection** were neutral: distance only, and ties do not depend on size.

So the test with seeds 301 to 304 above does not show that hardship made bodies complex. Mutation alone reaches the
size of its median winner.

Which rule did it? The calm plain, 60 generations, seeds 501 to 504, one old rule put back at a time:

| Rule put back | Needed bars | Needed motors | Distance, m |
|---|---|---|---|
| none | 2, 5, 2, 7 | 1, 2, 1, 2 | 7.8, 2.2, 7.0, 1.2 |
| strength and battery | 2, 2, 3, 2 | 1, 1, 1, 1 | 9.4, 9.1, 9.7, 10.0 |
| motors instead of muscles | 3, 3, 6, 3 | 2, 1, 5, 2 | 8.4, 3.7, 2.7, 9.5 |
| load | 2, 3, 2, 3 | 1, 2, 1, 2 | 3.3, 5.8, 4.0, 0.8 |
| short bars | 2, 2, 4, 5 | 1, 1, 1, 2 | 7.4, 6.0, 5.8, 7.0 |
| ground drain | 3, 7, 5, 6 | 1, 2, 2, 4 | 4.6, 0.9, 2.8, 1.3 |
| old mutation | 2, 9, 8, 3 | 1, 5, 3, 1 | 8.0, 1.3, 1.5, 5.7 |
| all old rules | 6, 5, 5, 5 | 2, 1, 1, 2 | 7.0, 5.0, 6.3, 7.3 |

With neutral rules the simple machines get furthest and the larger ones are the slow ones, so nothing pays for
complexity. Motors weigh nothing, but nobody collects them, so they were left as they are. Four seeds vary too much to
rank the single rules.

**New test, planned before any of its results.** `scripts/answers.py`, 8 worlds, seeds 601 to 608, 60 generations. A
hardship counts as *answered* if both hold:

1. In the median, its natives get at least 20% further in it than creatures of the plain do.
2. At least one of nine traits differs from the plain with p < 0.01 (exact rank-sum test, 8 against 8). Of the 63
   comparisons, less than one should do so by luck.

*Made themselves more complex* is claimed for a world only if needed bars are among the traits that differ, upwards.
In the high jump point 1 means little, as creatures of the plain do not jump at all.

## 2026-12-24: the window closed by itself, reported by the user

"Aborting due to Chipmunk error: this operation cannot be done safely during a call to cpSpaceStep() or during a query",
cpSpace.c:542, which is the removal of a joint. When a replay ended, pymunk took its world apart piece by piece as Python
collected the pieces. Evolution runs in a second thread, so two threads could do this to the same world at once.

Now the world is taken apart in one go when its trial is gone (`physics/world._take_apart`). Two earlier versions
failed: one missed the ground's body, which pymunk leaves out of `Space.bodies`, and crashed after 1.5 to 6 s. The next
did it in `Trial.__del__`, which is too late for machines with sensors, as sensor and trial refer to each other.

`tests/two_threads.py` provokes the crash: 14 of 14 runs without the fix crashed within 1.5 s, 8 of 8 with it lasted
45 s. Headless runs use one thread per process and are not affected: under the same stress in one thread, 2 of 2 runs
lasted without the fix.

After the crash its 16 workers stayed behind, with 13 GB of memory reserved. Workers now end when the program that
started them is gone (`evaluation.leave_with_parent`). Each reserves 94 MB instead of 800, because NumPy's maths library
no longer prepares for 24 threads (`mechgenesis/__init__.py`). 0 of 120 results changed.

## 2026-12-24: names of runs, asked for by the user

Two runs in the same world had the same name on the first page. A run is now named after its world and seed, "Caves on
ice, seed 205", and the same run again gets "(2)". The title comes from the folder, so no two saves share one, and
older saves show the new names without being changed. A name that is too long is cut before the seed. Restarting from
the Lab used to keep the old world's name; it now takes the name of the new world.

## 2026-12-24: the four ideas, asked for by the user

- **Name.** MechGenesis is now **Gritborn**, "No blueprints. Only survivors.": born from hardship, which is the
  question the project asks. A web search found no program, game or company of that name; that is not a trademark
  search. The name stands once, in `mechgenesis/__init__.py`. The package folder keeps the first name, because a window
  that was open during the change starts its workers from it.
- **Your own evolutions.** The seed can be typed (1 to 999999), the number of machines chosen (half, the usual, twice),
  and **All settings** takes the choices to the Lab before the first generation. `Start Gritborn.bat` now sets everything
  up by itself the first time. Tried in a clean copy without internet, with rebuilt packages: first start, second start,
  an interrupted setup and a computer without Python. Not tried: a real download, macOS, Linux.
- **A clean start.** `runs/` was never in Git, so a download has no saves in it. The empty list now says what will fill
  it, and a test guards both.
- **Films.** `scripts/film.py` makes the tutorial, a clip and pictures with the window's own renderer. `tests/test_film.py`
  checks that it still works.
- **A crash found on the way.** In the Lab, a gravity or grip other than the usual ones gave a run a name with a comma,
  "Boulders, gravity 7.4", which `ExperimentConfig.validate` refuses, so *Restart with these settings* closed the window.
  Such runs are now called "Boulders with gravity 7.4". A test goes through every gravity and grip of the Lab.

Measured for the films in the ready-made "First steps" (flat ground, seed 1): 92 of the 100 random machines get less than
10 cm. Of 4,019 changed copies 517 got more than 1 cm further than their parent, 2,397 fell more than 1 cm behind, and
1,105 stayed the same. Machine #216 differs from its parent #73 in one bar, 35 instead of 44 mm wide, and gets 3.9 m instead of 0.9.

**Used seeds, for show only:** 701 in canyons, boulders, mountain, caves, earthquake and high jump (60 generations each,
`runs/film`), and 42, 1859 and 2026 on flat ground on Mars. The hard worlds are shown with that one seed, not picked from
several. One seed each says nothing about how well evolution copes with a hardship. For the tour of the window, 2026 was
picked from the three because its climb is easy to see.

## 2026-12-24: Result of the hardship test, seeds 601 to 608

The test planned above under "rules that pushed toward complexity". All 64 runs finished. The judgement was not changed.

| World | Natives there, m | Plain's creatures there, m | Traits that differ, p < 0.01 | Needed bars, median (p) | Answered? |
|---|---|---|---|---|---|
| Canyons | 2.47 | 1.27 | more feet, taller, heavier | 4 (1.3%) | yes |
| High jump | 0.26 | 0.01 | more needed bars and motors, more feet, taller | 3 (0.9%) | yes |
| Boulders | 2.48 | 1.21 | none | 2 (57%) | no |
| The wild | 2.83 | 1.17 | none | 3 (10%) | no |
| Mountain | 4.26 | 3.35 | none | 2 (100%) | no |
| Caves | 4.22 | 3.67 | lower, 13 against 20 cm | 2 (100%) | no |
| Earthquake | 5.55 | 3.11 | none | 2.5 (23%) | no |

The plain's own winners: 6.11 m, 2 needed bars, 1 needed motor.

- **More complex: only in the high jump**, by the rule set beforehand. The canyons point the same way but miss it.
- **Adapted: nearly everywhere.** Natives got further than the plain's creatures in every world (p < 1%, except the
  mountain, 16%). In five of the seven they did so without more parts. In boulders and the earthquake none of the nine
  traits explains it, so the difference is in something not measured, such as proportions or rhythm.
- **More parts were not needed even there.** The highest of the 8 jumpers, 0.40 m, has two bars and one motor. In the
  canyons the two-bar winners got 2.18 and 2.48 m, those with four 1.20 to 3.34 m.
- **Specialists pay for it.** Winners from the canyons get 3.00 m on the plain, where its own get 6.11 m.

**Checked afterwards, on 20 starts nobody had been tested from.** The natives above were measured on the five starts they
evolved with, which favours them. On new starts, medians: canyons 2.17 m, boulders 2.07, wild 2.27, mountain 4.15, caves
4.16, earthquake 5.28, high jump 0.23, plain 5.81. All seven still lead the plain's creatures, by 13% in the caves, 24%
on the mountain and 70 to 95% on the other courses. 53 of the 64 winners are *real* (at least 80% as far on new starts, also
with half the timestep). Fragile: boulders 604, 607; canyons 601, 604, 605; caves 605; high jump 605, 607; wild 601,
604, 606. The two-bar jumper that got highest is real: 0.35 m on new starts.

Limits: 60 generations and 8 seeds. Distances were still rising slowly at the end, so longer runs may differ. Median
distances at generations 20, 40 and 60: canyons 2.01, 2.28, 2.48 m; high jump 0.14, 0.20, 0.30 m. Point 1 means little
in the high jump, as said in the plan. Saves and measurements: `runs/experiments/hardship-601-608`.

## 2026-12-24: hardship on the first page, asked for by the user

**Shaped by hardship** shows one winner per demanding world: canyons 603, boulders 602, wild 602, mountain 601, caves 607,
earthquake 601, high jump 602. The rule was the middle distance of the 8 runs, so nothing was picked for its looks. With
8 runs there are two middle ones. The first was taken, except in the caves, where it was fragile. All seven are real. They
add three rows of cards, so **Your evolutions** at the top now jumps to a person's own; it appears with the first save.

## 2026-12-24 and 25: a smooth window, and bolder mutations

Asked for by the user: no lag while evolving, and mutation settings (number, size, kinds) fitted to each landscape, because
hard worlds evolved too slowly.

### The lag

- The user's run "Caves, seed 802" took 3 to 20 s per generation. The laptop was on battery all through it.
  On mains power the old program takes 1.2 to 2.5 s for generations of a copy of that same run.
- When only one machine was left to test, it was tested inside the window's own process, where the two hold each other up.
  The workers had the same priority as the window, and more than half of each picture was drawn again without need.
- Changed: `Evaluator`, `begin_worker`, `App.turn`, `draw_moving`, terrain and physics. See "Staying smooth" in ARCHITECTURE.md.

| Caves while evolving | Before | Now |
|---|---|---|
| Copy of run 802, Windows' power-saving mode, 14 s | no generation finished | 8 generations, about 1.5 s each |
| Held to 4 processors, 5x speed | 20 pictures/s, 5% of gaps over 198 ms | 60 pictures/s, 5% over 20 ms |
| Power-saving mode, 1x | 44 pictures/s | 45 pictures/s, 5% of gaps about 50 ms |
| Power-saving mode, evolution off | 40 pictures/s | 58 pictures/s |

The physics uses 20 to 35% less processor time in most worlds. Results are identical to the last digit in all ten worlds.
**Not tried on real battery**, only in power-saving mode. Scripts: `runs/experiments/lag-2026-12-24`.

### The mutations

All runs compare settings on the same first machines. "Further" is the best machine's score against the then usual setting
(2 mutations at size 1), as a geometric mean over worlds and seeds, with its standard error. Data and scripts:
`runs/experiments/pace-2026-12-25`.

1. **Which of number, size and kind matters?** 400 runs, 10 worlds, 20 generations. More mutations are quicker (1: -16%, 2: 0,
   4: +16%), and so are larger ones (0.4: -12%, 1: +1%, 2: +10%). The kinds, whether more or fewer building changes, more
   rhythm or more shape, made no clear difference. So the shares stay as they are.
2. **How far does that go?** 300 runs, 20 generations. 4 at size 1: +25%, **4 at size 2: +36%**, 4 at size 3: +31%, 6 at size 1: +22%,
   6 at size 2: +6% (each se 6 to 8). Too much of both loses nearly everything.
3. **Whole evolutions on fresh seeds**, 300 runs, 60 generations. The rule was written before the first result (`plan3.py`):

| Against | At the end | Average over the generations | Better at the end |
|---|---|---|---|
| 4 at size 2, against the old 2 at size 1 | **+11% (3.5)** | **+15% (3.2)** | 65 of 100 |
| Bold then fine, against 4 at size 2 throughout | +3.7% (2.4) | +3.1% (1.5) | 67 of 100 |
| Bold then fine, against the old | +15% (3.9) | +19% (3.5) | 66 of 100 |

**Decisions**

- **4 mutations at size 2 are the new usual setting** (`EvolutionConfig`). The lead is largest early (25% at generation 5, 20% at 20,
  11% at 59). They used no more tests (9,700 against 10,200 per run) and less processor time (606 against 746 s).
- **No world gets its own setting.** The effect does not differ between worlds beyond luck: F(9, 90) = 1.97 at the end and
  1.03 on average, where the rule asked for 2.61. Rounds 1 and 2 gave no evidence of it either. Clear gains alone: high jump +53% (10),
  earthquake +25% (10). Caves +9% (5) at the end, +18% (6) on average. Flat ground -5% (6) and canyons -5% (7) are within luck.
- **"Bold then fine" stays in the copy** `MechEvo-bold-then-fine`. The idea is the user's: bold for 20 generations, then the
  old settings. A first test there (seeds 831 to 835, five ways to go on from the same saves) gave +5% (2). The rule asked for
  2 standard errors at the end; it reached 1.5. It won 67 runs of 100, so it may well be a little better, but that was
  not the rule. In the high jump it did worse than staying bold (-15%, se 13). Only a new test on new seeds may change this.
- **It does not favour complexity.** Winners have 2.6 bars with the new setting, 3.0 with the old. With nobody selected, bodies stay
  at 2.6 to 2.8 bars after 60 generations with either.
- Saves and ready-made evolutions keep their 2 at size 1 (tested). `scripts/answers.py` stays at them too, since the hardship test and
  the film's machines were made with them. A new evolution with an old seed now gives other machines than before.

**Obstacle course, winners tested from 100 unseen starts** (`reliable.py`, seeds 901 to 910 again, identical runs):

| | Scored as solved | Reach the goal from 90 or more of 100 | Average over all 10 winners |
|---|---|---|---|
| Old setting | 5 of 10 | 5 | 49% |
| New setting | 4 of 10 | 3; the fourth, seed 905, from 84 | 56% |

So the new setting is no help on the obstacle course and no clear harm: 10 pairs cannot tell 5 from 4 or 3.

**Limits:** distances are the scores evolution saw. Outside the obstacle course the winners were not tested from new starts.
60 generations; longer runs may differ. Round 2 picked the best of five, which is why its +36% did not hold up.

**Used seeds:** 811 to 814, 821 to 825, 831 to 835, 901 to 910 in all worlds. 802 is the user's own run.

## 2026-12-25: bold, then fine, in a bigger test

The user's idea again: bold mutations while machines still have to find out how to move, finer ones to refine them. The first
100 pairs were too close to call, so the user asked for a bigger test and decided: if it wins, it goes into the original.

- **300 pairs**, 10 worlds, seeds 911 to 940. Each pair shares its first 20 generations (0 to 19; 4 mutations at size 2) and
  then goes on twice for 40 more: unchanged ("bold"), or with 2 at size 1 ("fine").
- **The rule, written before the first result:** fine wins if its lead in the last generation is more than 2 standard errors above
  zero over all 300 pairs, and the average over generations 20 to 59 is not below zero. One look at the end. The
  first 100 pairs do not count. Script and data: `runs/experiments/bold-then-fine-2026-12-25`.

| Fine against bold | Lead (standard error) | Fine better | Bold better |
|---|---|---|---|
| **Best score in the last generation** | **+3.6% (1.1)**, 3.2 standard errors | 196 | 98 |
| Average over generations 20 to 59 | +3.2% (0.8) | 210 | 81 |
| Distance from 20 starts evolution never used, no say in the rule | +1.9% (1.0) | 162 | 107 |

**It wins, and is now the usual setting:** `fine_from = 20` halves number and size of the mutations from generation 20 on.

- The gain is small and steady: +2.5% at generation 25, and between 3.0 and 3.9% in every generation from 30 on.
- **From new starts the lead is smaller**, and at 1.9 standard errors not certain. Some of the gain may be fitting the known starts.
- By world: obstacles +14% (7), canyons +5% (2), flat ground of the hard worlds and the wild +4% (3 and 2), high jump +4% (6), mountain +3% (2),
  boulders +2% (2), caves and plain locomotion 0 to 1%, earthquake -1% (4). Thirty pairs are too few to judge a single world.
- **It does not favour complexity:** 2.46 bars and 1.27 motors, against 2.41 and 1.26 when staying bold.
- Not tested: other moments than generation 20, other amounts than half, more than 60 generations, and worlds changed on the way.

**Obstacle course, the 30 winners of each from 100 unseen starts:**

| | Scored as solved | Of those, reach the goal from 90 or more of 100 | Average over all 30 |
|---|---|---|---|
| Bold | 9 of 30 | 9 | 50% |
| Bold, then fine | 14 of 30 | 11; the other three from 87, 68 and 62 | 59% |

**In the program:** one setting instead of the copy's four, so that the two mutation sliders in the Lab still count after generation 20.
A third slider, "Halve both from generation", moves the moment or turns it off, and says when it has happened. Saves from
before, the ready-made evolutions and `scripts/answers.py` go on without the switch (tested).
With its usual settings the program repeats the test's winning runs exactly: one seed for each of the ten worlds, all 60
generations and the same winner (`built_in.py same`).

**Used seeds:** 911 to 940 in all worlds.

## 2026-12-25: fewer rules, asked for by the user

"Make as less rules as possible. They should be like our axioms." The world comes down to four:

1. **One nature.** Gravity, friction and energy work the same for every machine, and nothing comes from nothing.
2. **One kind of body.** Bars joined by hinges, with one battery that is never refilled.
3. **Blind copying.** A child is its parent with random changes. They do not know the goal, and on their own they do not make bodies grow
   (which is why parts are removed twice as often as added).
4. **Further lives on.** Machines that get further have more children. Between those that reach a finish line, energy and time decide.
   Nothing else counts.

- **Weight and number of parts no longer count in the score** (they were 0.10 and 0.05 of 1). They judged what a machine is, not what it
  does, and the second pushed towards simple bodies. They mattered only once a machine had arrived, so only on flat ground and the obstacle course.
  Energy and time stay: between machines that all arrive, something has to tell them apart.
- The Lab's slider for mass is gone, and the inspector shows only what counts. Older evolutions keep their weights, also in the inspector.
  *Restart with these settings* always uses today's score.
- **The five ready-made evolutions in which machines arrive were computed again**, with the same seeds and still 2 mutations at size 1. Each is
  identical to the old one until its first arrival (generations 6, 10, 24, 37 and 43). The old five and the script
  are in `runs/experiments/fewer-rules-2026-12-25`, which is not in Git.

| Final winner | Before | Now | Now, from 100 unseen starts |
|---|---|---|---|
| First steps | 2 bars, 0.23 kg, 34.5 J, 16.8 s | 2 bars, 0.36 kg, 41.5 J, 17.1 s | 100% |
| Moon walk | 2 bars, 0.47 kg, 23.5 J, 15.6 s | 2 bars, 0.32 kg, 20.5 J, 14.9 s | 100% |
| On ice | 3 bars, 0.61 kg, 80.9 J, 21.9 s | 3 bars, 0.67 kg, 84.1 J, 23.4 s | 100% |
| Heavyweight | 2 bars, 0.28 kg, 60.2 J, 16.4 s | 2 bars, 0.30 kg, 65.2 J, 15.4 s | 100% |
| Obstacle course | 2 bars, 0.64 kg, 89.3 J, 29.0 s | 2 bars, 0.64 kg, 89.0 J, 27.2 s | 95% |

- **Nobody became more complicated.** One run each proves nothing, but so far the old rule was not what kept them simple.
- **Moon walk ends at generation 45**, not 49. The winner of generation 46 (#4376) arrived in the usual calculation but got only 4.4 m in one
  twice as fine, so it lived off rounding. On flat ground the program does not test for that; only the hard worlds do.
- The tutorial was filmed before that. Its "First steps" is the old one: 517 of its 4,019 changed copies beat their parent, now 549.

## 2026-12-26: music for the tutorial, asked for by the user

`scripts/music.py` has a second song, `smooth`: held chords that share most of their notes, wooden bars walking through them, and a
tune that comes and goes, at 80 beats a minute and without drums. Nothing is a recording. It comes to rest when the name appears
at the end, and has bells when the winner of the race crosses the line, at 42.8 s.

- The picture is untouched: the sound was added to the finished film, whose picture stream is the same, byte for byte. If the
  tutorial is ever filmed again, `scripts/film.py` puts the song under it by itself.
- Measured, not heard: -18 LUFS (the clip has -14), at most 2.1 dB from one bar to the next, and that at the bells. Never silent
  before the last chord dies away, and no two notes of a bar lie a half step apart.
