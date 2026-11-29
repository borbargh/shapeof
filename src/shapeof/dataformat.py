"""The data format (docs/format.md): its version, the canonical writer, and the checks that the
JSON Schema cannot express (sort order, uniqueness, rounding, the version a reader knows)."""

import json
import sys
from importlib import resources

FORMAT = 1
DECIMALS = 3
DOC_MAX = 120


class FormatError(ValueError):
    """A data file does not follow the data format."""


def schema() -> dict:
    """The JSON Schema of this format version, shipped inside the package."""
    text = resources.files("shapeof").joinpath(f"format-v{FORMAT}.schema.json").read_text("utf-8")
    return json.loads(text)


def python_version() -> str:
    """The running Python's minor version, as tool.python records it ("3.14")."""
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def dumps(doc: dict) -> str:
    """The canonical text of a data file: sorted keys, two-space indent, UTF-8, final newline.

    Raises ValueError for NaN or infinity, which are not JSON."""
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def _itself(value):
    return value


def _by(*fields):
    return lambda item: tuple(item[f] for f in fields)


# Every list in the format and its sort key; each list is strictly ascending (no duplicates).
# Strings compare by Unicode code point, as Python's < does.
# Class bases (source order) and line spans are the only lists not here.
SORTED = [
    ("components", _by("name")),
    ("components[].modules", _itself),
    ("modules", _by("name")),
    ("modules[].tags", _itself),
    ("modules[].imports", _by("line", "module")),
    ("modules[].classes", _itself),
    ("modules[].functions", _itself),
    ("classes", _by("id")),
    ("classes[].methods", _itself),
    ("functions", _by("id")),
    ("rules", _by("from", "to", "reason")),
    ("rules[].except", _itself),
    ("system.boxes", _by("id")),
    ("system.boxes[].components", _itself),
    ("system.arrows", _by("from", "to", "label")),
    ("findings.violations", _by("module", "line", "imports", "from", "to")),
    ("findings.cycles", lambda c: (c["level"], tuple(c["members"]))),
    ("findings.cycles[].members", _itself),
    ("findings.cycles[].closing", _by("from", "to")),
    ("findings.complex", _itself),
    ("findings.unassigned", _itself),
    ("errors", lambda e: (e["path"], e["line"] is not None, e["line"] or 0, e["message"])),
]

# Every float in the format: rounded to DECIMALS places and written as a float (0.0, not 0).
ROUNDED = [
    f"{unit}[].metrics.{name}"
    for unit, names in [
        ("components", ["i", "a", "d", "complexity_mean"]),
        ("modules", ["i", "a", "d"]),
    ]
    for name in names
]


def _at(node, path: str):
    """Every value at a path such as "modules[].imports"; "[]" walks each item of a list."""
    nodes = [node]
    for part in path.split("."):
        key = part.removesuffix("[]")
        nodes = [n[key] for n in nodes]
        if part.endswith("[]"):
            nodes = [item for n in nodes for item in n]
    return nodes


def check(doc: dict) -> None:
    """Raise FormatError unless doc is in this format version, sorted, unique and rounded.

    It assumes nothing beyond what it reads; use the JSON Schema for the full shape."""
    version = doc.get("format") if isinstance(doc, dict) else None
    if version != FORMAT:
        raise FormatError(f"unknown data format {version!r}: this shapeof reads format {FORMAT}")
    try:
        for path, key in SORTED:
            for items in _at(doc, path):
                keys = [key(item) for item in items]
                for before, after in zip(keys, keys[1:]):
                    if not before < after:
                        raise FormatError(
                            f"{path} must be sorted by its key, with no duplicates: "
                            f"{after!r} comes after {before!r}"
                        )
        for path in ROUNDED:
            for value in _at(doc, path):
                if type(value) is not float or round(value, DECIMALS) != value:
                    raise FormatError(f"{path} must be a float rounded to {DECIMALS} places: {value!r}")
    except (KeyError, TypeError) as error:
        raise FormatError(f"the data does not match the format's shape: {error!r}") from error
