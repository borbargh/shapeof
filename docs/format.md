# The shapeof data format, version 1

The data file is the one interface between an extractor and the page (SO-AD-003). Two things
define it, and both are normative:

- the JSON Schema, [`src/shapeof/format-v1.schema.json`](../src/shapeof/format-v1.schema.json),
  for every field, its type, and each list's sort key (in the list's `description`);
- this document, for what a field means and the rules a schema cannot express.

`shapeof.dataformat.check` checks those rules, the schema's structure (every key, its type,
enum and item count), and that every name the page follows is in the file (a module's component,
classes and functions, a box's components, an arrow's boxes), so a reader such as the page can
rely on what it reads; the schema's string patterns and length
and number limits need a JSON Schema validator.

Two worked examples are in [`examples/data/`](../examples/data): `lending.json`, an invented
library-loans app with every case below, and `minimal.json`, an empty project outside git.

## Versioning

`format` is an integer, `1` for this version. A reader refuses a data file whose `format` it does
not know; `dataformat.check` raises `FormatError` for it.

**Format 1 is frozen at the first release that writes data files.** Until then (PyPI holds only a
placeholder), format 1 may still change in place, without a new number; each such change is
listed in the SPEC's revision history. From that release on, the table below applies.

Every object except `extras` is closed (`additionalProperties: false`) and every key is required,
so almost any change is a new version:

| Change | Version |
|---|---|
| A new value in an open string, such as a new box `kind` | same |
| New keys inside `extras` | same |
| Clearer wording in a `description` or in this document, with the same meaning | same |
| A key added, removed or renamed; a type, nullability, sort key, rounding or meaning changed | `format` + 1, and a new schema file `format-v<n>.schema.json` |

## Determinism (SPEC FR-1.6, NFR-5)

- **Writing.** `dataformat.dumps`: keys sorted, two-space indent, UTF-8 without `\u` escapes,
  one final newline.
- **Lists.** Every list is sorted ascending by the key its schema `description` names, with no
  duplicates. The two exceptions keep source order: a class's `bases`, and a `[first, last]`
  line span. Strings compare by Unicode code point, which is what Python's `<` does; an
  extractor in another language must do the same (Java's `String.compareTo`, for example,
  compares UTF-16 code units, which orders differently above U+FFFF). A key with several parts
  compares part by part, and in `errors` a `null` line sorts before any number.
- **Floats.** `i`, `a`, `d` and `complexity_mean` are rounded to 3 decimal places with Python's
  `round`, and written as floats (`0.0`, never `0`), so Python 3.11 to 3.14 write the same bytes.
  NaN and infinity are not JSON; the writer refuses them.
- **No absent keys.** A value that does not apply is `null` or `[]`. The fields that can be
  `null`: `project.commit` and `project.date` (no git repository, or one with no commit, or
  no `git` to ask), `modules[].component` (no
  component matches), `doc` (no docstring, or `--no-docstrings`), a component's or box's
  `description` (none in the config), and `errors[].line` (the error has no line).
