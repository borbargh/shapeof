"""Step 4: finding, naming and reading the modules under the source roots (docs/format.md, Modules).

Every fixture is an invented tree built in a temporary folder, so that symlinks and non-UTF-8
bytes need not be committed.
"""

import os
from pathlib import Path

import pytest

from shapeof import config, discover
from shapeof.config import ConfigError

CONFIG = """
[project]
name = "fixture"
roots = {roots}
exclude = ["src/**/generated/**", "src/skip_me.py"]

[[component]]
name = "app"
paths = ["src/**"]

[[tag]]
name = "web"
paths = ["src/shop/web/**"]
"""


def make(tmp_path: Path, files: dict[str, str | bytes], roots: str = '["src"]') -> config.Config:
    """Write a config and a tree of files; return the loaded config."""
    (tmp_path / "shapeof.toml").write_text(CONFIG.format(roots=roots), encoding="utf-8")
    for rel, content in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return config.load(tmp_path / "shapeof.toml")


def names(result: discover.Discovery) -> dict[str, str]:
    return {m.name: m.path for m in result.modules}


def errors(result: discover.Discovery) -> dict[str, str]:
    return {e["path"]: e["message"] for e in result.errors}


# --- Naming ------------------------------------------------------------------------------------


def test_modules_are_named_by_their_dotted_path_from_the_root(tmp_path):
    cfg = make(tmp_path, {"src/shop/cart.py": "", "src/shop/web/views.py": "", "src/tool.py": ""})
    result = discover.discover(cfg)
    assert names(result) == {
        "shop.cart": "src/shop/cart.py",
        "shop.web.views": "src/shop/web/views.py",
        "tool": "src/tool.py",
    }
    assert result.errors == ()


def test_a_package_init_is_the_package(tmp_path):
    cfg = make(tmp_path, {"src/shop/__init__.py": "", "src/shop/web/__init__.py": ""})
    assert names(discover.discover(cfg)) == {
        "shop": "src/shop/__init__.py",
        "shop.web": "src/shop/web/__init__.py",
    }


def test_a_namespace_package_names_its_modules_but_is_not_a_module(tmp_path):
    cfg = make(tmp_path, {"src/shop/__init__.py": "", "src/shop/store/memory.py": ""})
    assert names(discover.discover(cfg)) == {
        "shop": "src/shop/__init__.py",
        "shop.store.memory": "src/shop/store/memory.py",
    }


def test_an_init_directly_in_a_root_has_no_name(tmp_path):
    result = discover.discover(make(tmp_path, {"src/__init__.py": "", "src/a.py": ""}))
    assert names(result) == {"a": "src/a.py"}
    assert "directly in the source root" in errors(result)["src/__init__.py"]


def test_the_package_wins_over_a_module_of_the_same_name(tmp_path):
    cfg = make(tmp_path, {"src/shop.py": "", "src/shop/__init__.py": "", "src/shop/cart.py": ""})
    result = discover.discover(cfg)
    assert names(result) == {"shop": "src/shop/__init__.py", "shop.cart": "src/shop/cart.py"}
    assert errors(result) == {
        "src/shop.py": "shop is also the package src/shop/__init__.py, which Python imports instead"
    }


def test_the_first_root_wins_when_two_roots_give_one_name(tmp_path):
    cfg = make(tmp_path, {"src/util.py": "", "lib/util.py": "", "lib/extra.py": ""}, '["src", "lib"]')
    result = discover.discover(cfg)
    assert names(result) == {"util": "src/util.py", "extra": "lib/extra.py"}
    assert errors(result) == {
        "lib/util.py": "util is also src/util.py, under an earlier source root, which Python imports instead"
    }


def test_root_dot_names_from_the_project_root(tmp_path):
    cfg = make(tmp_path, {"shop/__init__.py": "", "setup_tasks.py": ""}, '["."]')
    assert names(discover.discover(cfg)) == {"setup_tasks": "setup_tasks.py", "shop": "shop/__init__.py"}


def test_unicode_names_are_normalized_like_python_identifiers(tmp_path):
    decomposed = "thème"  # "thème" written as e + combining grave accent
    cfg = make(tmp_path, {f"src/{decomposed}.py": ""})
    [module] = discover.discover(cfg).modules
    assert module.name == "thème"
    assert module.path == f"src/{decomposed}.py"


# --- What is left out --------------------------------------------------------------------------


def test_excluded_files_are_skipped_without_an_error(tmp_path):
    cfg = make(tmp_path, {"src/a.py": "", "src/skip_me.py": "", "src/x/generated/b.py": ""})
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert result.errors == ()


def test_only_py_files_are_modules(tmp_path):
    cfg = make(tmp_path, {"src/a.py": "", "src/a.pyi": "", "src/notes.txt": "", "src/b.pyc": b"\0"})
    assert names(discover.discover(cfg)) == {"a": "src/a.py"}


