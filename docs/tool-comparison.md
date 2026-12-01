# shapeof next to other tools (SPEC FR-6)

This is the part of the phase 1 comparison that can live in this public repository:

- **radon, pydeps and emerge**, run on invented code only: the golden fixture,
  `tests/fixtures/golden`, an invented app that waters plants. `examples/` holds data files and a
  config but no source code, so there is nothing there for these tools to read.
- **Projects with the same aim**, reviewed from their public pages: the two named archview, and
  floorplan.

Running the three tools on a first real-world codebase (FR-6.1) belongs with that codebase:
nothing from it (names, paths or numbers) is in this repository.

The backlog at the end lists ideas worth borrowing, each credited (FR-6.2). They are ideas, not
promises: none becomes a requirement in `docs/SPEC.md` without the owner's agreement.

## How the tools were run

| Tool | Version | What it was asked for |
|---|---|---|
| shapeof | 0.1.0 (this repository, after step 15) | `shapeof extract` on the fixture's `shapeof.toml` |
| radon | 6.0.1 | `radon cc -s -j`, `radon raw -j`, `radon mi -s` on `src/` |
| pydeps | 3.0.9 | `pydeps sprout --show-deps --no-output --max-bacon=0`, and `--show-cycles --show-dot` |
| emerge (`emerge-viz` on PyPI) | 2.0.7 | a config with number of methods, source lines, dependency graph, fan-in/out, Louvain modularity and TF-IDF, exported as JSON and its web app |

Every tool ran on Python 3.14.6, in a throwaway virtual environment outside the repository.
emerge 2.0.7 imports `pkg_resources`, which setuptools 81 and later no longer ship, so that
environment also had setuptools 80.10.2. pydeps draws through Graphviz; the commands above print
its graph as JSON and as Graphviz text instead, so Graphviz is not needed.

[`tools/compare-tools.sh`](../tools/compare-tools.sh) repeats every run (it needs the network to
install the tools, and no test runs it).

## What each one measures, and how the numbers compare

shapeof's numbers below are from `tests/fixtures/golden/golden.json`.

### Complexity of each function

| Function | shapeof | radon |
|---|---|---|
| `sprout.cli:main` | 1 | 1 |
| `sprout.core.plant:Plant.thirst` | 1 | 1 |
| `sprout.core.plant:Fern.thirst` | 1 | 1 |
| `sprout.core.schedule:due` | 6 | 6 |
| `sprout.core.schedule:run` | 3 | 3 |
| `sprout.io.pump:water` | 1 | 1 |

They agree. That is by design: SPEC FR-1.4 counts decision points "as radon and mccabe count
them". radon also gives each class a score (2 for `Plant` and 2 for `Fern` here); shapeof scores
functions and methods only. pydeps and emerge do not measure complexity.

### Lines of each module

| Module | shapeof code / doc / comment / blank | radon sloc / single_comments / comments / blank | emerge sloc |
|---|---|---|---|
| `sprout` | 0 / 1 / 0 / 0 | 0 / 1 / 0 / 0 | 1 |
| `sprout.cli` | 5 / 1 / 0 / 4 | 5 / 1 / 0 / 4 | 6 |
| `sprout.core` | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 |
| `sprout.core.plant` | 7 / 2 / 1 / 6 | 7 / 3 / 1 / 6 | 9 |
| `sprout.core.schedule` | 15 / 2 / 0 / 5 | 15 / 2 / 0 / 5 | 17 |
| `sprout.io` | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 |
| `sprout.io.pump` | 3 / 1 / 0 / 3 | 3 / 1 / 0 / 3 | 4 |
| `sprout.io.thermomètre` | 1 / 1 / 0 / 1 | 1 / 1 / 0 / 1 | 2 |

Each difference is a counting rule, not a bug on either side:

- **shapeof and radon agree on code lines.** radon's `sloc` is shapeof's `code`, and its `blank`
  is the same. radon's `single_comments` counts every line that holds only a comment or a
  docstring, so it is shapeof's `doc` + `comment` (`plant.py`: 2 docstring lines + 1 comment line
  = 3). shapeof keeps those apart, because a docstring line is documentation and a comment line is
  not (`docs/format.md`, Lines).
- **emerge's `sloc` counts docstring lines as source.** In every module it is shapeof's
  `code` + `doc` (`schedule.py`: 15 + 2 = 17).
