"""Step 11: the package map (SPEC FR-4.3, FR-4.9, FR-4.10).

The map is SVG the renderer writes, so it is read back as XML (which also checks it is well
formed) and its geometry is checked: every module inside its component, nothing overlapping,
and each area in proportion to its code lines."""

import json
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import pytest

from shapeof import package_map, render

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"
SVG = ""  # inline SVG in HTML needs no namespace, so the page holds no URL at all


def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def svg_of(doc: dict) -> ET.Element:
    text = render.render(doc)
    start = text.index('<svg id="package-svg"')
    return ET.fromstring(text[start:text.index("</svg>", start) + len("</svg>")])


def box(rect: ET.Element) -> tuple[float, float, float, float]:
    return tuple(float(rect.get(k)) for k in ("x", "y", "width", "height"))


def components(svg) -> dict:
    """component name -> (its box, {module name: (module group, module box)})"""
    found = {}
    for group in svg.iter(f"{SVG}g"):
        if group.get("class") == "c":
            modules = {
                m.get("data-module"): (m, box(m.find(f"{SVG}rect")))
                for m in group.iter(f"{SVG}g") if "m" in m.get("class", "").split()
            }
            found[group.get("data-component")] = (box(group.find(f"{SVG}rect")), modules)
    return found


def classes(group) -> dict:
    """{"cx": n, "d": n, "tg": n} from a module group's classes."""
    return {c.rsplit("-", 1)[0]: int(c.rsplit("-", 1)[1]) for c in group.get("class").split() if "-" in c}


# --- What is drawn -----------------------------------------------------------------------------


def test_components_hold_their_modules_and_unassigned_ones_have_a_group():
    found = components(svg_of(golden()))
    assert {name: sorted(mods) for name, (_, mods) in found.items()} == {
        "cli": ["sprout.cli"],
        "core": ["sprout.core", "sprout.core.plant", "sprout.core.schedule"],
        "io": ["sprout.io", "sprout.io.pump", "sprout.io.thermomètre"],
        "(unassigned)": ["sprout"],
    }


def test_every_module_lies_inside_its_component_and_nothing_overlaps():
    found = components(svg_of(golden()))
    boxes = []
    for outer, mods in found.values():
        ox, oy, ow, oh = outer
        assert ox >= 0 and oy >= 0 and ox + ow <= 960.05 and oy + oh <= 600.05
        for _, (x, y, w, h) in mods.values():
            assert w > 0 and h > 0
            assert ox - 0.05 <= x and oy - 0.05 <= y and x + w <= ox + ow + 0.05 and y + h <= oy + oh + 0.05
            boxes.append((x, y, w, h))
    for i, (ax, ay, aw, ah) in enumerate(boxes):
        for bx, by, bw, bh in boxes[i + 1:]:
            overlap_w = min(ax + aw, bx + bw) - max(ax, bx)
            overlap_h = min(ay + ah, by + bh) - max(ay, by)
            assert overlap_w <= 0.1 or overlap_h <= 0.1


def test_areas_follow_code_lines_with_one_line_for_an_empty_module():
    """Within a component, each module's share of the drawn area is its share of the lines (a
    module with no code counts as 1, so it can still be reached)."""
    doc = golden()
    lines = {m["name"]: max(m["lines"]["code"], 1) for m in doc["modules"]}
    for _, mods in components(svg_of(doc)).values():
        if len(mods) < 2:
            continue
        total_area = sum(w * h for _, (_, _, w, h) in mods.values())
        total_lines = sum(lines[name] for name in mods)
        for name, (_, (_, _, w, h)) in mods.items():
            # the 2-pixel gaps between rectangles shave a little off each; allow for them
            assert w * h / total_area == pytest.approx(lines[name] / total_lines, abs=0.06)


def test_components_with_no_modules_are_named_below_the_map():
    doc = golden()
    doc["components"].append({"name": "zz-empty", "description": None, "modules": [],
                              "metrics": doc["components"][0]["metrics"]})
    text = render.render(doc)
    assert "zz-empty" not in components(svg_of(doc))
    assert "No modules: zz-empty" in " ".join(text.split())