def test_hidden_folders_are_skipped_without_an_error(tmp_path):
    cfg = make(tmp_path, {"src/a.py": "", "src/.cache/b.py": "", "src/.venv/lib/c.py": ""})
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert result.errors == ()


def test_names_python_cannot_import_are_errors(tmp_path):
    cfg = make(tmp_path, {"src/a.py": "", "src/run-me.py": "", "src/my-tools/b.py": "", "src/my-tools/c.py": ""})
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert errors(result) == {
        "src/my-tools": "my-tools is not a Python name, so nothing under it is a module",
        "src/run-me.py": "run-me is not a Python name, so the file is not a module",
    }


# --- Symlinks ----------------------------------------------------------------------------------


@pytest.fixture
def outside(tmp_path):
    """A folder next to the project, which no symlink may lead into."""
    folder = tmp_path / "outside"
    folder.mkdir()
    (folder / "secret.py").write_text("TOKEN = 1\n", encoding="utf-8")
    return folder


def test_symlinks_are_never_followed(tmp_path, outside):
    project = tmp_path / "project"
    project.mkdir()
    cfg = make(project, {"src/a.py": ""})
    os.symlink(outside / "secret.py", project / "src" / "leak.py")
    os.symlink(outside, project / "src" / "leakdir")
    os.symlink(project / "src" / "a.py", project / "src" / "alias.py")
    os.symlink(project / "src", project / "src" / "loop")
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert errors(result) == {
        "src/alias.py": "a symlink, not followed",
        "src/leak.py": "a symlink, not followed",
        "src/leakdir": "a symlink, not followed",
        "src/loop": "a symlink, not followed",
    }


def test_a_root_that_is_a_symlink_is_refused(tmp_path, outside):
    project = tmp_path / "project"
    project.mkdir()
    cfg = make(project, {})
    os.symlink(outside, project / "src")
    with pytest.raises(ConfigError, match="project.roots\\[0\\]: 'src' is a symlink"):
        discover.discover(cfg)


# --- Reading -----------------------------------------------------------------------------------


def test_utf8_is_the_default_encoding(tmp_path):
    cfg = make(tmp_path, {"src/a.py": 'NAME = "café"\n'})
    [module] = discover.discover(cfg).modules
    assert module.text == 'NAME = "café"\n'


def test_a_pep_263_coding_line_is_honoured(tmp_path):
    source = '# -*- coding: latin-1 -*-\nNAME = "café"\n'
    cfg = make(tmp_path, {"src/a.py": source.encode("latin-1")})
    [module] = discover.discover(cfg).modules
    assert module.text == source


def test_a_byte_order_mark_is_dropped(tmp_path):
    cfg = make(tmp_path, {"src/a.py": b"\xef\xbb\xbf" + 'NAME = "café"\n'.encode()})
    [module] = discover.discover(cfg).modules
    assert module.text == 'NAME = "café"\n'


@pytest.mark.parametrize(
    "content, message",
    [
        (b'NAME = "caf\xe9"\n', "invalid or missing encoding declaration"),
        (b'X = 1\nY = 2\nNAME = "caf\xe9"\n', "cannot be decoded as utf-8"),
        (b"# -*- coding: klingon -*-\nX = 1\n", "unknown encoding"),
        (b"\xef\xbb\xbf# -*- coding: latin-1 -*-\nX = 1\n", "encoding problem"),
    ],
    ids=["invalid-utf8-first-line", "invalid-utf8-later", "unknown-codec", "bom-and-latin-1"],
)
def test_a_file_that_cannot_be_decoded_is_an_error(tmp_path, content, message):
    cfg = make(tmp_path, {"src/a.py": "", "src/bad.py": content})
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert message in errors(result)["src/bad.py"]
    assert "\n" not in errors(result)["src/bad.py"]


# --- Components, tags, roots -------------------------------------------------------------------


def test_modules_carry_their_component_and_tags(tmp_path):
    cfg = make(tmp_path, {"src/shop/web/views.py": "", "src/shop/cart.py": ""})
    by_name = {m.name: m for m in discover.discover(cfg).modules}
    assert (by_name["shop.web.views"].component, by_name["shop.web.views"].tags) == ("app", ("web",))
    assert (by_name["shop.cart"].component, by_name["shop.cart"].tags) == ("app", ())


def test_a_file_in_two_components_is_a_config_error(tmp_path):
    cfg = make(tmp_path, {"src/a.py": ""})
    text = (tmp_path / "shapeof.toml").read_text() + '\n[[component]]\nname = "more"\npaths = ["src/*.py"]\n'
    (tmp_path / "shapeof.toml").write_text(text)
    with pytest.raises(ConfigError, match="src/a.py.*app.*more"):
        discover.discover(config.load(tmp_path / "shapeof.toml"))