- **Paths.** POSIX (`/`), relative to the project root (the folder holding `shapeof.toml`); never
  absolute, never with `\`, and with no empty, `.` or `..` segment and no trailing `/`, so each
  file has exactly one spelling. Being relative also keeps a user's own folders out of the file.
- **Commit.** `project.commit` is the full hash of `HEAD` in the git repository that holds the
  project root (the project may be a folder inside it), as `git` reports it. The files are read
  as they are on disk, so uncommitted changes are extracted but not marked.
- **Date.** The commit's committer date in UTC, `YYYY-MM-DDTHH:MM:SSZ`. Never the time of the run.
- **One value per key.** No object repeats a key. The writer cannot: it writes Python
  dictionaries, which hold each key once. A reader refuses a file that does, since JSON parsers
  disagree on which of the two values counts (the page exits with code 2).
- **Python.** `tool.python` is the minor version of the Python that parsed the code (`3.14`),
  because its grammar decides what parses (see Parsing). The same commit, config and
  `tool.python` give the same bytes.

## Modules

- A module's name is its dotted path from the source root it is under: `src/lending/domain.py`
  under root `src` is `lending.domain`.
- A package's `__init__.py` is the package itself: `src/lending/__init__.py` is `lending`.
- A folder without `__init__.py` (a namespace package, PEP 420) still gives its name to the
  modules inside it (`src/lending/store/memory.py` is `lending.store.memory`), but is not a module
  itself, so `lending.store` has no entry.
- An `__init__.py` directly in a source root has no name, and is listed in `errors`. When two
  files give one name (`a.py` and `a/__init__.py`), the package wins, as in Python, and the other
  file is listed in `errors`. When two roots give one name, the root listed first in the config
  wins, as on `sys.path`, and the other file is listed in `errors`.
- Each part of a name is normalized to NFKC, as Python does for identifiers (PEP 3131); the
  `path` keeps the file's name as it is on disk.

**What is left out.** Only `.py` files are modules (not `.pyi`, `.pyc` or anything else). These
are skipped without an error: files the config's `exclude` matches, and any file or folder whose
name starts with `.` (such as `.git` or `.venv`). A folder the config wholly excludes (see
`docs/config.md`) is not even entered, so nothing under it is read or reported, whatever it is.
These are listed in `errors` and skipped:
- a **symlink**, to a file or a folder, inside the root or out of it: none is ever followed, so
  nothing outside the project is read and no file gets two names. A root that is itself a
  symlink is a config error;
- a folder whose name is not a Python identifier (`my-tools`), once, and nothing under it is
  entered; a file whose name is not one (`run-me.py`). An excluded one is not listed;
- a folder or file that cannot be read, or a file that cannot be decoded.

**Reading.** A file is decoded as Python decodes it: by its PEP 263 coding line
(`# -*- coding: latin-1 -*-`), else as UTF-8, dropping a byte-order mark. Whatever Python
refuses is an error for that file, and the rest is extracted: an unknown encoding, a coding line
that disagrees with a byte-order mark, or bytes that do not decode.

## Classes and functions

**Ids.** A class or function id is `<module>:<qualified name>`. The qualified name follows
Python's `__qualname__`: `Class.method`, `Outer.Inner`, and `outer.<locals>.inner` for a function
or class defined inside a function. The colon keeps ids unambiguous: `a.b:c` is never confused
with a module `a.b.c`.

**Repeated names.** When a qualified name is defined more than once in a module, the first
definition in source order keeps the plain id and the n-th gets `#n`. This covers a property's
getter and setter (`Loan.due`, `Loan.due#2`), `@overload` stubs and their implementation
(`parse`, `parse#2`, `parse#3`), and a name defined twice, for example in both branches of an
`if` (`main`, `main#2`). Things nested in a repeated definition carry its suffix:
`main#2.<locals>.helper`.

| Case | Example id in `lending.json` |
|---|---|
| Nested function | `lending.services:renew.<locals>.check` |
| Name defined twice | `lending.web.app:main`, `lending.web.app:main#2` |
| Property getter, setter | `lending.domain:Loan.due`, `lending.domain:Loan.due#2` |
| `@overload` | `lending.domain:parse`, `parse#2`, `parse#3` |
| Nested class, its method | `lending.domain:Loan.Status`, `lending.domain:Loan.Status.label` |
| Unicode names | `lending.web.thème:couleur` |

Lambdas are not recorded. `async def` is recorded like `def`.

**Fields.**
- `lines` is `[first, last]`: from the `def` or `class` line (decorators excluded) to the last
  line of the body.
- `loc` counts the code lines (see Lines) within that span, nested definitions included.
- `params` counts every parameter in the signature: positional-only, ordinary, `*args`,
  keyword-only and `**kwargs`, with `self` and `cls` included.
- `complexity` is McCabe's number for the function's own body: 1, plus one for each
  - `if` or `elif`, `for` or `async for`, `while`, `with` or `async with` (one per statement,
    however many items), `assert`;
  - conditional expression (`x if c else y`), each one when they nest;
  - `except` or `except*` handler (`finally` and `else` add nothing);
  - `case` of a `match`, the wildcard `case _` included;
  - `for` clause and `if` clause of a comprehension or generator expression
    (`[c for r in rows for c in r if c]` adds 3);
  - extra operand of a boolean operator: `a and b and c` adds 2, `a and b or c` adds 2.

  This is how radon and mccabe count, so the numbers compare (SPEC FR-6). Only the body
  counts, not decorators, defaults or annotations. A lambda's decisions count for the function it is in, since lambdas are not
  recorded; a nested function or class counts for itself and not for the function around it.
