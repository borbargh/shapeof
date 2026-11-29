"""Step 3: the project config, shapeof.toml (SPEC FR-2, docs/config.md)."""

import json
from pathlib import Path

import pytest

from shapeof import config
from shapeof.config import ConfigError

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "lending" / "shapeof.toml"

MINIMAL = """
[project]
name = "tiny"

[[component]]
name = "app"
paths = ["**"]
"""


def load_text(tmp_path: Path, text: str) -> config.Config:
    path = tmp_path / "shapeof.toml"
    path.write_text(text, encoding="utf-8")
    return config.load(path)


# --- Globs -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "glob, path, matches",
    [
        ("src/a.py", "src/a.py", True),
        ("src/a.py", "src/a.pyc", False),
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/x/a.py", False),
        ("src/?.py", "src/a.py", True),
        ("src/?.py", "src/ab.py", False),
        ("src/**", "src/a.py", True),
        ("src/**", "src/x/y/a.py", True),
        ("src/**", "srcx/a.py", False),
        ("**/test_*.py", "test_a.py", True),
        ("**/test_*.py", "x/y/test_a.py", True),
        ("**/test_*.py", "x/y/a_test.py", False),
        ("src/**/web/*.py", "src/web/a.py", True),
        ("src/**/web/*.py", "src/x/y/web/a.py", True),
        ("**", "a.py", True),
        ("src/a+b.py", "src/a+b.py", True),
        ("src/[ab].py", "src/a.py", False),
        ("src/thème.py", "src/thème.py", True),
    ],
)
def test_glob_matching(glob, path, matches):
    assert config.glob_matches(glob, path) is matches


@pytest.mark.parametrize("glob", ["", "/src/**", "src\\a.py", "src/../a.py", "./src/**", "src//a.py", "src/"])
def test_glob_must_be_a_relative_posix_pattern(tmp_path, glob):
    with pytest.raises(ConfigError, match="component\\[0\\].paths\\[0\\]"):
        load_text(tmp_path, MINIMAL.replace('"**"', json.dumps(glob)))


# --- The example config ------------------------------------------------------------------------


def test_example_config_loads():
    cfg = config.load(EXAMPLE)
    assert cfg.root == EXAMPLE.parent
    assert (cfg.name, cfg.language, cfg.roots) == ("lending", "python", ("src",))
    assert cfg.complexity_threshold == 10
    assert [c.name for c in cfg.components] == ["domain", "store", "web"]
    assert cfg.components[0].description == "Books, loans and the rules for renewing them."
    assert [t.name for t in cfg.tags] == ["core", "adapter"]
    assert cfg.rules == (
        config.Rule("core", "adapter", "Ports and adapters: the core does no I/O.", ()),
    )
    assert [b.id for b in cfg.boxes] == ["app", "browser"]
    assert cfg.boxes[1] == config.Box("browser", "Member's browser", "external", None, ())
    assert cfg.arrows == (config.Arrow("browser", "app", "HTTP"),)


def test_example_config_agrees_with_the_example_data():
    """Every module in lending.json gets the component and tags recorded there."""
    cfg = config.load(EXAMPLE)
    data = json.loads((ROOT / "examples" / "data" / "lending.json").read_text(encoding="utf-8"))
    for module in data["modules"]:
        assert cfg.component_for(module["path"]) == module["component"], module["name"]
        assert cfg.tags_for(module["path"]) == module["tags"], module["name"]
    assert [c.name for c in cfg.components] == [c["name"] for c in data["components"]]
    assert data["findings"]["complexity_threshold"] == cfg.complexity_threshold


@pytest.mark.parametrize(
    "exclude, folder, whole",
    [
        ("src/vendor/**", "src/vendor", True),
        ("src/vendor/**", "src/vendor/x/y", True),
        ("src/vendor/**", "src/vendorx", False),
        ("src/vendor/**", "src", False),
        ("**/node_modules/**", "web/node_modules", True),
        ("**/node_modules/**", "node_modules", True),
        ("src/**", "src/a", True),
        ("**", "anything", True),
        ("src/a/*/*.py", "src/a", False),  # src/a/b.py is not excluded
        ("src/vendor/*", "src/vendor", False),  # only one level
        ("src/vendor/**/*.py", "src/vendor", False),  # only .py files
    ],
)
def test_excludes_folder_only_when_every_file_under_it_is_excluded(tmp_path, exclude, folder, whole):
    cfg = load_text(tmp_path, MINIMAL.replace('name = "tiny"', f'name = "tiny"\nexclude = ["{exclude}"]'))
    assert cfg.excludes_folder(folder) is whole


