"""Step 2: the data format (docs/format.md) and its JSON Schema.

The example data files must validate and be canonical; broken copies of them must fail, either
against the schema or against `dataformat.check`, which holds the rules a schema cannot express.
"""

import copy
import json
from pathlib import Path

import jsonschema
import pytest

from shapeof import dataformat

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples" / "data").glob("*.json"))
SCHEMA = dataformat.schema()
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def lending() -> dict:
    return load(ROOT / "examples" / "data" / "lending.json")


def schema_errors(doc: dict) -> list[str]:
    return [error.message for error in VALIDATOR.iter_errors(doc)]


def is_valid(doc: dict) -> bool:
    """Valid in full: against the schema and against the checks the schema cannot express."""
    if schema_errors(doc):
        return False
    try:
        dataformat.check(doc)
    except dataformat.FormatError:
        return False
    return True


# --- The schema itself -------------------------------------------------------------------------


def test_schema_is_a_valid_draft_2020_12_schema_with_an_id():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert SCHEMA["$id"].endswith(f"format-v{dataformat.FORMAT}.schema.json")


def test_schema_and_code_agree_on_the_version_and_the_doc_cap():
    assert SCHEMA["properties"]["format"] == {
        "const": dataformat.FORMAT,
        "description": SCHEMA["properties"]["format"]["description"],
    }
    assert isinstance(dataformat.FORMAT, int)
    assert SCHEMA["$defs"]["doc"]["maxLength"] == dataformat.DOC_MAX


