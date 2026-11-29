"""The dependency graph (SPEC FR-4.4): components as nodes and the imports between them as
edges, and inside each component its modules, the same way.

It is SVG written here (FR-4.10). The layout is layered and computed, never simulated:
- the edges that close a cycle (the data's closing edges, and the back edges of a sorted search
  for any cycle the data does not close) are set aside, which leaves the graph acyclic;
- each node goes one layer below the lowest node that imports it (longest path from the top);
- an edge that spans several layers gets a waypoint in each layer between (a waypoint takes a
  narrow place in its layer, so the edge is routed around the boxes, never through them);
- each layer starts in name order, waypoints first, and a fixed number of barycenter sweeps,
  ties broken by name, reorders it to cut crossings.
So the same graph gives the same picture whatever order it arrives in. Every piece of text goes
through html.escape."""

import math
from dataclasses import dataclass
from html import escape

NODE_W, NODE_H = 156, 36
WAY_W = 20  # the place a waypoint takes in its layer
GAP_X, GAP_Y = 28, 84
MARGIN = 24
SIDE = 6  # downward edges leave and arrive this far left of a box's centre, upward ones right
SWEEPS = 4
WAY = "\x00"  # waypoint names start with it: no module or component name can
LABEL_MAX = 22  # characters of a node's label before it is cut with an ellipsis
CHAR = 6.6

RULE, CYCLE = "#dc3c3d", "#e8590c"  # status red for a broken rule; orange for a cycle


def edge_width(weight: int) -> float:
    """The stroke width for an edge of this many import lines: grows with the log, at most 8."""
    return round(min(1.5 + 1.5 * math.log2(weight), 8.0), 2)


def layers(names: list[str], links, closing: set) -> list[list[str]]:
    """The layered order of a graph's nodes, without the waypoints (see the module docstring)."""
    rows, _, _ = _layout(names, links, closing)
    return [[n for n in row if not n.startswith(WAY)] for row in rows]


def _layout(names: list[str], links, closing: set):
    """(rows with waypoints, each node's layer, each edge's waypoints from its start to its end)."""
    names = sorted(set(names))
    links = {(a, b) for a, b in links if a != b}
    dag = _acyclic(names, links, set(closing))
    below = {n: sorted(b for a, b in dag if a == n) for n in names}
    above = {n: sorted(a for a, b in dag if b == n) for n in names}
    level = {}
    for n in _topological(names, below, above):
        level[n] = 1 + max((level[a] for a in above[n]), default=-1)
    rows = [[] for _ in range(1 + max(level.values(), default=-1))]
    for n in names:
        rows[level[n]].append(n)
    up = {n: [] for n in names}  # the neighbours one layer up and one down, waypoints included
    down = {n: [] for n in names}
    ways = {}
    for a, b in sorted(links):
        top, bottom = (a, b) if level[a] < level[b] else (b, a)
        chain = [top]
        for depth in range(level[top] + 1, level[bottom]):
            way = f"{WAY}{a}{WAY}{b}{WAY}{depth:06}"
            rows[depth].append(way)
            up[way], down[way] = [], []
            chain.append(way)
        chain.append(bottom)
        for upper, lower in zip(chain, chain[1:]):
            if level[top] != level[bottom]:
                down[upper].append(lower)
                up[lower].append(upper)
        ways[(a, b)] = chain[1:-1] if top == a else list(reversed(chain[1:-1]))
    for row in rows:
        row.sort()
    for _ in range(SWEEPS):
        for i in range(1, len(rows)):
            rows[i] = _by_barycenter(rows[i], rows, up)
        for i in range(len(rows) - 2, -1, -1):
            rows[i] = _by_barycenter(rows[i], rows, down)
    for depth, row in enumerate(rows):
        for n in row:
            level.setdefault(n, depth)
    return rows, level, ways


