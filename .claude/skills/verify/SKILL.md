---
name: verify
description: Check that Gritborn works after a change - tests, headless run, real window, and the extra evidence needed for physics changes or claims about evolution. Use before saying any change is done.
---

# Verify Gritborn

Run from the project root with `.venv/Scripts/python`.

## Always

```
.venv/Scripts/python scripts/verify.py
```

Takes well under a minute; every part runs side by side. `--quick` runs only the tests. Then open the
images in `runs/_verify/` and look: a machine on the ground, no overlapping text, charts filled in.
Passing tests do not show that the window looks right.

## If the change touches `physics/`, `environments/` or `morphology/`

- Meant only to be faster: run `scripts/exact.py save` before and `scripts/exact.py check` after.
  Zero results may change. Compare speeds only while nothing else is running; a background
  experiment makes everything look several times slower.
- Meant to change behaviour: say so in DEVELOPMENT_LOG.md. Earlier results no longer compare.

## If you are about to claim that something evolves better

A single run proves nothing here; seeds differ hugely. Use `main.py compare` and:

- Use seeds that have not been looked at before. The log lists those already used.
- Give each condition the same number of physics trials (`--trials`).
- Do not read partial results: fast conditions finish first.
- Test an encouraging result again on new seeds. Speciation won 7 of 10 seeds, then lost.
- Judge obstacle machines by `reliability` (unseen starts), never by one success.
- Report what failed as plainly as what worked.

Long comparisons go in the background, one experiment per process.
