"""The drill-down (SPEC FR-4.6): each component, then its modules, then their classes and
functions, in sortable tables.

Each component and module is a <details>, and every module, class and function has an id
(dd-c-N, dd-m-N, dd-k-N, dd-f-N, numbered in the data's order) that the findings link to; the
page's script opens the <details> around a link's target. Every piece of text goes through
html.escape."""

from html import escape

from shapeof.tables import sortable

UNASSIGNED = "(unassigned)"


def anchors(doc: dict) -> dict:
    """The ids this view gives: ("component", name), ("module", name), ("class", id) and
    ("function", id) -> the element id. The unassigned group is ("component", None)."""
    found = {("component", None): "dd-c-0"}
    found.update({("component", c["name"]): f"dd-c-{i}"
                  for i, c in enumerate(sorted(doc["components"], key=lambda c: c["name"]), 1)})
    found.update({("module", m["name"]): f"dd-m-{i}" for i, m in enumerate(doc["modules"], 1)})
    found.update({("class", c["id"]): f"dd-k-{i}" for i, c in enumerate(doc["classes"], 1)})
    found.update({("function", f["id"]): f"dd-f-{i}" for i, f in enumerate(doc["functions"], 1)})
    return found


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' * (n != 1)}"


def _doc(text: str | None) -> str:
    return "—" if text is None else escape(text)


def section(doc: dict) -> str:
    ids = anchors(doc)
    classes = {c["id"]: c for c in doc["classes"]}
    functions = {f["id"]: f for f in doc["functions"]}
    groups = [(c["name"], c) for c in sorted(doc["components"], key=lambda c: c["name"])]
    if any(m["component"] is None for m in doc["modules"]):
        groups.append((None, None))
    parts = ['<section id="drill-down">', "<h2>Drill-down</h2>"]
    if not doc["modules"]:
        parts += ["<p>There are no modules to list.</p>", "</section>"]
        return "\n".join(parts)
    parts.append("<p>Open a component to see its modules, and a module to see its classes and functions. "
                 "Select a column's heading to sort by it.</p>")
    for name, component in groups:
        members = [m for m in doc["modules"] if m["component"] == name]
        loc = sum(m["lines"]["code"] for m in members)
        title = escape(name) if name is not None else UNASSIGNED
        parts.append(f'<details class="dd-component" id="{ids[("component", name)]}">')
        parts.append(f"<summary>{title} — {_plural(len(members), 'module')}, {_plural(loc, 'code line')}</summary>")
        if component is not None and component["description"] is not None:
            parts.append(f'<p class="note">{escape(component["description"])}</p>')
        parts.append(_modules_table(members, ids, functions))
        for m in members:
            parts.append(_module(m, ids, classes, functions))
        parts.append("</details>")
    parts.append("</section>")
    return "\n".join(parts)


def style() -> str:
    return """
details.dd-component { margin: .5rem 0; }
details.dd-component > summary { cursor: pointer; font-weight: 600; }
details.dd-module { margin: .5rem 0 .5rem 1.25rem; }
details.dd-module > summary { cursor: pointer; }
table.sortable button.sort { font: inherit; font-weight: 600; color: inherit; background: none; border: 0;
  padding: 0; cursor: pointer; text-align: left; }
table.sortable button.sort:focus-visible { outline: 2px solid var(--accent); }
th[aria-sort="ascending"] button.sort::after { content: " ▲"; }
th[aria-sort="descending"] button.sort::after { content: " ▼"; }
tr:target { outline: 2px solid var(--accent); }
.table-wrap { overflow-x: auto; }
table.sortable th { white-space: nowrap; overflow-wrap: normal; }
table.sortable td.num { white-space: nowrap; overflow-wrap: normal; text-align: right; }
table.sortable td code { overflow-wrap: normal; white-space: nowrap; }
"""


def _mean(ids: list[str], functions: dict) -> float | None:
    scores = [functions[f]["complexity"] for f in ids]
    return round(sum(scores) / len(scores), 3) if scores else None


def _modules_table(members: list[dict], ids: dict, functions: dict) -> str:
    rows = []
    for m in members:
        mean = _mean(m["functions"], functions)
        top = max((functions[f]["complexity"] for f in m["functions"]), default=None)
        metrics = m["metrics"]
        rows.append((None, [
            (f'<a href="#{ids[("module", m["name"])]}"><code>{escape(m["name"])}</code></a>', None),
            (str(m["lines"]["code"]), m["lines"]["code"]),
            (str(len(m["functions"])), len(m["functions"])),
            ("—" if mean is None else repr(mean), mean),
            ("—" if top is None else str(top), top),
            *((repr(metrics[k]), metrics[k]) for k in ("ca", "ce", "i", "a", "d")),
            (_doc(m["doc"]), None),
        ]))
    columns = [("Module", "text"), ("Code lines", "number"), ("Functions", "number"),
               ("Mean complexity", "number"), ("Max complexity", "number"), ("Ca", "number"), ("Ce", "number"),
               ("I", "number"), ("A", "number"), ("D", "number"), ("Docstring", "text")]
    return sortable("dd-modules", columns, rows)


def _module(m: dict, ids: dict, classes: dict, functions: dict) -> str:
    n = len(m["classes"])
    summary = (f"<code>{escape(m['name'])}</code> — {n} class{'es' * (n != 1)}, "
               f"{_plural(len(m['functions']), 'function')}")
    class_rows = []
    for cid in m["classes"]:
        c = classes[cid]
        class_rows.append((ids[("class", cid)], [
            (f"<code>{escape(cid.split(':', 1)[1])}</code>", None),
            ("yes" if c["abstract"] else "no", None),
            (str(len(c["methods"])), len(c["methods"])),
            (escape(", ".join(c["bases"])) or "—", None),
            (f"{c['lines'][0]}–{c['lines'][1]}", c["lines"][0]),
            (_doc(c["doc"]), None),
        ]))
    function_rows = []
    for fid in m["functions"]:
        f = functions[fid]
        function_rows.append((ids[("function", fid)], [
            (f"<code>{escape(fid.split(':', 1)[1])}</code>", None),
            (str(f["loc"]), f["loc"]),
            (str(f["complexity"]), f["complexity"]),
            (str(f["params"]), f["params"]),
            (f"{f['lines'][0]}–{f['lines'][1]}", f["lines"][0]),
            (_doc(f["doc"]), None),
        ]))
    return "\n".join([
        f'<details class="dd-module" id="{ids[("module", m["name"])]}">',
        f"<summary>{summary}</summary>",
        sortable("dd-classes", [("Class", "text"), ("Abstract", "text"), ("Methods", "number"), ("Bases", "text"),
                                ("Lines", "number"), ("Docstring", "text")], class_rows, empty="No classes."),
        sortable("dd-functions", [("Function", "text"), ("Code lines", "number"), ("Complexity", "number"),
                                  ("Parameters", "number"), ("Lines", "number"), ("Docstring", "text")],
                 function_rows, empty="No functions."),
        "</details>",
    ])
