"""The main-sequence chart (SPEC FR-4.5): each component as a point at its instability I (x) and
abstractness A (y), with the main sequence A + I = 1 drawn and the zones of pain and uselessness
shaded.

It is SVG written here (FR-4.10). The zones are the corners where D >= 0.5: pain below the main
sequence (stable and concrete, I + A <= 0.5), uselessness above it (unstable and abstract,
I + A >= 1.5). A point's area grows with the component's code lines. Points at the same place
are fanned out around it in name order, so each can be pointed at; every point is also
focusable, and listed in a table. Every piece of text goes through html.escape."""

import math
from html import escape

R_MIN, R_MAX = 5.0, 18.0
LEFT, TOP, PLOT = 76, 24, 440  # the margins leave room for a point of R_MAX on any edge
WIDTH, HEIGHT = LEFT + PLOT + 28, TOP + PLOT + 64
TICK_GAP = R_MAX + 8  # tick labels sit beyond the largest point, so no point hides one
SPREAD = 12.0  # how far apart points at the same place are fanned out
LABELLED = 12  # with this many points or fewer, each carries its name


def zone(i: float, a: float, d: float) -> str | None:
    """'pain', 'uselessness', or None."""
    if d < 0.5:
        return None
    return "pain" if i + a < 1 else "uselessness"


def _x(i: float) -> float:
    return LEFT + PLOT * i


def _y(a: float) -> float:
    return TOP + PLOT * (1 - a)


def _f(value: float) -> str:
    return f"{value:.1f}"


def section(doc: dict) -> str:
    """The main-sequence chart's section of the page."""
    charted = sorted((c for c in doc["components"] if c["metrics"]["modules"] > 0), key=lambda c: c["name"])
    empty = sorted(c["name"] for c in doc["components"] if c["metrics"]["modules"] == 0)
    parts = ['<section id="main-sequence">', "<h2>Main sequence</h2>"]
    if not charted:
        parts.append("<p>There are no components with modules to chart.</p>")
    else:
        parts.append(
            "<p>Each component is a point at its instability I (how much it depends on others rather than "
            "others on it) and its abstractness A (its share of abstract classes); the larger the point, the "
            "more code lines. Components near the line A + I = 1 balance the two; D is the distance from it. "
            "The shaded corners, where D is 0.5 or more, are the zone of pain (stable and concrete: hard to "
            "change) and the zone of uselessness (abstract, and nothing depends on it).</p>")
        parts.append(_svg(charted))
        parts.append('<div id="ms-detail" class="detail" aria-live="polite" hidden>'
                     "Point at or focus a component to see its numbers here.</div>")
    if empty:
        parts.append(f'<p class="note">Left out, with no modules: {escape(", ".join(empty))}.</p>')
    if charted:
        parts.append(_table(charted))
    parts.append("</section>")
    return "\n".join(parts)


def style() -> str:
    return """
.ms-wrap { overflow-x: auto; margin: .5rem 0; }
.ms-wrap svg { display: block; max-width: 100%; height: auto; }
.ms-frame { fill: none; stroke: var(--line); }
.ms-grid { stroke: var(--line); stroke-dasharray: 2 4; }
.ms-pain { fill: var(--rule, #dc3c3d); fill-opacity: .13; }
.ms-useless { fill: #e8590c; fill-opacity: .13; }
.ms-line { stroke: var(--muted); stroke-width: 1.5; }
.ms-axis, .ms-zone, .ms-label { font-size: 11px; fill: var(--muted); }
.ms-title { font-size: 12px; fill: var(--fg); }
.ms-zone { font-style: italic; }
.p circle { fill: var(--seq-3, #257de0); fill-opacity: .85; stroke: var(--panel); stroke-width: 2; }
.p text { font-size: 11px; fill: var(--fg); pointer-events: none; }
.p:focus { outline: none; }
.p:hover circle, .p:focus circle { stroke: var(--fg); }
"""


def _details(c: dict) -> list[str]:
    m = c["metrics"]
    lines = [c["name"]]
    if c["description"] is not None:
        lines.append(c["description"])
    lines.append(f"{m['modules']} module{'s' * (m['modules'] != 1)} · {m['loc']} code line{'s' * (m['loc'] != 1)}")
    lines.append(f"Ca {m['ca']!r} · Ce {m['ce']!r} · I {m['i']!r} · A {m['a']!r} · D {m['d']!r}")
    where = zone(m["i"], m["a"], m["d"])
    if where is not None:
        lines.append(f"In the zone of {where}.")
    elif m["d"] == 0:
        lines.append("On the main sequence.")
    return lines


def _centres(charted: list[dict]) -> dict:
    """Each component's centre: its (I, A) place, fanned out in name order when it shares it."""
    places: dict = {}
    for c in charted:  # charted is in name order
        places.setdefault((c["metrics"]["i"], c["metrics"]["a"]), []).append(c["name"])
    centres = {}
    for (i, a), names in places.items():
        for k, name in enumerate(names):
            if len(names) == 1:
                centres[name] = (_x(i), _y(a))
            else:
                angle = -math.pi / 2 + 2 * math.pi * k / len(names)
                centres[name] = (_x(i) + SPREAD * math.cos(angle), _y(a) + SPREAD * math.sin(angle))
    return centres


