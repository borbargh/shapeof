"""Step 5: per-module facts: lines, docstrings and imports (docs/format.md), SO-5 and SO-8.

Every fixture is an invented snippet of Python, written for the test it sits in.
"""

import ast
import json
import sys
import textwrap
from pathlib import Path

import pytest

from shapeof import facts
from shapeof.discover import SourceFile

INTERNAL = frozenset({
    "shop", "shop.cart", "shop.util", "shop.web", "shop.web.views", "tool",
})


def source(text: str, name: str = "shop.web.views", path: str | None = None) -> SourceFile:
    if path is None:
        path = "src/" + name.replace(".", "/") + ".py"
    return SourceFile(name, path, None, (), text)


def analyze(text: str, name: str = "shop.web.views", path: str | None = None, **kwargs):
    return facts.analyze(source(text, name, path), INTERNAL, **kwargs)


def lines(text: str) -> dict:
    result, errors = analyze(text)
    assert errors == [], errors
    return result.lines


def counts(total, code, comment, doc, blank) -> dict:
    assert total == code + comment + doc + blank
    return {"total": total, "code": code, "comment": comment, "doc": doc, "blank": blank}


def dedent(text: str) -> str:
    return textwrap.dedent(text).lstrip("\n")


# --- Lines -------------------------------------------------------------------------------------


def test_each_line_counts_once_in_its_class():
    text = dedent('''
        """Module doc."""

        import os  # a trailing comment makes no difference

        # a comment on its own

        def f():
            """Function doc.

            More.
            """
            return os.sep
    ''')
    assert lines(text) == counts(total=12, code=3, comment=1, doc=5, blank=3)


def test_a_multi_line_string_that_is_not_a_docstring_is_code():
    assert lines('X = 1\nY = """one\ntwo\n"""\n') == counts(4, 4, 0, 0, 0)


def test_a_docstring_sharing_a_line_with_code_counts_as_code():
    assert lines('def f(): """Doc."""\nclass C: """Doc."""; x = 1\n') == counts(2, 2, 0, 0, 0)


def test_a_hash_inside_a_docstring_is_doc_not_comment():
    text = dedent('''
        def f():
            """Doc.
            # not a comment, part of the string
            """
    ''')
    assert lines(text) == counts(4, 1, 0, 3, 0)


def test_a_comment_inside_a_parenthesized_docstring_is_doc():
    text = dedent('''
        def f():
            ("Doc, "
             # a real comment, but inside the docstring's span
             "continued.")
    ''')
    assert lines(text) == counts(4, 1, 0, 3, 0)


def test_a_backslash_continuation_is_code_on_both_lines():
    assert lines("x = 1 + \\\n    2\n") == counts(2, 2, 0, 0, 0)


@pytest.mark.parametrize(
    "text",
    ["x = 1\r\n# c\r\n\r\ny = 2\r\n", "x = 1\r# c\r\ry = 2\r", "x = 1\n# c\r\n\ry = 2\n"],
    ids=["crlf", "lone-cr", "mixed"],
)
def test_line_endings_count_as_python_counts_them(text):
    assert lines(text) == counts(4, 2, 1, 0, 1)


def test_line_numbers_follow_the_same_line_endings():
    result, _ = analyze("import os\rimport sys\r\nimport json\n")
    assert [(i["module"], i["line"]) for i in result.imports] == [("os", 1), ("sys", 2), ("json", 3)]


def test_a_form_feed_is_whitespace():
    assert lines("x = 1\n\f\n\fy = 2\n") == counts(3, 2, 0, 0, 1)


def test_a_file_without_a_final_newline():
    assert lines("x = 1\ny = 2") == counts(2, 2, 0, 0, 0)


def test_an_empty_file_and_a_blank_file():
    assert lines("") == counts(0, 0, 0, 0, 0)
    assert lines("\n\n") == counts(2, 0, 0, 0, 2)


def test_a_line_separator_inside_a_string_is_not_a_line_end():
    assert lines('X = "a\u2028b"\n') == counts(1, 1, 0, 0, 0)


# --- Docstrings --------------------------------------------------------------------------------


