"""Step 10: the page's skeleton (SPEC FR-4.1, FR-4.9, FR-4.10, NFR-3, NFR-5).

The page is read back with the standard library's HTML parser, so the tests check what a browser
would build, not substrings of the markup."""

import copy
import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from shapeof import cli, render

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden" / "golden.json"
VIEWS = [("package-map", "Package map"), ("dependency-graph", "Dependency graph"),
         ("main-sequence", "Main sequence"), ("system-map", "System map")]


def golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


class Page(HTMLParser):
    """Every element with its attributes, the text inside each element by id (the <title> under
    "title"), and the text of each script element."""

    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.elements, self.scripts, self.text_by_id = [], [], {}
        self._open = []  # ids of the open elements, None for one without
        self._in_script = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.elements.append((tag, attrs))
        if tag in ("meta", "link", "br", "hr", "img", "input"):
            return
        element_id = attrs.get("id") or ("title" if tag == "title" else None)
        self._open.append(element_id)
        if element_id:
            self.text_by_id[element_id] = ""
        if tag == "script":
            self._in_script = True
            self.scripts.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False
        if self._open:
            self._open.pop()

    def handle_data(self, data):
        if self._in_script:
            self.scripts[-1] += data
        for element_id in self._open:
            if element_id:
                self.text_by_id[element_id] += data

    def tags(self, name):
        return [attrs for tag, attrs in self.elements if tag == name]


def page_of(doc: dict) -> Page:
    return Page(render.render(doc))


# --- The skeleton ------------------------------------------------------------------------------


def test_the_header_names_the_project_commit_date_and_tool():
    doc = golden()
    doc["project"]["commit"] = "0123456789abcdef0123456789abcdef01234567"
    doc["project"]["date"] = "2026-03-01T15:20:30Z"
    page = page_of(doc)
    header = " ".join(page.text_by_id["header"].split())
    assert "sprout" in header
    assert "0123456789ab" in header and doc["project"]["commit"] not in header  # the short commit
    assert [c["title"] for c in page.tags("code") if "title" in c] == [doc["project"]["commit"]]  # the full one
    assert "2026-03-01 15:20:30 UTC" in header
    assert "shapeof 0.1.0" in header and "Python 3.14" in header


def test_a_project_outside_git_says_so():
    header = " ".join(page_of(golden()).text_by_id["header"].split())
    assert "no commit" in header


def test_the_navigation_lists_the_four_views_and_each_has_a_placeholder():
    page = page_of(golden())
    hrefs = [a["href"] for a in page.tags("a")]
    assert hrefs[:4] == [f"#{view}" for view, _ in VIEWS]
    for view, title in VIEWS:
        assert title in page.text_by_id[view]
        assert "later version" in page.text_by_id[view]


def test_the_errors_are_listed_when_there_are_any():
    page = page_of(golden())
    assert [a["href"] for a in page.tags("a")][-1] == "#errors"
    errors = " ".join(page.text_by_id["errors"].split())
    assert "src/sprout/io/broken.py" in errors and "unmatched ')'" in errors and "3" in errors


def test_without_errors_there_is_no_errors_section():
    doc = golden()
    doc["errors"] = []
    page = page_of(doc)
    assert "errors" not in page.text_by_id
    assert "#errors" not in [a["href"] for a in page.tags("a")]


def test_an_error_without_a_line_shows_a_dash():
    doc = golden()
    doc["errors"] = [{"path": "a.py", "line": None, "message": "source code cannot contain null bytes"}]
    assert "a.py — source code" in " ".join(page_of(doc).text_by_id["errors"].split())


# --- Self-contained (FR-4.1) -------------------------------------------------------------------


def test_the_page_loads_nothing():
    page = page_of(golden())
    for tag, attrs in page.elements:
        assert "src" not in attrs, tag
        assert tag not in ("link", "iframe", "img", "object", "embed"), tag
        if "href" in attrs:
            assert attrs["href"].startswith("#"), attrs["href"]
    text = render.render(golden())
    assert "url(" not in text and "@import" not in text and "://" not in text


def test_a_content_security_policy_forbids_every_load():
    (policy,) = [m["content"] for m in page_of(golden()).tags("meta") if m.get("http-equiv") == "Content-Security-Policy"]
    assert "default-src 'none'" in policy
    assert "connect-src" not in policy and "script-src" not in policy  # nothing widens the default


def test_the_data_is_embedded_and_reads_back_whole():
    doc = golden()
    page = page_of(doc)
    (data,) = [s for s in page.tags("script") if s.get("id") == "shapeof-data"]
    assert data["type"] == "application/json"
    assert json.loads(page.scripts[0]) == doc


# --- Text from the codebase is text ------------------------------------------------------------


HOSTILE = "<script>alert('x')</script> </script><!-- & \"q\" 'a' \u2028 \u2029 end"