- **Which files are read.** radon and emerge were given the whole `src/` folder, so they also read
  `vendor/lib.py`, which the fixture's `shapeof.toml` excludes, and `io/broken.py`, which does
  not parse. radon reports the same parser message as shapeof for it (`unmatched ')'` at line 3).
  emerge tokenizes with pyparsing rather than Python's own parser, so it counts `broken.py`'s
  lines (2) as if the file were fine, and reports no error.

radon's `lloc` (logical lines: statements) and its maintainability index (60.88 for
`schedule.py`, 100 for every other module here) have no shapeof counterpart. emerge's number of methods per file
(cli 1, plant 2, schedule 2, pump 1) is shapeof's number of functions per module.

### Imports between modules

| From | shapeof | pydeps | emerge |
|---|---|---|---|
| `sprout.cli` | `sprout.core.schedule` (and `sys`, external) | `sprout.core.schedule`, `sprout.core`, `sprout` | `schedule.py`, `sys` |
| `sprout.core.schedule` | `sprout.core.plant`, `sprout.io.pump` | `sprout.core.plant`, `sprout.io.pump`, `sprout.io`, `sprout.core`, `sprout` | `plant.py`, the package `sprout/io` |
| `sprout.core.plant` | `abc` (external) | — | `abc` |
| `sprout.io.pump` | `sprout.core.schedule` | `sprout.core.schedule`, `sprout.core`, `sprout` | the package `sprout/core` |

All three find the same internal imports, and differ on what an import points at:

- **pydeps also lists the parent packages.** `from sprout.io import pump` makes Python import
  `sprout` and `sprout.io` before `sprout.io.pump`, and pydeps, which follows what the import
  system loads, records all three. shapeof records the one module named, the longest internal
  prefix (`docs/format.md`, Imports). pydeps hides external modules at `--max-bacon=0`, and its
  output also held a few `test.support` entries from its own environment, not from the fixture.
- **emerge stops at the package.** For `from sprout.io import pump` it records the package
  `sprout/io`, not the module `pump` inside it. shapeof records `sprout.io.pump` because that name
  is a module (`docs/format.md`, Imports). emerge also counts external modules (`sys`, `abc`) as
  nodes, so its fan-in and fan-out include them, where shapeof's Ca and Ce count only modules in
  the project.

### Cycles

| Tool | What it finds |
|---|---|
| shapeof | The module cycle `sprout.core.schedule` ↔ `sprout.io.pump`, closed by `pump` → `schedule`, and the component cycle `core` ↔ `io`, closed by `io` → `core` |
| pydeps | `sprout.core.schedule` ↔ `sprout.io.pump`, both edges, with no edge singled out |
| emerge | None: its edges point at the packages `sprout/io` and `sprout/core`, so the two modules no longer point at each other |
| radon | (does not read imports) |

pydeps agrees on the module cycle. emerge's miss follows from its package rule above, not from a
bug in its cycle search. Neither tool has components, so neither can find the component cycle.

### What only one of them has

- **shapeof:** components and tags from a config, Martin's Ca, Ce, I, A and D per component and per
  module, the main-sequence chart, forbidden dependencies (`[[rule]]`) and their violations, the
  closing edge of each cycle, the system map, and a deterministic data file with a published
  format.
- **radon:** the maintainability index, Halstead metrics (`radon hal`, not run here) and logical
  lines.
- **pydeps:** clustering of external dependencies, and the import graph as Graphviz, with depth
  limits (`--max-bacon`) and a choice of arrow direction (`--reverse`).
- **emerge:** a browser app with a force-directed graph, a heatmap, search, Louvain communities
  (groups of files that import each other more than the rest) and TF-IDF keywords per file, and
  git-history metrics (not run here).

No difference above shows a bug in shapeof, so this pull request changes no code.

## Projects with the same aim

Each is reviewed from its public pages: the README, the documentation, the file list and the
repository's metadata. Nothing was run, and no code from any of them was copied; the ideas taken
from them are described and credited in the backlog.

### ChristianUtria/archview

- **Where:** <https://github.com/ChristianUtria/archview>, commit
  `73278bc281a620872e9e25c6d532e9a2b4a3e387` (2026-05-28), MIT, TypeScript.
- **Aim:** a VS Code extension that helps someone build context for a language model. They pick
  files from a project tree, see each file's token count, compress the text (three profiles that
  strip comments, blank lines and more), optionally summarise it through Anthropic's API, and copy
  the result.
- **Views:** a files panel, a live project-structure tree, a floating tree panel, and a per-file
  "Analyze Dependencies" command.