def _subschemas(node, path="#"):
    """Every schema object in the schema, with a readable path."""
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            yield from _subschemas(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _subschemas(value, f"{path}/{i}")


def _types(node: dict) -> set[str]:
    t = node.get("type", [])
    return {t} if isinstance(t, str) else set(t)


def test_every_object_is_closed_except_extras():
    open_objects = [
        path
        for path, node in _subschemas(SCHEMA)
        if "object" in _types(node) and node.get("additionalProperties") is not False
    ]
    assert open_objects == ["#/properties/extras"]


def test_every_key_is_always_present():
    partial = [
        path
        for path, node in _subschemas(SCHEMA)
        if "properties" in node and path != "#/$defs"
        and set(node.get("required", [])) != set(node["properties"])
    ]
    assert partial == []


def test_every_list_names_its_order():
    unnamed = [
        path
        for path, node in _subschemas(SCHEMA)
        if "array" in _types(node)
        and "Sorted by" not in node.get("description", "")
        and "Source order" not in node.get("description", "")
        and "prefixItems" not in node
    ]
    assert unnamed == []


# A pattern opens with one of these lookaheads: no line break anywhere, or no whitespace anywhere.
# (A plain `^...$` is not enough: Python's `$` also matches before a final newline.)
SINGLE_LINE_GUARDS = ("^(?![\\s\\S]*[\\r\\n\\u2028\\u2029])", "^(?![\\s\\S]*\\s)")


def test_every_string_is_bounded_and_single_line():
    """NFR-2: a string field that could hold several lines could hold source text."""
    weak = []
    for path, node in _subschemas(SCHEMA):
        if "string" not in _types(node) or "const" in node or "enum" in node:
            continue
        if node.get("maxLength", 10**9) > 1024 or not node.get("pattern", "").startswith(
            SINGLE_LINE_GUARDS
        ):
            weak.append(path)
    assert weak == []


def _string_leaves(node, path=()):
    if isinstance(node, str):
        yield path
    elif isinstance(node, dict):
        for key, value in node.items():
            if path == () and key == "extras":
                continue
            yield from _string_leaves(value, path + (key,))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _string_leaves(value, path + (i,))


def _set(doc, path, value):
    for step in path[:-1]:
        doc = doc[step]
    doc[path[-1]] = value


def test_no_string_field_can_carry_a_docstring():
    """SO-8, NFR-2: put a two-line docstring in every string field; each copy must fail."""
    docstring = "Renew a loan.\n\n    The member must have no overdue loans."
    accepted = []
    for path in _string_leaves(lending()):
        doc = lending()
        _set(doc, path, docstring)
        if not schema_errors(doc):
            accepted.append(path)
    assert accepted == []


def test_python_version_is_the_running_minor_version():
    """FR-1.6: the parser's grammar is the running Python's, so the data file records it."""
    import re
    import sys

    version = dataformat.python_version()
    assert version == f"{sys.version_info.major}.{sys.version_info.minor}"
    assert re.search(SCHEMA["properties"]["tool"]["properties"]["python"]["pattern"], version)


# --- The examples ------------------------------------------------------------------------------


def test_there_are_examples():
    assert [p.name for p in EXAMPLES] == ["lending.json", "minimal.json"]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_is_valid(path):
    doc = load(path)
    assert schema_errors(doc) == []
    dataformat.check(doc)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_is_canonical(path):
    """FR-1.6: the stored bytes are exactly what the writer produces."""
    assert path.read_text(encoding="utf-8") == dataformat.dumps(load(path))


def test_dumps_does_not_depend_on_key_insertion_order():
    doc = lending()
    reversed_doc = json.loads(json.dumps(doc), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    assert list(reversed_doc) != list(doc)
    assert dataformat.dumps(reversed_doc) == dataformat.dumps(doc)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")], ids=repr)
@pytest.mark.parametrize(
    "where",
    [("components", 0, "metrics", "i"), ("functions", 0, "complexity"), ("extras",)],
    ids=lambda w: ".".join(map(str, w)),
)
def test_dumps_refuses_nan_and_infinity_anywhere(value, where):
    """NaN and Infinity are not JSON; the writer must refuse them, not write them."""
    doc = lending()
    if where == ("extras",):
        doc["extras"] = {"x": [value]}
    else:
        _set(doc, where, value)
    with pytest.raises(ValueError):
        dataformat.dumps(doc)


def test_errors_sort_a_missing_line_first():
    doc = load(ROOT / "examples" / "data" / "minimal.json")
    doc["errors"] = [
        {"path": "a.py", "line": None, "message": "m"},
        {"path": "a.py", "line": 1, "message": "m"},
    ]
    assert is_valid(doc)
    doc["errors"].reverse()
    with pytest.raises(dataformat.FormatError):
        dataformat.check(doc)


def test_lending_example_has_unicode_names():
    """Python identifiers may be Unicode; keep one module and one function so it stays tested."""
    doc = lending()
    assert "lending.web.thème" in {m["name"] for m in doc["modules"]}
    assert "lending.web.thème:couleur" in {f["id"] for f in doc["functions"]}


def test_lending_example_covers_every_id_case():
    """The id rules in docs/format.md, one case each."""
    doc = lending()
    function_ids = {f["id"] for f in doc["functions"]}
    class_ids = {c["id"] for c in doc["classes"]}
    assert "lending.services:renew.<locals>.check" in function_ids  # nested function
    assert {"lending.domain:parse", "lending.domain:parse#2", "lending.domain:parse#3"} <= function_ids  # @overload
    assert {"lending.domain:Loan.due", "lending.domain:Loan.due#2"} <= function_ids  # property getter, setter
    assert "lending.domain:Loan.Status" in class_ids  # nested class
    assert "lending.domain:Loan.Status.label" in function_ids  # method of a nested class
    assert "lending.web.app:main#2" in function_ids  # a name defined twice
    modules = {m["name"]: m for m in doc["modules"]}
    assert modules["lending"]["path"] == "src/lending/__init__.py"  # package __init__.py
    assert modules["lending.store.memory"]["path"] == "src/lending/store/memory.py"  # namespace package
    assert "lending.store" not in modules


# --- Broken copies -----------------------------------------------------------------------------


def _drop_module_doc(doc):
    del doc["modules"][0]["doc"]


def _drop_commit(doc):
    del doc["project"]["commit"]


def _add_module_key(doc):
    doc["modules"][0]["source"] = "x"


def _add_top_level_key(doc):
    doc["generated_at"] = "2026-11-29T10:00:00Z"


def _unknown_format(doc):
    doc["format"] = 2


def _format_as_string(doc):
    doc["format"] = "1"


def _long_doc(doc):
    doc["modules"][0]["doc"] = "x" * (dataformat.DOC_MAX + 1)


def _absolute_path(doc):
    doc["modules"][0]["path"] = "/home/someone/lending/src/lending/__init__.py"


def _parent_path(doc):
    doc["modules"][0]["path"] = "../elsewhere/lending/__init__.py"


def _backslash_path(doc):
    doc["modules"][0]["path"] = "src\\lending\\__init__.py"


def _dot_segment_path(doc):
    doc["modules"][0]["path"] = "src/./lending/__init__.py"


def _empty_segment_path(doc):
    doc["modules"][0]["path"] = "src//lending/__init__.py"


def _trailing_slash_path(doc):
    doc["modules"][0]["path"] = "src/lending/"


def _no_python(doc):
    del doc["tool"]["python"]


def _python_with_patch(doc):
    doc["tool"]["python"] = "3.14.1"


def _python_two(doc):
    doc["tool"]["python"] = "2.7"


def _python_major_only(doc):
    doc["tool"]["python"] = "3"


def _local_date(doc):
    doc["project"]["date"] = "2026-11-02T10:15:00+01:00"


def _short_commit(doc):
    doc["project"]["commit"] = "3f1c2a9"


def _source_in_bases(doc):
    doc["classes"][0]["bases"] = ["Base(metaclass=Meta)"]


SCHEMA_BREAKS = [
    _drop_module_doc,
    _drop_commit,
    _add_module_key,
    _add_top_level_key,
    _unknown_format,
    _format_as_string,
    _long_doc,
    _absolute_path,
    _parent_path,
    _backslash_path,
    _dot_segment_path,
    _empty_segment_path,
    _trailing_slash_path,
    _no_python,
    _python_with_patch,
    _python_two,
    _python_major_only,
    _local_date,
    _short_commit,
    _source_in_bases,
]


@pytest.mark.parametrize("breaks", SCHEMA_BREAKS, ids=lambda f: f.__name__.strip("_"))
def test_broken_copy_fails_the_schema(breaks):
    doc = lending()
    breaks(doc)
    assert schema_errors(doc) != []


def _unsorted_modules(doc):
    doc["modules"].reverse()


def _unsorted_imports(doc):
    module = next(m for m in doc["modules"] if len(m["imports"]) > 1)
    module["imports"].reverse()


def _unsorted_tags(doc):
    module = next(m for m in doc["modules"] if m["tags"])
    module["tags"].append("aaa")


def _duplicate_function(doc):
    doc["functions"].insert(1, copy.deepcopy(doc["functions"][0]))


def _unsorted_cycle_members(doc):
    doc["findings"]["cycles"][0]["members"].reverse()


def _unrounded_ratio(doc):
    doc["components"][0]["metrics"]["i"] = 1 / 3


def _integer_ratio(doc):
    doc["components"][0]["metrics"]["d"] = 0


CHECK_BREAKS = [
    _unsorted_modules,
    _unsorted_imports,
    _unsorted_tags,
    _duplicate_function,
    _unsorted_cycle_members,
    _unrounded_ratio,
    _integer_ratio,
]


@pytest.mark.parametrize("breaks", CHECK_BREAKS, ids=lambda f: f.__name__.strip("_"))
def test_broken_copy_fails_the_check(breaks):
    doc = lending()
    breaks(doc)
    with pytest.raises(dataformat.FormatError):
        dataformat.check(doc)


def test_check_refuses_an_unknown_format():
    """The page refuses a format it does not know."""
    doc = lending()
    doc["format"] = 2
    with pytest.raises(dataformat.FormatError, match="format 2"):
        dataformat.check(doc)


def test_check_refuses_a_document_missing_a_list():
    doc = lending()
    del doc["modules"]
    with pytest.raises(dataformat.FormatError):
        dataformat.check(doc)


def _wrong_type(doc):
    doc["modules"][0]["lines"]["code"] = "7"


def _bool_for_integer(doc):
    doc["findings"]["complexity_threshold"] = True


def _unknown_key(doc):
    doc["project"]["owner"] = "someone"


def _missing_nested_key(doc):
    del doc["modules"][1]["metrics"]["d"]


def _missing_top_level_object(doc):
    del doc["project"]


def _wrong_enum(doc):
    doc["findings"]["cycles"][0]["level"] = "package"


def _short_span(doc):
    doc["functions"][0]["lines"] = [3]


def _neither_name_nor_null(doc):
    doc["modules"][0]["component"] = 7


def _unknown_component(doc):
    doc["modules"][1]["component"] = "nowhere"


def _unknown_function(doc):
    doc["modules"][1]["functions"].append("lending.domain:ghost")


def _unknown_class(doc):
    doc["modules"][1]["classes"].append("lending.domain:Ghost")


@pytest.mark.parametrize("breaks", [_unknown_component, _unknown_function, _unknown_class],
                         ids=lambda f: f.__name__.strip("_"))
def test_check_refuses_a_module_that_names_what_is_not_there(breaks):
    """The schema cannot see these; the page would fail on them."""
    doc = lending()
    breaks(doc)
    with pytest.raises(dataformat.FormatError, match="which is not in"):
        dataformat.check(doc)


@pytest.mark.parametrize("breaks", [
    _wrong_type, _bool_for_integer, _unknown_key, _missing_nested_key, _missing_top_level_object,
    _wrong_enum, _short_span, _neither_name_nor_null,
], ids=lambda f: f.__name__.strip("_"))
def test_check_refuses_a_document_of_the_wrong_shape(breaks):
    """check walks the schema's structure, so a reader can trust every key and type it reads."""
    doc = lending()
    breaks(doc)
    assert not is_valid(doc)
    with pytest.raises(dataformat.FormatError):
        dataformat.check(doc)


def test_extras_is_open():
    doc = lending()
    doc["extras"] = {"coverage": {"lending.domain": [1, 2, 3]}}
    assert is_valid(doc)
