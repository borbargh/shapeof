"""Step 9: `shapeof extract` end to end (SPEC FR-1, FR-5.1, NFR-2, NFR-4), SO-6.

tests/fixtures/golden is an invented app that waters plants. Its data file, golden.json, was
written by the extractor and then checked by hand; the facts tests below state the parts that
matter without reading golden.json. Every run copies the fixture to a temporary folder, so the
project is not inside this repository's git checkout.
"""

import getpass
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from shapeof import cli, dataformat

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "fixtures" / "golden"


def project(tmp_path: Path, name: str = "sprout") -> Path:
    """A copy of the golden fixture's config and sources, without golden.json."""
    target = tmp_path / name
    shutil.copytree(GOLDEN, target, ignore=shutil.ignore_patterns("golden.json", "__pycache__"))
    return target


def extract(folder: Path, *args: str) -> tuple[int, Path]:
    out = folder.parent / f"{folder.name}.json"
    code = cli.main(["extract", "--config", str(folder / "shapeof.toml"), "--out", str(out), *args])
    return code, out


def expected_bytes() -> bytes:
    """golden.json, with tool.python set to the Python running the tests: the only difference
    3.11 to 3.14 may make (SO-6)."""
    text = (GOLDEN / "golden.json").read_text(encoding="utf-8")
    assert text.count('"python": "3.14"') == 1
    return text.replace('"python": "3.14"', f'"python": "{dataformat.python_version()}"').encode("utf-8")


# --- The golden file ---------------------------------------------------------------------------


def test_the_golden_file(tmp_path):
    code, out = extract(project(tmp_path))
    assert code == 0
    assert out.read_bytes() == expected_bytes()