- **Data format:** none published. Its output is plain text for the clipboard.
- **Limits, for shapeof's aim:** it shares the name but not the aim. It has no components, no
  coupling or complexity metrics, no rules, and no view of the whole system, and its dependency
  analysis is per file.

### eularixs/archview

- **Where:** <https://github.com/eularixs/archview>, commit
  `c7cd04449ecc5118568480fccc14785336895ad1` (2026-06-26; latest tag `v0.8.2`), MIT, Go.
- **Aim:** a live flow graph for Go backends: how each HTTP, gRPC, GraphQL or ConnectRPC endpoint
  flows through controller, service and repository. It is built from the source by static
  analysis (go/packages, an SSA call graph), with no annotations, and served by the running
  application at `/graph`.
- **Views:** a swimlane per module and a column per layer. Lanes can be collapsed and moved,
  hovering highlights a node's neighbours, there is pan and zoom, and clicking a node opens its
  definition in the editor (`vscode://` or `cursor://` links built from `file:line:col`).
- **Data format:** a node and edge graph served as JSON at `/graph/data`, each function node
  carrying its source position. The README does not document it as a stable format.
- **How it classifies:** a layer comes from naming keywords in the package path (for example
  `handler` → controller, `usecase` → service, `store` → repository), or, when names follow no
  convention, from each function's role in the call chain from an endpoint ("auto-layer"). It can
  surface hexagonal ports and command, query and event buses.
- **Limits** (from its README): it runs only live, beside the source and the Go toolchain, with no
  baked artifact; it over-approximates edges where an interface has several implementations; and
  it reads Go only. A layer-violation linter and a config file are on its roadmap.
- **Next to shapeof:** it looks at call flow per endpoint, inside one running Go service; shapeof
  looks at module dependencies, metrics and rules across a whole codebase, offline, from a data
  file. They complement each other more than they compete.

### haydenschmitty/floorplan

- **Where:** <https://github.com/haydenschmitty/floorplan>, commit
  `94f81b463b7617e06d873ac71323ce71644c8399` (2026-11-16, tag `floorplan--v0.11.0`; the repository
  was created on 2026-10-27), MIT, JavaScript: plain Node 18+ with no dependencies, installed as a
  plugin for Claude Code or Codex. Reviewed from its README, `docs/`, `skills/floorplan/SKILL.md`,
  `skills/floorplan/references/` and the names of its tests; a few lines of its scripts were read
  only to confirm two facts (the query commands and the 10% message).
- **Aim:** an interactive, plain-English map of an app for the owner who built it, often with AI,
  and does not read its code. The work is split. An AI agent writes `architecture.json`: the parts
  of the app as path globs, the outside services, the connections the scan cannot see (queues,
  scheduled jobs, webhooks), guided flows and a "Start here" tour. It also writes a name and a
  one-line description for every file and endpoint. Node scripts do the mechanical work: scanning,
  assigning files, building and laying out the map.
- **Facts:** a pattern-based scan, in about a dozen languages, finds imports (resolved to files),
  exported definitions and their doc comments, the endpoints a server defines, and the web
  requests the code makes. It matches requests to endpoints, across separate repositories too.
  Content fingerprints let an update re-read only what changed, and an entry whose signature (its
  exports, endpoints and doc comments) changed is flagged for review.
- **Views:** a zoomable board of cards. Inside a part, the outside cards sit in columns marked
  **Used by**, **Inside** and **Uses**. There is search; deep links in the URL hash (`#v=` for a
  view, `#s=` for a selected item); a "Start here" tour; guided flows, and new ones on request;
  **Screens**, everything behind one page of the app; **Health**; **Recent work**, the cards an
  agent just changed with a note on why; and an **Ask** bar, which answers through `claude -p` or
  `codex exec`, read-only, by way of a small local server. **Export** writes one HTML file that
  leaves out the Ask bar, editor links and anything about the local computer, such as its folder
  path.
- **Health:** checks for common web-app security mistakes (secrets in the code or sent to the
  browser, open Supabase tables and Firebase rules, Stripe webhooks without a signature check,
  endpoints anyone can use), files nothing uses, and files over about 1,000 lines. **What was
  checked** says what each check had to look at, or that it found nothing to look at, because a
  check with nothing to read cannot find a problem. An issue can be marked **Not a problem**, with
  an optional reason. That stays through rebuilds, and the issue comes back when the same check
  finds something new in that file or its severity changes.