- A class is `abstract` when a base's last name part is `Protocol` or `ABC` (`Protocol`,
  `typing.Protocol[T]`, `abc.ABC`), when its metaclass's last part is `ABCMeta`, or when one of
  its methods has a decorator whose last part is `abstractmethod` (or the older
  `abstractproperty`, `abstractclassmethod`, `abstractstaticmethod`). Names are matched as
  written and never resolved, so a class named `Protocol` of the project's own would count, and
  a subclass of an abstract class is not abstract unless it says so itself.
- A class's `methods` are the functions defined in its body, also those under an `if` or `try`
  there, but not those in a nested class; `bases` are the dotted names of its base expressions in
  source order (`Generic[T]` gives `Generic`; a call, a starred list or an attribute of a call
  gives `<expr>`), never the expression's text; keyword arguments such as `metaclass=` are not
  bases.
- A module's `classes` and `functions` list everything defined in it, at any depth.

## Imports

- `import a.b.c` imports `a.b.c`, and so does `import a.b.c as d`. `from m import x` imports
  `m.x` when `m.x` is a module, and `m` otherwise (`x` is then a name inside `m`);
  `from m import *` imports `m`.
- Only `import` and `from … import` statements are imports. Calls such as `__import__("m")` or
  `importlib.import_module("m")` are not, since their argument is known only when the code runs
  (SPEC §9, dynamic imports).
- A relative import (`from . import x`, `from ..m import y`) is resolved against the importing
  module's package (for an `__init__.py`, the package itself) and written in absolute form. One
  that climbs above the top-level package (including any relative import in a top-level module,
  which has no package) is listed in `errors` with its line, not in `imports`; the rest of the
  module is still extracted.
- An import is internal when its module, or the longest dotted prefix of it that is, is a module
  in the data, and it is recorded as that module. Otherwise it is external, and recorded by its
  top-level name (`http.server` is `http`; SO-AD-007).
- Every import counts: at the top of the file, inside functions, and under
  `if TYPE_CHECKING:`. A module importing itself is dropped, and so is `from __future__ import …`,
  a directive to the compiler rather than a dependency.
- There is one entry per imported module per line: `from typing import Protocol, overload` is one
  entry, `typing`.

## Lines

Each physical line counts once, as the first that applies:
1. **code**: it holds part of a statement other than a docstring;
2. **doc**: it is part of a module, class or function docstring;
3. **comment**: it holds a comment;
4. **blank**: anything else.

So `x = 1  # note` is code, and `total = code + comment + doc + blank`. A module's code lines are
the lines of code that the metrics add up.

- **Line ends** are `\n`, `\r\n` and a lone `\r`, as Python reads them. A form feed, and the
  characters `str.splitlines` also splits on (such as U+2028), are not line ends. A last line
  without a final newline still counts; an empty file has no lines.
- **Docstrings.** A docstring is a plain string literal that is the first statement of a module,
  class or function, including an implicitly joined or parenthesized one; all of its lines,
  from its first character to its last (parentheses included), are doc unless they hold code. A
  bytes literal or an f-string first is not a docstring, so it is code.
- A line inside a multi-line string that is not a docstring is code, and a backslash
  continuation makes both lines code.

## Parsing

A module is parsed with `ast` from the standard library of the Python that runs shapeof, so
**the result depends on that Python's minor version**: a file using syntax newer than it (for
example `type X = int`, PEP 695, parsed from Python 3.12) is an error under an older one. Run
shapeof with a Python at least as new as the project's. The data file records that version as
`tool.python`, and two runs give the same bytes when the commit, the config and `tool.python` are
the same (SPEC FR-1.6).

