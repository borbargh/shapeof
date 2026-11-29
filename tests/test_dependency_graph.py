"""Step 12: the dependency graph (SPEC FR-4.4, FR-4.9, FR-4.10).

The graph is SVG the renderer writes, read back as XML. The layout is layered: the graph without
its cycle closing edges is acyclic, each node sits one layer below the lowest of the nodes that
import it, and the order inside each layer comes from a fixed number of barycenter sweeps."""

import json
import random
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from shapeof import dependency_graph, render

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"
REASON = "The core never touches a device."


def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def svgs(doc: dict) -> dict:
    """svg id -> parsed SVG, for every dependency-graph SVG in the page."""
    text = render.render(doc)
    found = {}
    start = text.find('<svg id="dg-')
    while start != -1:
        end = text.index("</svg>", start) + len("</svg>")
        svg = ET.fromstring(text[start:end])
        found[svg.get("id")] = svg
        start = text.find('<svg id="dg-', end)
    return found


def nodes(svg) -> dict:
    """node name -> (group, (x, y, width, height))"""
    return {
        g.get("data-node"): (g, tuple(float(g.find("rect").get(k)) for k in ("x", "y", "width", "height")))
        for g in svg.iter("g") if g.get("class", "").split()[:1] == ["n"]
    }


def edges(svg) -> dict:
    """(from, to) -> edge group"""
    return {(g.get("data-from"), g.get("data-to")): g for g in svg.iter("g") if g.get("class", "").split()[:1] == ["e"]}


def kinds(group) -> set:
    return set(group.get("class").split()[1:])


# --- The component graph -----------------------------------------------------------------------


def test_components_are_nodes_and_imports_between_them_are_weighted_edges():
    svg = svgs(golden())["dg-components"]
    assert sorted(nodes(svg)) == ["cli", "core", "io"]
    found = edges(svg)
    assert sorted(found) == [("cli", "core"), ("core", "io"), ("io", "core")]
    for group in found.values():
        assert group.find("text").text == "1"  # each is one import line


def test_the_weight_counts_import_lines_between_the_components():
    """sprout.cli imports sprout.core.plant on two lines: weight 2. An import of a module in no
    component, or of an external one, makes no component edge."""
    doc = golden()
    doc["modules"] = [m for m in doc["modules"] if m["name"] in ("sprout.cli", "sprout.core.plant")]
    one, two = doc["modules"]
    one["imports"] = [{"module": "sprout.core.plant", "line": 3, "internal": True},
                      {"module": "sprout.core.plant", "line": 9, "internal": True},
                      {"module": "sprout", "line": 10, "internal": True},
                      {"module": "json", "line": 11, "internal": False}]
    two["imports"] = []
    doc["findings"]["cycles"], doc["findings"]["violations"] = [], []
    found = edges(svgs(doc)["dg-components"])
    assert list(found) == [("cli", "core")] and found[("cli", "core")].find("text").text == "2"


def test_wider_edges_carry_more_imports():
    widths = [dependency_graph.edge_width(w) for w in (1, 2, 4, 8, 16, 1000)]
    assert widths == sorted(widths) and widths[0] < widths[3] and widths[-1] <= 8


def test_a_rule_breaking_edge_carries_the_rule_and_a_closing_edge_the_cycle():
    found = edges(svgs(golden())["dg-components"])
    assert kinds(found[("core", "io")]) == {"rule"}
    assert kinds(found[("io", "core")]) == {"cycle"}
    assert kinds(found[("cli", "core")]) == set()
    rule_title = found[("core", "io")].find("title").text
    assert REASON in rule_title and "pure → device" in rule_title
    assert "Closes the cycle core, io." in found[("io", "core")].find("title").text


