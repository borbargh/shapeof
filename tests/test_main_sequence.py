"""Step 13: the main-sequence chart (SPEC FR-4.5, FR-4.9, FR-4.10).

The chart is SVG the renderer writes, read back as XML. The plot is PLOT pixels square with its
top-left corner at (LEFT, TOP), so a point at instability I and abstractness A is drawn at
(LEFT + PLOT I, TOP + PLOT (1 - A)).
"""

import json
import math
import random
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from shapeof import main_sequence, render

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"


def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def svg_of(doc: dict) -> ET.Element:
    text = render.render(doc)
    start = text.index('<svg id="ms-chart"')
    return ET.fromstring(text[start:text.index("</svg>", start) + len("</svg>")])


def points(svg) -> dict:
    """component -> (group, (cx, cy, r))"""
    return {
        g.get("data-component"): (g, tuple(float(g.find("circle").get(k)) for k in ("cx", "cy", "r")))
        for g in svg.iter("g") if g.get("class", "").split()[:1] == ["p"]
    }


def at(i: float, a: float) -> tuple[float, float]:
    ms = main_sequence
    return ms.LEFT + ms.PLOT * i, ms.TOP + ms.PLOT * (1 - a)


def test_every_point_fits_the_drawing_and_no_point_can_hide_a_tick_label():
    doc = with_components(*(component(n, i, a, 0.0, 100) for n, i, a in
                            [("c00", 0.0, 0.0), ("c11", 1.0, 1.0), ("c10", 1.0, 0.0), ("c01", 0.0, 1.0)]))
    svg = svg_of(doc)
    width, height = float(svg.get("width")), float(svg.get("height"))
    for _, (cx, cy, r) in points(svg).values():
        assert r <= cx and cx + r <= width and r <= cy and cy + r <= height
    ticks = [t for t in svg.iter("text") if t.get("class") == "ms-axis"]
    x0, y0 = at(0, 0)
    for t in ticks:
        x, y = float(t.get("x")), float(t.get("y"))
        assert y - 10 > y0 + main_sequence.R_MAX or x < x0 - main_sequence.R_MAX


def component(name, i, a, d, loc, modules=1):
    return {"name": name, "description": None, "modules": [],
            "metrics": {"ca": 1, "ce": 1, "i": i, "a": a, "d": d, "loc": loc, "modules": modules,
                        "classes": 0, "functions": 0, "complexity_mean": 0.0, "complexity_max": 0}}


def with_components(*components) -> dict:
    """The golden data with these components instead, and its modules in none of them."""
    doc = golden()
    doc["components"] = sorted(components, key=lambda c: c["name"])
    for m in doc["modules"]:
        m["component"] = None
    return doc


# --- The points --------------------------------------------------------------------------------


def test_each_component_is_a_point_at_its_i_and_a():
    """cli: I 1.0, A 0.0; core: I 0.333, A 0.5; io: I 0.5, A 0.0 (golden.json)."""
    found = points(svg_of(golden()))
    assert sorted(found) == ["cli", "core", "io"]
    for name, (i, a) in {"cli": (1.0, 0.0), "core": (0.333, 0.5), "io": (0.5, 0.0)}.items():
        cx, cy, _ = found[name][1]
        assert (cx, cy) == pytest.approx(at(i, a), abs=0.05)


def test_the_point_size_follows_the_code_lines():
    """The area grows with loc: core 22 lines, cli 5, io 4."""
    found = points(svg_of(golden()))
    r = {name: box[2] for name, (_, box) in found.items()}
    assert r["core"] > r["cli"] > r["io"] >= main_sequence.R_MIN
    assert max(r.values()) <= main_sequence.R_MAX


def test_each_point_is_focusable_and_tells_its_numbers():
    found = points(svg_of(golden()))
    for group, _ in found.values():
        assert group.get("tabindex") == "0"
        assert group.get("aria-label") == group.find("title").text.replace("\n", ". ")
    assert found["io"][0].find("title").text.split("\n") == [
        "io", "3 modules · 4 code lines", "Ca 1 · Ce 1 · I 0.5 · A 0.0 · D 0.5", "In the zone of pain.",
    ]
    assert found["cli"][0].find("title").text.split("\n")[-1] == "On the main sequence."


def test_points_at_the_same_place_are_spread_so_each_can_be_reached():
    """Three components at I 0, A 0 are fanned out around that spot, in name order; a fourth
    elsewhere stays put."""
    doc = with_components(component("a", 0.0, 0.0, 1.0, 10), component("b", 0.0, 0.0, 1.0, 10),
                          component("c", 0.0, 0.0, 1.0, 10), component("d", 0.5, 0.5, 0.0, 10))
    found = points(svg_of(doc))
    centres = {name: box[:2] for name, (_, box) in found.items()}
    assert centres["d"] == pytest.approx(at(0.5, 0.5))
    spot = at(0.0, 0.0)
    spread = [centres[n] for n in "abc"]
    for i, (x, y) in enumerate(spread):
        assert math.dist((x, y), spot) == pytest.approx(main_sequence.SPREAD, abs=0.1)
        for other in spread[i + 1:]:
            assert math.dist((x, y), other) > 2 * main_sequence.SPREAD * math.sin(math.pi / 3) - 0.2
    assert all(found[n][0].get("tabindex") == "0" for n in "abcd")


