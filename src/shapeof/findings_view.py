"""The findings (SPEC FR-4.7): rule violations, cycles, the functions above the complexity
threshold, the largest modules and the unassigned modules, each linked to its place in the views:
modules, classes and functions in the drill-down, components in the drill-down, and edges in the
dependency graph. Every piece of text goes through html.escape."""

from html import escape

from shapeof.dependency_graph import edge_ids
from shapeof.drill_down import anchors
from shapeof.tables import sortable

LARGEST = 10


def section(doc: dict) -> str:
    ids = anchors(doc)
    edges = edge_ids(doc)
    component_of = {m["name"]: m["component"] for m in doc["modules"]}
    findings = doc["findings"]
    parts = ['<section id="findings">', "<h2>Findings</h2>",
             _violations(findings["violations"], ids, edges, component_of),
             _cycles(findings["cycles"], ids, edges, component_of),
             _complex(doc, ids),
             _largest(doc["modules"], ids),
             _unassigned(findings["unassigned"], ids),
             "</section>"]
    return "\n".join(parts)


def style() -> str:
    return """
#findings h3 { font-size: 1.05rem; margin: 1.25rem 0 .5rem; }
#findings ul { padding-left: 1.25rem; }
"""


def _module_link(name: str, ids: dict) -> str:
    target = ids.get(("module", name))
    text = f"<code>{escape(name)}</code>"
    return f'<a href="#{target}">{text}</a>' if target else text


def _edge_link(edge_id: str | None, text: str) -> str:
    return f'<a href="#{edge_id}">{text}</a>' if edge_id else text


def _graph_edge(a: str, b: str, edges: dict, component_of: dict) -> str | None:
    """The dependency-graph edge an import from module a to module b is drawn on: between their
    components, or inside the one they share; None when one is in no component."""
    ca, cb = component_of.get(a), component_of.get(b)
    if ca is None or cb is None:
        return None
    return edges.get(("component", ca, cb)) if ca != cb else edges.get(("module", a, b))


def _violations(violations: list[dict], ids: dict, edges: dict, component_of: dict) -> str:
    head = f"<h3>Rule violations ({len(violations)})</h3>"
    if not violations:
        return head + "\n<p>No import breaks a rule.</p>"
    rows = []
    for v in violations:
        edge = _graph_edge(v["module"], v["imports"], edges, component_of)
        rows.append((None, [
            (_module_link(v["module"], ids), None),
            (str(v["line"]), v["line"]),
            (_module_link(v["imports"], ids), None),
            (f"{escape(v['from'])} → {escape(v['to'])}", None),
            (escape(v["reason"]), None),
            (_edge_link(edge, "the arrow") if edge else "—", None),
        ]))
    columns = [("Module", "text"), ("Line", "number"), ("Imports", "text"), ("Rule", "text"),
               ("Reason", "text"), ("In the graph", "text")]
    return head + "\n" + sortable("findings-violations", columns, rows)


def _cycles(cycles: list[dict], ids: dict, edges: dict, component_of: dict) -> str:
    head = f"<h3>Cycles ({len(cycles)})</h3>"
    if not cycles:
        return head + "\n<p>No cycles.</p>"
    items = []
    for c in cycles:
        if c["level"] == "component":
            members = ", ".join(f'<a href="#{ids[("component", n)]}">{escape(n)}</a>' if ("component", n) in ids
                                else escape(n) for n in c["members"])
            closing = ", ".join(_edge_link(edges.get(("component", e["from"], e["to"])),
                                           f"{escape(e['from'])} → {escape(e['to'])}") for e in c["closing"])
            items.append(f"<li>Components {members}; closed by {closing}.</li>")
        else:
            members = ", ".join(_module_link(n, ids) for n in c["members"])
            closing = ", ".join(_edge_link(_graph_edge(e["from"], e["to"], edges, component_of),
                                           f"<code>{escape(e['from'])}</code> → <code>{escape(e['to'])}</code>")
                                for e in c["closing"])
            items.append(f"<li>Modules {members}; closed by {closing}.</li>")
    return head + '\n<ul class="findings-cycles">\n' + "\n".join(items) + "\n</ul>"


def _complex(doc: dict, ids: dict) -> str:
    threshold = doc["findings"]["complexity_threshold"]
    functions = {f["id"]: f for f in doc["functions"]}
    found = sorted((functions[i] for i in doc["findings"]["complex"] if i in functions),
                   key=lambda f: (-f["complexity"], f["id"]))
    head = f"<h3>Functions above the complexity threshold of {threshold} ({len(found)})</h3>"
    if not found:
        return head + f"\n<p>No function is above {threshold}.</p>"
    rows = [(None, [
        (f'<a href="#{ids[("function", f["id"])]}"><code>{escape(f["id"])}</code></a>', None),
        (str(f["complexity"]), f["complexity"]),
        (str(f["loc"]), f["loc"]),
        (str(f["params"]), f["params"]),
    ]) for f in found]
    columns = [("Function", "text"), ("Complexity", "number"), ("Code lines", "number"), ("Parameters", "number")]
    return head + "\n" + sortable("findings-complex", columns, rows, sorted_by=(1, "descending"))


def _largest(modules: list[dict], ids: dict) -> str:
    found = sorted(modules, key=lambda m: (-m["lines"]["code"], m["name"]))[:LARGEST]
    head = f"<h3>The largest modules ({len(found)})</h3>"
    if not found:
        return head + "\n<p>There are no modules.</p>"
    rows = [(None, [
        (_module_link(m["name"], ids), None),
        (escape(m["component"]) if m["component"] is not None else "(unassigned)", None),
        (str(m["lines"]["code"]), m["lines"]["code"]),
    ]) for m in found]
    columns = [("Module", "text"), ("Component", "text"), ("Code lines", "number")]
    return head + "\n" + sortable("findings-largest", columns, rows, sorted_by=(2, "descending"))


def _unassigned(names: list[str], ids: dict) -> str:
    head = f"<h3>Modules in no component ({len(names)})</h3>"
    if not names:
        return head + "\n<p>Every module is in a component.</p>"
    return head + '\n<ul class="findings-unassigned">\n' + "\n".join(f"<li>{_module_link(n, ids)}</li>" for n in names) + "\n</ul>"