def section(doc: dict) -> str:
    """The dependency graph's section of the page."""
    modules = doc["modules"]
    component_of = {m["name"]: m["component"] for m in modules}
    components = [c["name"] for c in doc["components"]]
    loose = sum(1 for m in modules if m["component"] is None)
    parts = ['<section id="dependency-graph">', "<h2>Dependency graph</h2>"]
    if not components:
        parts += ["<p>There are no components to draw.</p>", "</section>"]
        return "\n".join(parts)
    parts.append("<p>An arrow points from the importer to what it imports, with the number of import lines "
                 "on it; wider arrows carry more. Each component's own modules are drawn below it.</p>")
    if loose:
        parts.append(f'<p class="note">{loose} module{"" if loose == 1 else "s"} in no component '
                     f'{"is" if loose == 1 else "are"} left out of this graph.</p>')
    parts.append(_legend())

    def unit(name):
        return component_of.get(name)

    weights = _weights(modules, unit)
    rules = _rules(doc["findings"]["violations"], unit)
    cycles = _closing(doc["findings"]["cycles"], "component")
    details = {c["name"]: _component_details(c) for c in doc["components"]}
    parts += _graph("dg-components", components, weights, rules, cycles, details)

    module_cycles = _closing(doc["findings"]["cycles"], "module")
    for i, c in enumerate(doc["components"], 1):
        members = [m for m in modules if m["component"] == c["name"]]
        if not members:
            continue
        inside = {m["name"] for m in members}

        def own(name, inside=inside):
            return name if name in inside else None

        parts.append(f'<details class="dg-inside" id="dg-inside-{i}">')
        parts.append(f"<summary>Inside {escape(c['name'])}: {len(members)} module{'s' * (len(members) != 1)}</summary>")
        parts += _graph(f"dg-module-{i}", sorted(inside), _weights(members, own),
                        _rules(doc["findings"]["violations"], own),
                        {e: m for e, m in module_cycles.items() if e[0] in inside and e[1] in inside},
                        {m["name"]: _module_details(m) for m in members})
        parts.append("</details>")
    parts.append("</section>")
    return "\n".join(parts)


def edge_ids(doc: dict) -> dict:
    """The id of each drawn edge, for links from elsewhere in the page:
    ("component", from, to) -> "dg-components-e-K", and ("module", from, to) -> "dg-module-I-e-K"."""
    ids: dict = {}
    if not doc["components"]:
        return ids
    component_of = {m["name"]: m["component"] for m in doc["modules"]}
    for k, edge in enumerate(sorted(_weights(doc["modules"], component_of.get))):
        ids[("component", *edge)] = f"dg-components-e-{k}"
    for i, c in enumerate(doc["components"], 1):
        members = [m for m in doc["modules"] if m["component"] == c["name"]]
        inside = {m["name"] for m in members}
        for k, edge in enumerate(sorted(_weights(members, lambda n: n if n in inside else None))):
            ids[("module", *edge)] = f"dg-module-{i}-e-{k}"
    return ids


def style() -> str:
    return f"""
:root {{ --rule: {RULE}; --cycle: {CYCLE}; }}
.dg-wrap {{ overflow-x: auto; margin: .5rem 0; }}
.dg-wrap svg {{ display: block; }}
.dg-legend {{ list-style: none; padding: 0; margin: .25rem 0 .5rem; display: flex; flex-wrap: wrap; gap: .25rem 1.25rem; font-size: .9em; }}
.dg-legend svg {{ vertical-align: middle; margin-right: .35em; }}
.dg-legend line {{ stroke: var(--muted); stroke-width: 2.5; }}
.e path {{ fill: none; stroke: var(--muted); }}
.e polygon {{ fill: var(--muted); }}
.e.rule path {{ stroke: var(--rule); stroke-dasharray: 8 4; }}
.e.cycle path {{ stroke: var(--cycle); stroke-dasharray: 2 4; }}
.e.rule.cycle path {{ stroke: var(--rule); stroke-dasharray: 8 3 2 3; }}
.e.rule polygon, .e.rule.cycle polygon {{ fill: var(--rule); }}
.e.cycle polygon {{ fill: var(--cycle); }}
.dg-legend .lg-rule line {{ stroke: var(--rule); stroke-dasharray: 8 4; }}
.dg-legend .lg-cycle line {{ stroke: var(--cycle); stroke-dasharray: 2 4; }}
.dg-legend .lg-both line {{ stroke: var(--rule); stroke-dasharray: 8 3 2 3; }}
.e rect {{ fill: var(--panel); stroke: var(--line); }}
.e text {{ font-size: 11px; fill: var(--fg); text-anchor: middle; }}
.n rect {{ fill: var(--bg); stroke: var(--fg); stroke-width: 1; }}
.n text {{ font-size: 12px; fill: var(--fg); text-anchor: middle; pointer-events: none; }}
.n:focus, .e:focus {{ outline: none; }}
.n:hover rect, .n:focus rect, .e:hover rect, .e:focus rect {{ stroke: var(--accent); stroke-width: 2; }}
details.dg-inside {{ margin: .75rem 0; }}
details.dg-inside > summary {{ cursor: pointer; font-weight: 600; }}
"""