def test_excluded():
    cfg = config.load(EXAMPLE)
    assert cfg.excluded("src/lending/__pycache__/domain.cpython-311.py")
    assert not cfg.excluded("src/lending/domain.py")


# --- Defaults ----------------------------------------------------------------------------------


def test_defaults(tmp_path):
    cfg = load_text(tmp_path, MINIMAL)
    assert cfg.language == "python"
    assert cfg.roots == (".",)
    assert cfg.exclude == ()
    assert cfg.complexity_threshold == 10
    assert cfg.components == (config.Component("app", ("**",), None),)
    assert (cfg.tags, cfg.rules, cfg.boxes, cfg.arrows) == ((), (), (), ())


def test_two_components_matching_one_module_is_an_error(tmp_path):
    cfg = load_text(tmp_path, MINIMAL + '\n[[component]]\nname = "web"\npaths = ["web/**"]\n')
    assert cfg.component_for("lib/a.py") == "app"
    with pytest.raises(ConfigError, match="web/a.py.*app.*web"):
        cfg.component_for("web/a.py")


def test_tags_overlap_and_come_back_sorted(tmp_path):
    cfg = load_text(
        tmp_path,
        MINIMAL + '\n[[tag]]\nname = "web"\npaths = ["**"]\n\n[[tag]]\nname = "api"\npaths = ["web/**"]\n',
    )
    assert cfg.tags_for("web/a.py") == ["api", "web"]
    assert cfg.tags_for("lib/a.py") == ["web"]


# --- Errors ------------------------------------------------------------------------------------

