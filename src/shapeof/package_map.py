"""The package map (SPEC FR-4.3): a treemap of components, then their modules, sized by code lines
and coloured by mean complexity, by D or by tag set.

It is SVG written here (FR-4.10), so it shows without a script. The colour toggle is three radio
buttons and CSS rules on `:has()`; the page's script only copies a module's details into a panel
on hover or focus. Every piece of text goes through html.escape."""

from html import escape

WIDTH, HEIGHT = 960, 600
UNASSIGNED = "(unassigned)"  # not a valid component name, so it cannot clash with one
HEADER, PAD = 18, 3
CHAR = 6.6  # roughly the width of one character of the labels, to decide whether a label fits
CATEGORIES = 8  # the categorical palette's hues; more tag sets than this fold into "other"
OTHER = CATEGORIES + 1

# The reference palette: ordinal blue for magnitude, eight categorical hues in their fixed order,
# and neutral greys for "none" and "other". Dark mode has its own steps.
LIGHT = {
    "seq-0": "#d0d7de", "seq-1": "#84b9f3", "seq-2": "#519ced", "seq-3": "#257de0", "seq-4": "#1b64be",
    "seq-5": "#0f4a96", "other": "#8c959f",
    "cat-1": "#257de0", "cat-2": "#f47230", "cat-3": "#00b894", "cat-4": "#f2a600", "cat-5": "#ee7fac",
    "cat-6": "#008a17", "cat-7": "#6a4ce2", "cat-8": "#ec4647",
}
DARK = {
    "seq-0": "#3d444d", "seq-1": "#9dc8f7", "seq-2": "#6aabf1", "seq-3": "#338ced", "seq-4": "#2370cd",
    "seq-5": "#1757ac", "other": "#6e7681",
    "cat-1": "#338ced", "cat-2": "#e76624", "cat-3": "#00a888", "cat-4": "#d28e05", "cat-5": "#e24d8b",
    "cat-6": "#0aac23", "cat-7": "#9887ef", "cat-8": "#eb6263",
}
DARK_INK, LIGHT_INK = "#111111", "#ffffff"  # label inks; the neutral steps use var(--fg)
SEQ_INK = {0: "var(--fg)", 1: DARK_INK, 2: DARK_INK, 3: LIGHT_INK, 4: LIGHT_INK, 5: LIGHT_INK}


def squarify(items: list[tuple[str, float]], x: float, y: float, w: float, h: float) -> dict:
    """Bruls, Huizing and van Wijk's squarified treemap: key -> (x, y, width, height), each area
    in proportion to its weight. Items are laid out largest first, ties by key, so the input
    order does not matter. Weights must be positive."""
    ordered = sorted(items, key=lambda kv: (-kv[1], kv[0]))
    total = sum(weight for _, weight in ordered)
    scale = w * h / total if total else 0
    areas = [(key, weight * scale) for key, weight in ordered]
    rects, row = {}, []

    def worst(row_areas, side):
        s = sum(row_areas)
        return max(max(side * side * a / (s * s), s * s / (side * side * a)) for a in row_areas)

    def place(row_items):
        nonlocal x, y, w, h
        s = sum(a for _, a in row_items)
        if w >= h:  # a column on the left
            width = s / h
            offset = y
            for key, a in row_items:
                rects[key] = (x, offset, width, a / width)
                offset += a / width
            x, w = x + width, w - width
        else:  # a row along the top
            height = s / w
            offset = x
            for key, a in row_items:
                rects[key] = (offset, y, a / height, height)
                offset += a / height
            y, h = y + height, h - height

    i = 0
    while i < len(areas):
        side = min(w, h)
        candidate = row + [areas[i]]
        if not row or worst([a for _, a in candidate], side) <= worst([a for _, a in row], side):
            row = candidate
            i += 1
        else:
            place(row)
            row = []
    if row:
        place(row)
    return rects


