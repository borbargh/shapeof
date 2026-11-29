"""Step 1: the package installs, reports its version, and depends on the standard library only."""

import ast
import subprocess
import sys
from pathlib import Path

import shapeof

PACKAGE_DIR = Path(shapeof.__file__).parent


def test_version_is_a_string():
    assert isinstance(shapeof.__version__, str)
    assert shapeof.__version__.count(".") == 2


def test_cli_prints_version():
    result = subprocess.run(
        [sys.executable, "-m", "shapeof", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == f"shapeof {shapeof.__version__}"


def test_cli_without_command_fails_with_usage():
    result = subprocess.run(
        [sys.executable, "-m", "shapeof"], capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "usage:" in result.stderr


def _top_level_imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_package_imports_only_the_standard_library():
    """NFR-3: the extractor and the renderer use the standard library only."""
    allowed = set(sys.stdlib_module_names) | {"shapeof"}
    files = sorted(PACKAGE_DIR.rglob("*.py"))
    assert files
    offenders = {
        str(path.relative_to(PACKAGE_DIR)): sorted(_top_level_imports(path) - allowed)
        for path in files
    }
    assert {k: v for k, v in offenders.items() if v} == {}