# --- The graph's pieces -----------------------------------------------------------------------


def _weights(modules: list[dict], unit) -> dict:
    """(from, to) -> import lines, between different units, both known; unit(name) gives a
    module's unit (component or module), or None to leave it out."""
    weights: dict = {}
    for m in modules:
        a = unit(m["name"])
        for i in m["imports"]:
            b = unit(i["module"]) if i["internal"] else None
            if a is not None and b is not None and a != b:
                weights[(a, b)] = weights.get((a, b), 0) + 1
    return weights


def _rules(violations: list[dict], unit) -> dict:
    """(from, to) -> sorted (rule from, rule to, reason) the edge's imports break."""
    found: dict = {}
    for v in violations:
        a, b = unit(v["module"]), unit(v["imports"])
        if a is not None and b is not None and a != b:
            found.setdefault((a, b), set()).add((v["from"], v["to"], v["reason"]))
    return {edge: sorted(rules) for edge, rules in found.items()}


def _closing(cycles: list[dict], level: str) -> dict:
    """(from, to) -> the members of the cycle the edge closes, at one level."""
    return {(e["from"], e["to"]): c["members"] for c in cycles if c["level"] == level for e in c["closing"]}


def _component_details(c: dict) -> list[str]:
    m = c["metrics"]
    lines = [c["name"]]
    if c["description"] is not None:
        lines.append(c["description"])
    lines.append(f"{m['modules']} module{'s' * (m['modules'] != 1)} · {m['loc']} code line{'s' * (m['loc'] != 1)}")
    lines.append(_coupling(m))
    return lines


def _module_details(module: dict) -> list[str]:
    lines = [module["name"]]
    if module["doc"] is not None:
        lines.append(module["doc"])
    code = module["lines"]["code"]
    lines.append(f"{code} code line{'s' * (code != 1)}")
    lines.append(_coupling(module["metrics"]))
    return lines


def _coupling(m: dict) -> str:
    return f"Ca {m['ca']!r} · Ce {m['ce']!r} · I {m['i']!r} · A {m['a']!r} · D {m['d']!r}"


def _edge_details(edge, weight, rules, cycle) -> list[str]:
    lines = [f"{edge[0]} → {edge[1]}", f"{weight} import line{'s' * (weight != 1)}"]
    lines += [f"Breaks the rule {a} → {b}: {reason}" for a, b, reason in rules]
    if cycle is not None:
        lines.append(f"Closes the cycle {', '.join(cycle)}.")
    return lines


def _legend() -> str:
    def sample(kind, text):
        return (f'<li class="lg-{kind}"><svg width="34" height="10" aria-hidden="true">'
                f'<line x1="1" y1="5" x2="33" y2="5"/></svg>{text}</li>')

    return ('<ul class="dg-legend">\n' + "\n".join([
        sample("plain", "imports"), sample("rule", "breaks a rule (dashed)"),
        sample("cycle", "closes a cycle (dotted)"), sample("both", "both (dash-dot)"),
    ]) + "\n</ul>")


def _f(value: float) -> str:
    return f"{value:.1f}"


@dataclass(frozen=True)
class Placement:
    """Where a layered drawing puts each node (waypoints included): its centre and top."""
    centre: dict
    top: dict
    level: dict
    ways: dict
    width: float
    height: float
    node_w: float
    node_h: float