def section(doc: dict) -> str:
    """The package map's section of the page."""
    threshold = doc["findings"]["complexity_threshold"]
    complexity = {f["id"]: f["complexity"] for f in doc["functions"]}
    modules = doc["modules"]
    intro = ("<p>Each box is a component and each block in it a module, sized by its lines of code "
             "(a module with none counts as one line, so it can still be reached).</p>")
    if not modules:
        return ('<section id="package-map">\n<h2>Package map</h2>\n'
                "<p>There are no modules to map.</p>\n</section>")
    tag_class, tag_labels = _tag_sets(modules)
    facts = {m["name"]: _facts(m, complexity, threshold, tag_class) for m in modules}
    groups: dict[str, list[dict]] = {}
    for m in modules:
        groups.setdefault(m["component"] if m["component"] is not None else UNASSIGNED, []).append(m)
    empty = [c["name"] for c in doc["components"] if c["name"] not in groups]
    parts = [
        '<section id="package-map">', "<h2>Package map</h2>", intro,
        _toggle(),
        _legend("complexity", "Mean complexity of the module's functions", _complexity_steps(threshold)),
        _legend("d", "D, the distance from the main sequence", _d_steps()),
        _legend("tag", "Tag set", tag_labels),
        '<div class="map">', _svg(groups, facts, {c["name"]: i for i, c in enumerate(sorted(doc["components"], key=lambda c: c["name"]), 1)}), "</div>",
        '<div id="package-detail" class="detail" aria-live="polite" hidden>'
        "Point at or focus a module to see its details here.</div>",
    ]
    if empty:
        parts.append(f'<p class="note">No modules: {escape(", ".join(empty))}.</p>')
    parts += [_table(modules, facts), "</section>"]
    return "\n".join(parts)


def style() -> str:
    """The map's CSS: the palette, the fills of each colour mode, and the legends' switching."""
    lines = [":root {" + " ".join(f"--{k}: {v};" for k, v in LIGHT.items()) + "}",
             "@media (prefers-color-scheme: dark) { :root {" + " ".join(f"--{k}: {v};" for k, v in DARK.items()) + "} }"]
    lines += [
        "fieldset.toggle { border: 0; padding: 0; margin: .5rem 0; display: flex; flex-wrap: wrap; gap: .25rem 1rem; }",
        "fieldset.toggle legend { font-weight: 600; float: left; margin-right: .5rem; }",
        ".legend { list-style: none; padding: 0; margin: .25rem 0 .75rem; display: flex; flex-wrap: wrap; gap: .25rem 1rem; font-size: .9em; }",
        ".legend .caption { font-weight: 600; }",
        ".sw { display: inline-block; width: .9em; height: .9em; border-radius: 2px; vertical-align: -.1em; margin-right: .35em; }",
        ".legend-d, .legend-tag { display: none; }",
        "#package-map:has(#pm-colour-d:checked) .legend-complexity, #package-map:has(#pm-colour-tag:checked) .legend-complexity { display: none; }",
        "#package-map:has(#pm-colour-d:checked) .legend-d, #package-map:has(#pm-colour-tag:checked) .legend-tag { display: flex; }",
        ".map svg { display: block; width: 100%; height: auto; }",
        ".c > rect { fill: none; stroke: var(--line); stroke-width: 1; }",
        ".c-label { font-size: 12px; font-weight: 600; fill: var(--fg); }",
        ".m text { font-size: 11px; pointer-events: none; }",
        ".m:focus { outline: none; }",
        ".m:hover rect, .m:focus rect { stroke: var(--fg); stroke-width: 2; }",
        ".detail { white-space: pre-line; margin: .75rem 0; padding: .5rem .75rem; border-left: 3px solid var(--accent); }",
        ".note { color: var(--muted); }",
    ]
    for n in range(6):
        sw = f"var(--seq-{n})"
        lines.append(f".sw-seq-{n} {{ background: {sw}; }}")
        lines.append(f".m.cx-{n} rect {{ fill: {sw}; }} .m.cx-{n} text {{ fill: {SEQ_INK[n]}; }}")
        lines.append(f"#package-map:has(#pm-colour-d:checked) .m.d-{n} rect {{ fill: {sw}; }} "
                     f"#package-map:has(#pm-colour-d:checked) .m.d-{n} text {{ fill: {SEQ_INK[n]}; }}")
    tag_fills = {0: "var(--seq-0)", OTHER: "var(--other)", **{n: f"var(--cat-{n})" for n in range(1, CATEGORIES + 1)}}
    for n, fill in tag_fills.items():
        lines.append(f".sw-tg-{n} {{ background: {fill}; }}")
        lines.append(f"#package-map:has(#pm-colour-tag:checked) .m.tg-{n} rect {{ fill: {fill}; }} "
                     f"#package-map:has(#pm-colour-tag:checked) .m.tg-{n} text {{ fill: {'var(--fg)' if n == 0 else DARK_INK}; }}")
    return "\n".join(lines) + "\n"