A file that does not parse is listed in `errors`, with the parser's line (or `null` when it has
none, for example for a null byte) and its message, and is left out of `modules`; the rest is
extracted (SO-5). The message is the parser's own, made one line: it may quote one name or
character from the file (`invalid character '€' (U+20AC)`), never a line of it. Warnings the
parser raises, such as `SyntaxWarning` for an invalid escape, are not shown.

## Components and metrics

- A module's `component` is the one component whose globs match its path, or `null` when none
  does; such modules are also listed in `findings.unassigned`, and the page shows them as
  `(unassigned)`.
- `ca`, `ce`, `i`, `a` and `d` are defined in SPEC FR-3.1, and count modules: a unit's (a
  module's, or a component's) `ca` is the number of distinct modules outside it that import a
  module in it, and its `ce` the number of distinct modules outside it that a module in it
  imports. Importing the same module twice counts once; an import inside the unit never counts.
- Only internal imports between modules in the data count. An external import never does, nor
  an import of an internal module that has no entry (for example one that did not parse).
- A module in no component is still a module outside every component, so it counts towards
  the `ca` of the components it imports and the `ce` of the components that import it.
- `a` is the share of abstract classes among the unit's classes, all depths included: a
  module's own, or all of a component's modules'. `i` is `0.0` when `ca` and `ce` are both 0, and
  `a` is `0.0` with no classes. `d` = |`a` + `i` − 1| is computed from the unrounded `a` and `i`,
  and then all three are rounded with Python's `round` to 3 places. `round` rounds the exact
  binary value of the double, and a true tie to the even digit: `0.0625` and `0.9375` are exact,
  so they give `0.062` and `0.938`, but `1.0875` is stored as `1.08749999…`, so it gives `1.087`,
  where rounding the decimal text `1.0875` would give `1.088`. Another extractor must round the
  double the same way: in Java, `new BigDecimal(x).setScale(3, RoundingMode.HALF_EVEN).doubleValue()`,
  with the `BigDecimal(double)` constructor, not `BigDecimal.valueOf`, which rounds the text.
- A component's `loc` adds up its modules' code lines; `modules`, `classes` and `functions` count
  them (classes and functions at any depth); `complexity_mean` (rounded the same way) and
  `complexity_max` are over its functions, and are `0.0` and `0` when it has none.
- `findings.complex` lists the functions whose complexity is above (strictly greater than)
  `findings.complexity_threshold`.

## Cycles and violations (SPEC FR-3.2, FR-3.3)

Both are worked out from the modules' imports, with the same edges as the metrics: internal
imports between modules in the data.

- A **cycle** is a strongly connected set of 2 or more nodes. A module-level cycle lists module
  names as its `members`; a component-level cycle lists component names, from the graph with an
  edge between two components when a module in one imports a module in the other. A module in no
  component, and an import inside one component, make no component edge.
- A cycle's `closing` edges are found by a depth-first search inside the cycle that starts from
  the members in sorted order and visits each node's neighbours in sorted order: an edge to a node
  still on the search path closes the cycle. Two cycles that share a node are one strongly
  connected set, so one entry with all their closing edges (A ↔ B inside A → B → C → A gives
  B → A and C → A).
- A **violation** is an import that breaks a rule: the importing module is in the rule's `from`
  (its component, or one of its tags), its path matches none of the rule's `except` globs, and the
  imported module is in the rule's `to`. Each import is listed once for each rule it breaks, with
  its line; an import inside a function or under `TYPE_CHECKING` counts like any other. When
  `from` and `to` are the same name, imports between modules of that name are violations.
- An import of a module with no entry, external or one that did not parse, is never a violation,
  because its component and tags are not known.

## Privacy (SPEC NFR-2, SO-8)

No field holds source text: the file holds names, paths, numbers, one-line text from the config
and the parser, and the first line of each docstring. In the schema every string has a length
limit and a pattern that refuses line breaks, and identifiers refuse whitespace, so no field can
hold a statement or a whole docstring. `tests/test_format.py` puts a two-line docstring into every
string field of the example and checks that each copy is rejected.

A `doc` is the first non-blank line of the docstring, stripped of surrounding whitespace, and cut
to 120 characters, counted in Unicode code points: a longer line keeps its first 119 characters, without trailing spaces, and
ends with `…`. It is `null`
with `--no-docstrings`.