def place(names, links, closing, node_w: float = NODE_W, node_h: float = NODE_H) -> Placement:
    """The layered layout (see the module docstring) turned into positions."""
    rows, level, ways = _layout(names, links, set(closing))
    widths = [sum(WAY_W if n.startswith(WAY) else node_w for n in row) + GAP_X * (len(row) - 1) for row in rows]
    inner = max(widths, default=0)
    centre, top = {}, {}
    for depth, row in enumerate(rows):
        x = MARGIN + (inner - widths[depth]) / 2
        for n in row:
            w = WAY_W if n.startswith(WAY) else node_w
            centre[n], top[n] = x + w / 2, MARGIN + depth * (node_h + GAP_Y)
            x += w + GAP_X
    height = 2 * MARGIN + len(rows) * node_h + (len(rows) - 1) * GAP_Y
    return Placement(centre, top, level, ways, 2 * MARGIN + inner, height, node_w, node_h)


def route(edge, p: Placement) -> list[tuple[float, float]]:
    """The points an edge's path goes through: down from the bottom of one node to the top of the
    other, or (set aside to break a cycle) up, through its waypoints."""
    a, b = edge
    centre, top, h = p.centre, p.top, p.node_h
    if p.level[b] > p.level[a]:
        points = [(centre[a] - SIDE, top[a] + h)]
        for w in p.ways[edge]:
            points += [(centre[w] - SIDE, top[w]), (centre[w] - SIDE, top[w] + h)]
        return points + [(centre[b] - SIDE, top[b])]
    if p.level[b] < p.level[a]:
        points = [(centre[a] + SIDE, top[a])]
        for w in p.ways[edge]:
            points += [(centre[w] + SIDE, top[w] + h), (centre[w] + SIDE, top[w])]
        return points + [(centre[b] + SIDE, top[b] + h)]
    # same layer (only from inconsistent data): over the top of both
    return [(centre[a], top[a]), ((centre[a] + centre[b]) / 2, top[a] - GAP_Y / 3), (centre[b], top[b])]


def arrowhead(points) -> list[tuple[float, float]]:
    """A triangle at the path's end, pointing along its last segment."""
    (px, py), (ex, ey) = points[-2], points[-1]
    length = math.hypot(ex - px, ey - py) or 1.0
    ux, uy = (ex - px) / length, (ey - py) / length
    return [(ex, ey), (ex - 10 * ux + 5 * uy, ey - 10 * uy - 5 * ux), (ex - 10 * ux - 5 * uy, ey - 10 * uy + 5 * ux)]


def _graph(svg_id, names, weights, rules, cycles, details) -> list[str]:
    p = place(names, list(weights), set(cycles))
    out = [f'<div class="dg-wrap"><svg id="{svg_id}" width="{_f(p.width)}" height="{_f(p.height)}" '
           f'viewBox="0 0 {_f(p.width)} {_f(p.height)}" role="group" aria-label="Dependency graph" '
           f'data-panel="{svg_id}-detail">']
    for k, edge in enumerate(sorted(weights)):
        out.append(_edge(f"{svg_id}-e-{k}", edge, route(edge, p), weights[edge], rules.get(edge, []), cycles.get(edge)))
    for name in sorted(n for n in p.centre if not n.startswith(WAY)):
        out.append(_node(name, (p.centre[name] - NODE_W / 2, p.top[name]), details[name]))
    out.append("</svg></div>")
    out.append(f'<div id="{svg_id}-detail" class="detail" aria-live="polite" hidden>'
               "Point at or focus a box or an arrow to see its details here.</div>")
    out.append(_table(svg_id, weights, rules, cycles))
    return out


def _node(name, at, lines) -> str:
    x, y = at
    label = name if len(name) <= LABEL_MAX else name[: LABEL_MAX - 1] + "…"
    return "\n".join([
        f'<g class="n" tabindex="0" role="img" data-node="{escape(name)}" aria-label="{escape(". ".join(lines))}">',
        f"<title>{escape(chr(10).join(lines))}</title>",
        f'<rect x="{_f(x)}" y="{_f(y)}" width="{NODE_W}" height="{NODE_H}" rx="4"/>',
        f'<text x="{_f(x + NODE_W / 2)}" y="{_f(y + NODE_H / 2 + 4)}">{escape(label)}</text>',
        "</g>",
    ])


