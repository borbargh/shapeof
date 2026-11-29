# The project config, `shapeof.toml`

The config says what the code cannot: which files form which components, which tags they carry,
which dependencies are forbidden, and what runs where (SPEC FR-2). It is TOML, read with the
standard library's `tomllib`. This document is normative, together with SPEC FR-2;
`shapeof.config` implements it.

A full example is [`examples/lending/shapeof.toml`](../examples/lending/shapeof.toml), the config
of the invented app that [`examples/data/lending.json`](../examples/data/lending.json) describes.

## Paths and globs

Every path and glob is relative to the **project root**, the folder that holds `shapeof.toml`,
and is written in POSIX form: `/` between segments, no leading `/`, no `\`, no drive letter, and
no empty, `.` or `..` segment. A glob is at most 512 characters and a root at most 1024, the
caps of the data format. A glob matches a whole path:

| Pattern | Matches |
|---|---|
| `*` | any characters within one segment |
| `?` | one character within one segment |
| `**` as a whole segment | any number of segments, including none |
| anything else | itself (`[`, `]`, `{` and `}` have no special meaning) |

So `src/**` matches every file under `src`, `**/test_*.py` matches `test_a.py` and
`x/y/test_a.py`, and `src/*.py` matches `src/a.py` but not `src/x/a.py`.

## `[project]`

| Key | Required | Default | Meaning |
|---|---|---|---|
| `name` | yes | | The project's name, one line of text |
| `language` | no | `"python"` | The only language so far |
| `roots` | no | `["."]` | The source roots: module names are dotted paths from these folders. No root twice, and none inside another (`"."` holds every other folder), so each file has one name |
| `exclude` | no | `[]` | Globs of files to skip. A glob `<folder>/**` (or `**`) excludes a whole folder, which is then not entered at all: use it for vendored or generated trees, such as `**/node_modules/**` |
| `complexity_threshold` | no | `10` | A function above this complexity is a finding (FR-3.4); a whole number, 1 or more |

## `[[component]]`

| Key | Required | Meaning |
|---|---|---|
| `name` | yes | A name |
| `paths` | yes | Globs of the files in the component; at least one |
| `description` | no | One line of text |

Each file belongs to at most one component. A file matched by no component has none (it is
*unassigned*, FR-2.2), and a file matched by two is an error, reported with both names.

## `[[tag]]`

| Key | Required | Meaning |
|---|---|---|
| `name` | yes | A name |
| `paths` | yes | Globs of the files with the tag; at least one |

Tags can overlap: a file has every tag whose globs match it.

## `[[rule]]`

| Key | Required | Meaning |
|---|---|---|
| `from` | yes | A component or tag name |
| `to` | yes | A component or tag name |
| `reason` | yes | One line of text, shown with each violation |
| `except` | no | Globs of importing files the rule does not apply to |

A rule forbids every import from a module in `from` (in the component, or with the tag) to a
module in `to`, unless the importing module's path matches an `except` glob. When `from` and `to`
are the same name, the rule forbids imports between modules of that name: with a tag `plugin`,
"plugins do not import each other"; with a component, any import inside it.

## `[[system.box]]` and `[[system.arrow]]`

The system map (FR-2.5), drawn by hand because code does not say what runs where.

| `[[system.box]]` key | Required | Meaning |
|---|---|---|
| `id` | yes | A name, unique among boxes |
| `label` | yes | One line of text |
| `kind` | yes | A name, such as `machine`, `service`, `store` or `external` |
| `description` | no | One line of text |
| `components` | no | The names of the components that run in the box |

| `[[system.arrow]]` key | Required | Meaning |
|---|---|---|
| `from` | yes | A box id |
| `to` | yes | A box id |
| `label` | yes | One line of text, such as `HTTP` or `SQL` |

## Names and text

- A **name** (component, tag, box id, kind) is 1 to 128 ASCII letters, digits, `_`, `.` or `-`.
- Component and tag names share one namespace, so a rule's `from` and `to` each mean exactly one
  thing: a component and a tag with the same name is an error.
- **Text** (`name` in `[project]`, descriptions, labels, reasons) is one line of 1 to 500
  characters.

## What the loader refuses

The loader stops at the first problem and names where it is (for example
`component[1].paths[0]`):
- a file that cannot be read or is not valid TOML;
- a missing required key, an unknown key in any table (so a typo is caught), or a value of the
  wrong type;
- a path or glob that is not relative POSIX, a name or text that breaks the rules above;
- a duplicate name, a rule end that is not a component or tag, a box component that is not a
  component, an arrow end that is not a box;
- anything listed twice that the data file must hold once: two rules with the same `from` and
  `to` (whatever their reasons: a violation names its rule by its ends), two arrows with the
  same `from`, `to` and `label`, a box component, or an `except` glob, listed twice in one list;
  a root listed twice or inside another root;
- `[[extra]]`, which this version of shapeof does not support yet (FR-2.6).

It does not check that the roots exist or can be read, and it cannot tell in general whether two components'
globs overlap. Extraction checks both: a root that is missing, is a file, is a symlink or cannot be read, and a
file that two components match, are config errors then, the last naming the file and both
components.
