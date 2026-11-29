"""Step 14: the system map (SPEC FR-4.2, FR-4.9, FR-4.10).

The map is SVG the renderer writes, read back as XML. It is laid out like the dependency graph;
a box is a link to its entry in the list below, which links each component into the package map.
"""

import json
import random
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import pytest

from shapeof import dataformat, render, system_map

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"


def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def svg_of(doc: dict) -> ET.Element:
    text = render.render(doc)
    start = text.index('<svg id="sm-chart"')
    return ET.fromstring(text[start:text.index("</svg>", start) + len("</svg>")])


def boxes(svg) -> dict:
    """box id -> (link element, (x, y, w, h))"""
    return {a.get("data-box"): (a, tuple(float(a.find("rect").get(k)) for k in ("x", "y", "width", "height")))
            for a in svg.iter("a") if a.get("class") == "b"}


def arrows(svg) -> dict:
    return {(g.get("data-from"), g.get("data-to")): g for g in svg.iter("g") if g.get("class") == "a"}


class Ids(HTMLParser):
    """Every id in the page, and every link's target."""

    def __init__(self, text):
        super().__init__()
        self.ids, self.hrefs = set(), []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])


def with_system(boxes_, arrows_) -> dict:
    doc = golden()
    doc["system"] = {"boxes": boxes_, "arrows": arrows_}
    return doc


def box(box_id, label=None, kind="service", description=None, components=()):
    return {"id": box_id, "label": label or box_id.title(), "kind": kind, "description": description,
            "components": list(components)}


# --- The map -----------------------------------------------------------------------------------


def test_the_boxes_and_the_arrow_of_the_golden_config():
    svg = svg_of(golden())
    found = boxes(svg)
    assert sorted(found) == ["pi", "sensor"]
    assert found["pi"][1][1] < found["sensor"][1][1]  # pi -> sensor: pi above
    texts = {b: [t.text for t in a.iter("text")] for b, (a, _) in found.items()}
    assert texts == {"pi": ["Garden computer", "machine"], "sensor": ["Soil sensor", "external"]}
    (edge,) = arrows(svg).values()
    assert (edge.get("data-from"), edge.get("data-to")) == ("pi", "sensor")
    assert edge.find("text").text == "I2C"


def test_a_box_tells_its_kind_description_and_components():
    found = boxes(svg_of(golden()))
    assert found["sensor"][0].find("title").text.split("\n") == [
        "Soil sensor", "Kind: external", "Reports soil moisture.", "Components: none"]
    assert found["pi"][0].find("title").text.split("\n")[-1] == "Components: cli, core, io"
    assert found["sensor"][0].get("data-kind") == "external"  # drawn dashed (CSS)
    for link, _ in found.values():
        assert link.get("tabindex") == "0"
        assert link.get("aria-label") == link.find("title").text.replace("\n", ". ")


def test_a_box_opens_its_components_which_link_into_the_package_map():
    text = render.render(golden())
    page = Ids(text)
    found = boxes(svg_of(golden()))
    target = found["pi"][0].get("href")
    assert target.startswith("#sm-box-") and target[1:] in page.ids
    entry = text.split(f'<li id="{target[1:]}">', 1)[1].split("</li>", 1)[0]
    assert "Garden computer" in entry and "(machine)" in entry
    for name in ("cli", "core", "io"):
        assert f">{name}</a>" in entry
    component_links = [h for h in page.hrefs if h.startswith("#pm-c-")]
    assert component_links and all(h[1:] in page.ids for h in component_links)  # every link lands


def test_several_labels_between_two_boxes_share_one_arrow_and_a_box_may_point_at_itself():
    doc = with_system([box("app"), box("db", kind="store")],
                      [{"from": "app", "to": "db", "label": "SQL"}, {"from": "app", "to": "db", "label": "backup"},
                       {"from": "app", "to": "app", "label": "cron"}])
    svg = svg_of(doc)
    found = arrows(svg)
    assert sorted(found) == [("app", "app"), ("app", "db")]
    assert found[("app", "db")].find("text").text == "SQL, backup"
    assert found[("app", "app")].find("path").get("d").count("C") == 1  # a loop on the box's side
    width = float(svg.get("width"))
    (x, _, w, _) = boxes(svg)["app"][1]
    assert x + w + system_map.LOOP <= width


