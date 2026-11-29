"""The page: one self-contained HTML file built from a data file (SPEC FR-4).

Every piece of text from the data goes through html.escape, and the data embedded for the page's
script is JSON with `<`, U+2028 and U+2029 written as escapes, so text from the codebase can never
open an element or close the data block. The page loads nothing: a Content-Security-Policy
forbids every fetch, and there are no URLs in it. The page's one script runs by its sha256 hash,
never by 'unsafe-inline'."""

import base64
import hashlib
import json
from html import escape

from shapeof import (dataformat, dependency_graph, drill_down, findings_view, main_sequence, package_map,
                     system_map)

VIEWS = [
    ("package-map", "Package map"),
    ("dependency-graph", "Dependency graph"),
    ("main-sequence", "Main sequence"),
    ("system-map", "System map"),
    ("drill-down", "Drill-down"),
    ("findings", "Findings"),
]
POLICY = "default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'"

# The page's script. For each drawing that names a details panel (data-panel), it copies the
# details of the box or arrow under the pointer or the focus, already in the page as that item's
# <title>, into the panel; it writes text, never markup. No "</" may appear in it.
SCRIPT = """
"use strict";
(function () {
  var each = function (list, run) { Array.prototype.forEach.call(list, run); };

  // Details panels: the box, arrow or point under the pointer or the focus shows its <title>.
  each(document.querySelectorAll("svg[data-panel]"), function (drawing) {
    var panel = document.getElementById(drawing.getAttribute("data-panel"));
    if (!panel) { return; }
    panel.hidden = false;
    function show(event) {
      var item = event.target.closest ? event.target.closest("[tabindex]") : null;
      var title = item ? item.querySelector("title") : null;
      if (title) { panel.textContent = title.textContent; }
    }
    drawing.addEventListener("mouseover", show);
    drawing.addEventListener("focusin", show);
  });

  // Sortable tables: a button in each heading sorts by that column; ties go by the first column.
  function value(row, column, numeric) {
    var cell = row.cells[column];
    var text = cell.hasAttribute("data-value") ? cell.getAttribute("data-value") : cell.textContent;
    if (!numeric) { return text; }
    var n = parseFloat(text);
    return isNaN(n) ? -Infinity : n;
  }
  function compare(x, y) { return x < y ? -1 : (x > y ? 1 : 0); }
  each(document.querySelectorAll("table.sortable"), function (table) {
    var heads = table.tHead.rows[0].cells;
    each(heads, function (th, column) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "sort";
      while (th.firstChild) { button.appendChild(th.firstChild); }
      th.appendChild(button);
      button.addEventListener("click", function () {
        var ascending = th.getAttribute("aria-sort") !== "ascending";
        var numeric = th.getAttribute("data-type") === "number";
        var body = table.tBodies[0];
        var rows = Array.prototype.slice.call(body.rows);
        rows.sort(function (a, b) {
          var order = compare(value(a, column, numeric), value(b, column, numeric));
          if (!ascending) { order = -order; }
          return order || compare(value(a, 0, false), value(b, 0, false));
        });
        each(rows, function (row) { body.appendChild(row); });
        each(heads, function (other) { other.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", ascending ? "ascending" : "descending");
      });
    });
  });

  // A link to something inside a closed <details> opens it.
  function reveal() {
    var target = location.hash ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
    for (var node = target; node; node = node.parentElement) {
      if (node.tagName === "DETAILS") { node.open = true; }
    }
    if (target) { target.scrollIntoView(); }
  }
  window.addEventListener("hashchange", reveal);
  reveal();
})();
"""

STYLE = """
:root { color-scheme: light dark; --fg: #1f2328; --bg: #ffffff; --muted: #59636e; --line: #d1d9e0;
  --panel: #f6f8fa; --accent: #0969da; }
@media (prefers-color-scheme: dark) {
  :root { --fg: #e6edf3; --bg: #0d1117; --muted: #9198a1; --line: #3d444d; --panel: #151b23;
    --accent: #4493f8; }
}
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; color: var(--fg);
  background: var(--bg); }
header, nav, main { max-width: 72rem; margin: 0 auto; padding: 0 1.25rem; }
header { padding-top: 1.5rem; }
h1 { margin: 0 0 .25rem; font-size: 1.6rem; overflow-wrap: anywhere; }
.facts { margin: 0; color: var(--muted); }
code { font: .9em ui-monospace, SFMono-Regular, Menlo, monospace; }
main a { color: var(--accent); }
nav { display: flex; flex-wrap: wrap; gap: .5rem; padding-top: 1rem; padding-bottom: 1rem;
  border-bottom: 1px solid var(--line); }
nav a { color: var(--accent); text-decoration: none; padding: .25rem .6rem; border-radius: .4rem;
  border: 1px solid var(--line); }
nav a:hover, nav a:focus-visible { background: var(--panel); outline: 2px solid var(--accent); }
section { margin: 1.5rem 0; padding: 1rem 1.25rem; background: var(--panel); border: 1px solid var(--line);
  border-radius: .5rem; }
h2 { margin: 0 0 .5rem; font-size: 1.2rem; }
.placeholder { color: var(--muted); margin: 0; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: .35rem .6rem; border-top: 1px solid var(--line);
  overflow-wrap: anywhere; }
th { font-weight: 600; }
td.line { text-align: right; white-space: nowrap; }
"""


