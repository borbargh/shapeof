"""Step 15: the drill-down (SPEC FR-4.6) and the findings (FR-4.7), and the sortable tables.

The page is read back with the standard library's HTML parser into a small tree, so the tests
look at elements, ids and links rather than substrings."""

import json
from html.parser import HTMLParser
from pathlib import Path

import pytest

from shapeof import render, tables

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"
VOID = {"meta", "link", "br", "hr", "img", "input", "rect", "circle", "line", "path", "polygon"}


def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


class Node:
    """An element; its children are elements and strings, in document order."""

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def find_all(self, tag=None, **attrs):
        return [n for n in self.walk() if (tag is None or n.tag == tag)
                and all(n.attrs.get(k.rstrip("_")) == v for k, v in attrs.items())]

    def all_text(self):
        return "".join(c if isinstance(c, str) else c.all_text() for c in self.children)

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent


class Tree(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = self.current = Node("root", [], None)
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.current = node.parent

    def handle_data(self, data):
        self.current.children.append(data)


def page(doc=None):
    return Tree(render.render(doc or golden())).root


def by_id(root):
    return {n.attrs["id"]: n for n in root.walk() if "id" in n.attrs}


def rows(table):
    return [[" ".join(td.all_text().split()) for td in tr.find_all("td")] for tr in table.find_all("tbody")[0].find_all("tr")]


def section(root, name):
    return by_id(root)[name]


# --- The drill-down ----------------------------------------------------------------------------


def test_each_component_and_the_unassigned_group_is_a_details_with_its_modules():
    root = page()
    drill = section(root, "drill-down")
    groups = drill.find_all("details", class_="dd-component")
    titles = [" ".join(g.find_all("summary")[0].all_text().split()) for g in groups]
    assert titles == ["cli — 1 module, 5 code lines", "core — 3 modules, 22 code lines",
                      "io — 3 modules, 4 code lines", "(unassigned) — 1 module, 0 code lines"]
    core = groups[1].find_all("table")[0]
    assert [r[0] for r in rows(core)] == ["sprout.core", "sprout.core.plant", "sprout.core.schedule"]
    assert rows(core)[2][:5] == ["sprout.core.schedule", "15", "2", "4.5", "6"]


def test_a_module_lists_its_classes_and_functions():
    root = page()
    ids = by_id(root)
    doc = golden()
    module_ids = {m["name"]: f"dd-m-{i}" for i, m in enumerate(doc["modules"], 1)}
    schedule = ids[module_ids["sprout.core.schedule"]]
    assert schedule.tag == "details"
    functions = schedule.find_all("table")[1]
    assert rows(functions) == [
        ["due", "9", "6", "3", "7–16", "Whether the plant needs water now."],
        ["run", "4", "3", "1", "19–22", "—"],
    ]
    plant = ids[module_ids["sprout.core.plant"]]
    assert rows(plant.find_all("table")[0]) == [
        ["Fern", "no", "1", "Plant", "13–16", "—"],
        ["Plant", "yes", "1", "ABC", "6–10", "A plant in a pot."],
    ]
    assert rows(ids[module_ids["sprout.core"]].find_all("table")[0]) == [["No classes."]]


def test_every_module_class_and_function_has_an_anchor():
    doc = golden()
    ids = by_id(page())
    for kind, items, key in (("m", doc["modules"], "name"), ("k", doc["classes"], "id"), ("f", doc["functions"], "id")):
        for i, _ in enumerate(items, 1):
            assert f"dd-{kind}-{i}" in ids


# --- Sortable tables ---------------------------------------------------------------------------


def test_sortable_tables_say_how_they_are_sorted_and_carry_numeric_values():
    root = page()
    for table in root.find_all("table"):
        if "sortable" not in table.attrs.get("class", "").split():
            continue
        heads = table.find_all("th")
        assert all(th.attrs.get("data-type") in ("text", "number") for th in heads)
        assert [th.attrs.get("aria-sort") for th in heads if "aria-sort" in th.attrs] in (["ascending"], ["descending"])
        numeric = [i for i, th in enumerate(heads) if th.attrs["data-type"] == "number"]
        for tr in table.find_all("tbody")[0].find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) == len(heads):
                for i in numeric:
                    value = cells[i].attrs.get("data-value")
                    assert value is None or float(value) == float(value)


