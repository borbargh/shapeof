# AGENTS.md — shapeof

shapeof is a **public**, MIT-licensed tool: an extractor reads a codebase statically and writes a
versioned JSON data file, and a renderer turns that file into one offline HTML page.

## Source of truth

`docs/SPEC.md` is the specification, and `docs/decisions.md` holds the decisions it cites
(SO-AD-nnn). A change that departs from the spec updates `docs/SPEC.md` in the same pull request,
with a revision-history row; a new decision is appended to `docs/decisions.md`.

The data format is defined by `docs/format.md` and `src/shapeof/format-v1.schema.json`. A change
to either follows the versioning table in `docs/format.md`, and the examples in `examples/data/`
must still validate (`tests/test_format.py`).

The config, `shapeof.toml`, is defined by `docs/config.md`; `examples/lending/shapeof.toml` must
still agree with `examples/data/lending.json` (`tests/test_config.py`).

## Build and test

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest -q
.venv/bin/shapeof extract --config tests/fixtures/golden/shapeof.toml --out /tmp/golden.json
.venv/bin/shapeof render tests/fixtures/golden/golden.json --out /tmp/golden.html
```

`tests/browser` (SO-7) needs the `browser` extra and a browser:
`.venv/bin/pip install -e '.[dev,browser]'` and `.venv/bin/python -m playwright install chromium`
(an installed Google Chrome also works). Without them it is skipped with the reason shown; CI runs
it in its own job with `SHAPEOF_REQUIRE_BROWSER=1`, where a missing browser fails.

`tools/compare-tools.sh` repeats the runs behind `docs/tool-comparison.md`: it installs radon,
pydeps and emerge in a throwaway environment outside the repository (they are never shapeof
dependencies) and needs the network. No test runs it.

`tests/fixtures/golden/golden.json` is the extractor's whole output for that fixture. When a change
alters the output on purpose, regenerate it from a copy of the fixture outside the git checkout
(so `commit` stays `null`), check the difference by hand, and say so in the pull request.

CI (`.github/workflows/ci.yml`) runs the tests on Linux and macOS, Python 3.11 to 3.14. Write
code that runs on 3.11: no 3.12+ syntax or library calls (for example `PurePath.full_match`).
`.github/workflows/publish.yml` publishes a release's tag to PyPI. The owner makes tags and
releases and runs that workflow; a change only bumps `__version__` and adds a `CHANGELOG.md` entry.

## Rules

- **Public repo.** Every name, path, host, example and fixture is invented for the purpose.
  Content from any real private system, including the owner's own projects, stays out of the
  repo, its tests, its commit messages and its pull requests.
- **Standard library only** in `src/shapeof/` (NFR-3); `tests/test_scaffold.py` enforces it.
  Development tools go in the `dev` extra of `pyproject.toml`.
- **Static only** (NFR-1): the extractor parses with `ast` and `tokenize`; it never imports or
  runs the code it reads.
- **Deterministic output** (FR-1.6, NFR-5): sorted keys and lists, no timestamps of the run, so
  the same input gives the same bytes.
- **Tests first.** Each step starts with failing tests on fixtures written for the purpose, tied
  to the spec's scenarios (SO-n) where one applies.
- **One step per pull request**, on its own branch, with a structured description (what, why,
  spec references, how it was checked, what is left out). Work never goes onto `main` directly,
  and the owner reviews and merges every pull request; the next step starts after the merge.