def test_the_output_passes_the_schema_and_the_format_checks(tmp_path):
    import jsonschema

    _, out = extract(project(tmp_path))
    doc = json.loads(out.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(dataformat.schema()).validate(doc)
    dataformat.check(doc)


def test_the_golden_facts(tmp_path):
    """Worked out from the fixture's sources by hand."""
    _, out = extract(project(tmp_path))
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["format"] == 1
    assert doc["tool"] == {"name": "shapeof", "version": "0.1.0", "python": dataformat.python_version()}
    assert doc["project"] == {"name": "sprout", "language": "python", "commit": None, "date": None}
    # vendor/ is excluded and never read; broken.py does not parse.
    assert [m["name"] for m in doc["modules"]] == [
        "sprout", "sprout.cli", "sprout.core", "sprout.core.plant", "sprout.core.schedule",
        "sprout.io", "sprout.io.pump", "sprout.io.thermomètre",
    ]
    assert doc["errors"] == [{"path": "src/sprout/io/broken.py", "line": 3, "message": "unmatched ')'"}]
    assert [(c["name"], c["description"], c["modules"]) for c in doc["components"]] == [
        ("cli", None, ["sprout.cli"]),
        ("core", "Plants and watering schedules.", ["sprout.core", "sprout.core.plant", "sprout.core.schedule"]),
        ("io", None, ["sprout.io", "sprout.io.pump", "sprout.io.thermomètre"]),
    ]
    findings = doc["findings"]
    assert findings["complexity_threshold"] == 4
    assert findings["complex"] == ["sprout.core.schedule:due"]  # 1 + if + if + or + for + if = 6
    assert findings["unassigned"] == ["sprout"]
    assert findings["cycles"] == [
        {"level": "component", "members": ["core", "io"], "closing": [{"from": "io", "to": "core"}]},
        {"level": "module", "members": ["sprout.core.schedule", "sprout.io.pump"],
         "closing": [{"from": "sprout.io.pump", "to": "sprout.core.schedule"}]},
    ]
    assert findings["violations"] == [{
        "module": "sprout.core.schedule", "line": 4, "imports": "sprout.io.pump", "from": "pure",
        "to": "device", "reason": "The core never touches a device.",
    }]
    assert doc["rules"] == [{"from": "pure", "to": "device", "reason": "The core never touches a device.",
                            "except": ["src/sprout/core/__init__.py", "src/sprout/core/plant.py"]}]
    assert doc["system"] == {
        "boxes": [
            {"id": "pi", "label": "Garden computer", "kind": "machine", "description": None,
             "components": ["cli", "core", "io"]},
            {"id": "sensor", "label": "Soil sensor", "kind": "external", "description": "Reports soil moisture.",
             "components": []},
        ],
        "arrows": [{"from": "pi", "to": "sensor", "label": "I2C"}],
    }
    assert doc["extras"] == {}
    modules = {m["name"]: m for m in doc["modules"]}
    assert modules["sprout.core.schedule"]["tags"] == ["pure"]
    assert modules["sprout.core.plant"]["classes"] == ["sprout.core.plant:Fern", "sprout.core.plant:Plant"]
    assert modules["sprout.core.plant"]["lines"] == {"total": 16, "code": 7, "comment": 1, "doc": 2, "blank": 6}
    # core: Ca from cli and pump; Ce to pump; A: Plant of Plant and Fern. Functions: the two
    # thirst methods (1 each), due (6) and run (1 + for + if = 3).
    core = doc["components"][1]["metrics"]
    assert {k: core[k] for k in ("ca", "ce", "i", "a", "d")} == {"ca": 2, "ce": 1, "i": 0.333, "a": 0.5, "d": 0.167}
    assert (core["functions"], core["complexity_mean"], core["complexity_max"]) == (4, 2.75, 6)


def test_no_docstrings_drops_every_doc(tmp_path):
    _, out = extract(project(tmp_path), "--no-docstrings")
    doc = json.loads(out.read_text(encoding="utf-8"))
    docs = [item["doc"] for key in ("modules", "classes", "functions") for item in doc[key]]
    assert docs and all(d is None for d in docs)


# --- SO-6: determinism -------------------------------------------------------------------------


def test_so_6_two_runs_give_the_same_bytes(tmp_path):
    """In fresh interpreters with different hash seeds, from different working folders, with
    the config given as an absolute and as a relative path."""
    folder = project(tmp_path)
    outputs = []
    for seed, cwd, config in [("1", tmp_path, folder / "shapeof.toml"), ("2", folder, Path("shapeof.toml"))]:
        out = tmp_path / f"run{seed}.json"
        env = dict(os.environ, PYTHONHASHSEED=seed)
        subprocess.run([sys.executable, "-m", "shapeof", "extract", "--config", str(config), "--out", str(out)],
                       cwd=cwd, env=env, check=True, capture_output=True)
        outputs.append(out.read_bytes())
    assert outputs[0] == outputs[1] == expected_bytes()


# --- NFR-2: nothing about the machine ----------------------------------------------------------


def test_no_absolute_path_user_or_host_in_the_output(tmp_path):
    user, host = getpass.getuser(), socket.gethostname()
    folder = project(tmp_path / f"{user}-{host}", "sprout")
    _, out = extract(folder)
    text = out.read_text(encoding="utf-8")
    assert str(tmp_path) not in text and str(Path.home()) not in text
    for name in (user, host):
        if len(name) >= 3 and name not in expected_bytes().decode("utf-8"):
            assert name not in text
    doc = json.loads(text)
    paths = [m["path"] for m in doc["modules"]] + [e["path"] for e in doc["errors"]]
    assert paths and not any(p.startswith("/") or ":" in p for p in paths)


# --- The commit and its date (FR-5.1) ----------------------------------------------------------


def git(folder: Path, *args: str) -> str:
    env = dict(os.environ, GIT_AUTHOR_NAME="Tester", GIT_AUTHOR_EMAIL="tester@example.com",
               GIT_COMMITTER_NAME="Tester", GIT_COMMITTER_EMAIL="tester@example.com",
               GIT_AUTHOR_DATE="2026-03-01T10:20:30-05:00", GIT_COMMITTER_DATE="2026-03-01T10:20:30-05:00")
    return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args],
                          cwd=folder, env=env, check=True, capture_output=True, text=True).stdout.strip()


def test_the_commit_and_its_committer_date_in_utc(tmp_path):
    folder = project(tmp_path)
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "plants")
    out = tmp_path / "o.json"
    # In Tokyo the commit was on 2 March: a date in local time would show it, on any machine.
    subprocess.run([sys.executable, "-m", "shapeof", "extract", "--config", str(folder / "shapeof.toml"),
                    "--out", str(out)], env=dict(os.environ, TZ="Asia/Tokyo"), check=True, capture_output=True)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["project"]["commit"] == git(folder, "rev-parse", "HEAD")
    assert doc["project"]["date"] == "2026-03-01T15:20:30Z"


def test_a_project_in_a_subfolder_of_a_repository_gets_its_commit(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    folder = project(repo)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "plants")
    _, out = extract(folder)
    assert json.loads(out.read_text(encoding="utf-8"))["project"]["commit"] == git(repo, "rev-parse", "HEAD")


def test_a_repository_without_commits_gives_null(tmp_path):
    folder = project(tmp_path)
    git(folder, "init", "-q")
    _, out = extract(folder)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert (doc["project"]["commit"], doc["project"]["date"]) == (None, None)


# --- Exit codes and messages -------------------------------------------------------------------


def run(capsys, *argv: str) -> tuple[int, str]:
    code = cli.main(list(argv))
    return code, capsys.readouterr().err


def test_files_that_do_not_parse_exit_0_and_are_named(tmp_path, capsys):
    folder = project(tmp_path)
    code, err = run(capsys, "extract", "--config", str(folder / "shapeof.toml"), "--out", str(tmp_path / "o.json"))
    assert code == 0
    assert err == f"shapeof: 1 error, listed under errors in {tmp_path / 'o.json'}\n"


