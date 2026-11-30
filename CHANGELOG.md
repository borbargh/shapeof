# Changelog

## 0.1.0 (2026-11-29)

The first release: phase 1 of [`docs/SPEC.md`](docs/SPEC.md) (v1.0). It is a git tag and a GitHub
release; install it with `pip install "shapeof @ git+https://github.com/borbargh/shapeof@v0.1.0"`.
0.1.0 is on PyPI: `pip install shapeof==0.1.0`.

- **`shapeof extract`** reads a Python codebase without running it, as a `shapeof.toml` describes
  it ([`docs/config.md`](docs/config.md)), and writes one data file: components, modules, classes
  and functions, their lines and complexity, the imports between them, Martin's Ca, Ce, I, A and
  D, cycles and their closing edges, and `[[rule]]` violations. It exits 0, 1 with `--strict` when
  a file could not be read, or 2 when it cannot run.
- **`shapeof render`** turns a data file into one self-contained HTML page that works offline and
  loads nothing from the network, with six views: the system map, the package map, the
  dependency graph, the main-sequence chart, the drill-down to classes and functions, and the
  findings.
- **Data format 1, frozen** ([`docs/format.md`](docs/format.md) and its JSON Schema): a
  deterministic file; any change from this release on follows the format's version table.
- **Standard library only** for the extractor and the renderer. Python 3.11 to 3.14, tested in CI
  on Ubuntu and macOS, plus a CI job that checks the page in headless Chromium (SO-7).
- **The tool comparison** ([`docs/tool-comparison.md`](docs/tool-comparison.md)): radon, pydeps
  and emerge on an invented fixture, a review of the two archview projects, and a backlog of
  ideas to borrow.