# --- Pieces ------------------------------------------------------------------------------------


def _toggle() -> str:
    options = [("complexity", "mean complexity"), ("d", "D"), ("tag", "tag")]
    radios = "\n".join(
        f'<label><input type="radio" name="pm-colour" id="pm-colour-{mode}"{" checked" if mode == "complexity" else ""}> {label}</label>'
        for mode, label in options
    )
    return f'<fieldset class="toggle">\n<legend>Colour by</legend>\n{radios}\n</fieldset>'


def _legend(mode: str, caption: str, steps: list[tuple[str, str]]) -> str:
    items = "\n".join(f'<li><span class="sw sw-{swatch}"></span>{escape(label)}</li>' for swatch, label in steps)
    return f'<ul class="legend legend-{mode}">\n<li class="caption">{escape(caption)}:</li>\n{items}\n</ul>'


def _plain(value: float) -> str:
    """A legend's number: 2 rather than 2.0, else up to 3 decimals."""
    value = round(value, 3)
    return str(int(value)) if value == int(value) else repr(value)


def _complexity_steps(threshold: int) -> list[tuple[str, str]]:
    return [("seq-0", "no functions")] + [
        (f"seq-{n}", f"up to {_plain(threshold * n / 4)}" + (" (the threshold)" if n == 4 else ""))
        for n in range(1, 5)
    ] + [("seq-5", f"above {threshold}")]


def _d_steps() -> list[tuple[str, str]]:
    return [(f"seq-{n}", f"{_plain((n - 1) / 5)} to {_plain(n / 5)}") for n in range(1, 6)]


def _complexity_step(mean: float | None, threshold: int) -> int:
    if mean is None:
        return 0
    for n in range(1, 5):
        if mean <= threshold * n / 4:
            return n
    return 5


def _d_step(d: float) -> int:
    for n in range(1, 5):
        if d <= n / 5:
            return n
    return 5


def _tag_sets(modules: list[dict]) -> tuple[dict, list[tuple[str, str]]]:
    """Each tag set's class number, in a fixed order by the set's names, and the legend: up to
    eight sets get a hue each; with more, the first seven do and the rest are "other"."""
    sets = sorted({tuple(m["tags"]) for m in modules if m["tags"]})
    keep = sets if len(sets) <= CATEGORIES else sets[: CATEGORIES - 1]
    numbers = {s: i for i, s in enumerate(keep, 1)}
    numbers.update({s: OTHER for s in sets if s not in numbers})
    legend = [(f"tg-{numbers[s]}", " + ".join(s)) for s in keep]
    if len(keep) < len(sets):
        legend.append((f"tg-{OTHER}", "other tag sets"))
    legend.append(("tg-0", "no tag"))
    return numbers, legend


def _facts(m: dict, complexity: dict, threshold: int, tag_class: dict) -> dict:
    scores = [complexity[f] for f in m["functions"]]
    mean = sum(scores) / len(scores) if scores else None
    metrics = m["metrics"]
    component = m["component"] if m["component"] is not None else UNASSIGNED
    lines = [m["name"]]
    if m["doc"] is not None:
        lines.append(m["doc"])
    lines.append(f"Component: {component} · Tags: {', '.join(m['tags']) or 'none'}")
    count = f"{len(scores)} function{'s' * (len(scores) != 1)}" if scores else "no functions"
    size = f"{m['lines']['code']} code line{'s' * (m['lines']['code'] != 1)} · {count}"
    if mean is not None:
        size += f" · mean complexity {round(mean, 3)!r}"
    lines.append(size)
    lines.append(" · ".join(f"{k.upper() if len(k) == 1 else k.capitalize()} {metrics[k]!r}"
                            for k in ("ca", "ce", "i", "a", "d")))
    return {
        "mean": mean, "lines": lines, "component": component,
        "classes": f"m cx-{_complexity_step(mean, threshold)} d-{_d_step(metrics['d'])} tg-{tag_class.get(tuple(m['tags']), 0)}",
    }