@pytest.mark.parametrize("make_root", [lambda p: None, lambda p: (p / "src").write_text("")],
                         ids=["missing", "a-file"])
def test_a_root_must_be_a_folder(tmp_path, make_root):
    cfg = make(tmp_path, {})
    make_root(tmp_path)
    with pytest.raises(ConfigError, match="project.roots\\[0\\]: 'src' is not a folder"):
        discover.discover(cfg)


def test_results_are_sorted_and_repeatable(tmp_path):
    files = {f"src/m{i}/__init__.py": "" for i in (3, 1, 2)} | {"src/z.py": "", "src/a-b.py": ""}
    cfg = make(tmp_path, files)
    first, second = discover.discover(cfg), discover.discover(cfg)
    assert first == second
    assert [m.name for m in first.modules] == ["m1", "m2", "m3", "z"]
    assert [e["path"] for e in first.errors] == sorted(e["path"] for e in first.errors)


def test_an_excluded_folder_with_a_non_python_name_is_not_an_error(tmp_path):
    cfg = make(tmp_path, {"src/a.py": "", "src/skip-me/b.py": "", "src/keep-me/c.py": ""})
    text = (tmp_path / "shapeof.toml").read_text().replace(
        'exclude = ["src/**/generated/**", "src/skip_me.py"]', 'exclude = ["src/skip-me/**"]'
    )
    (tmp_path / "shapeof.toml").write_text(text)
    result = discover.discover(config.load(tmp_path / "shapeof.toml"))
    assert list(errors(result)) == ["src/keep-me"]


def test_every_error_entry_fits_the_data_format(tmp_path, outside):
    """The entries go straight into the data file's errors list."""
    import json

    import jsonschema

    from shapeof import dataformat

    project = tmp_path / "project"
    project.mkdir()
    cfg = make(project, {
        "src/__init__.py": "", "src/shop.py": "", "src/shop/__init__.py": "", "src/run-me.py": "",
        "src/my-tools/b.py": "", "src/bad.py": b"\xff\xfe\x00", "src/odd.py": b"# coding: klingon\n",
    })
    os.symlink(outside, project / "src" / "leakdir")
    result = discover.discover(cfg)
    assert len(result.errors) == 7
    doc = json.loads((Path(__file__).resolve().parents[1] / "examples/data/minimal.json").read_text())
    doc["errors"] = list(result.errors)
    jsonschema.Draft202012Validator(dataformat.schema()).validate(doc)
    dataformat.check(doc)


def test_an_excluded_symlink_is_not_reported(tmp_path, outside):
    """Excluding a folder silences it whatever it is, a symlink included."""
    project = tmp_path / "project"
    project.mkdir()
    cfg = make(project, {"src/a.py": ""})
    text = (project / "shapeof.toml").read_text().replace(
        'exclude = ["src/**/generated/**", "src/skip_me.py"]', 'exclude = ["src/vendor/**", "src/link.py"]'
    )
    (project / "shapeof.toml").write_text(text)
    os.symlink(outside, project / "src" / "vendor")
    os.symlink(outside / "secret.py", project / "src" / "link.py")
    result = discover.discover(config.load(project / "shapeof.toml"))
    assert result.errors == ()


def test_a_folder_that_cannot_be_read_is_an_error(tmp_path):
    cfg = make(tmp_path, {"src/a.py": "", "src/locked/b.py": ""})
    _lock(tmp_path / "src" / "locked")
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert errors(result)["src/locked"].startswith("cannot be read")


def test_a_root_that_cannot_be_read_is_refused(tmp_path):
    cfg = make(tmp_path, {"src/a.py": ""})
    _lock(tmp_path / "src")
    with pytest.raises(ConfigError, match="project.roots\\[0\\]: 'src' cannot be read"):
        discover.discover(cfg)


def test_a_wholly_excluded_folder_is_not_entered(tmp_path):
    """NFR-4: a vendored tree is skipped, not walked file by file. A locked folder inside it
    would be an error if the walk went in."""
    cfg = make(tmp_path, {"src/a.py": "", "src/x/generated/b.py": "", "src/x/generated/deep/c.py": ""})
    _lock(tmp_path / "src" / "x" / "generated" / "deep")
    result = discover.discover(cfg)
    assert names(result) == {"a": "src/a.py"}
    assert result.errors == ()


@pytest.fixture(autouse=True)
def _unlock_afterwards():
    """Give locked folders their permissions back, so pytest can delete them."""
    yield
    for folder in _LOCKED:
        folder.chmod(0o755)
    _LOCKED.clear()


_LOCKED: list[Path] = []


def _lock(folder: Path) -> None:
    if os.geteuid() == 0:
        pytest.skip("permissions do not stop root")
    folder.chmod(0)
    _LOCKED.append(folder)
