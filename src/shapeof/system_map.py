"""The system map (SPEC FR-4.2): the config's boxes (what runs where) and the arrows between them,
each box listing its components, linked to their place in the package map.

It is SVG written here (FR-4.10), laid out like the dependency graph (layered, never simulated;
see dependency_graph). A box is a link to its entry in the list below the map, which names its
components with links into the package map: clicking a box opens its components. Every piece of
text goes through html.escape."""

from html import escape

from shapeof.dependency_graph import WAY, arrowhead, place, route

BOX_W, BOX_H = 184, 48
LABEL_MAX = 26
ARROW_LABEL_MAX = 24
CHAR = 6.6
LOOP = 44  # how far an arrow from a box to itself loops out to the right


def _f(value: float) -> str:
    return f"{value:.1f}"


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def section(doc: dict) -> str:
    """The system map's section of the page."""
    boxes = sorted(doc["system"]["boxes"], key=lambda b: b["id"])
    arrows = sorted(doc["system"]["arrows"], key=lambda a: (a["from"], a["to"], a["label"]))
    parts = ['<section id="system-map">', "<h2>System map</h2>"]
    if not boxes:
        parts += ["<p>The config draws no system map. Add <code>[[system.box]]</code> and "
                  "<code>[[system.arrow]]</code> tables to <code>shapeof.toml</code> to say what runs where.</p>",
                  "</section>"]
        return "\n".join(parts)
    parts.append("<p>What runs where, as the config draws it: each box is a machine, a service, a store or "
                 "something outside, and each arrow a connection, labelled with how it talks. Select a box to "
                 "see its components.</p>")
    index = {b["id"]: i for i, b in enumerate(boxes, 1)}
    links = {c["name"]: f"#pm-c-{i}" for i, c in enumerate(sorted(doc["components"], key=lambda c: c["name"]), 1)}
    drawn = {c for m in doc["modules"] if (c := m["component"]) is not None}
    labels: dict = {}
    for a in arrows:
        labels.setdefault((a["from"], a["to"]), []).append(a["label"])
    parts.append(_svg(boxes, labels, index))
    parts.append('<div id="sm-detail" class="detail" aria-live="polite" hidden>'
                 "Point at or focus a box or an arrow to see its details here.</div>")
    parts.append(_list(boxes, index, links, drawn))
    parts.append(_table(boxes, arrows))
    parts.append("</section>")
    return "\n".join(parts)


def style() -> str:
    return """
.sm-wrap { overflow-x: auto; margin: .5rem 0; }
.sm-wrap svg { display: block; }
.b rect { fill: var(--bg); stroke: var(--fg); stroke-width: 1.5; }
.b[data-kind="external"] rect { stroke-dasharray: 6 4; }
.b .sm-label { font-size: 13px; font-weight: 600; fill: var(--fg); text-anchor: middle; }
.b .sm-kind { font-size: 11px; fill: var(--muted); text-anchor: middle; }
.b:focus, .a:focus { outline: none; }
.b:hover rect, .b:focus rect { stroke: var(--accent); stroke-width: 2.5; }
.a path { fill: none; stroke: var(--muted); stroke-width: 1.5; }
.a polygon { fill: var(--muted); }
.a rect { fill: var(--panel); stroke: var(--line); }
.a text { font-size: 11px; fill: var(--fg); text-anchor: middle; }
.a:hover rect, .a:focus rect { stroke: var(--accent); stroke-width: 2; }
.sm-boxes { padding-left: 1.25rem; }
.sm-boxes li { margin: .35rem 0; padding: .15rem .35rem; border-radius: .3rem; }
.sm-boxes li:target { outline: 2px solid var(--accent); }
.sm-kind-name { color: var(--muted); }
.sm-boxes a { color: var(--accent); }
"""


def _box_details(box: dict) -> list[str]:
    lines = [box["label"], f"Kind: {box['kind']}"]
    if box["description"] is not None:
        lines.append(box["description"])
    lines.append(f"Components: {', '.join(box['components']) or 'none'}")
    return lines


