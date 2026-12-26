# Design principles

## Window

- **Something to see at once.** It opens with finished evolutions. Nobody has to wait or configure first.
- **Nothing to break.** Examples cannot change, work saves itself, no name is reused, and one bad file never
  stops the rest. Prefer making a mistake harmless to asking "are you sure?".
- **Simple first.** The simple view has no settings. Everything technical lives in the Lab. Making your own takes
  only choices that are all safe, and a seed to type.
- **A clean start.** Nobody finds evolutions of others among their own. An empty list says what will fill it.
- One orange button per screen: the thing most people want next.
- Show scale by what was achieved where the goal is out of reach on purpose. A 30 m axis hides a 3 m success.
- Never overstate. "Reaches the goal" is shown only for a machine that passed every test it was given, and
  on obstacles only if it was tested from enough starts.
- A dark, quiet room. The machine stands out against its world.
- **The interface has no colour, the world does.** Panels, buttons and text are black, grey and silver, so that
  colour always means something: **green** is nature, growth and the goal, **orange** is energy and action (motors,
  battery, the next step, where you are now), magenta is trouble. An interface tinted in one hue looked dull.
- Sharp: hairline borders, corners of 4 pixels, no shadows or glows, high contrast. What is on is
  lit in silver. Titles, numbers and everything that can be pressed are in Bahnschrift, text in Segoe UI, on one
  baseline.
- **One system, not loose boxes.** Controls that answer the same question share one frame (`tray`), and the light
  slides from the old choice to the new one. A setting is a row: name on the left, value on the right.
- **Quietly alive.** Everything that can be pressed brightens under the mouse, shows a hand, and sinks for a moment
  when pressed. Arrows lean the way they lead. Text that has just changed lights up. Motion takes about a fifth of
  a second and only ever answers the person or the evolution: nothing moves for decoration.
- Draw a machine as few, clear shapes: rounded bars, the main body in front, a thin gap where bars overlap,
  joints as small pins. Instruments such as the centre of mass belong in the Lab.
- In the Lab, every control sits under when it takes effect: immediately, next generation, or on restart.
- Colour carries meaning: a tone of silver is a material, an orange dot is a motor, a dark one a free hinge, the
  dark box is the load. Sky and ground hint at gravity and grip. Never colour alone; there is a legend or label.
- Charts have one axis and a readout on hover. Empty charts say so.
- Must work at any size from 700 x 600. Narrow windows fold to two columns and drop charts instead of
  squeezing them. Text never overlaps or gets cut short; the tests check this at eleven sizes.
- Draw in logical pixels through `Canvas`, so text is sharp on scaled screens.
- Start and pause stay visible at every size.
- Plain words: "Best distance", not "max_disp".

## Code

- Layers point one way (see ARCHITECTURE.md). Physics knows nothing of evolution.
- Every constant with a physical or evolutionary meaning is in `core/config.py`, in SI units.
- Comments give reasons, not restatements.
- Prefer deleting to generalising. Add an abstraction at its second real use.
- Profile before optimising, and prove the results did not change.