def test_rule_and_cycle_edges_differ_without_colour():
    style = render.render(golden()).split("<style>", 1)[1].split("</style>", 1)[0]
    dashes = {kind: style.split(f".e.{kind} path {{", 1)[1].split("}", 1)[0] for kind in ("rule", "cycle")}
    patterns = {kind: d.split("stroke-dasharray:", 1)[1].split(";", 1)[0].strip() for kind, d in dashes.items()}
    assert patterns["rule"] != patterns["cycle"] and "none" not in patterns.values()
    assert ".e.rule.cycle path" in style  # an edge that is both has its own pattern


def test_layers_put_importers_above_what_they_import():
    found = nodes(svgs(golden())["dg-components"])
    y = {name: box[1] for name, (_, box) in found.items()}
    assert y["cli"] < y["core"] < y["io"]  # io -> core closes the cycle, so it is not layered


def test_unassigned_modules_are_left_out_and_said_to_be():
    text = " ".join(render.render(golden()).split())
    assert "1 module in no component is left out of this graph." in text


def test_every_node_and_edge_is_focusable_with_its_details():
    svg = svgs(golden())["dg-components"]
    items = [g for g, _ in nodes(svg).values()] + list(edges(svg).values())
    for group in items:
        assert group.get("tabindex") == "0"
        assert group.find("title") is not None and group.find("title").text
        assert group.get("aria-label") == group.find("title").text.replace("\n", ". ")
    assert svg.get("data-panel") == "dg-components-detail"
    core = nodes(svg)["core"][0].find("title").text.split("\n")
    assert core[0] == "core" and core[1] == "Plants and watering schedules."


def test_nodes_do_not_overlap_and_fit_the_drawing():
    for svg in svgs(golden()).values():
        width, height = float(svg.get("width")), float(svg.get("height"))
        boxes = [box for _, box in nodes(svg).values()]
        for i, (x, y, w, h) in enumerate(boxes):
            assert 0 <= x and 0 <= y and x + w <= width and y + h <= height
            for bx, by, bw, bh in boxes[i + 1:]:
                assert x + w <= bx or bx + bw <= x or y + h <= by or by + bh <= y


def test_an_edge_that_skips_a_layer_goes_around_the_boxes_between():
    """In the lending example web imports both domain and store, and domain sits between them:
    the web -> store edge bends through a waypoint instead of crossing domain's box."""
    doc = json.loads((ROOT / "examples" / "data" / "lending.json").read_text(encoding="utf-8"))
    svg = svgs(doc)["dg-components"]
    boxes = nodes(svg)
    for (a, b), group in edges(svg).items():
        points = [tuple(float(v) for v in p.split(",")) for p in group.find("path").get("d")[1:].split(" L")]
        assert (len(points) > 2) == ((a, b) == ("web", "store"))
        for name, (_, (x, y, w, h)) in boxes.items():
            if name in (a, b):
                continue
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                for k in range(101):  # sample the segment; none of it may be inside the box
                    px, py = x0 + (x1 - x0) * k / 100, y0 + (y1 - y0) * k / 100
                    assert not (x < px < x + w and y < py < y + h), (a, b, name)


# --- Module level, inside each component --------------------------------------------------------


def test_each_component_has_its_module_graph_in_a_details_element():
    text = render.render(golden())
    found = svgs(golden())
    assert sorted(found) == ["dg-components", "dg-module-1", "dg-module-2", "dg-module-3"]
    for i, name in enumerate(["cli", "core", "io"], 1):
        assert f'<details class="dg-inside" id="dg-inside-{i}">' in text
        assert sorted(nodes(found[f"dg-module-{i}"])) == sorted(
            m["name"] for m in golden()["modules"] if m["component"] == name)
    core = edges(found["dg-module-2"])
    assert list(core) == [("sprout.core.schedule", "sprout.core.plant")]
    assert edges(found["dg-module-3"]) == {}  # pump imports schedule, which is outside io