def test_a_project_without_modules_says_so():
    doc = golden()
    doc["modules"], doc["classes"], doc["functions"] = [], [], []
    for c in doc["components"]:
        c["modules"] = []
    text = render.render(doc)
    assert '<svg id="package-svg"' not in text
    assert "There are no modules to map." in text


# --- Details on hover or focus -----------------------------------------------------------------


def test_every_module_is_reachable_and_carries_its_details():
    doc = golden()
    mods = {name: group for _, ms in components(svg_of(doc)).values() for name, (group, _) in ms.items()}
    assert len(mods) == len(doc["modules"])
    for group in mods.values():
        assert group.get("tabindex") == "0"
        assert group.get("aria-label") == group.find(f"{SVG}title").text.replace("\n", ". ")
    schedule = mods["sprout.core.schedule"].find(f"{SVG}title").text.split("\n")
    assert schedule == [
        "sprout.core.schedule",
        "When to water.",
        "Component: core · Tags: pure",
        "15 code lines · 2 functions · mean complexity 4.5",
        "Ca 2 · Ce 2 · I 0.5 · A 0.0 · D 0.5",
    ]
    bare = mods["sprout.core"].find(f"{SVG}title").text.split("\n")
    assert bare == ["sprout.core", "Component: core · Tags: pure", "0 code lines · no functions",
                    "Ca 0 · Ce 0 · I 0.0 · A 0.0 · D 1.0"]
    loose = mods["sprout"].find(f"{SVG}title").text.split("\n")
    assert loose[2] == "Component: (unassigned) · Tags: none"


def test_the_details_panel_is_filled_by_the_script_only():
    text = render.render(golden())
    assert '<div id="package-detail" class="detail" aria-live="polite" hidden>' in text
    script = text.split("<script>", 1)[1].split("</script>", 1)[0]
    assert 'data-panel="package-detail"' in text
    assert 'getAttribute("data-panel")' in script and "textContent" in script
    assert "innerHTML" not in script and "eval" not in script


# --- Colour: complexity, D or tag (a toggle that needs no script) -----------------------------


def test_colour_buckets():
    """The threshold is 4. schedule: (6 + 3) / 2 = 4.5, above it; plant and pump: 1, a quarter
    of it; modules without functions get the neutral step. D: 0.5 is in (0.4, 0.6], 1.0 in
    (0.8, 1], 0.0 in [0, 0.2]. Tags: device and pure, in name order; none is neutral."""
    mods = {name: classes(group) for _, ms in components(svg_of(golden())).values() for name, (group, _) in ms.items()}
    assert mods == {
        "sprout": {"cx": 0, "d": 5, "tg": 0},
        "sprout.cli": {"cx": 1, "d": 1, "tg": 0},
        "sprout.core": {"cx": 0, "d": 5, "tg": 2},
        "sprout.core.plant": {"cx": 1, "d": 3, "tg": 2},
        "sprout.core.schedule": {"cx": 5, "d": 3, "tg": 2},
        "sprout.io": {"cx": 0, "d": 5, "tg": 1},
        "sprout.io.pump": {"cx": 1, "d": 3, "tg": 1},
        "sprout.io.thermomètre": {"cx": 0, "d": 5, "tg": 1},
    }


def test_the_toggle_is_three_radios_and_css_switches_fills_and_legends():
    text = render.render(golden())
    for mode in ("complexity", "d", "tag"):
        assert f'id="pm-colour-{mode}"' in text
        assert f'class="legend legend-{mode}"' in text
    assert 'id="pm-colour-complexity" checked' in text
    style = text.split("<style>", 1)[1].split("</style>", 1)[0]
    assert "#package-map:has(#pm-colour-d:checked) .m.d-3 rect" in style
    assert "#package-map:has(#pm-colour-tag:checked) .legend-tag" in style


def test_the_legends_name_each_step():
    legend = " ".join(render.render(golden()).split('class="legend legend-complexity"', 1)[1].split("</ul>", 1)[0].split())
    for label in ("no functions", "up to 1", "up to 2", "up to 3", "up to 4 (the threshold)", "above 4"):
        assert label in legend
    tags = render.render(golden()).split('class="legend legend-tag"', 1)[1].split("</ul>", 1)[0]
    assert tags.index(">device<") < tags.index(">pure<") and "no tag" in tags