def _svg(boxes: list[dict], labels: dict, index: dict) -> str:
    ids = [b["id"] for b in boxes]
    between = sorted(edge for edge in labels if edge[0] != edge[1])
    loops = sorted(edge for edge in labels if edge[0] == edge[1])
    p = place(ids, between, set(), node_w=BOX_W, node_h=BOX_H)
    width = p.width + (LOOP + 8 if loops else 0)
    out = [f'<div class="sm-wrap"><svg id="sm-chart" width="{_f(width)}" height="{_f(p.height)}" '
           f'viewBox="0 0 {_f(width)} {_f(p.height)}" role="group" aria-label="System map" data-panel="sm-detail">']
    for edge in between:
        points = route(edge, p)
        (sx, sy), (nx, ny) = points[0], points[1]
        out.append(_arrow(edge, labels[edge], points, (sx + 0.4 * (nx - sx), sy + 0.4 * (ny - sy))))
    for edge in loops:
        x, y = p.centre[edge[0]] + BOX_W / 2, p.top[edge[0]]
        points = [(x, y + 14), (x + LOOP, y + 4), (x + LOOP, y + BOX_H - 4), (x, y + BOX_H - 14)]
        out.append(_arrow(edge, labels[edge], points, (x + LOOP, y + BOX_H / 2)))
    by_id = {b["id"]: b for b in boxes}
    for box_id in sorted(n for n in p.centre if not n.startswith(WAY)):
        box = by_id[box_id]
        x, y = p.centre[box_id] - BOX_W / 2, p.top[box_id]
        lines = _box_details(box)
        out.append("\n".join([
            f'<a class="b" href="#sm-box-{index[box_id]}" tabindex="0" data-box="{escape(box_id)}" '
            f'data-kind="{escape(box["kind"])}" aria-label="{escape(". ".join(lines))}">',
            f"<title>{escape(chr(10).join(lines))}</title>",
            f'<rect x="{_f(x)}" y="{_f(y)}" width="{BOX_W}" height="{BOX_H}" rx="6"/>',
            f'<text class="sm-label" x="{_f(x + BOX_W / 2)}" y="{_f(y + 20)}">{escape(_cut(box["label"], LABEL_MAX))}</text>',
            f'<text class="sm-kind" x="{_f(x + BOX_W / 2)}" y="{_f(y + 37)}">{escape(_cut(box["kind"], LABEL_MAX))}</text>',
            "</a>",
        ]))
    out.append("</svg></div>")
    return "\n".join(out)


def _arrow(edge, names: list[str], points, at) -> str:
    text = ", ".join(names)
    lines = [f"{edge[0]} → {edge[1]}", text]
    shown = _cut(text, ARROW_LABEL_MAX)
    pill = len(shown) * CHAR + 12
    if len(points) == 4:  # a loop: one cubic curve
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points
        path = f"M{_f(x0)},{_f(y0)} C{_f(x1)},{_f(y1)} {_f(x2)},{_f(y2)} {_f(x3)},{_f(y3)}"
    else:
        path = "M" + " L".join(f"{_f(x)},{_f(y)}" for x, y in points)
    return "\n".join([
        f'<g class="a" tabindex="0" role="img" data-from="{escape(edge[0])}" data-to="{escape(edge[1])}" '
        f'aria-label="{escape(". ".join(lines))}">',
        f"<title>{escape(chr(10).join(lines))}</title>",
        f'<path d="{path}"/>',
        f'<polygon points="{" ".join(f"{_f(x)},{_f(y)}" for x, y in arrowhead(points))}"/>',
        f'<rect x="{_f(at[0] - pill / 2)}" y="{_f(at[1] - 8)}" width="{_f(pill)}" height="16" rx="8"/>',
        f'<text x="{_f(at[0])}" y="{_f(at[1] + 4)}">{escape(shown)}</text>',
        "</g>",
    ])


def _list(boxes: list[dict], index: dict, links: dict, drawn: set) -> str:
    items = []
    for box in boxes:
        names = [
            f'<a href="{links[c] if c in drawn else "#package-map"}">{escape(c)}</a>' if c in links else escape(c)
            for c in box["components"]
        ]
        text = box["description"]
        description = "" if text is None else f" — {escape(text)}"
        stop = "" if text is not None and text.endswith((".", "!", "?")) else "."
        items.append(
            f'<li id="sm-box-{index[box["id"]]}"><strong>{escape(box["label"])}</strong> '
            f'<span class="sm-kind-name">({escape(box["kind"])})</span>{description}{stop} '
            f"Components: {', '.join(names) or 'none'}.</li>")
    return '<ul class="sm-boxes">\n' + "\n".join(items) + "\n</ul>"


def _table(boxes: list[dict], arrows: list[dict]) -> str:
    label = {b["id"]: b["label"] for b in boxes}
    rows = [f"<tr><td>{escape(label.get(a['from'], a['from']))}</td><td>{escape(label.get(a['to'], a['to']))}</td>"
            f"<td>{escape(a['label'])}</td></tr>" for a in arrows]
    body = "\n".join(rows) if rows else '<tr><td colspan="3">No arrows.</td></tr>'
    return ("<details>\n<summary>The arrows as a table</summary>\n"
            '<table class="sm-table">\n<thead><tr><th scope="col">From</th><th scope="col">To</th>'
            f'<th scope="col">Label</th></tr></thead>\n<tbody>\n{body}\n</tbody>\n</table>\n</details>')