def first_line(text: str, **kwargs):
    result, errors = analyze(text, **kwargs)
    assert errors == []
    return result.doc


def test_module_doc_is_the_first_non_blank_line_stripped():
    assert first_line('"""\n\n    Title of the module.  \n    More.\n"""\n') == "Title of the module."


def test_class_and_function_docs_use_the_same_rule():
    tree = ast.parse(dedent('''
        class C:
            """

            The class.
            """
            def m(self):
                """The method."""
    '''))
    cls = tree.body[0]
    assert facts.first_doc_line(cls) == "The class."
    assert facts.first_doc_line(cls.body[1]) == "The method."


@pytest.mark.parametrize(
    "line, expected",
    [
        ("x" * 120, "x" * 120),
        ("x" * 121, "x" * 119 + "\u2026"),
        ("x" * 118 + " " + "y" * 10, "x" * 118 + "\u2026"),
        ("\u00e9" * 120, "\u00e9" * 120),
        ("\U0001F600" * 121, "\U0001F600" * 119 + "\u2026"),
    ],
    ids=["at-cap", "over-cap", "space-at-cut", "two-byte-at-cap", "astral-over-cap"],
)
def test_doc_is_capped_at_120_code_points(line, expected):
    doc = first_line(f'"""{line}"""\n')
    assert doc == expected
    assert len(doc) <= 120


@pytest.mark.parametrize(
    "text",
    ['"""   \n\n  """\n', 'b"bytes are not a docstring"\n', 'f"nor is an f-string"\n', "x = 1\n", ""],
    ids=["blank", "bytes", "f-string", "no-string", "empty-file"],
)
def test_no_docstring_gives_null(text):
    assert first_line(text) is None


def test_no_docstrings_gives_null_but_keeps_the_line_counts():
    text = '"""Module doc."""\nx = 1\n'
    result, _ = analyze(text, docstrings=False)
    assert result.doc is None
    assert result.lines == counts(2, 1, 0, 1, 0)


# --- Imports -----------------------------------------------------------------------------------


def imports(text: str, name: str = "shop.web.views", path: str | None = None):
    result, errors = analyze(text, name, path)
    return [(i["module"], i["line"], i["internal"]) for i in result.imports], errors


@pytest.mark.parametrize(
    "statement, expected",
    [
        ("import os.path", [("os", 1, False)]),
        ("import shop.cart", [("shop.cart", 1, True)]),
        ("import shop.cart.Item", [("shop.cart", 1, True)]),  # the longest internal prefix
        ("import shop.missing", [("shop", 1, True)]),
        ("import a.b as c", [("a", 1, False)]),
        ("from shop import cart", [("shop.cart", 1, True)]),  # a module
        ("from shop import CONSTANT", [("shop", 1, True)]),  # a name inside shop
        ("from shop import *", [("shop", 1, True)]),
        ("from shop.cart import Item, Price", [("shop.cart", 1, True)]),  # one entry per module
        ("from shop import cart, util", [("shop.cart", 1, True), ("shop.util", 1, True)]),
        ("import os, os.path", [("os", 1, False)]),
        ("from . import helpers", [("shop.web", 1, True)]),
        ("from .. import util", [("shop.util", 1, True)]),
        ("from ..cart import Item", [("shop.cart", 1, True)]),
        ("import shop.web.views", []),  # a self-import is dropped
        ("from __future__ import annotations", []),  # a compiler directive, not a dependency
        ("__import__('json')\nimport importlib\nimportlib.import_module('csv')", [("importlib", 2, False)]),
    ],
)
def test_import_resolution(statement, expected):
    assert imports(statement + "\n") == (expected, [])


def test_relative_imports_from_a_package_init_start_at_the_package():
    found, errors = imports("from . import views\nfrom .views import f\n", "shop.web", "src/shop/web/__init__.py")
    assert (found, errors) == ([("shop.web.views", 1, True), ("shop.web.views", 2, True)], [])


def test_imports_inside_functions_and_under_type_checking_count():
    text = dedent('''
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            from shop import cart

        def f():
            import json
    ''')
    assert imports(text) == ([("typing", 1, False), ("shop.cart", 4, True), ("json", 7, False)], [])


