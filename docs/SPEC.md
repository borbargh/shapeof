# shapeof: an architecture view of a codebase, for people who do not read its code — Specification

| | |
|---|---|
| Status | v1.2 (2026-11-30): phase 1 released as shapeof v0.1.0, on PyPI; phase 2 specified (SO-AD-008) |
| Owner | the repository owner (borbargh) |
| Home | this file, `docs/SPEC.md`, is the source of truth. A change that departs from it updates it in the same pull request. |
| Decisions | [`decisions.md`](decisions.md) (SO-AD-nnn) |

## 1. Executive summary

### Problem
More and more code is written by AI agents and checked by tests, not read line by line by a
person. The owner of such a system still has to judge its design: how it is divided, how big
each part is, how tangled the parts are, and whether the rules the design set (for example
"domain code never imports the web layer", enforced by a small check script) still hold. Today
that judgement needs either reading the code or running several separate tools. Each of those
tools shows one slice, none speaks the project's own terms, and none shows how the design changes
from one milestone to the next.

### Proposed solution
shapeof is a small open-source tool in three parts:
1. **An extractor** reads a codebase without running it and writes one data file: components,
   modules, classes, functions, their sizes, complexity and dependencies. There is one extractor
   per language, and Python comes first.
2. **A data format**, a versioned JSON contract. It is the one interface between the extractors
   and the page.
3. **A page** that reads only that data file: a single self-contained HTML file that works
   offline. It shows the system map, the package map, the dependency graph, Robert C. Martin's
   component metrics, a drill-down to classes and functions, rule violations, and trends across
   snapshots.

A small **project config file** per system says what the code cannot: which folders form which
components, which layers they belong to, which dependencies are forbidden, and the system map's
boxes and arrows (what runs on which machine).

