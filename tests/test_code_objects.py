"""Step 6: classes and functions (SPEC FR-1.3, FR-1.4, docs/format.md), SO-4.

The fixtures are Python files in tests/fixtures/code, written for these tests. They are parsed,
never imported or run.
"""

import json
from pathlib import Path

import pytest

from shapeof import facts
from shapeof.discover import SourceFile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "code"


def analyze(name: str, **kwargs) -> facts.ModuleFacts:
    text = (FIXTURES / f"{name}.py").read_text(encoding="utf-8")
    result, errors = facts.analyze(SourceFile(name, f"code/{name}.py", None, (), text), frozenset(), **kwargs)
    assert errors == []
    return result


def by_id(items: list) -> dict:
    return {item["id"]: item for item in items}


def line_of(name: str, needle: str) -> int:
    """The 1-based line of the first line in a fixture that contains needle."""
    text = (FIXTURES / f"{name}.py").read_text(encoding="utf-8")
    return next(n for n, line in enumerate(text.split("\n"), 1) if needle in line)


def trailing_number(qualname: str) -> int:
    return int(qualname.rsplit(".", 1)[-1].rsplit("_", 1)[-1])


# --- Ids ---------------------------------------------------------------------------------------


def test_every_id_case():
    result = analyze("ids")
    assert [c["id"] for c in result.classes] == [
        "ids:Outer",
        "ids:Outer.Inner",
        "ids:plain.<locals>.inner.<locals>.Local",
    ]
    assert [f["id"] for f in result.functions] == [
        "ids:Outer.Inner.deep",
        "ids:Outer.size",  # property getter
        "ids:Outer.size#2",  # its setter
        "ids:decorated",
        "ids:fetch",  # async def
        "ids:main",  # defined in both branches of an if
        "ids:main#2",
        "ids:main#2.<locals>.helper",  # nested in a repeated definition
        "ids:main.<locals>.helper",
        "ids:parse",  # @overload stubs and the implementation
        "ids:parse#2",
        "ids:parse#3",
        "ids:plain",
        "ids:plain.<locals>.inner",  # nested function
        "ids:plain.<locals>.inner.<locals>.Local.method",  # method of a class in a function
    ]


def test_lambdas_are_not_recorded():
    assert not any("lambda" in f["id"] or "square" in f["id"] for f in analyze("ids").functions)


def test_methods_are_the_functions_directly_in_the_class():
    classes = by_id(analyze("ids").classes)
    assert classes["ids:Outer"]["methods"] == ["ids:Outer.size", "ids:Outer.size#2"]
    assert classes["ids:Outer.Inner"]["methods"] == ["ids:Outer.Inner.deep"]


def test_spans_start_at_the_def_or_class_line_not_the_decorators():
    functions = by_id(analyze("ids").functions)
    first = line_of("ids", "def decorated():")
    assert functions["ids:decorated"]["lines"] == [first, first + 1]
    getter = line_of("ids", "def size(self):")
    assert functions["ids:Outer.size"]["lines"] == [getter, getter + 1]
    classes = by_id(analyze("ids").classes)
    outer = line_of("ids", "class Outer:")
    assert classes["ids:Outer"]["lines"] == [outer, line_of("ids", "def size(self, value):") + 1]


def test_loc_counts_code_lines_in_the_span_without_docstring_lines():
    functions = by_id(analyze("ids").functions)
    assert functions["ids:decorated"]["loc"] == 1  # the def line; its docstring line is doc
    assert functions["ids:plain"]["loc"] == 7  # nested definitions included, blank lines not


def test_docstrings_follow_the_module_rule_and_the_flag():
    functions = by_id(analyze("ids").functions)
    assert functions["ids:decorated"]["doc"] == "Decorated twice; its span starts at the def line."
    assert functions["ids:plain"]["doc"] is None
    without = by_id(analyze("ids", docstrings=False).functions)
    assert without["ids:decorated"]["doc"] is None


# --- Complexity --------------------------------------------------------------------------------


def test_so_4_known_complexities():
    functions = by_id(analyze("mccabe").functions)
    assert [functions[f"mccabe:{n}"]["complexity"] for n in ("one", "three", "seven")] == [1, 3, 7]


def test_each_decision_point_of_fr_1_4():
    """The number at the end of each fixture function's name is its expected complexity."""
    found = {
        f["id"]: (f["complexity"], trailing_number(f["id"]))
        for f in analyze("mccabe").functions
        if f["id"].split(":")[1] not in ("one", "three", "seven")
    }
    assert len(found) == 21
    assert {k: v for k, v in found.items() if v[0] != v[1]} == {}


def test_a_nested_function_counts_for_itself_only():
    functions = by_id(analyze("mccabe").functions)
    assert functions["mccabe:outer_2"]["complexity"] == 2
    assert functions["mccabe:outer_2.<locals>.inner_3"]["complexity"] == 3


# --- Parameters --------------------------------------------------------------------------------


def test_params_count_every_kind():
    functions = analyze("params").functions
    assert len(functions) == 5
    assert {f["id"]: f["params"] for f in functions} == {f["id"]: trailing_number(f["id"]) for f in functions}


# --- Classes -----------------------------------------------------------------------------------


def test_abstract_classes():
    classes = by_id(analyze("classes").classes)
    abstract = sorted(k.split(":")[1] for k, c in classes.items() if c["abstract"])
    assert abstract == [
        "ByABC", "ByAbcABC", "ByAbstractMethod", "ByMetaclass", "ByProtocol", "ByStackedAbstract",
        "ByTypingProtocol",
    ]
    assert classes["classes:Concrete"]["abstract"] is False
    assert classes["classes:DecoratedButConcrete"]["abstract"] is False  # other decorators do not count


def test_bases_are_dotted_names_or_expr():
    classes = by_id(analyze("classes").classes)
    assert {k.split(":")[1]: c["bases"] for k, c in classes.items() if not k.startswith("classes:By")} == {
        "Plain": ["Base"],
        "Dotted": ["pkg.mod.Base", "Mixin"],  # source order
        "Subscripted": ["Generic"],
        "WithKeywords": ["typing.Generic"],  # keywords are not bases
        "Called": ["<expr>"],
        "Starred": ["<expr>"],
        "AttributeOfCall": ["<expr>"],
        "Concrete": ["ByABC"],
        "DecoratedButConcrete": [],
    }
    assert classes["classes:ByTypingProtocol"]["bases"] == ["typing.Protocol"]


# --- The data format and SO-8 ------------------------------------------------------------------


def test_classes_and_functions_fit_the_data_format():
    import jsonschema

    from shapeof import dataformat

    doc = json.loads((ROOT / "examples" / "data" / "minimal.json").read_text(encoding="utf-8"))
    for name in ("ids", "mccabe", "classes", "params"):
        result = analyze(name)
        doc["classes"] += result.classes
        doc["functions"] += result.functions
    doc["classes"].sort(key=lambda c: c["id"])
    doc["functions"].sort(key=lambda f: f["id"])
    jsonschema.Draft202012Validator(dataformat.schema()).validate(doc)
    dataformat.check(doc)


def test_no_source_text_in_class_or_function_records():
    marker = "SHAPEOF_MARKER_44e1d0"
    text = (
        f"class C(Base):\n"
        f'    """Doc.\n\n    {marker} on a later line.\n    """\n'
        f"    def m(self, x={marker!r}):\n"
        f"        y = '{marker}'  # {marker}\n"
        f"        return y\n"
    )
    result, errors = facts.analyze(SourceFile("m", "m.py", None, (), text), frozenset())
    assert errors == []
    assert marker not in json.dumps([result.classes, result.functions])