def test_bigger_points_are_drawn_first_so_smaller_ones_stay_on_top():
    doc = with_components(component("a-small", 0.5, 0.5, 0.0, 1), component("z-big", 0.5, 0.5, 0.0, 1000))
    order = [g.get("data-component") for g in svg_of(doc).iter("g") if g.get("class", "").split()[:1] == ["p"]]
    assert order == ["z-big", "a-small"]  # by size, not by name


def test_components_without_modules_are_left_out_and_named():
    doc = golden()
    doc["components"].append(component("zz-empty", 0.0, 0.0, 1.0, 0, modules=0))
    assert "zz-empty" not in points(svg_of(doc))
    assert "Left out, with no modules: zz-empty." in " ".join(render.render(doc).split())


def test_no_components_with_modules_means_no_chart():
    doc = with_components(component("lonely", 0.0, 0.0, 1.0, 0, modules=0))
    text = render.render(doc)
    assert '<svg id="ms-chart"' not in text and "There are no components with modules to chart." in text


# --- The frame ---------------------------------------------------------------------------------


def test_the_main_sequence_and_both_zones_are_drawn():
    svg = svg_of(golden())
    (line,) = [e for e in svg.iter("line") if e.get("class") == "ms-line"]
    assert (float(line.get("x1")), float(line.get("y1")), float(line.get("x2")), float(line.get("y2"))) == (
        *at(0, 1), *at(1, 0))
    zones = {p.get("class"): p.get("points") for p in svg.iter("polygon")}
    # pain: I + A <= 0.5, the corner at (0, 0); uselessness: I + A >= 1.5, the corner at (1, 1)
    pain = [tuple(float(v) for v in xy.split(",")) for xy in zones["ms-pain"].split()]
    useless = [tuple(float(v) for v in xy.split(",")) for xy in zones["ms-useless"].split()]
    assert sorted(pain) == sorted([at(0, 0), at(0.5, 0), at(0, 0.5)])
    assert sorted(useless) == sorted([at(1, 1), at(0.5, 1), at(1, 0.5)])
    labels = " ".join(t.text or "" for t in svg.iter("text"))
    assert "Zone of pain" in labels and "Zone of uselessness" in labels
    assert "Instability (I)" in labels and "Abstractness (A)" in labels


def test_zones_by_d_and_side():
    assert main_sequence.zone(0.0, 0.0, 1.0) == "pain"
    assert main_sequence.zone(0.25, 0.25, 0.5) == "pain"  # on the zone's edge: in it
    assert main_sequence.zone(1.0, 1.0, 1.0) == "uselessness"
    assert main_sequence.zone(0.75, 0.75, 0.5) == "uselessness"
    assert main_sequence.zone(0.3, 0.3, 0.4) is None
    assert main_sequence.zone(0.5, 0.5, 0.0) is None


# --- The table (FR-4.9) ------------------------------------------------------------------------


def test_the_table_is_sorted_by_d_descending_then_by_name():
    doc = with_components(component("b", 0.0, 0.5, 0.5, 3), component("a", 0.5, 0.0, 0.5, 3),
                          component("c", 1.0, 0.0, 0.0, 3), component("d", 0.0, 0.0, 1.0, 3))
    table = render.render(doc).split('<table class="ms-table">', 1)[1].split("</table>", 1)[0]
    rows = table.split("<tbody>", 1)[1].split("<tr>")[1:]
    assert [r.split("<code>", 1)[1].split("</code>", 1)[0] for r in rows] == ["d", "a", "b", "c"]
    assert "pain" in rows[0] and "—" in rows[3]


# --- Determinism -------------------------------------------------------------------------------


def test_the_chart_ignores_the_order_of_the_components():
    comps = [component(n, random.Random(n).choice([0.0, 0.5]), 0.0, 0.5, 5) for n in "abcdefgh"]
    doc = with_components(*comps)
    expected = main_sequence.section(doc)
    rng = random.Random(13)
    for _ in range(10):
        doc["components"] = rng.sample(comps, len(comps))  # section() is given them out of order
        assert main_sequence.section(doc) == expected


# --- Text from the codebase stays text ---------------------------------------------------------


HOSTILE = "<script>alert('x')</script> </script><!-- & \"q\" 'a' \u2028 end"


def test_names_never_become_markup_in_the_chart():
    doc = golden()
    doc["components"][1]["name"] = "core" + HOSTILE
    for m in doc["modules"]:
        if m["component"] == "core":
            m["component"] = "core" + HOSTILE
    found = points(svg_of(doc))  # still well formed
    group, _ = found["core" + HOSTILE]
    assert group.find("title").text.split("\n")[0] == "core" + HOSTILE
    assert render.render(doc).count("<script") == 2
