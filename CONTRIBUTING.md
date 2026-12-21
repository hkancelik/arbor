# Contributing

Thank you for your interest in contributing to Arbor! Bug reports, translations, and focused pull requests are welcome.

## Running from source

```bash
python3 main.py [folder]
```

To test changes with `--standalone` (without forwarding to an already running Arbor window):

```bash
python3 main.py --standalone [folder]
```

## Running tests

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests
```

Run a single test module:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_design -v
```

Run the 5,000-file performance and startup benchmark:

```bash
python3 tools/benchmark_perf.py
```

## Code style

- **QML design tokens**: Do not hardcode colors or animation durations in QML. Colors must come from `qml/Theme.qml` tokens and durations from `Theme.dur(...)`. `tests/test_design.py` enforces this.
- **Sandboxing**: Media decoders, thumbnailers, and format converters run inside `bubblewrap` (`backend/sandbox.py`) without network, `$HOME`, or D-Bus access. Keep any new media/document handling isolated.
- **Comments**: Existing codebase comments are mostly in Turkish; English or Turkish comments are both welcome in new code.

## Translations

The UI source language is Turkish; strings are wrapped in `qsTr("…")` in QML and `tr("…")` / `trn("…", n)` in Python.

To add or update a translation (`qt6-tools` required for `lupdate6` / `lrelease6`):

```bash
python3 tools/i18n_update.py xx      # create or update translations/arbor_xx.ts
linguist6 translations/arbor_xx.ts   # translate strings
python3 tools/i18n_update.py         # compile .qm files
```

## Pull requests

- Keep each PR focused on a single feature or fix, and include a screenshot for UI changes.
- Ensure CI passes (`QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests`).