### Value
- The owner can opine on the design and give the agents concrete feedback ("the API layer is too
  big", "the scheduler and the workers must not share X") without reading code.
- Each such opinion can become a machine-checked rule in the config, so the next snapshot flags a
  violation.
- One snapshot per milestone shows the design's direction over time.
- It is generic: the same tool serves any system whose language has an extractor. That includes a
  knowledge base that tracks several repositories, which could build a view of each of them
  (phase 4).

### Differentiators
- It speaks the project's own vocabulary through the config: components, layers and rules.
- It joins a hand-written system map (the deployment view) with code-derived structure, on one
  page.
- It computes Martin's per-component metrics directly: fan-in, fan-out, instability,
  abstractness and distance from the main sequence.
- Snapshots and trends are built in.
- Everything is static, with no network: no code runs, and nothing leaves the machine unless the
  user publishes the HTML file.

## 2. Users

- **Primary: the system owner who does not read the generated code.** They know software design
  well and want to judge structure, size, coupling and complexity, and turn their judgement into
  rules and tasks. They use the page after each milestone, or when something feels off.
- **Secondary: the AI agents building the system.** They read the data file or the rule
  violations as feedback, the way they read CI results today.
- **Tertiary: open-source users and contributors.** They point shapeof at their own codebase,
  and may add extractors for other languages.

## 3. Functional requirements

### FR-1 Python extractor
- **FR-1.1** `shapeof extract --config shapeof.toml --out data.json` parses every `.py` file
  under the configured roots with the standard library's `ast`. It never imports or runs project
  code, and never follows a symlink. `docs/format.md` (Modules) says how files are named, which
  are left out, and how they are decoded.
- **FR-1.2** Per module, it records: dotted name, path, lines (total, code, comment, doc and
  blank, each line counted once), the first line of the module docstring, and imports resolved to
  internal modules or marked external. An external import records its top-level import name (for example
  `yaml`), not the distribution name (`PyYAML`): finding the distribution needs the project's
  installed environment, which NFR-1 rules out (SO-AD-007). Every import counts, including those
  inside functions and `if TYPE_CHECKING:` blocks.
- **FR-1.3** Per class, it records: name, line span, base classes, whether it is abstract (a
  `typing.Protocol`, an `abc.ABC`, a class with an `ABCMeta` metaclass, or any class with an
  `abstractmethod`; names are matched as written, never resolved), its methods, and the first
  line of its docstring.
- **FR-1.4** Per function and method, it records: name, line span, lines of code, the number of
  parameters, the cyclomatic complexity (McCabe, counted on the AST: `if`, `for`, `while`,
  `except`, `with`, `assert`, boolean operators, conditional expressions, comprehension `for`s
  and `if`s, `match` cases, as radon and mccabe count them), and the first line of its
  docstring. `docs/format.md` (Classes and functions) gives the exact counting.
- **FR-1.5** A file that does not parse is listed under `errors`, with its path, the line and the
  parser's message. The run goes on and exits 0 unless `--strict` is given.
- **FR-1.6** The output is deterministic: the same commit, config and Python minor version give
  a byte-identical data file. The parser's grammar is that of the running Python, so the data
  file records its minor version as `tool.python` (`docs/format.md`, Parsing), with sorted keys and sorted lists. The date recorded is the commit's date, never the time
  of the run.
- **FR-1.7** Exit codes: 0 when the data file is written; 1 when it is written, `--strict` was
  given and `errors` is not empty; 2 when nothing is written (a usage error, a config that
  cannot be used, a missing or unreadable root, a file two components match, an output that
  cannot be written), with one line on standard error saying why. With entries under `errors`,
  one line on standard error gives their number. Each vacuous rule (FR-7.3) gets one line on
  standard error too, and with `--strict` a vacuous rule also gives exit 1. Coaching messages
  (FR-9.2) go to standard error and never change the exit code.

### FR-2 Project config (`shapeof.toml`)
[`config.md`](config.md) is the full reference: keys, defaults, glob syntax, and what the loader
refuses.
- **FR-2.1** `[project]` holds the name, the language, the source roots, the globs of files to
  exclude, and the complexity threshold (FR-3.4). Paths and globs are relative to the folder
  that holds the config.
- **FR-2.2** `[[component]]` holds a name, path globs and a description. Every module belongs to
  exactly one component. A module matched by none has no component (`null` in the data file), is
  listed under `findings.unassigned`, and is shown as `(unassigned)`. A module matched by two
  components is a config error.
- **FR-2.3** `[[tag]]` holds a name and path globs. Tags can overlap: for example `core`,
  `adapter`, `cli` and `test`. Component and tag names share one namespace, so a name used for
  both is a config error.
- **FR-2.4** `[[rule]]` holds a forbidden dependency between tags or components (`from`, `to`,
  `reason`, and optional `except` globs, matched against the importing module's path). Example:
  from `core` to `adapter`, with the reason "ports and adapters: the core does no I/O".
- **FR-2.5** `[system]` is the system map, written as `[[system.box]]` and `[[system.arrow]]`: boxes (`id`, `label`, `kind` such as machine, service,
  store or external, `description`, and optional `components`) and arrows (`from`, `to`, `label`,
  for example "WebSocket", "HTTP" or "SQL"). The map is hand-written, because code does not say
  what runs where. It lives in `shapeof.toml`.
- **FR-2.6** `[[extra]]` holds an optional command that prints JSON in a documented shape, attached
  to modules: for example a mapping from test files to the acceptance criteria they cover. Extras
  are opt-in and run only from the config, never by discovery. Not in phase 1: until then, a
  config with `[[extra]]` is refused.
- **FR-2.7** `[[accept]]` records a finding the owner has accepted: `kind`, the finding's key,
  and a required one-line `reason`. `kind` is `violation`, `cycle` or `complexity`, and the key
  uses the data file's names:
  - a violation: `module` (the importing module) and `imports` (the imported module). It covers
    every line of that import and every rule it breaks;
  - a cycle: `level` (`module` or `component`) and `members`;
  - complexity: `function` (its id) and `max`, the complexity accepted.

  An accepted finding is raised again when it grows: a cycle at the same level whose members are
  a strict superset of the accepted ones, or the function's complexity above `max`. An accept
  that matches no finding, exactly or grown, is *stale* (FR-7). Two accepts with the same kind
  and key are a config error. `docs/config.md` gains the `[[accept]]` table in the step that
  implements it.

### FR-3 Metrics
- **FR-3.1** Per component, and per module, it computes:
  - **Ca**, fan-in: the number of internal modules outside the unit that import a module in it;
  - **Ce**, fan-out: the number of internal modules outside the unit that a module in it imports;
  - **I** = Ce / (Ca + Ce), and 0 when both are 0;
  - **A** = abstract classes / all classes, and 0 with no classes;
  - **D** = |A + I − 1|, from the unrounded A and I.

  Counting modules, not components, is the nearest match to Martin's class-level counts.
- **FR-3.2** Cycles: strongly connected components of the module graph and of the component
  graph, each listed with its members, and the edges that close each cycle (the back edges of a
  depth-first search started from the members in sorted order).
- **FR-3.3** Rule violations: each import that breaks a `[[rule]]`, with the importing module, the
  line, the imported module and the rule's reason.
- **FR-3.4** Totals per component: modules, classes, functions, lines of code, the mean and
  maximum complexity, and the functions above a complexity threshold (config, default 10).

### FR-4 The page
- **FR-4.1** `shapeof render data.json [--history DIR [--compare OLD NEW]] --out view.html`
  writes one HTML file with the data embedded. It uses no CDN and no network, and opens from
  disk: a Content-Security-Policy in the page forbids every fetch. It refuses a data file that is
  not UTF-8 JSON or that the format checks reject, writing nothing, with exit code 2 and one line on
  standard error (as FR-1.7). Text from the data is escaped wherever it appears, and the embedded
  data writes `<`, U+2028 and U+2029 as JSON escapes, so a docstring or name can never become
  markup. The page's script runs only by its sha256 hash in the policy, never by
  `'unsafe-inline'`. `--history` adds the trends and the change view (FR-4.8).
- **FR-4.2 System map:** the `[system]` boxes and arrows. Clicking a box opens its components.
  A box shows its label and kind (an `external` one is dashed), and its details its description
  and components; it links to its entry in a list below the map, which links each component to
  its place in the package map. Arrows between the same two boxes share one line, with their
  labels joined; an arrow from a box to itself loops on its side. The layout is the dependency
  graph's (FR-4.4).
- **FR-4.3 Package map:** a treemap of components, then modules, sized by lines of code and
  coloured by mean complexity, or by D, or by tag (a toggle). The layout is squarified; a module
  with no code counts as one line, so it can be reached; modules in no component form their own
  `(unassigned)` group, and a component with no modules is named below the map. Mean complexity
  is coloured in quarters of the complexity threshold, D in fifths, and tag sets with the
  categorical palette in a fixed order (more than eight sets: seven, then "other"). Each module
  is focusable, and its name, docstring line and metrics show on hover or focus.
- **FR-4.4 Dependency graph:** at component level, or module level within a component.
  Rule-breaking edges are red, cycle edges are highlighted, and edge width counts the imports.
  An edge's weight is the number of import lines from one unit into the other, and is written on
  it; modules in no component are left out of the component graph, as from component cycles.
  "Cycle edges" are the closing edges of `findings.cycles`. Rule-breaking edges are dashed and
  closing edges dotted (dash-dot for both), so neither depends on colour, and each edge's rules
  and cycle are in its details and in a table. The layout is layered, never simulated: the
  closing edges set aside, longest-path layers, waypoints for edges that skip a layer, and a fixed
  number of barycenter sweeps with ties by name. Each component's module graph is in a
  `<details>` below the component graph.
- **FR-4.5 Main-sequence chart:** each component as a point on I (x) and A (y), with the zone of
  pain (low I, low A) and the zone of uselessness (high I, high A) shaded, and the main sequence
  drawn. The zones are the corners where D ≥ 0.5: pain where I + A ≤ 0.5, uselessness where
  I + A ≥ 1.5. A point's area grows with the component's lines of code, and its name is written
  beside it when there are 12 points or fewer; points at the same place are fanned out around it
  in name order, so each can be reached. Components with no modules are left out and named. The
  table lists the components by D, largest first, then by name.
- **FR-4.6 Drill-down:** a component, then its modules, then its classes and functions, in a
  sortable table: lines, complexity, parameters, Ca, Ce, and the docstring's first line. Each
  component and module is a `<details>`; modules in no component form an `(unassigned)` group. A
  table is written in the data's order, which its `aria-sort` states; the page's script adds a
  button to each heading that sorts by that column, by click or keyboard, ties broken by the
  first column, and keeps `aria-sort` up to date. Without the script the order is the data's.
- **FR-4.7 Findings:** rule violations, cycles, the functions above the complexity threshold, the
  largest modules, and unassigned modules. Each links to its place in the views. Modules, classes
  and functions link into the drill-down, components to their drill-down group, and an import or
  closing edge to its arrow in the dependency graph; following a link opens the `<details>` around
  its target. "The largest" are the ten with the most code lines, ties by name. A **What was
  checked** table lists, per rule, how many modules match its `from` and its `to` and how many
  imports were examined (FR-7.3); a vacuous rule is marked there in words, not by colour alone.
- **FR-4.8 Trends and changes** (with `--history DIR`). The snapshots are the data files in DIR
  (FR-5.2), ordered by `project.date`, ties by file name.
  - **Trends:** per component, lines of code, classes, mean complexity, I, A and D across the
    snapshots, as tables and charts.
  - **Changes** between two snapshots, `--compare OLD NEW` (file names in DIR), by default the two
    newest: components and modules added, removed or grown (more code lines); dependencies between
    components added or removed; cycles and violations new or resolved. They are listed, and the
    ones that exist in `data.json` are highlighted on the package map, the dependency graph and the
    system map, with a legend and a marker or pattern as well as colour (FR-4.9). The change view
    says so when NEW is not `data.json`'s commit; with fewer than two snapshots it says there is
    nothing to compare.
  - A snapshot of another `format` version, or an OLD or NEW that is not in DIR, is refused, writing
    nothing, with exit 2 and one line on standard error saying why (as FR-4.1).
- **FR-4.9** Light and dark themes; keyboard navigation; every chart also available as a table.
- **FR-4.10** Tables and charts are generated as HTML and SVG by the renderer, so the page shows
  its data without JavaScript; the page's script adds only toggles, sorting and navigation.
- **FR-4.11 Focus view:** per component, three columns. **Used by**: the components that import
  it, each with its number of import lines into it. **Inside**: its modules. **Uses**: the
  components and external packages it imports, each with its number of import lines. Import lines
  are counted as the dependency graph's edge weights (FR-4.4); modules in no component appear as
  `(unassigned)`. It is reached from the component's drill-down group and from each component on
  the system map.

### FR-5 Snapshots
- **FR-5.1** The data file records the commit, its date, the extractor's version, the Python
  minor version that parsed the code, and the data format's version.
- **FR-5.2** `shapeof snapshot --config … --history DIR` extracts and stores `DIR/<date>-<short
  commit>.json`. It never overwrites a different commit's snapshot. A project whose commit is
  `null` (outside git) is refused with exit 2, since the file's name needs a commit.

### FR-6 Comparison with other tools (phase 1 evaluation)
- **FR-6.1** For a first real-world codebase, run at least emerge (github.com/glato/emerge),
  pydeps and radon on the same commit, and record each one's views and numbers next to shapeof's.
  If that codebase is private, its comparison stays with it, outside this repository. Also review
  two projects with the same aim, both named archview (github.com/ChristianUtria/archview and
  github.com/eularixs/archview): their views, data formats and limits, in
  `docs/tool-comparison.md`. The review borrows ideas and does not change shapeof's core
  (SO-AD-002 to SO-AD-005).
- **FR-6.2** Each feature worth borrowing becomes a data-format field or a page panel in the
  backlog, credited to the tool it came from.

### FR-7 `shapeof check`
- **FR-7.1** `shapeof check --config shapeof.toml data.json` judges the data file's findings
  against the config's `[[accept]]` (FR-2.7), for CI. The findings come from the data file; from
  the config it reads the accepts, and the rules, to compare: a config whose rules differ from the
  data file's `rules` is refused, because the data file is then out of date.
- **FR-7.2** Exit codes: 0 when no finding is unaccepted; 1 when a rule violation or a cycle
  (module or component level) is unaccepted, or grown; 2 on bad input (the refusals of `render`,
  FR-4.1, and any config error), with one line on standard error. A complex function is reported,
  and gives exit 1 only with `--strict`; `--strict` also gives exit 1 on a vacuous rule and on a
  stale accept.
- **FR-7.3 Vacuity:** a rule is vacuous when its `from` or its `to` matches no module: no module
  is in that component or has that tag. Per rule, shapeof counts the modules that match `from`,
  the modules that match `to`, and the imports examined: the internal imports, between modules in
  the data, from a module that matches `from` and no `except` glob. All of it is worked out from
  the data file's modules and rules, so data format 1 does not change. `extract` warns (FR-1.7),
  `check` reports it, and the page shows it (FR-4.7).
- **FR-7.4 Output:** one line per finding, sorted by kind (violations, cycles, complex functions,
  then the warnings: vacuous rules and stale accepts) and then by key, each saying whether it is
  unaccepted, accepted (with the reason) or grown; then one summary line with the counts. With
  `--json` it prints one object instead: `schema` (`"shapeof/check@1"`), `ok` (true when the
  exit code is 0), `findings` (kind, key, status and the accept's reason, if any) and `warnings`
  (kind and key). Its shape is documented in the step that implements it.

### FR-8 `shapeof query`
- **FR-8.1** `shapeof query data.json overview | show <name> | path <a> <b> | why <importer>
  <imported>` answers questions from the data file alone, for agents and scripts:
  - `overview`: the project, its commit, the totals, each component with its size and metrics,
    and the number of findings of each kind;
  - `show`: a component (its modules, metrics, and Used by and Uses as in FR-4.11) or a module
    (its component, tags, lines, classes, functions, imports and importers). A name that is both
    is written `component:<name>` or `module:<name>`; written bare, it is refused as ambiguous,
    naming both;
  - `path`: the shortest import chain from `a` to `b`, both modules or both components, ties
    broken by comparing the chains name by name;
  - `why`: the import's lines, the rules it breaks with their reasons, and, with
    `--config shapeof.toml`, the accept that covers it (accepts live in the config, not the data
    file).
- **FR-8.2** Text by default; with `--json`, one object with `schema` (`"shapeof/query@1"`), `ok`
  and the answer. Exit codes: 0 when found; 1 when not found (no such name, no path, no such
  import), with "did you mean" and up to three close names (the standard library's `difflib`, ties
  by name); 2 on bad input, as FR-7.2.

### FR-9 `shapeof init` and coaching messages
- **FR-9.1** `shapeof init [--root .]` writes a draft `shapeof.toml` in the root for the owner to
  edit: `[project]`, with the root folder's name and the source root (`src` when the code is
  under it); one `[[component]]` per top-level package, or, when there is only one (as in a
  `src/<package>` layout), one per module and sub-package directly inside it, with a `tests/`
  folder as a component of its own; an `adapter` tag on the folders with a conventional name (a
  fixed list in `docs/config.md`, such as `adapters`, `cli`, `db` and `web`); and one
  `[[system.box]]` holding every component. It reads folder and file names only, never file
  contents, and refuses to overwrite an existing `shapeof.toml` (exit 2).
- **FR-9.2 Coaching messages**, on standard error from `extract` and `check`, never changing the
  exit code: the unassigned modules grouped by directory, largest group first; "did you mean" for
  a misspelt component or tag name in the config (as in FR-8.2); and a hint for a component that
  holds several sub-packages, naming them as possible components.

## 4. Non-functional requirements

- **NFR-1 Static only:** no project code runs, no network is used, no model is called, and nothing
  is installed into the project.
- **NFR-2 Privacy:** the data file holds names, paths, numbers and docstring first lines, never
  source text. `--no-docstrings` drops the docstrings. The README says plainly that publishing the
  HTML file publishes the system's structure, so users check their organisation's policy first.
- **NFR-3 Dependencies:** the Python extractor and the renderer use the standard library only, on
  Python 3.11 or later. The page is plain HTML, CSS and JavaScript, with any chart code bundled in
  the file. Development tools (test runner, schema validator, headless browser) may be
  development-only dependencies; they are never installed with the tool.
- **NFR-4 Speed:** 100,000 lines of Python extract and render in under 30 seconds on a laptop.
- **NFR-5 Determinism:** FR-1.6, also for `render` given the same data and history, and for
  `snapshot`, `check`, `query` and `init` given the same inputs: the same bytes on standard output
  and in every file written.
- **NFR-6 Licence:** MIT (SO-AD-006). No code is copied from tools whose licences are incompatible
  with MIT; ideas are re-implemented.

## 5. Data format (v1)

The format is defined by [`format.md`](format.md) and the JSON Schema
[`src/shapeof/format-v1.schema.json`](../src/shapeof/format-v1.schema.json); both are normative,
and a change to either follows the versioning rules in `format.md`. They settle what this spec
leaves open: the ids of classes and functions (including nested and repeated definitions), the
names of packages and namespace packages, how imports are resolved and counted, how lines are
classified, and what makes the file byte-for-byte deterministic (sort keys, rounding, `null`s,
paths and dates). The top level is:

```json
{
  "format": 1,
  "tool": {"name": "shapeof", "version": "0.1.0", "python": "3.14"},
  "project": {"name": "…", "language": "python", "commit": "…", "date": "…"},
  "components": [], "modules": [], "classes": [], "functions": [], "rules": [],
  "system": {"boxes": [], "arrows": []},
  "findings": {"complexity_threshold": 10, "violations": [], "cycles": [], "complex": [], "unassigned": []},
  "extras": {},
  "errors": []
}
```

## 6. Test scenarios (acceptance)

Every scenario runs on a fixture written for the purpose; no fixture is taken from a real system.

- **SO-1** A fixture project of 6 modules with a known import graph gives the expected Ca, Ce, I,
  A and D for each component, to 3 decimal places.
- **SO-2** A fixture with a 3-module cycle lists exactly that cycle and its closing edge.
- **SO-3** A rule `core → adapter` with one offending import lists one violation, with the right
  line and reason.
- **SO-4** Functions with known McCabe numbers (1, 3 and 7) get exactly those numbers.
- **SO-5** A file with a syntax error is listed in `errors`, and the rest is extracted.
- **SO-6** Two runs on the same commit give byte-identical files.
- **SO-7** The rendered HTML opens with the network disabled and shows every view, and its tables
  hold the same numbers as the data file. `tests/browser` checks it in a headless browser
  (Playwright, a development-only extra): no request beyond the page itself, no
  Content-Security-Policy violation, each view drawn, the keyboard reaching a module, an edge, a
  point and a box with the details panel filled, and the tables equal to the data. It runs in its
  own CI job, and is skipped, with the reason shown, where no browser is installed.
- **SO-8** No source line appears in the data file. A fixture with a unique marker string in a
  function body proves it.

Phase 2 (SO-9 is the view of a first real-world codebase, kept with that codebase):

- **SO-10 Vacuity (FR-7.3, FR-4.7):** a fixture whose config has a rule to a tag no module has.
  `extract` writes the data file, prints one line naming the rule, and exits 0, or 1 with
  `--strict`. The page's What was checked table shows 0 modules for that end, and for every rule
  the module and import counts worked out by hand.
- **SO-11 Check (FR-7, FR-2.7):** on the golden fixture (one violation, a module cycle, a
  component cycle, one complex function), `check` exits 1 and lists each finding once, in order.
  With an accept for each, it exits 0. A module added to the cycle makes it grown (exit 1); a
  complexity accept whose `max` is below the function's complexity is grown, giving exit 1 only
  with `--strict`; an accept that matches nothing is a stale warning, exit 1 only with
  `--strict`; two equal accepts, and a config whose rules differ from the data file's, give
  exit 2. Two runs print the same bytes, text and `--json`.
- **SO-12 Query (FR-8):** on a fixture with two import chains of the same length, `path` gives
  the one that comes first name by name; `why` names the rule and reason, and with `--config` the
  accept; a misspelt name exits 1 with "did you mean" and the right name; a name that is both a
  component and a module is refused as ambiguous.
- **SO-13 Snapshot (FR-5.2):** in a fixture git repository with two commits, `snapshot` at each
  writes `<date>-<short commit>.json` named from the data file's date and commit; running it
  again at the same commit adds no file; a different commit never overwrites a file; outside git
  it exits 2.
- **SO-14 Trends and changes (FR-4.8):** with three snapshots of a fixture, the trends tables
  equal the snapshots' numbers; the change view between the last two lists exactly the module
  added, the dependency removed, the cycle that appeared and the violation resolved, and
  `--compare` with the first two lists theirs. The headless-browser test (SO-7) finds each
  highlight's marker and the legend. A snapshot of another format version exits 2.
- **SO-15 Focus view (FR-4.11):** for each component of a fixture, the three columns and their
  counts equal those worked out from the data file, and the keyboard reaches the view from the
  drill-down and from the system map.
- **SO-16 Init and coaching (FR-9):** on a fixture tree with a `src/<package>` layout, a `tests/`
  folder and a folder with a conventional adapter name, `init` writes a config that loads, with
  one component per sub-package, the tests apart and the `adapter` tag on that folder; on the
  golden fixture's tree it gives `core`, `io` and `cli`; a second run exits 2 and changes nothing;
  two runs in fresh copies write the same bytes. A fixture with
  unassigned modules in two folders gets them grouped, largest first, and a misspelt rule end gets
  "did you mean" with the right name.

## 7. Phases

1. **Python MVP.** Extractor, metrics, the standalone page with the system map, package map,
   dependency graph, main-sequence chart, drill-down and findings. A config for a first
   real-world codebase. The tool comparison (FR-6). The first published view of a first
   real-world codebase. Not in phase 1: `[[extra]]` (FR-2.6), snapshots (FR-5.2) and trends
   (FR-4.8); the data file does record FR-5.1's fields.
2. **Rules, history and agents** (SO-AD-008).
   - `shapeof check` with `[[accept]]`, and vacuous rules with What was checked (FR-7, FR-2.7,
     FR-4.7).
   - Snapshots (FR-5.2), trends and the change view between two snapshots (FR-4.8).
   - `shapeof query` (FR-8).
   - Brought forward from the backlog: the focus view (FR-4.11), and `shapeof init` with coaching
     messages (FR-9).
   - One snapshot per milestone of the first real-world codebase (by checking out each milestone's
     close commit), done with that codebase, outside this repository.

   Deferred, each needing its own decision first: `packages` on system-map boxes, a labels file
   shown in place of docstrings, and `render --level component`. `[[extra]]` (FR-2.6) stays out.
3. **Java extractor**, writing the same data format, so a Java system can be viewed.
4. **Knowledge-base integration:** a skill or script for a knowledge base that tracks several
   repositories, which runs shapeof for each repo in its config and links the views from the
   knowledge base.
5. **Open-source readiness:** the README, contributor guide, CI, releases on PyPI (published from
   tags since v0.1.0), and an example gallery.

## 8. Dependencies and constraints

- The repo `borbargh/shapeof` is public (SO-AD-001).
- No project-specific code in the tool (SO-AD-002). A project's config and extras live in that
  project's own repository.
- Nothing from any organisation's private systems goes into the repo, its fixtures or its
  examples.

## 9. Risks

- **The numbers become the goal.** Metrics invite gaming. The page shows numbers next to the
  structure, and the owner judges; the tool's thresholds are advisory, except for the rules.
- **Python imports are dynamic.** Some dependencies (for example `importlib`, plugin loading)
  are invisible to `ast`. They are documented as a limit, and the config can declare extra edges.
- **The scope grows into a code-quality platform.** The phase list is the boundary; anything else
  needs a new decision.

## 10. Open questions

1. ~~Licence~~: answered, MIT (SO-AD-006).
2. ~~The name~~: answered, `shapeof` (SO-AD-006). It was free on PyPI and had no notable GitHub
   repo on 2026-11-28; trademarks and domains are not checked. Reserve the PyPI name early.
3. ~~Should the system map live in `shapeof.toml` or in its own file?~~ Answered: in
   `shapeof.toml` (FR-2.5).
4. ~~Which views from emerge and the two archview projects are worth borrowing first?~~
   Answered: the phase 2 list (SO-AD-008), drawn from the backlog in `docs/tool-comparison.md`.
5. ~~Should the page diff two snapshots side by side in phase 1?~~ Answered: phase 2.

## Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-11-28 | First draft, from the owner's request. |
| 0.2 | 2026-11-28 | Named shapeof (the name archview was taken); MIT licence; the two archview projects added to the comparison (FR-6.1). |
| 0.3 | 2026-11-29 | Moved into this repository and made generic. Phase 1 interpretations recorded: external imports by top-level name (FR-1.2, SO-AD-007), Ca and Ce count modules (FR-3.1), overlapping components are an error (FR-2.2), cycle closing edges defined (FR-3.2), renderer-generated tables and charts (FR-4.10), dev-only test dependencies allowed (NFR-3), extras and snapshots out of phase 1, open questions 3 and 5 answered. |
| 0.4 | 2026-11-29 | §5 replaced by `docs/format.md` and the JSON Schema (format 1). Lines gain a separate `comment` count (FR-1.2); errors carry a line (FR-1.5); an unassigned module's component is `null` (FR-2.2); the data file gains `rules` and `findings.complexity_threshold`. |
| 0.5 | 2026-11-29 | FR-2 refers to `docs/config.md`. The complexity threshold lives in `[project]` (FR-2.1); component and tag names share one namespace (FR-2.3); `except` globs match the importing module (FR-2.4); the system map is `[[system.box]]` and `[[system.arrow]]` (FR-2.5); `[[extra]]` is refused until supported (FR-2.6). |
| 0.6 | 2026-11-29 | FR-1.1: symlinks are never followed. `docs/format.md` adds the rules for left-out files (hidden, excluded, symlinks, names that are not identifiers), roots giving one name, NFKC names, decoding (PEP 263, BOM; whatever Python refuses is an error), and wholly excluded folders, which are not entered (NFR-4). |
| 0.7 | 2026-11-29 | FR-1.6: determinism holds for the same Python minor version, since parsing uses the running Python's grammar. `docs/format.md` adds Parsing, line ends, what is a docstring, and that `__import__` and `importlib` calls are not imports. |
| 0.8 | 2026-11-29 | Format 1 changed in place, as it is unreleased (frozen at the first release that writes data files): `tool.python` records the parsing Python's minor version (FR-1.6, FR-5.1). `from __future__` imports are not dependencies. |
| 0.9 | 2026-11-29 | FR-1.3: an `ABCMeta` metaclass also makes a class abstract, and names are matched as written. FR-1.4: conditional expressions and comprehension `for` clauses also count, as in radon and mccabe, so the numbers compare (FR-6); `docs/format.md` gives the exact counting (one per `with` statement, each extra boolean operand, lambdas count for their function, nested definitions for themselves). |
| 0.10 | 2026-11-29 | FR-3.1: D is computed before rounding; `docs/format.md` adds that Ca and Ce count distinct modules, that unassigned modules count as outside every component, that only imports between modules in the data count, and that rounding is Python's `round` (half to even). |
| 0.11 | 2026-11-29 | FR-3.2 and FR-3.3: `docs/format.md` gives the cycle and violation rules (closing edges from a sorted search, component cycles without unassigned modules, `except` matched on the importing module, imports of modules without an entry never violate). FR-2.4: two rules with the same `from` and `to` are a config error, whatever their reasons. FR-3.1: rounding is of the double's exact value, with the Java equivalent. |
| 0.12 | 2026-11-29 | FR-1.7 added: the exit codes and messages of `shapeof extract`. FR-5.1: the commit is `HEAD` of the git repository holding the project root, read from disk as it is (`docs/format.md`, Commit). The status line gives the current version. |
| 0.13 | 2026-11-29 | FR-4.1: the page's Content-Security-Policy, the refusal of a data file the format checks reject (exit 2), escaping of text from the data, and `--history` deferred to the trends view. |
| 0.14 | 2026-11-29 | FR-4.3: the package map's layout, colour steps and details on hover or focus. FR-4.1: the script runs by its hash. `docs/format.md`: no repeated keys, and `dataformat.check` also checks the schema's structure, so the page refuses a file missing a key instead of failing on it. |
| 0.15 | 2026-11-29 | FR-4.4: edge weights, what cycle edges are, the dash patterns, the layered layout, and module graphs in `<details>`. |
| 0.16 | 2026-11-29 | FR-4.5: the zones, point sizes and labels, fanned-out points, left-out components and the table's order. `docs/format.md`: `dataformat.check` also checks that a module's component, classes and functions exist. |
| 0.17 | 2026-11-29 | FR-4.2: the system map's boxes, arrows, links and layout. SO-7: how the headless-browser test checks it. `docs/format.md`: `dataformat.check` also checks a box's components and an arrow's boxes. |
| 0.18 | 2026-11-29 | FR-4.6: the drill-down's structure and sortable tables. FR-4.7: what each finding links to, and the ten largest modules. |
| 0.19 | 2026-11-29 | FR-6: `docs/tool-comparison.md` compares radon, pydeps and emerge with shapeof on the invented golden fixture, reviews the two archview projects, and lists borrowable ideas (FR-6.2) that are not requirements. The comparison on a first real-world codebase stays with that codebase. |
| 1.0 | 2026-11-29 | Phase 1 released as shapeof v0.1.0, a git tag and GitHub release (not on PyPI). Data format 1 is frozen from that release (`docs/format.md`, Versioning); `CHANGELOG.md` lists what it delivers. Phase 1's real-world part (the first real-world codebase's config, its comparison under FR-6.1 and its published view) is done with that codebase, outside this repository. |
| 1.1 | 2026-11-29 | Releases are published to PyPI by trusted publishing (`.github/workflows/publish.yml`), from a published GitHub release or by hand for a given tag; this brings phase 5's PyPI releases forward. v0.1.0 is published from its tag. |
| 1.2 | 2026-11-30 | Phase 2 specified (SO-AD-008): FR-7 `shapeof check` with vacuous rules; FR-2.7 `[[accept]]`; FR-4.1 and FR-4.8 the change view between two snapshots, highlighted on the maps; FR-4.7 What was checked; FR-4.11 the focus view; FR-5.2 refuses a project outside git; FR-8 `shapeof query`; FR-9 `shapeof init` and coaching messages; FR-1.7 warnings for vacuous rules; NFR-1 no model is called; NFR-5 covers the new commands; SO-10 to SO-16; §7 phase 2 rewritten, with its deferrals; open question 4 answered. Data format 1 does not change. |