def test_text_from_the_codebase_never_becomes_markup():
    """Names, docstrings, messages and reasons come from the codebase: in the page's text and in
    the embedded data, none of it may open an element or close the data block."""
    doc = golden()
    doc["project"]["name"] = HOSTILE
    doc["modules"][0]["doc"] = HOSTILE
    doc["errors"][0]["message"] = HOSTILE
    doc["rules"][0]["reason"] = HOSTILE
    text = render.render(doc)
    page = Page(text)
    assert [tag for tag, _ in page.elements].count("script") == 1  # only the data block
    assert HOSTILE in page.text_by_id["header"]
    assert HOSTILE in page.text_by_id["errors"]
    assert json.loads(page.scripts[0]) == doc  # the block ends where it should, and reads back
    block = text.split('id="shapeof-data">', 1)[1].split("</script>", 1)[0]
    assert "<" not in block and "\u2028" not in block and "\u2029" not in block


def test_a_title_holds_the_project_name_as_text():
    doc = golden()
    doc["project"]["name"] = HOSTILE
    page = page_of(doc)
    assert page.text_by_id["title"].startswith(HOSTILE)


# --- Determinism (NFR-5) -----------------------------------------------------------------------


def test_the_same_data_gives_the_same_bytes(tmp_path):
    outputs = []
    for seed in ("1", "2"):
        out = tmp_path / f"view{seed}.html"
        subprocess.run([sys.executable, "-m", "shapeof", "render", str(GOLDEN), "--out", str(out)],
                       env=dict(os.environ, PYTHONHASHSEED=seed, TZ="Asia/Tokyo" if seed == "2" else "UTC"),
                       check=True, capture_output=True)
        outputs.append(out.read_bytes())
    assert outputs[0] == outputs[1]
    assert outputs[0].decode("utf-8") == render.render(golden())


def test_the_same_data_in_another_order_gives_the_same_page():
    """The data file's own key order does not matter: the page is built from what it means."""
    doc = golden()
    shuffled = json.loads(json.dumps(doc, sort_keys=False))
    reordered = {k: shuffled[k] for k in reversed(list(shuffled))}
    assert render.render(reordered) == render.render(doc)


# --- The command -------------------------------------------------------------------------------


def run(capsys, *argv) -> tuple[int, str]:
    code = cli.main([str(a) for a in argv])
    return code, capsys.readouterr().err


def test_render_writes_the_page_and_exits_0(tmp_path, capsys):
    out = tmp_path / "view.html"
    code, err = run(capsys, "render", GOLDEN, "--out", out)
    assert (code, err) == (0, "")
    assert out.read_text(encoding="utf-8") == render.render(golden())


def unsorted(doc):
    doc["modules"].reverse()


def wrong_format(doc):
    doc["format"] = 2


def missing_key(doc):
    del doc["project"]


@pytest.mark.parametrize(("change", "message"), [
    (unsorted, "modules must be sorted"),
    (wrong_format, "unknown data format 2"),
    (missing_key, "does not match the format"),
], ids=["unsorted", "format-2", "missing-key"])
def test_a_data_file_the_format_checks_reject_exits_2(tmp_path, capsys, change, message):
    doc = copy.deepcopy(golden())
    change(doc)
    data = tmp_path / "data.json"
    data.write_text(json.dumps(doc), encoding="utf-8")
    out = tmp_path / "view.html"
    code, err = run(capsys, "render", data, "--out", out)
    assert code == 2 and err.startswith("shapeof: ") and message in err and err.count("\n") == 1
    assert not out.exists()


@pytest.mark.parametrize(("content", "message"), [
    (None, "cannot read"),
    ("{not json", "is not a shapeof data file: not JSON"),
    ('{"format": NaN}', "not JSON: NaN is not a JSON number"),
    ("[]", "unknown data format"),
    (b"\xff\xfe", "not UTF-8"),
], ids=["missing", "not-json", "nan", "not-an-object", "not-utf8"])
def test_a_file_that_is_not_a_data_file_exits_2(tmp_path, capsys, content, message):
    data = tmp_path / "data.json"
    if isinstance(content, bytes):
        data.write_bytes(content)
    elif content is not None:
        data.write_text(content, encoding="utf-8")
    out = tmp_path / "view.html"
    code, err = run(capsys, "render", data, "--out", out)
    assert code == 2 and message in err and err.count("\n") == 1
    assert not out.exists()


def test_an_output_that_cannot_be_written_exits_2(tmp_path, capsys):
    code, err = run(capsys, "render", GOLDEN, "--out", tmp_path / "no" / "view.html")
    assert code == 2 and err.startswith("shapeof: cannot write ")


def test_render_takes_no_history_yet(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["render", str(GOLDEN), "--out", "v.html", "--history", "h"])
    assert stop.value.code == 2