def _f(value: float) -> str:
    return f"{value:.1f}"


def _svg(groups: dict[str, list[dict]], facts: dict, ids: dict) -> str:
    """ids: component name -> its number, for the group's id (pm-c-n), which the system map links to."""
    weight = {name: max(m["lines"]["code"], 1) for ms in groups.values() for m in ms for name in [m["name"]]}
    outer = squarify([(c, sum(weight[m["name"]] for m in ms)) for c, ms in groups.items()], 0, 0, WIDTH, HEIGHT)
    out = [f'<svg id="package-svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
           f'role="group" aria-label="Package map" data-panel="package-detail">']
    for component in sorted(outer):
        x, y, w, h = outer[component]
        header = HEADER if w > 40 and h > 2 * HEADER else 0
        anchor = f' id="pm-c-{ids[component]}"' if component in ids else ""
        out.append(f'<g class="c"{anchor} data-component="{escape(component)}">')
        out.append(f'<rect x="{_f(x + .5)}" y="{_f(y + .5)}" width="{_f(max(w - 1, .1))}" height="{_f(max(h - 1, .1))}"/>')
        if header and len(component) * CHAR + 2 * PAD < w:
            out.append(f'<text class="c-label" x="{_f(x + 2 * PAD)}" y="{_f(y + 13)}">{escape(component)}</text>')
        inner = squarify([(m["name"], weight[m["name"]]) for m in groups[component]],
                         x + PAD, y + PAD + header, max(w - 2 * PAD, .2), max(h - 2 * PAD - header, .2))
        for name in sorted(inner):
            out.append(_module(name, inner[name], facts[name]))
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


def _module(name: str, rect: tuple, facts: dict) -> str:
    x, y, w, h = rect
    inset = 1 if w > 3 and h > 3 else 0  # a 2-pixel gap between neighbours, where there is room
    title = escape("\n".join(facts["lines"]))
    label = name.rsplit(".", 1)[-1]
    parts = [
        f'<g class="{facts["classes"]}" tabindex="0" role="img" data-module="{escape(name)}" '
        f'aria-label="{escape(". ".join(facts["lines"]))}">',
        f"<title>{title}</title>",
        f'<rect x="{_f(x + inset)}" y="{_f(y + inset)}" width="{_f(max(w - 2 * inset, .1))}" '
        f'height="{_f(max(h - 2 * inset, .1))}"/>',
    ]
    if h >= 16 and len(label) * CHAR + 8 <= w:
        parts.append(f'<text x="{_f(x + 4)}" y="{_f(y + 13)}">{escape(label)}</text>')
    parts.append("</g>")
    return "\n".join(parts)


def _table(modules: list[dict], facts: dict) -> str:
    head = ("Module", "Component", "Tags", "Code lines", "Functions", "Mean complexity", "Ca", "Ce", "I", "A", "D")
    rows = []
    for m in modules:
        f = facts[m["name"]]
        mean = "—" if f["mean"] is None else repr(round(f["mean"], 3))
        cells = [f"<code>{escape(m['name'])}</code>", escape(f["component"]), escape(", ".join(m["tags"])) or "—",
                 str(m["lines"]["code"]), str(len(m["functions"])), mean,
                 *(repr(m["metrics"][k]) for k in ("ca", "ce", "i", "a", "d"))]
        rows.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    header = "".join(f'<th scope="col">{h}</th>' for h in head)
    return ("<details>\n<summary>The package map as a table</summary>\n"
            f'<table class="package-table">\n<thead><tr>{header}</tr></thead>\n<tbody>\n'
            + "\n".join(rows) + "\n</tbody>\n</table>\n</details>")
