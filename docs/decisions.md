# shapeof — architecture decisions

Each decision has an id (SO-AD-nnn) that the spec ([`SPEC.md`](SPEC.md)) cites. A new decision is
appended; an old one is superseded by a new one, never edited away.

## SO-AD-001: Its own public repository, open source

**Date**: 2026-11-28
**Status**: Accepted (owner)

### Decision
shapeof lives in its own public repository, `borbargh/shapeof`, under the MIT licence
(SO-AD-006). It is not part of any system it views.

### Rationale
It is a product of its own, useful to anyone with a codebase to judge. A public repo can be used
from any machine, by personal and work systems alike, and invites contributors.

### Consequences
- Nothing private, from any organisation, goes into it: no hosts, names, data or structure
  dumps. Examples use fixtures written for the purpose.

## SO-AD-002: A generic tool with a per-project config

**Date**: 2026-11-28
**Status**: Accepted (owner)

### Decision
Everything project-specific is in a project's `shapeof.toml` and optional extras, kept in that
project's own repository. The tool has no project-specific code.

### Rationale
The same page must serve any system, in other languages (phase 3), and knowledge bases that track
several repositories (phase 4).

## SO-AD-003: The data format is the contract; one extractor per language

**Date**: 2026-11-28
**Status**: Accepted (owner)

### Decision
Extractors write a versioned JSON format, and the page reads only that format. A new language is a
new extractor, and needs no change to the page.

### Rationale
It decouples analysis from presentation, lets each language use the best parser for it, and makes
the snapshots themselves useful data, which agents can also read.

## SO-AD-004: Static analysis only, and a standalone offline HTML page first

**Date**: 2026-11-28
**Status**: Accepted (owner)

### Decision
No project code is imported or run. The primary output is one self-contained HTML file that works
offline. Publishing it anywhere is a separate step the user chooses.

### Rationale
It is safe to run on any codebase, and keeps a system's structure on the machine unless the user
decides otherwise, which some organisations require.

## SO-AD-005: The system map is hand-written; the rest is derived from code

**Date**: 2026-11-28
**Status**: Accepted

### Decision
The deployment view (what runs on which machine, over what protocol) comes from the config's
`[system]` section. Components, modules, classes, metrics and findings come from the code.

### Rationale
Code shows structure, not deployment. Keeping the two apart makes the hand-written part small and
explicit, and the derived part always current.

## SO-AD-006: The name is shapeof, and the licence is MIT

**Date**: 2026-11-28
**Status**: Accepted (owner)

### Decision
The tool is named `shapeof`, so the command reads as English (`shapeof .`). The repo is
`borbargh/shapeof`, and the licence is MIT.

### Rationale
The working name, archview, was already taken by at least two projects with a similar aim. Those
two are reviewed for ideas (SPEC FR-6.1). `shapeof` was free on PyPI and had no notable GitHub
repo on 2026-11-28. MIT is the most common open-source licence and the simplest for companies to
accept.

## SO-AD-007: External imports are recorded by top-level import name

**Date**: 2026-11-29
**Status**: Accepted (owner), in the phase 1 planning discussion, 2026-11-29

### Decision
An external import is recorded by its top-level import name (`yaml`), not by the distribution
that provides it (`PyYAML`).

### Rationale
Mapping an import name to a distribution needs the project's installed environment
(`importlib.metadata`), and the environment of the tool is not the project's. Reading it would
break static-only analysis (SO-AD-004), or give wrong answers.

### Consequences
- The page shows import names. A later version may accept a mapping in the config.