- **Data format:** `floorplan/architecture.json` (`"$schema": "floorplan/architecture@1"`,
  documented in `skills/floorplan/references/schema.md`), `descriptions/*.json`, one per part,
  `recent-work.json`, and the built `graph.json`. Six of its scripts (`scan`, `build`,
  `describe`, `refresh`, `recent`, `status`) take `--json`, and each prints one object with `schema`
  (for example `floorplan/build-result@1`) and `ok`. `skills/floorplan/workflow.json` describes the
  whole pipeline as data, with a JSON Schema for each model answer, so a program can run it with
  any model and no agent session.
- **How it classifies:** the agent chooses the parts, each with a `kind` (`ui`, `service`,
  `worker`, `library`, `data`, `external` and others) and path globs. Each file goes to the
  deepest part whose globs match it; at the same depth, the glob with the longer literal prefix
  wins. Files no part claims go to an Unassigned card, and the build's report asks for more parts
  or globs when they are over 10%. The build also names problems ("did you mean …"), lists
  unassigned files by directory, and suggests parts to split.
- **Limits, for shapeof's aim:** the map is not deterministic, since an AI writes its parts and
  labels. It has no coupling or complexity metrics, no design rules of the project's own, and no
  trends. Its extraction is pattern matching, not a parser, so its docs say it misses some
  connections. The layout engine it bundles, elkjs 0.9.3, is under the Eclipse Public License 2.0,
  not MIT.
- **Next to shapeof:** the same promise to the same audience (the structure of an app for someone
  who does not read its code), reached the other way round. floorplan starts from an AI's
  description and adds checks around it; shapeof starts from deterministic facts and metrics and
  lets the owner's config name the parts. It complements shapeof more than it competes.

## Backlog of ideas to borrow (FR-6.2)

Each would be a data-format field (inside `extras` first, so format 1 does not change), a page
panel, or the other kind of change its "As" column names. None is planned yet.

| Idea | Credit | As |
|---|---|---|
| A maintainability index per module | radon | a data-format field |
| Logical lines (statements) beside code lines | radon | a data-format field |
| A search box over modules, classes and functions | emerge | a page panel |
| Suggested groupings from Louvain communities, for a project whose config has no components yet | emerge | a page panel, and a hint for writing `shapeof.toml` |
| Highlighting a node's neighbours on hover in the dependency graph | emerge; eularixs/archview | a page behaviour |
| Collapsing groups, and pan and zoom, for large graphs | eularixs/archview | a page behaviour |
| Suggested tags from naming conventions in paths (`handler`, `service`, `repository`, …) | eularixs/archview | a hint for writing `shapeof.toml` |
| Links from a module or function to its file and line in the editor (`vscode://`) | eularixs/archview | a page behaviour, off by default, since it exposes local paths |
| External dependencies grouped per component | pydeps | a page panel |
| Copying the project's structure as text | ChristianUtria/archview | a page action |
| What each rule checked (the modules each end matched), and a warning for a vacuous rule whose end matches no module | floorplan (What was checked) | a page panel, and a warning from `extract` |
| Accepted findings with a reason (`[[accept]]`), raised again when the finding grows | floorplan (Not a problem) | a config table, and part of the phase 2 check |
| What changed since the last snapshot, highlighted on the maps | floorplan (Recent work) | a page panel (phase 2) |
| A focus view of one component in three columns: Used by, Inside, Uses | floorplan | a page panel |
| `shapeof query` with `overview`, `show`, `path` and `why`, for agents (floorplan's `query.mjs` has `overview`, `find`, `show` and `path`) | floorplan | a new command |
| `packages` on system-map boxes, so an arrow can be checked against the code's imports | floorplan (`packages` on external nodes) | a config field, and a finding |
| `shapeof init`, which drafts a config, and messages that coach: unassigned modules by directory, components to split, "did you mean" | floorplan | a new command, and messages |
| An optional labels file shown in place of docstrings, each label marked "to review" when its module's signature changes | floorplan (descriptions and refresh) | a render input |
| Deep links to a view and a selected item in the URL hash | floorplan | a page behaviour |
| A test that fails on any import outside the standard library or any subprocess other than git, and a `docs/is-it-safe.md` | floorplan (`tests/supply-chain.test.mjs`, `docs/is-it-safe.md`) | a test, and docs |
| Bidirectional-control and disguised-name cases in the escaping tests | floorplan (`tests/hostile-content.test.mjs`) | a test |
| `render --level component`: a view without module, class or function names | floorplan (Export leaves out what is local) | a render option |