@pytest.mark.parametrize(
    "name, path, statement",
    [
        ("shop.web.views", None, "from ... import x"),
        ("tool", None, "from . import x"),
        ("shop", "src/shop/__init__.py", "from .. import x"),
    ],
    ids=["three-dots-from-depth-two", "top-level-module", "package-at-the-top"],
)
def test_a_relative_import_above_the_top_package_is_an_error(name, path, statement):
    result, errors = analyze(f"import os\n{statement}\n", name, path)
    assert [(i["module"], i["line"]) for i in result.imports] == [("os", 1)]
    assert errors == [{
        "path": path or "src/" + name.replace(".", "/") + ".py",
        "line": 2,
        "message": "relative import climbs above the top-level package",
    }]


def test_imports_are_sorted_by_line_then_module():
    found, _ = imports("import tool, shop\nimport os\n")
    assert found == [("shop", 1, True), ("tool", 1, True), ("os", 2, False)]


# --- SO-5: a file that does not parse ----------------------------------------------------------


@pytest.mark.parametrize(
    "text, line",
    [("def f(:\n    pass\n", 1), ("x = 1\ny = (\n", 2), ("x = 1\n\0\n", None)],
    ids=["bad-syntax", "never-closed", "null-byte"],
)
def test_a_file_that_does_not_parse_is_an_error_with_its_line(text, line):
    result, errors = analyze(text)
    assert result is None
    [error] = errors
    assert (error["path"], error["line"]) == ("src/shop/web/views.py", line)
    assert error["message"] and "\n" not in error["message"]


def test_the_rest_is_extracted_when_one_file_does_not_parse():
    """SO-5: analysis is per file, so one broken file does not stop the others."""
    good = facts.analyze(source("import os\n", "shop.cart"), INTERNAL)
    bad = facts.analyze(source("def f(:\n", "shop.util"), INTERNAL)
    assert good[0] is not None and good[1] == []
    assert bad[0] is None and len(bad[1]) == 1


def test_new_syntax_depends_on_the_running_python():
    """PEP 695 parses from 3.12 on; on 3.11 the file is an error (docs/format.md, Parsing)."""
    result, errors = analyze("type Price = int\n")
    if sys.version_info >= (3, 12):
        assert result is not None and errors == []
    else:
        assert result is None and errors[0]["line"] == 1


def test_syntax_warnings_are_not_printed(recwarn):
    analyze('PATTERN = "\\d+"\n')
    assert [w for w in recwarn if issubclass(w.category, SyntaxWarning)] == []


# --- SO-8: no source text in the output --------------------------------------------------------

MARKER = "SHAPEOF_MARKER_9f27c1"


def test_no_source_text_reaches_the_output():
    text = dedent(f'''
        """First line of the module.

        {MARKER} on a later docstring line.
        """
        import os as {MARKER}_alias

        def f():
            """Doc of f.

            {MARKER} on a later line of a function docstring.
            """
            secret = "{MARKER}"  # {MARKER}
            return secret
    ''')
    result, errors = analyze(text)
    output = json.dumps({"lines": result.lines, "doc": result.doc, "imports": result.imports, "errors": errors})
    assert MARKER not in output
    assert result.doc == "First line of the module."


def test_no_source_text_reaches_a_syntax_error_message():
    _, errors = analyze(f"x = 1\n{MARKER} = = 2\n")
    assert errors and MARKER not in json.dumps(errors)


def test_facts_fit_the_data_format():
    """lines, doc and imports drop straight into a module entry, errors into the errors list."""
    import jsonschema

    from shapeof import dataformat

    result, errors = analyze("from ... import x\nimport os\nfrom shop import cart\n")
    example = Path(__file__).resolve().parents[1] / "examples" / "data" / "lending.json"
    doc = json.loads(example.read_text(encoding="utf-8"))
    doc["modules"][0].update(lines=result.lines, doc=result.doc, imports=result.imports)
    doc["errors"] = sorted(doc["errors"] + errors, key=lambda e: (e["path"], e["line"] is not None, e["line"] or 0))
    jsonschema.Draft202012Validator(dataformat.schema()).validate(doc)
    dataformat.check(doc)
