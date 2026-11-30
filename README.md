# shapeof

An architecture view of a codebase, for people who judge a design without reading its code.

shapeof reads a codebase without running it and writes one JSON data file: components, modules,
classes, functions, their sizes, complexity and dependencies. It then renders that file as one
self-contained HTML page that works offline: a system map, a package map, a dependency graph,
Robert C. Martin's component metrics, a drill-down to classes and functions, and findings such as
rule violations and cycles. A small `shapeof.toml` per project says what the code cannot: which
folders form which components, which dependencies are forbidden, and what runs where.

**Status:** early development; v0.1.0 is the first release ([changes](CHANGELOG.md)). Python
first. The extractor, the data format (version 1) and the page with all its views work. Python 3.11
or later; shapeof itself needs nothing beyond the standard library.

## Use

Write a `shapeof.toml` next to your code ([the config reference](docs/config.md); an example is
[`examples/lending/shapeof.toml`](examples/lending/shapeof.toml)), then:

```bash
pip install "shapeof @ git+https://github.com/borbargh/shapeof@v0.1.0"   # the v0.1.0 release
pip install .                                   # or from a clone of this repository
shapeof extract --config shapeof.toml --out data.json
shapeof render data.json --out view.html        # open view.html in a browser, offline
```

shapeof is not on PyPI yet (the name there holds only a placeholder); that comes later.

`extract` reads the code without running it and writes the data file
([its format](docs/format.md)); it exits 0, or 1 with `--strict` when some file could not be
read, or 2 when it cannot run. `render` turns the data file into one HTML page that loads
nothing from the network. The page has:

- a **package map**: components and their modules, sized by lines of code and coloured by mean
  complexity, by D, or by tag;
- a **dependency graph**: the imports between components, with the ones that break a
  `[[rule]]` dashed and the ones that close a cycle dotted, and each component's module graph;
- a **main-sequence chart**: each component's instability against its abstractness, with the
  zones of pain and uselessness;
- a **system map**: the boxes and arrows the config draws, linked to the components;
- a **drill-down**: each component's modules, and each module's classes and functions, in
  tables you can sort;
- the **findings**: rule violations, cycles, the most complex functions, the largest modules and
  the modules in no component, each linked to its place in the views;
- the files that could not be read, if any.

Each view can be read from the keyboard, and each also comes as a table.

See the
[specification](docs/SPEC.md) and the [decisions](docs/decisions.md).

## Privacy

shapeof never imports or runs the code it reads, uses no network, and never puts source text in
its data file, only names, paths, numbers and the first line of each docstring
(`--no-docstrings` drops those). The HTML page, though, shows your system's structure: its
module names, its components and how they depend on each other. **Publishing the page publishes
that structure.** Check your organisation's policy before you share it.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest -q
```

The SO-7 tests in `tests/browser` open the page in a headless browser. They need Playwright,
which only they use; without it they are skipped, and pytest says why:

```bash
.venv/bin/pip install -e '.[dev,browser]'
.venv/bin/python -m playwright install chromium   # or let it use an installed Google Chrome
.venv/bin/python -m pytest -q tests/browser
```

See [`docs/SPEC.md`](docs/SPEC.md) for what shapeof is meant to do,
[`docs/tool-comparison.md`](docs/tool-comparison.md) for how it compares with radon, pydeps and
emerge, and [`AGENTS.md`](AGENTS.md) for how this repository is worked on.

## Licence

MIT. See [LICENSE](LICENSE).