def test_strict_exits_1_on_any_error_and_still_writes(tmp_path, capsys):
    folder = project(tmp_path)
    out = tmp_path / "o.json"
    code, err = run(capsys, "extract", "--config", str(folder / "shapeof.toml"), "--out", str(out), "--strict")
    assert code == 1 and "1 error," in err
    assert json.loads(out.read_text(encoding="utf-8"))["errors"]


def test_strict_exits_0_without_errors(tmp_path, capsys):
    folder = project(tmp_path)
    (folder / "src" / "sprout" / "io" / "broken.py").unlink()
    code, err = run(capsys, "extract", "--config", str(folder / "shapeof.toml"), "--out", str(tmp_path / "o.json"), "--strict")
    assert (code, err) == (0, "")


@pytest.mark.parametrize(("change", "message"), [
    (lambda f: (f / "shapeof.toml").write_text('[project]\nname = "x"\ncolour = "red"\n', encoding="utf-8"),
     "project: unknown key 'colour'"),
    (lambda f: (f / "shapeof.toml").write_text("[project\n", encoding="utf-8"), "is not valid TOML"),
    (lambda f: (f / "shapeof.toml").unlink(), "cannot read"),
    (lambda f: shutil.rmtree(f / "src"), "project.roots[0]"),
    (lambda f: (f / "shapeof.toml").write_text(
        (f / "shapeof.toml").read_text(encoding="utf-8").replace('"src/sprout/cli.py"', '"src/sprout/**"'),
        encoding="utf-8"), "more than one component"),
], ids=["unknown-key", "not-toml", "missing-config", "missing-root", "overlapping-components"])
def test_a_config_that_cannot_be_used_exits_2_and_writes_nothing(tmp_path, capsys, change, message):
    folder = project(tmp_path)
    change(folder)
    out = tmp_path / "o.json"
    code, err = run(capsys, "extract", "--config", str(folder / "shapeof.toml"), "--out", str(out))
    assert code == 2
    assert err.startswith("shapeof: ") and message in err and err.count("\n") == 1
    assert not out.exists()


def test_an_output_that_cannot_be_written_exits_2(tmp_path, capsys):
    folder = project(tmp_path)
    code, err = run(capsys, "extract", "--config", str(folder / "shapeof.toml"), "--out", str(tmp_path / "no" / "o.json"))
    assert code == 2 and err.startswith("shapeof: cannot write ") and err.count("\n") == 1


def test_missing_arguments_are_a_usage_error(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["extract", "--out", "o.json"])
    assert stop.value.code == 2
    assert "--config" in capsys.readouterr().err


# --- Errors from several places in one file ----------------------------------------------------


def test_a_repeated_error_is_listed_once(tmp_path):
    """Two imports that climb too far on one line give the same entry; the data holds it once."""
    folder = tmp_path / "p"
    (folder / "pkg").mkdir(parents=True)
    (folder / "shapeof.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
    (folder / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "pkg" / "m.py").write_text("from ... import a; from ... import b\n", encoding="utf-8")
    code, out = extract(folder)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["errors"] == [{"path": "pkg/m.py", "line": 1, "message": "relative import climbs above the top-level package"}]
    assert "pkg.m" in [m["name"] for m in doc["modules"]]  # the module is still extracted
    assert code == 0


# --- NFR-4: speed ------------------------------------------------------------------------------


def test_100000_lines_extract_and_render_well_within_the_budget(tmp_path):
    """NFR-4 gives extract and render 30 seconds together for 100,000 lines; the test allows half."""
    folder = tmp_path / "big"
    (folder / "pkg").mkdir(parents=True)
    (folder / "shapeof.toml").write_text(
        '[project]\nname = "big"\n\n[[component]]\nname = "all"\npaths = ["pkg/**"]\n', encoding="utf-8")
    (folder / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    body = "".join(
        f"def f{i}(x, y):\n    \"\"\"Step {i}.\"\"\"\n    if x > y or x < 0:\n        return [v for v in range(x) if v]\n"
        f"    for v in range(y):\n        x += v\n    return x\n\n\n"
        for i in range(111)
    )  # 9 lines per function, 999 per module
    for n in range(100):
        (folder / "pkg" / f"m{n:03}.py").write_text(f"from pkg import m{(n + 1) % 100:03}\n" + body, encoding="utf-8")
    start = time.perf_counter()
    code, out = extract(folder)
    page = tmp_path / "big.html"
    assert cli.main(["render", str(out), "--out", str(page)]) == 0
    elapsed = time.perf_counter() - start
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and sum(m["lines"]["total"] for m in doc["modules"]) == 100_000
    assert page.read_text(encoding="utf-8").count('class="m ') == 101
    assert elapsed < 15, f"{elapsed:.1f} s"