def test_eight_tag_sets_each_get_a_hue_and_a_ninth_folds_into_other():
    """The categorical palette has eight hues, in a fixed order by tag set. With more than eight
    sets, the first seven keep theirs and the rest share a neutral "other" (class tg-9)."""
    doc = golden()
    for i, m in enumerate(doc["modules"]):
        m["tags"] = [f"t{i}"] + (["z"] if i < 4 else [])
    tg = lambda d: {n: classes(g)["tg"] for _, ms in components(svg_of(d)).values() for n, (g, _) in ms.items()}
    assert sorted(tg(doc).values()) == [1, 2, 3, 4, 5, 6, 7, 8]
    extra = dict(doc["modules"][-1], name="sprout.zz", path="src/sprout/zz.py", component=None, tags=["u"])
    doc["modules"].append(extra)
    assert sorted(tg(doc).values()) == [1, 2, 3, 4, 5, 6, 7, 9, 9]


# --- The table (FR-4.9) ------------------------------------------------------------------------


def test_the_map_is_also_a_table():
    text = render.render(golden())
    table = text.split('<table class="package-table">', 1)[1].split("</table>", 1)[0]
    rows = table.split("<tbody>", 1)[1].count("<tr>")
    assert rows == len(golden()["modules"])
    assert "sprout.io.thermomètre" in table and "(unassigned)" in table


# --- Text from the codebase stays text ---------------------------------------------------------


HOSTILE = "<script>alert('x')</script> </script><!-- & \"q\" 'a' \u2028 end"


class Elements(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


def test_names_docs_and_tags_never_become_markup_in_the_map():
    doc = golden()
    doc["modules"][0]["name"] = HOSTILE  # sorts first still: '<' is before 's'
    doc["modules"][0]["doc"] = HOSTILE
    doc["modules"][0]["tags"] = [HOSTILE]
    doc["components"][0]["name"] = HOSTILE + "c"
    for m in doc["modules"]:
        if m["component"] == "cli":
            m["component"] = HOSTILE + "c"
    text = render.render(doc)
    assert Elements(text).tags.count("script") == 2  # the data block and the page's script
    svg = svg_of(doc)  # still well formed
    found = components(svg)
    assert HOSTILE + "c" in found
    (hostile,) = [g for _, ms in found.values() for name, (g, _) in ms.items() if name == HOSTILE]
    assert hostile.find(f"{SVG}title").text.split("\n")[:2] == [HOSTILE, HOSTILE]


# --- The squarified layout ---------------------------------------------------------------------


def test_four_equal_weights_in_a_square_make_a_grid():
    rects = package_map.squarify([("a", 1), ("b", 1), ("c", 1), ("d", 1)], 0, 0, 100, 100)
    assert sorted(rects.values()) == [(0, 0, 50, 50), (0, 50, 50, 50), (50, 0, 50, 50), (50, 50, 50, 50)]


def test_the_layout_fills_the_area_exactly_and_keeps_shapes_squarish():
    weights = [(f"k{i}", w) for i, w in enumerate([60, 30, 25, 12, 9, 7, 5, 3, 2, 1, 1, 1])]
    rects = package_map.squarify(weights, 10, 20, 400, 250)
    assert sum(w * h for _, _, w, h in rects.values()) == pytest.approx(400 * 250)
    total = sum(w for _, w in weights)
    for key, weight in weights:
        x, y, w, h = rects[key]
        assert w * h == pytest.approx(400 * 250 * weight / total)
        assert 10 <= x and 20 <= y and x + w <= 410 + 1e-9 and y + h <= 270 + 1e-9
    worst = max(max(w / h, h / w) for _, _, w, h in rects.values())
    assert worst < 4  # slicing in one direction would give 30 or more here


def test_the_layout_is_the_same_whatever_the_input_order():
    weights = [("a", 5), ("b", 3), ("c", 3), ("d", 1)]
    assert package_map.squarify(weights, 0, 0, 90, 60) == package_map.squarify(list(reversed(weights)), 0, 0, 90, 60)