def test_module_level_marks_rule_breaking_and_closing_edges_inside_the_component():
    doc = golden()
    for m in doc["modules"]:  # put the pump into core, so the schedule <-> pump cycle is inside it
        if m["name"] == "sprout.io.pump":
            m["component"] = "core"
    found = edges(svgs(doc)["dg-module-2"])
    assert kinds(found[("sprout.core.schedule", "sprout.io.pump")]) == {"rule"}
    assert kinds(found[("sprout.io.pump", "sprout.core.schedule")]) == {"cycle"}


# --- The table view (FR-4.9) -------------------------------------------------------------------


def test_the_edges_are_also_a_table():
    text = render.render(golden())
    table = text.split('<table class="dg-table" id="dg-components-table">', 1)[1].split("</table>", 1)[0]
    rows = [" ".join(r.split()) for r in table.split("<tbody>", 1)[1].split("<tr>")[1:]]
    assert len(rows) == 3
    assert "core" in rows[1] and "io" in rows[1] and REASON in rows[1]
    assert "closes a cycle" in rows[2]


# --- The layout --------------------------------------------------------------------------------


def test_longest_path_layers_without_the_closing_edges():
    layers = dependency_graph.layers(["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("a", "c"), ("c", "a"), ("d", "c")], {("c", "a")})
    assert layers == [["a", "d"], ["b"], ["c"]]


def test_the_datas_closing_edge_is_the_one_set_aside():
    """For a <-> b a search from a would set aside b -> a; the data names a -> b (as a search from
    b would), and the layout follows the data, so b is on top."""
    assert dependency_graph.layers(["a", "b"], [("a", "b"), ("b", "a")], {("a", "b")}) == [["b"], ["a"]]
    assert dependency_graph.layers(["a", "b"], [("a", "b"), ("b", "a")], set()) == [["a"], ["b"]]


def test_barycenter_sweeps_untangle_a_crossing():
    """a -> y and b -> x cross in name order; one sweep puts y before x."""
    assert dependency_graph.layers(["a", "b", "x", "y"], [("a", "y"), ("b", "x")], set()) == [["a", "b"], ["y", "x"]]


def test_a_cycle_the_data_does_not_close_is_still_broken():
    """If the data's closing edges miss a cycle, the back edges of a sorted search break it, so
    the layout never loops; those edges are drawn but not marked as closing a cycle."""
    layers = dependency_graph.layers(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")], set())
    assert layers == [["a"], ["b"], ["c"]]
    doc = golden()
    doc["findings"]["cycles"] = []
    found = edges(svgs(doc)["dg-components"])
    assert kinds(found[("io", "core")]) == set()


def test_the_layout_ignores_the_input_order():
    names = [f"n{i}" for i in range(12)]
    rng = random.Random(12)
    links = sorted({(rng.choice(names), rng.choice(names)) for _ in range(30)} - {(n, n) for n in names})
    expected = dependency_graph.layers(names, links, set())
    for _ in range(20):
        assert dependency_graph.layers(rng.sample(names, len(names)), rng.sample(links, len(links)), set()) == expected


# --- Text from the codebase stays text ---------------------------------------------------------


HOSTILE = "<script>alert('x')</script> </script><!-- & \"q\" 'a' \u2028 end"


def test_names_and_reasons_never_become_markup_in_the_graph():
    doc = golden()
    doc["components"][1]["name"] = "core" + HOSTILE  # still sorts between cli and io
    for m in doc["modules"]:
        if m["component"] == "core":
            m["component"] = "core" + HOSTILE
    doc["findings"]["violations"][0]["reason"] = HOSTILE
    doc["findings"]["cycles"][0]["members"] = ["core" + HOSTILE, "io"]
    doc["findings"]["cycles"][0]["closing"] = [{"from": "io", "to": "core" + HOSTILE}]
    found = svgs(doc)  # every SVG still parses
    graph = found["dg-components"]
    assert "core" + HOSTILE in nodes(graph)
    rule = edges(graph)[("core" + HOSTILE, "io")]
    assert HOSTILE in rule.find("title").text
    assert render.render(doc).count("<script") == 2
