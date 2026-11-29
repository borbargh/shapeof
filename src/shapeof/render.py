"""The page: one self-contained HTML file built from a data file (SPEC FR-4).

Every piece of text from the data goes through html.escape, and the data embedded for the page's
script is JSON with `<`, U+2028 and U+2029 written as escapes, so text from the codebase can never
open an element or close the data block. The page loads nothing: a Content-Security-Policy
forbids every fetch, and there are no URLs in it."""

import json
from html import escape

from shapeof import dataformat

VIEWS = [
    ("package-map", "Package map", "components and modules, sized by lines of code"),
    ("dependency-graph", "Dependency graph", "who imports whom, with rule-breaking and cycle edges marked"),
    ("main-sequence", "Main sequence", "each component's instability against its abstractness"),
    ("system-map", "System map", "what runs where, from the config's boxes and arrows"),
]
POLICY = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"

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
    nav = [f'<a href="#{view}">{title}</a>' for view, title, _ in VIEWS]
    sections = [
        f'<section id="{view}">\n<h2>{title}</h2>\n'
        f'<p class="placeholder">This view, {about}, comes in a later version of shapeof.</p>\n</section>'
        for view, title, about in VIEWS
    ]
    if doc["errors"]:
        nav.append(f'<a href="#errors">Errors ({len(doc["errors"])})</a>')
        sections.append(_errors(doc["errors"]))
    return "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="referrer" content="no-referrer">',
        f"<title>{name} — shapeof</title>",
        f"<style>{STYLE}</style>",
        "</head>",
        "<body>",
        f'<header id="header">\n<h1>{name}</h1>\n<p class="facts">{_facts(project, tool)}</p>\n</header>',
        f'<nav aria-label="Views">\n{chr(10).join(nav)}\n</nav>',
        "<main>",
        *sections,
        "</main>",
        f'<script type="application/json" id="shapeof-data">{_embedded(doc)}</script>',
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

    try:
        doc = json.loads(text, parse_constant=refuse)
    except ValueError as error:
        raise ValueError(f"not JSON: {error}") from error
    dataformat.check(doc)
    return doc