def render(doc: dict) -> str:
    """The page for a data-format document that has passed dataformat.check."""
    project, tool = doc["project"], doc["tool"]
    name = escape(project["name"])
    nav = [f'<a href="#{view}">{title}</a>' for view, title in VIEWS]
    sections = [package_map.section(doc), dependency_graph.section(doc), main_sequence.section(doc),
                system_map.section(doc), drill_down.section(doc), findings_view.section(doc)]
    if doc["errors"]:
        nav.append(f'<a href="#errors">Errors ({len(doc["errors"])})</a>')
        sections.append(_errors(doc["errors"]))
    return "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{POLICY.format(digest=_digest(SCRIPT))}">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="referrer" content="no-referrer">',
        f"<title>{name} — shapeof</title>",
        f"<style>{STYLE}{package_map.style()}{dependency_graph.style()}{main_sequence.style()}{system_map.style()}{drill_down.style()}{findings_view.style()}</style>",
        "</head>",
        "<body>",
        f'<header id="header">\n<h1>{name}</h1>\n<p class="facts">{_facts(project, tool)}</p>\n</header>',
        f'<nav aria-label="Views">\n{chr(10).join(nav)}\n</nav>',
        "<main>",
        *sections,
        "</main>",
        f'<script type="application/json" id="shapeof-data">{_embedded(doc)}</script>',
        f"<script>{SCRIPT}</script>",
        "</body>",
        "</html>",
        "",
    ])


def _facts(project: dict, tool: dict) -> str:
    if project["commit"] is None:
        where = "no commit (not in a git repository)"
    else:
        commit = escape(project["commit"])
        date = escape(project["date"].replace("T", " ").replace("Z", " UTC"))
        where = f'commit <code title="{commit}">{commit[:12]}</code> of {date}'
    return f"{where} · shapeof {escape(tool['version'])} · Python {escape(tool['python'])}"


def _errors(errors: list[dict]) -> str:
    rows = "\n".join(
        f'<tr>\n<td><code>{escape(e["path"])}</code></td>\n'
        f'<td class="line">{"—" if e["line"] is None else e["line"]}</td>\n<td>{escape(e["message"])}</td>\n</tr>'
        for e in errors
    )
    return (
        '<section id="errors">\n<h2>Errors</h2>\n'
        "<p>These files were left out, or only partly read; the rest of the page leaves them out too.</p>\n"
        '<table>\n<thead><tr><th scope="col">File</th><th scope="col">Line</th><th scope="col">Message</th></tr></thead>\n'
        f"<tbody>\n{rows}\n</tbody>\n</table>\n</section>"
    )


def _digest(script: str) -> str:
    """The base64 sha256 of a script's exact text, as a CSP script-src hash names it."""
    return base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")


def _embedded(doc: dict) -> str:
    """The data as JSON that is safe inside a script element: no `<`, so no `</script>` or
    `<!--`, and no U+2028 or U+2029, which older JavaScript treats as line ends."""
    text = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return text.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def load(text: str) -> dict:
    """A data file's text as a checked document; raises ValueError (a FormatError when the
    format checks reject it) with the reason."""
    def refuse(constant):
        raise ValueError(f"{constant} is not a JSON number")

    def one_value_per_key(pairs):
        found = {}
        for key, value in pairs:
            if key in found:
                raise ValueError(f"the key {key!r} appears twice in one object")
            found[key] = value
        return found

    try:
        doc = json.loads(text, parse_constant=refuse, object_pairs_hook=one_value_per_key)
    except ValueError as error:
        raise ValueError(f"not JSON: {error}") from error
    dataformat.check(doc)
    return doc
