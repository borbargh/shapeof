"""The data format (docs/format.md): its version, the canonical writer, and the checks a reader
runs: the shape the JSON Schema gives, and what it cannot express (sort order, uniqueness,
rounding, the version a reader knows)."""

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
    """Raise FormatError unless doc is in this format version, has the schema's shape, and is
    sorted, unique and rounded.

    The shape is the schema's structure: every object's keys (required, and no others where it is
    closed), and each value's type, enum or const, and item count. A module's component, classes
    and functions must also be in the document. The schema's string patterns,
    lengths and number ranges are left to a JSON Schema validator (tests/test_format.py runs one)."""
    version = doc.get("format") if isinstance(doc, dict) else None
    if version != FORMAT:
        raise FormatError(f"unknown data format {version!r}: this shapeof reads format {FORMAT}")
    spec = schema()
    _shape(doc, spec, spec, "")
    _references(doc)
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


def _references(doc: dict) -> None:
    """Every name the page follows exists: a module's component, classes and functions, a box's
    components, and an arrow's boxes."""
    components = {c["name"] for c in doc["components"]}
    classes = {c["id"] for c in doc["classes"]}
    functions = {f["id"] for f in doc["functions"]}
    for m in doc["modules"]:
        if m["component"] is not None and m["component"] not in components:
            raise FormatError(f"modules: {m['name']!r} is in component {m['component']!r}, which is not in components")
        for key, known in (("classes", classes), ("functions", functions)):
            missing = [i for i in m[key] if i not in known]
            if missing:
                raise FormatError(f"modules: {m['name']!r} lists {key} {missing[0]!r}, which is not in {key}")
    boxes = {b["id"] for b in doc["system"]["boxes"]}
    for b in doc["system"]["boxes"]:
        for c in b["components"]:
            if c not in components:
                raise FormatError(f"system.boxes: {b['id']!r} lists component {c!r}, which is not in components")
    for a in doc["system"]["arrows"]:
        for end in (a["from"], a["to"]):
            if end not in boxes:
                raise FormatError(f"system.arrows: {a['from']!r} → {a['to']!r} names {end!r}, which is not in system.boxes")


_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _shape(value, node, root: dict, where: str) -> None:
    """Raise FormatError where value breaks the structure of schema node (see check)."""
    if node is False:
        raise FormatError(f"{where or 'the data'}: no value is allowed here")
    if "$ref" in node:
        target = root
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        _shape(value, target, root, where)
    if "oneOf" in node:
        for branch in node["oneOf"]:
            try:
                _shape(value, branch, root, where)
                break
            except FormatError:
                continue
        else:
            raise FormatError(f"{where or 'the data'}: {value!r} has none of the allowed shapes")
    kinds = node.get("type")
    if kinds is not None:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(_TYPES[k](value) for k in kinds):
            raise FormatError(f"{where or 'the data'}: must be {' or '.join(kinds)}, not {type(value).__name__}")
    if "const" in node and value != node["const"]:
        raise FormatError(f"{where}: must be {node['const']!r}")
    if "enum" in node and value not in node["enum"]:
        raise FormatError(f"{where}: must be one of {node['enum']!r}")
    if isinstance(value, dict):
        properties = node.get("properties", {})
        for key in node.get("required", []):
            if key not in value:
                raise FormatError(f"{where}.{key}: missing" if where else f"{key}: missing")
        for key, item in value.items():
            here = f"{where}.{key}" if where else key
            if key in properties:
                _shape(item, properties[key], root, here)
            elif node.get("additionalProperties") is False:
                raise FormatError(f"{here}: not a key of this format")
    if isinstance(value, list):
        if len(value) < node.get("minItems", 0) or len(value) > node.get("maxItems", len(value)):
            raise FormatError(f"{where}: has {len(value)} items")
        prefix = node.get("prefixItems", [])
        for i, item in enumerate(value):
            rest = node.get("items", True)
            sub = prefix[i] if i < len(prefix) else rest
            if sub is not True:
                _shape(item, sub, root, f"{where}[{i}]")