def test_boxes_fit_and_do_not_overlap():
    doc = with_system([box(f"b{i}") for i in range(5)],
                      [{"from": f"b{i}", "to": f"b{j}", "label": "x"} for i, j in [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (0, 4)]])
    svg = svg_of(doc)
    width, height = float(svg.get("width")), float(svg.get("height"))
    found = [b for _, b in boxes(svg).values()]
    for i, (x, y, w, h) in enumerate(found):
        assert 0 <= x and 0 <= y and x + w <= width and y + h <= height
        for bx, by, bw, bh in found[i + 1:]:
            assert x + w <= bx or bx + bw <= x or y + h <= by or by + bh <= y


def test_long_labels_are_cut_in_the_drawing_and_whole_in_the_details():
    long = "A box with a label far too long to fit"
    svg = svg_of(with_system([box("x", label=long)], []))
    link, _ = boxes(svg)["x"]
    assert link.find("text").text == long[: system_map.LABEL_MAX - 1] + "…"
    assert link.find("title").text.split("\n")[0] == long


def test_a_description_ends_with_one_full_stop():
    text = render.render(golden())
    assert "Reports soil moisture. Components: none." in text
    assert "(machine)</span>. Components:" in text


def test_no_boxes_means_no_map():
    text = render.render(with_system([], []))
    assert '<svg id="sm-chart"' not in text and "The config draws no system map." in text


def test_the_arrows_are_also_a_table():
    table = render.render(golden()).split('<table class="sm-table">', 1)[1].split("</table>", 1)[0]
    assert "<td>Garden computer</td><td>Soil sensor</td><td>I2C</td>" in table


def test_the_map_ignores_the_order_of_boxes_and_arrows():
    bs = [box(f"b{i}", components=[]) for i in range(6)]
    arr = [{"from": f"b{i}", "to": f"b{(i * 3 + 1) % 6}", "label": f"l{i}"} for i in range(6)]
    expected = system_map.section(with_system(bs, arr))
    rng = random.Random(14)
    for _ in range(10):
        assert system_map.section(with_system(rng.sample(bs, 6), rng.sample(arr, 6))) == expected


# --- The format check refuses what the map would follow -----------------------------------------


@pytest.mark.parametrize(("change", "message"), [
    (lambda d: d["system"]["boxes"][0]["components"].append("nowhere"), "lists component 'nowhere'"),
    (lambda d: d["system"]["arrows"][0].update({"to": "moon"}), "names 'moon'"),
], ids=["box-component", "arrow-end"])
def test_check_refuses_a_box_or_arrow_naming_what_is_not_there(change, message):
    doc = golden()
    change(doc)
    with pytest.raises(dataformat.FormatError, match=message):
        dataformat.check(doc)


# --- Text from the config stays text -----------------------------------------------------------


HOSTILE = "<script>alert('x')</script> </script><!-- & \"q\" 'a' end" + chr(0x2028)


def test_labels_kinds_and_descriptions_never_become_markup():
    doc = with_system([box("app", label=HOSTILE, kind=HOSTILE, description=HOSTILE, components=["core"])],
                      [{"from": "app", "to": "app", "label": HOSTILE}])
    svg = svg_of(doc)  # still well formed
    link, _ = boxes(svg)["app"]
    assert link.find("title").text.split("\n")[:3] == [HOSTILE, "Kind: " + HOSTILE, HOSTILE]
    assert arrows(svg)[("app", "app")].find("title").text.split("\n")[1] == HOSTILE
    assert render.render(doc).count("<script") == 2
