# Threat model

A single-user desktop program. It opens no network connections, has no accounts and stores no
personal data or secrets.

**The one untrusted input is a file from someone else**: a checkpoint (`.json.gz`) or a config.

- Read them only as JSON into known fields. Never use pickle, `eval`, or import paths from a file.
- A file must not choose where we write. The experiment name becomes a folder, so configuration
  rejects names with slashes or leading dots.
- Unknown settings and wrong versions are refused with a message. So are infinite numbers, NaN and text in place of
  a number (`config._wrong_numbers`); JSON files may hold all three, and they froze or crashed the window.
- A hostile file can still waste time or memory (huge population, compressed bulk). Accepted: the
  user can close the program.

**Losing someone's experiment is the likeliest real harm.** Saves are written to a temporary file and
then swapped in. So that nobody has to remember anything:

- The window saves by itself on pause, on leaving, on closing, and every 25 generations.
- Ready-made evolutions are read only. The first change to one makes a copy.
- A new experiment never takes a name already in use, and the window never writes over a save that it did
  not open or make. If another window got there first, it saves under a new name.
- If saving fails, evolution stops and the window says why. Nothing in memory is dropped.
- The first time the window writes to a save it opened, it keeps the opened version beside it as
  `checkpoint.before.json.gz`. The next session replaces that copy with the version it opens.
- An unreadable file is marked and left alone.

Not worth effort here: authentication, encryption, sandboxing, hardening against the local user.