def _svg(charted: list[dict]) -> str:
    most = max(c["metrics"]["loc"] for c in charted) or 1
    centres = _centres(charted)
    out = [f'<div class="ms-wrap"><svg id="ms-chart" width="{WIDTH}" height="{HEIGHT}" '
           f'viewBox="0 0 {WIDTH} {HEIGHT}" role="group" aria-label="Main sequence" data-panel="ms-detail">']
    pain = [(_x(0), _y(0)), (_x(0.5), _y(0)), (_x(0), _y(0.5))]
    useless = [(_x(1), _y(1)), (_x(0.5), _y(1)), (_x(1), _y(0.5))]
    for cls, corners in (("ms-pain", pain), ("ms-useless", useless)):
        out.append(f'<polygon class="{cls}" points="{" ".join(f"{_f(x)},{_f(y)}" for x, y in corners)}"/>')
    for tick in (0.25, 0.5, 0.75):
        out.append(f'<line class="ms-grid" x1="{_f(_x(tick))}" y1="{_f(_y(0))}" x2="{_f(_x(tick))}" y2="{_f(_y(1))}"/>')
        out.append(f'<line class="ms-grid" x1="{_f(_x(0))}" y1="{_f(_y(tick))}" x2="{_f(_x(1))}" y2="{_f(_y(tick))}"/>')
    out.append(f'<rect class="ms-frame" x="{LEFT}" y="{TOP}" width="{PLOT}" height="{PLOT}"/>')
    out.append(f'<line class="ms-line" x1="{_f(_x(0))}" y1="{_f(_y(1))}" x2="{_f(_x(1))}" y2="{_f(_y(0))}"/>')
    for tick in (0, 0.25, 0.5, 0.75, 1):
        label = f"{tick:g}"
        out.append(f'<text class="ms-axis" x="{_f(_x(tick))}" y="{_f(_y(0) + TICK_GAP + 8)}" text-anchor="middle">{label}</text>')
        out.append(f'<text class="ms-axis" x="{_f(_x(0) - TICK_GAP)}" y="{_f(_y(tick) + 4)}" text-anchor="end">{label}</text>')
    out.append(f'<text class="ms-title" x="{_f(_x(0.5))}" y="{HEIGHT - 10}" text-anchor="middle">Instability (I)</text>')
    out.append(f'<text class="ms-title" x="16" y="{_f(_y(0.5))}" text-anchor="middle" '
               f'transform="rotate(-90 16 {_f(_y(0.5))})">Abstractness (A)</text>')
    out.append(f'<text class="ms-zone" x="{_f(_x(0) + 8)}" y="{_f(_y(0) - 8)}">Zone of pain</text>')
    out.append(f'<text class="ms-zone" x="{_f(_x(1) - 8)}" y="{_f(_y(1) + 16)}" text-anchor="end">Zone of uselessness</text>')
    for c in sorted(charted, key=lambda c: (-c["metrics"]["loc"], c["name"])):  # small points on top
        cx, cy = centres[c["name"]]
        r = R_MIN + (R_MAX - R_MIN) * math.sqrt(c["metrics"]["loc"] / most)
        lines = _details(c)
        point = [f'<g class="p" tabindex="0" role="img" data-component="{escape(c["name"])}" '
                 f'aria-label="{escape(". ".join(lines))}">',
                 f"<title>{escape(chr(10).join(lines))}</title>",
                 f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r)}"/>']
        if len(charted) <= LABELLED:
            right = cx < _x(0.75)
            tx = cx + r + 4 if right else cx - r - 4
            point.append(f'<text x="{_f(tx)}" y="{_f(cy + 4)}" text-anchor="{"start" if right else "end"}">'
                         f"{escape(c['name'])}</text>")
        point.append("</g>")
        out.append("\n".join(point))
    out.append("</svg></div>")
    return "\n".join(out)


def _table(charted: list[dict]) -> str:
    rows = []
    for c in sorted(charted, key=lambda c: (-c["metrics"]["d"], c["name"])):
        m = c["metrics"]
        where = zone(m["i"], m["a"], m["d"]) or "—"
        cells = [f"<code>{escape(c['name'])}</code>", str(m["loc"]),
                 *(repr(m[k]) for k in ("ca", "ce", "i", "a", "d")), where]
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    head = "".join(f'<th scope="col">{h}</th>' for h in ("Component", "Code lines", "Ca", "Ce", "I", "A", "D", "Zone"))
    return ("<details>\n<summary>The chart as a table, by distance from the main sequence</summary>\n"
            f'<table class="ms-table">\n<thead><tr>{head}</tr></thead>\n<tbody>\n'
            + "\n".join(rows) + "\n</tbody>\n</table>\n</details>")
