"""SO-7: the rendered page, opened from disk in a real headless browser with the network off,
makes no request, breaks no Content-Security-Policy rule, shows every view, lets the keyboard
reach a module, an edge, a point and a box with their details in a panel, and its tables hold
the same numbers as the data file.

This group needs Playwright and a browser, which shapeof itself never depends on: install them
with `pip install -e '.[dev,browser]'` and `python -m playwright install chromium` (or let it use
an installed Google Chrome). Without them every test here is skipped, with the reason shown
(pytest runs with -rs). CI runs this group in its own job with SHAPEOF_REQUIRE_BROWSER=1, where a
missing browser is a failure, not a skip.
"""

import json
import os
from pathlib import Path

import pytest

REQUIRED = os.environ.get("SHAPEOF_REQUIRE_BROWSER") == "1"
try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:
    if REQUIRED:
        raise
    pytest.skip("Playwright is not installed: pip install -e '.[dev,browser]'", allow_module_level=True)

from shapeof import render

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"

WATCH = """
window.__csp = [];
document.addEventListener("securitypolicyviolation", function (e) {
  window.__csp.push(e.violatedDirective + " " + e.blockedURI);
});
"""

FOCUSED = """() => {
  const el = document.activeElement;
  const drawing = el && el.closest ? el.closest("svg[data-panel]") : null;
  if (!drawing) { return null; }
  const panel = document.getElementById(drawing.getAttribute("data-panel"));
  const title = el.querySelector("title");
  return {kind: (el.getAttribute("class") || "").split(" ")[0], drawing: drawing.id,
          title: title ? title.textContent : null, panel: panel.textContent, hidden: panel.hidden};
}"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        problems = []
        for options in ({}, {"channel": "chrome"}):  # Playwright's Chromium, else an installed Chrome
            try:
                launched = p.chromium.launch(**options)
                break
            except Error as error:
                problems.append(str(error).strip().splitlines()[0])
        else:
            if REQUIRED:
                pytest.fail("no browser could start: " + " / ".join(problems))
            pytest.skip("no browser Playwright can start (python -m playwright install chromium): " + problems[0])
        yield launched
        launched.close()


@pytest.fixture(scope="module")
def doc():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


@pytest.fixture()
def opened(browser, doc, tmp_path):
    """The golden page, opened from disk with the network off: (page, its URL, the requests it
    made, the console errors and page errors it raised)."""
    view = tmp_path / "view.html"
    view.write_text(render.render(doc), encoding="utf-8")
    context = browser.new_context(offline=True)
    context.add_init_script(WATCH)
    page = context.new_page()
    requests, errors = [], []
    page.on("request", lambda r: requests.append(r.url))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    url = view.as_uri()
    page.goto(url)
    page.wait_for_load_state("load")
    yield page, url, requests, errors
    context.close()


def test_the_page_makes_no_request_and_breaks_no_policy(opened):
    page, url, requests, errors = opened
    page.hover("#package-svg .m")  # run the script once, too
    assert requests == [url]
    assert page.evaluate("window.__csp") == []
    assert errors == []


def test_every_view_is_drawn(opened):
    page, *_ = opened
    for selector in ("#package-svg", "#dg-components", "#ms-chart", "#sm-chart"):
        shape = page.locator(selector).bounding_box()
        assert shape and shape["width"] > 100 and shape["height"] > 100, selector


def test_the_keyboard_reaches_a_module_an_edge_a_point_and_a_box_and_fills_the_panel(opened):
    page, *_ = opened
    wanted = {"m": "package-svg", "e": "dg-components", "p": "ms-chart", "b": "sm-chart"}
    reached = {}
    for _ in range(300):
        page.keyboard.press("Tab")
        focus = page.evaluate(FOCUSED)
        if focus and focus["kind"] in wanted and focus["drawing"] == wanted[focus["kind"]]:
            assert focus["hidden"] is False
            assert focus["title"] and focus["panel"] == focus["title"], focus
            reached.setdefault(focus["kind"], focus["title"].split("\n")[0])
        if len(reached) == len(wanted):
            break
    assert sorted(reached) == sorted(wanted), reached


def test_pointing_at_a_module_fills_the_panel(opened):
    page, *_ = opened
    page.hover('#package-svg .m[data-module="sprout.core.schedule"]')
    assert page.text_content("#package-detail").startswith("sprout.core.schedule\nWhen to water.")


def test_selecting_a_box_opens_its_components(opened):
    page, *_ = opened
    page.click('#sm-chart .b[data-box="pi"]')
    assert page.evaluate("location.hash") == "#sm-box-1"
    entry = page.locator("#sm-box-1")
    assert entry.is_visible() and [a.text_content() for a in entry.locator("a").all()] == ["cli", "core", "io"]


def rows(page, selector):
    return page.eval_on_selector_all(f"{selector} tbody tr",
                                     "rows => rows.map(r => Array.from(r.cells, c => c.textContent.trim()))")


def test_the_tables_hold_the_numbers_of_the_data_file(opened, doc):
    page, *_ = opened
    modules = rows(page, ".package-table")
    assert [r[0] for r in modules] == [m["name"] for m in doc["modules"]]
    for row, m in zip(modules, doc["modules"]):
        assert row[3] == str(m["lines"]["code"]) and row[4] == str(len(m["functions"]))
        assert row[6:] == [repr(m["metrics"][k]) for k in ("ca", "ce", "i", "a", "d")]
    components = {r[0]: r for r in rows(page, ".ms-table")}
    for c in doc["components"]:
        m = c["metrics"]
        assert components[c["name"]][1:7] == [str(m["loc"]), *(repr(m[k]) for k in ("ca", "ce", "i", "a", "d"))]
    component_of = {m["name"]: m["component"] for m in doc["modules"]}
    lines: dict = {}
    for m in doc["modules"]:
        for i in m["imports"]:
            a, b = component_of[m["name"]], component_of.get(i["module"])
            if i["internal"] and a and b and a != b:
                lines[(a, b)] = lines.get((a, b), 0) + 1
    edges = {(r[0], r[1]): int(r[2]) for r in rows(page, "#dg-components-table")}
    assert edges == lines


def column(page, table):
    return page.eval_on_selector_all(f"{table} tbody tr", "rows => rows.map(r => r.cells[0].textContent.trim())")


def test_a_column_sorts_by_click_and_by_keyboard(opened):
    page, *_ = opened
    page.click("#dd-c-2 > summary")  # core
    table = "#dd-c-2 table.dd-modules"
    heads = page.locator(f"{table} th")
    heads.nth(1).locator("button").click()  # Code lines: 0, 7, 15
    assert column(page, table) == ["sprout.core", "sprout.core.plant", "sprout.core.schedule"]
    assert heads.nth(1).get_attribute("aria-sort") == "ascending" and heads.nth(0).get_attribute("aria-sort") is None
    heads.nth(1).locator("button").click()
    assert column(page, table) == ["sprout.core.schedule", "sprout.core.plant", "sprout.core"]
    assert heads.nth(1).get_attribute("aria-sort") == "descending"
    heads.nth(3).locator("button").focus()  # Mean complexity, by keyboard: none (—) first, then 1.0, 4.5
    page.keyboard.press("Enter")
    assert column(page, table) == ["sprout.core", "sprout.core.plant", "sprout.core.schedule"]
    page.keyboard.press("Space")
    assert column(page, table) == ["sprout.core.schedule", "sprout.core.plant", "sprout.core"]


def test_ties_are_broken_by_the_first_column(opened):
    page, *_ = opened
    table = "#findings table.findings-largest"
    button = page.locator(f"{table} th").nth(2).locator("button")  # Code lines, shown descending
    button.click()
    assert column(page, table) == ["sprout", "sprout.core", "sprout.io", "sprout.io.thermomètre",
                                   "sprout.io.pump", "sprout.cli", "sprout.core.plant", "sprout.core.schedule"]
    button.click()
    assert column(page, table) == ["sprout.core.schedule", "sprout.core.plant", "sprout.cli", "sprout.io.pump",
                                   "sprout.io.thermomètre", "sprout", "sprout.core", "sprout.io"]


def test_every_findings_link_lands_on_a_visible_place(opened):
    page, *_ = opened
    links = page.locator("#findings a")
    hrefs = [links.nth(i).get_attribute("href") for i in range(links.count())]
    assert len(hrefs) >= 10
    for i, href in enumerate(hrefs):
        page.locator("#findings a").nth(i).click()
        assert page.evaluate("location.hash") == href
        assert page.locator(href).first.is_visible(), href
