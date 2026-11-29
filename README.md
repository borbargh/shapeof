# shapeof

An architecture view of a codebase, for people who judge a design without reading its code.

shapeof reads a codebase without running it and writes one JSON data file: components, modules,
classes, functions, their sizes, complexity and dependencies. It then renders that file as one
self-contained HTML page that works offline: a system map, a package map, a dependency graph,
Robert C. Martin's component metrics, a drill-down to classes and functions, and findings such as
rule violations and cycles. A small `shapeof.toml` per project says what the code cannot: which
folders form which components, which dependencies are forbidden, and what runs where.

**Status:** early development; Python first. The extractor works; the page is a skeleton so
far, with its views still to come:

```bash
shapeof extract --config shapeof.toml --out data.json
shapeof render data.json --out view.html
```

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

## Licence

MIT. See [LICENSE](LICENSE).