def test_the_table_helper_writes_ids_values_and_an_empty_row():
    text = tables.sortable("t", [("Name", "text"), ("N", "number")], [("r1", [("a", None), ("2", 2)])], sorted_by=(1, "descending"))
    assert '<th scope="col" data-type="number" aria-sort="descending">N</th>' in text
    assert '<tr id="r1"><td>a</td><td class="num" data-value="2">2</td></tr>' in text
    assert '<td colspan="2">Nothing.</td>' in tables.sortable("t", [("A", "text"), ("B", "text")], [], empty="Nothing.")


def test_the_script_sorts_with_buttons_aria_sort_and_ties_by_the_first_column():
    script = render.SCRIPT
    assert 'createElement("button")' in script and 'setAttribute("aria-sort"' in script
    assert "compare(value(a, 0, false), value(b, 0, false))" in script  # the tie-break
    assert "node.open = true" in script  # a link into a closed <details> opens it
    assert "innerHTML" not in script and "</" not in script


# --- The findings ------------------------------------------------------------------------------


def test_the_findings_list_each_kind_and_link_into_the_views():
    root = page()
    ids = by_id(root)
    findings = ids["findings"]
    heads = [" ".join(h.all_text().split()) for h in findings.find_all("h3")]
    assert heads == ["Rule violations (1)", "Cycles (2)", "Functions above the complexity threshold of 4 (1)",
                     "The largest modules (8)", "Modules in no component (1)"]
    links = [a.attrs["href"] for a in findings.find_all("a")]
    assert links and all(h.startswith("#") and h[1:] in ids for h in links)  # every link lands


def test_a_violation_links_both_modules_and_its_arrow():
    root = page()
    ids = by_id(root)
    violation = ids["findings"].find_all("table")[0].find_all("tbody")[0].find_all("tr")[0]
    targets = [ids[a.attrs["href"][1:]] for a in violation.find_all("a")]
    assert [t.tag for t in targets] == ["details", "details", "g"]
    assert targets[2].attrs["data-from"] == "core" and targets[2].attrs["data-to"] == "io"
    assert "The core never touches a device." in violation.all_text()


def test_cycles_link_their_members_and_closing_edges():
    root = page()
    ids = by_id(root)
    component, module = ids["findings"].find_all("ul", class_="findings-cycles")[0].find_all("li")
    assert [ids[a.attrs["href"][1:]].attrs.get("class") for a in component.find_all("a")] == [
        "dd-component", "dd-component", "e cycle"]
    closing = ids[module.find_all("a")[-1].attrs["href"][1:]]
    assert closing.tag == "g" and closing.attrs["data-from"] == "io" and closing.attrs["data-to"] == "core"


def test_complex_functions_and_the_largest_modules_in_order():
    root = page()
    tables_ = by_id(root)["findings"].find_all("table")
    complex_, largest = tables_[1], tables_[2]
    assert rows(complex_) == [["sprout.core.schedule:due", "6", "9", "3"]]
    assert [r[0] for r in rows(largest)] == [
        "sprout.core.schedule", "sprout.core.plant", "sprout.cli", "sprout.io.pump", "sprout.io.thermomètre",
        "sprout", "sprout.core", "sprout.io"]  # by code lines, then by name


def test_no_findings_says_so():
    doc = golden()
    doc["findings"].update({"violations": [], "cycles": [], "complex": [], "unassigned": []})
    text = " ".join(by_id(page(doc))["findings"].all_text().split())
    for line in ("No import breaks a rule.", "No cycles.", "No function is above 4.", "Every module is in a component."):
        assert line in text


# --- Text from the codebase stays text ---------------------------------------------------------


HOSTILE = "<script>alert('x')</script> </script><!-- & \"q\" 'a' end" + chr(0x2028)


def test_docstrings_names_and_reasons_never_become_markup_in_these_views():
    doc = golden()
    doc["functions"][3]["doc"] = HOSTILE  # sprout.core.schedule:due
    doc["classes"][0]["doc"] = HOSTILE
    doc["classes"][0]["bases"] = [HOSTILE]
    doc["modules"][4]["doc"] = HOSTILE
    doc["findings"]["violations"][0]["reason"] = HOSTILE
    doc["components"][0]["description"] = HOSTILE
    text = render.render(doc)
    root = Tree(text).root
    assert len(root.find_all("script")) == 2
    drill, findings = by_id(root)["drill-down"].all_text(), by_id(root)["findings"].all_text()
    assert drill.count(HOSTILE) >= 4 and HOSTILE in findings