BAD = [
    ("toml_syntax", "[project\n", "not valid TOML"),
    ("no_project", '[[component]]\nname = "a"\npaths = ["**"]\n', "project: missing"),
    ("no_name", "[project]\n", "project.name: missing"),
    ("unknown_top_key", MINIMAL + "\n[metrics]\nx = 1\n", "unknown key 'metrics'"),
    ("unknown_project_key", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroot = "src"'), "project: unknown key 'root'"),
    ("unknown_component_key", MINIMAL + 'globs = ["x"]\n', "component\\[0\\]: unknown key 'globs'"),
    ("language", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nlanguage = "java"'), "project.language"),
    ("name_type", MINIMAL.replace('name = "tiny"', "name = 3"), "project.name: must be a string"),
    ("multiline_text", MINIMAL + 'description = """one\ntwo"""\n', "component\\[0\\].description: must be one line"),
    ("long_text", MINIMAL + f'description = "{"x" * 501}"\n', "component\\[0\\].description: at most 500"),
    ("no_paths", '[project]\nname = "t"\n\n[[component]]\nname = "a"\n', "component\\[0\\].paths: missing"),
    ("empty_paths", MINIMAL.replace('["**"]', "[]"), "component\\[0\\].paths: must not be empty"),
    ("bad_name", MINIMAL.replace('name = "app"', 'name = "my app"'), "component\\[0\\].name"),
    ("duplicate_component", MINIMAL + '\n[[component]]\nname = "app"\npaths = ["x/**"]\n', "component\\[1\\].name: 'app' is already"),
    ("component_tag_clash", MINIMAL + '\n[[tag]]\nname = "app"\npaths = ["**"]\n', "tag\\[0\\].name: 'app' is already"),
    ("rule_unknown_name", MINIMAL + '\n[[rule]]\nfrom = "app"\nto = "db"\nreason = "r"\n', "rule\\[0\\].to: 'db' is not a component or tag"),
    ("rule_no_reason", MINIMAL + '\n[[rule]]\nfrom = "app"\nto = "app"\n', "rule\\[0\\].reason: missing"),
    ("box_unknown_component", MINIMAL + '\n[[system.box]]\nid = "b"\nlabel = "B"\nkind = "service"\ncomponents = ["nope"]\n', "system.box\\[0\\].components\\[0\\]: 'nope' is not a component"),
    ("duplicate_box", MINIMAL + '\n[[system.box]]\nid = "b"\nlabel = "B"\nkind = "service"\n\n[[system.box]]\nid = "b"\nlabel = "C"\nkind = "store"\n', "system.box\\[1\\].id: 'b' is already"),
    ("arrow_unknown_box", MINIMAL + '\n[[system.box]]\nid = "b"\nlabel = "B"\nkind = "service"\n\n[[system.arrow]]\nfrom = "b"\nto = "c"\nlabel = "SQL"\n', "system.arrow\\[0\\].to: 'c' is not a box"),
    ("unknown_system_key", MINIMAL + '\n[system]\nboxes = []\n', "system: unknown key 'boxes'"),
    ("extra", MINIMAL + '\n[[extra]]\nname = "x"\ncommand = ["true"]\n', "extra: not supported"),
    ("absolute_root", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = ["/src"]'), "project.roots\\[0\\]"),
    ("parent_root", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = ["../src"]'), "project.roots\\[0\\]"),
    ("threshold_zero", MINIMAL.replace('name = "tiny"', 'name = "tiny"\ncomplexity_threshold = 0'), "project.complexity_threshold"),
    ("threshold_bool", MINIMAL.replace('name = "tiny"', 'name = "tiny"\ncomplexity_threshold = true'), "project.complexity_threshold"),
    ("duplicate_rule", MINIMAL + '\n[[rule]]\nfrom = "app"\nto = "app"\nreason = "r"\n' * 2, "rule\\[1\\]: the same from and to as rule\\[0\\]"),
    ("rule_ends_twice", MINIMAL + '\n[[rule]]\nfrom = "app"\nto = "app"\nreason = "r"\n' + '\n[[rule]]\nfrom = "app"\nto = "app"\nreason = "other"\n', "rule\\[1\\]: the same from and to as rule\\[0\\]"),
    ("duplicate_except", MINIMAL + '\n[[rule]]\nfrom = "app"\nto = "app"\nreason = "r"\nexcept = ["a/**", "a/**"]\n', "rule\\[0\\].except\\[1\\]: 'a/\\*\\*' is listed twice"),
    ("duplicate_box_component", MINIMAL + '\n[[system.box]]\nid = "b"\nlabel = "B"\nkind = "service"\ncomponents = ["app", "app"]\n', "system.box\\[0\\].components\\[1\\]: 'app' is listed twice"),
    ("duplicate_arrow", MINIMAL + '\n[[system.box]]\nid = "b"\nlabel = "B"\nkind = "service"\n' + '\n[[system.arrow]]\nfrom = "b"\nto = "b"\nlabel = "SQL"\n' * 2, "system.arrow\\[1\\]: the same from, to and label as system.arrow\\[0\\]"),
    ("duplicate_root", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = ["src", "src"]'), "project.roots\\[1\\]: 'src' is listed twice"),
    ("nested_root", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = ["src/lib", "src"]'), "project.roots\\[0\\]: 'src/lib' is inside the root 'src'"),
    ("dot_root_with_other", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = [".", "src"]'), "project.roots\\[1\\]: 'src' is inside the root '.'"),
    ("long_glob", MINIMAL.replace('["**"]', '["' + "a" * 510 + '/**"]'), "component\\[0\\].paths\\[0\\]: at most 512"),
    ("long_root", MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = ["' + "a" * 1025 + '"]'), "project.roots\\[0\\]: at most 1024"),
    ("threshold_string", MINIMAL.replace('name = "tiny"', 'name = "tiny"\ncomplexity_threshold = "10"'), "project.complexity_threshold"),
]


@pytest.mark.parametrize("text, message", [b[1:] for b in BAD], ids=[b[0] for b in BAD])
def test_bad_config_is_refused_with_its_location(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_text(tmp_path, text)


def test_sibling_roots_and_a_rule_to_itself_are_allowed(tmp_path):
    """Roots that only share a prefix are not nested; a rule may forbid imports within one name."""
    cfg = load_text(
        tmp_path,
        MINIMAL.replace('name = "tiny"', 'name = "tiny"\nroots = ["src", "src2", "lib/a", "lib/b"]')
        + '\n[[rule]]\nfrom = "app"\nto = "app"\nreason = "Modules in app stay independent."\n',
    )
    assert cfg.roots == ("src", "src2", "lib/a", "lib/b")
    assert cfg.rules[0].from_ == cfg.rules[0].to == "app"


def test_glob_and_root_at_their_caps_are_allowed(tmp_path):
    cfg = load_text(
        tmp_path,
        MINIMAL.replace('["**"]', '["' + "a" * 509 + '/**"]').replace(
            'name = "tiny"', 'name = "tiny"\nroots = ["' + "a" * 1024 + '"]'
        ),
    )
    assert len(cfg.components[0].paths[0]) == 512
    assert len(cfg.roots[0]) == 1024


def test_source_has_no_invisible_line_separators():
    """U+2028 and U+2029 are written as escapes, never as the characters themselves."""
    offenders = [
        str(path.relative_to(ROOT))
        for path in sorted((ROOT / "src").rglob("*.py")) + sorted((ROOT / "tests").rglob("*.py"))
        if "\u2028" in path.read_text(encoding="utf-8") or "\u2029" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_missing_file_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        config.load(tmp_path / "nope.toml")