def _edge(edge_id, edge, points, weight, rules, cycle) -> str:
    path = "M" + " L".join(f"{_f(x)},{_f(y)}" for x, y in points)
    tip = arrowhead(points)
    # The label sits on the first segment, 40% along it: two arrows between the same pair of boxes,
    # one down and one up, then have their labels at different heights.
    (sx, sy), (nx, ny) = points[0], points[1]
    mid = (sx + 0.4 * (nx - sx), sy + 0.4 * (ny - sy))
    label = str(weight)
    lines = _edge_details(edge, weight, rules, cycle)
    kinds = "".join([" rule" if rules else "", " cycle" if cycle is not None else ""])
    pill = len(label) * CHAR + 10
    return "\n".join([
        f'<g class="e{kinds}" id="{edge_id}" tabindex="0" role="img" data-from="{escape(edge[0])}" data-to="{escape(edge[1])}" '
        f'aria-label="{escape(". ".join(lines))}">',
        f"<title>{escape(chr(10).join(lines))}</title>",
        f'<path d="{path}" stroke-width="{edge_width(weight)}"/>',
        f'<polygon points="{" ".join(f"{_f(x)},{_f(y)}" for x, y in tip)}"/>',
        f'<rect x="{_f(mid[0] - pill / 2)}" y="{_f(mid[1] - 8)}" width="{_f(pill)}" height="16" rx="8"/>',
        f'<text x="{_f(mid[0])}" y="{_f(mid[1] + 4)}">{label}</text>',
        "</g>",
    ])


def _table(svg_id, weights, rules, cycles) -> str:
    rows = []
    for edge in sorted(weights):
        broken = "<br>".join(f"{escape(a)} → {escape(b)}: {escape(r)}" for a, b, r in rules.get(edge, [])) or "—"
        cycle = f"closes a cycle of {escape(', '.join(cycles[edge]))}" if edge in cycles else "—"
        rows.append(f"<tr><td><code>{escape(edge[0])}</code></td><td><code>{escape(edge[1])}</code></td>"
                    f"<td>{weights[edge]}</td><td>{broken}</td><td>{cycle}</td></tr>")
    body = "\n".join(rows) if rows else '<tr><td colspan="5">No imports between these.</td></tr>'
    return ("<details>\n<summary>These arrows as a table</summary>\n"
            f'<table class="dg-table" id="{svg_id}-table">\n<thead><tr><th scope="col">From</th><th scope="col">To</th>'
            '<th scope="col">Import lines</th><th scope="col">Rule broken</th><th scope="col">Cycle</th></tr></thead>\n'
            f"<tbody>\n{body}\n</tbody>\n</table>\n</details>")


# --- The layout's steps ------------------------------------------------------------------------


def _acyclic(names: list[str], links: set, closing: set) -> set:
    """The links without the closing edges, and without the back edges of a search from the
    nodes in name order, visiting neighbours in name order: so no cycle is left."""
    remaining = links - closing
    after = {n: sorted(b for a, b in remaining if a == n) for n in names}
    on_path, done, back = set(), set(), set()
    for root in names:
        if root in done:
            continue
        on_path.add(root)
        work = [(root, iter(after[root]))]
        while work:
            node, neighbours = work[-1]
            for nxt in neighbours:
                if nxt in on_path:
                    back.add((node, nxt))
                elif nxt not in done:
                    on_path.add(nxt)
                    work.append((nxt, iter(after[nxt])))
                    break
            else:
                work.pop()
                on_path.discard(node)
                done.add(node)
    return remaining - back


def _topological(names, below, above) -> list[str]:
    """Kahn's order, always taking the first ready node by name."""
    waiting = {n: len(above[n]) for n in names}
    ready = sorted(n for n in names if waiting[n] == 0)
    order = []
    while ready:
        n = ready.pop(0)
        order.append(n)
        for b in below[n]:
            waiting[b] -= 1
            if waiting[b] == 0:
                ready.append(b)
                ready.sort()
    return order


def _by_barycenter(row: list[str], rows: list[list[str]], neighbours: dict) -> list[str]:
    """The row sorted by the mean relative position of each node's neighbours in other rows (a
    node without any keeps its own), ties by name."""
    where = {n: (i + 0.5) / len(r) for r in rows for i, n in enumerate(r)}
    def key(n):
        found = [where[m] for m in neighbours[n]]
        return (sum(found) / len(found) if found else where[n], n)
    return sorted(row, key=key)
