"""The project config, shapeof.toml (SPEC FR-2, docs/config.md): loading, checking, and the globs
that give each file its component and tags."""

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_COMPLEXITY_THRESHOLD = 10
NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
TEXT_MAX = 500
GLOB_MAX = 512  # the data format's caps (format-v1.schema.json)
PATH_MAX = 1024


class ConfigError(ValueError):
    """The config cannot be read, or breaks a rule in docs/config.md."""


@dataclass(frozen=True)
class Component:
    name: str
    paths: tuple[str, ...]
    description: str | None


@dataclass(frozen=True)
class Tag:
    name: str
    paths: tuple[str, ...]


@dataclass(frozen=True)
class Rule:
    from_: str
    to: str
    reason: str
    except_: tuple[str, ...]


@dataclass(frozen=True)
class Box:
    id: str
    label: str
    kind: str
    description: str | None
    components: tuple[str, ...]


@dataclass(frozen=True)
class Arrow:
    from_: str
    to: str
    label: str


@dataclass(frozen=True)
class Config:
    root: Path
    name: str
    language: str
    roots: tuple[str, ...]
    exclude: tuple[str, ...]
    complexity_threshold: int
    components: tuple[Component, ...]
    tags: tuple[Tag, ...]
    rules: tuple[Rule, ...]
    boxes: tuple[Box, ...]
    arrows: tuple[Arrow, ...]

    def component_for(self, path: str) -> str | None:
        """The one component whose globs match path, or None; two matches are a ConfigError."""
        names = [c.name for c in self.components if _any_match(c.paths, path)]
        if len(names) > 1:
            raise ConfigError(f"{path} is matched by more than one component: {', '.join(names)}")
        return names[0] if names else None

    def tags_for(self, path: str) -> list[str]:
        """The names of the tags whose globs match path, sorted."""
        return sorted(t.name for t in self.tags if _any_match(t.paths, path))

    def excluded(self, path: str) -> bool:
        return _any_match(self.exclude, path)

    def excludes_folder(self, path: str) -> bool:
        """Whether every file under the folder at path is excluded, so it need not be entered.

        True only for an exclude glob `<prefix>/**` (or `**`) whose prefix matches the folder
        or one of the folders above it: then the glob matches anything below. Any other glob
        is left to `excluded`, file by file."""
        parts = path.split("/")
        folders = ["/".join(parts[:n]) for n in range(1, len(parts) + 1)]
        for glob in self.exclude:
            if glob == "**":
                return True
            if glob.endswith("/**") and any(glob_matches(glob[: -len("/**")], f) for f in folders):
                return True
        return False


# --- Globs -------------------------------------------------------------------------------------


@lru_cache(maxsize=None)
def _glob_regex(glob: str) -> re.Pattern:
    parts = glob.split("/")
    out = []
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        if part == "**":
            out.append("(?:[^/]+/)*[^/]+" if last else "(?:[^/]+/)*")
            continue
        out.append(
            "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in part)
        )
        if not last:
            out.append("/")
    return re.compile("".join(out))


def glob_matches(glob: str, path: str) -> bool:
    """Whether a glob matches a whole POSIX path: * and ? stay within a segment, ** spans any."""
    return _glob_regex(glob).fullmatch(path) is not None


def _any_match(globs, path: str) -> bool:
    return any(glob_matches(g, path) for g in globs)


# --- Loading -----------------------------------------------------------------------------------


def load(path: Path) -> Config:
    """Read and check a config file. Paths in it are relative to the folder that holds it."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError(f"cannot read {path}: {error.strerror}") from error
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from error
    return _parse(raw, path.parent)


def _table(value, where: str, required: set[str], optional: set[str]) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{where}: must be a table")
    for key in sorted(value):
        if key not in required | optional:
            raise ConfigError(f"{where}: unknown key {key!r}")
    for key in sorted(required):
        if key not in value:
            raise ConfigError(f"{where}.{key}: missing")
    return value


def _tables(raw: dict, key: str, where: str) -> list:
    value = raw.get(key, [])
    if not isinstance(value, list):
        raise ConfigError(f"{where}: must be an array of tables ([[{where}]])")
    return value


def _text(value, where: str) -> str:
    if not isinstance(value, str):
        raise ConfigError(f"{where}: must be a string")
    if not value.strip():
        raise ConfigError(f"{where}: must not be empty")
    if any(c in value for c in "\r\n\u2028\u2029"):
        raise ConfigError(f"{where}: must be one line")
    if len(value) > TEXT_MAX:
        raise ConfigError(f"{where}: at most {TEXT_MAX} characters")
    return value


def _name(value, where: str) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ConfigError(
            f"{where}: must be 1 to 128 letters, digits, '_', '.' or '-', got {value!r}"
        )
    return value


def _relative_path(value, where: str, glob: bool) -> str:
    if not isinstance(value, str):
        raise ConfigError(f"{where}: must be a string")
    if value == "." and not glob:
        return value
    segments = value.split("/")
    if (
        not value
        or "\\" in value
        or value.startswith("/")
        or re.match(r"[A-Za-z]:", value)
        or any(s in ("", ".", "..") for s in segments)
        or any(c in value for c in "\r\n\u2028\u2029")
    ):
        kind = "glob" if glob else "path"
        raise ConfigError(
            f"{where}: must be a relative POSIX {kind} with no empty, '.' or '..' segment, "
            f"got {value!r}"
        )
    cap = GLOB_MAX if glob else PATH_MAX
    if len(value) > cap:
        raise ConfigError(f"{where}: at most {cap} characters")
    return value


def _list(value, where: str, item, *, non_empty: bool = False) -> tuple:
    if not isinstance(value, list):
        raise ConfigError(f"{where}: must be an array")
    if non_empty and not value:
        raise ConfigError(f"{where}: must not be empty")
    return tuple(item(v, f"{where}[{i}]") for i, v in enumerate(value))


def _no_repeats(items: tuple, where: str) -> tuple:
    for i, item in enumerate(items):
        if item in items[:i]:
            raise ConfigError(f"{where}[{i}]: {item!r} is listed twice")
    return items


def _globs(value, where: str, *, non_empty: bool = False) -> tuple[str, ...]:
    return _list(value, where, lambda v, w: _relative_path(v, w, glob=True), non_empty=non_empty)


def _no_repeated_tables(items: list, where: str, keys: str) -> None:
    for i, item in enumerate(items):
        if item in items[:i]:
            raise ConfigError(f"{where}[{i}]: the same {keys} as {where}[{items.index(item)}]")


def _check_roots(roots: tuple[str, ...]) -> None:
    """No root twice, and none inside another, so each file has one module name."""
    _no_repeats(roots, "project.roots")
    for i, root in enumerate(roots):
        for other in roots:
            if other != root and (other == "." or root.startswith(other + "/")):
                raise ConfigError(f"project.roots[{i}]: {root!r} is inside the root {other!r}")


def _unique(name: str, seen: dict[str, str], where: str) -> None:
    if name in seen:
        raise ConfigError(f"{where}: {name!r} is already the name of {seen[name]}")
    seen[name] = where


def _parse(raw: dict, root: Path) -> Config:
    _table(raw, "config", {"project"}, {"component", "tag", "rule", "system", "extra"})
    if "extra" in raw:
        raise ConfigError("extra: not supported in this version of shapeof ([[extra]], SPEC FR-2.6)")

    p = _table(raw["project"], "project", {"name"},
               {"language", "roots", "exclude", "complexity_threshold"})
    language = p.get("language", "python")
    if language != "python":
        raise ConfigError(f"project.language: only 'python' is supported, got {language!r}")
    threshold = p.get("complexity_threshold", DEFAULT_COMPLEXITY_THRESHOLD)
    if type(threshold) is not int or threshold < 1:
        raise ConfigError(f"project.complexity_threshold: must be a whole number of 1 or more, got {threshold!r}")
    roots = _list(p.get("roots", ["."]), "project.roots",
                  lambda v, w: _relative_path(v, w, glob=False), non_empty=True)
    _check_roots(roots)

    names: dict[str, str] = {}
    components = []
    for i, c in enumerate(_tables(raw, "component", "component")):
        where = f"component[{i}]"
        _table(c, where, {"name", "paths"}, {"description"})
        name = _name(c["name"], f"{where}.name")
        _unique(name, names, f"{where}.name")
        description = c.get("description")
        components.append(Component(
            name,
            _globs(c["paths"], f"{where}.paths", non_empty=True),
            None if description is None else _text(description, f"{where}.description"),
        ))
    component_names = set(names)

    tags = []
    for i, t in enumerate(_tables(raw, "tag", "tag")):
        where = f"tag[{i}]"
        _table(t, where, {"name", "paths"}, set())
        name = _name(t["name"], f"{where}.name")
        _unique(name, names, f"{where}.name")
        tags.append(Tag(name, _globs(t["paths"], f"{where}.paths", non_empty=True)))

    rules = []
    for i, r in enumerate(_tables(raw, "rule", "rule")):
        where = f"rule[{i}]"
        _table(r, where, {"from", "to", "reason"}, {"except"})
        ends = []
        for end in ("from", "to"):
            name = _name(r[end], f"{where}.{end}")
            if name not in names:
                raise ConfigError(f"{where}.{end}: {name!r} is not a component or tag")
            ends.append(name)
        rules.append(Rule(ends[0], ends[1], _text(r["reason"], f"{where}.reason"),
                          _no_repeats(_globs(r.get("except", []), f"{where}.except"),
                                      f"{where}.except")))
    # One rule per pair of ends, so a violation is known by its module, line, import and ends.
    _no_repeated_tables([(r.from_, r.to) for r in rules], "rule", "from and to")

    system = _table(raw.get("system", {}), "system", set(), {"box", "arrow"})
    boxes, box_ids = [], {}
    for i, b in enumerate(_tables(system, "box", "system.box")):
        where = f"system.box[{i}]"
        _table(b, where, {"id", "label", "kind"}, {"description", "components"})
        box_id = _name(b["id"], f"{where}.id")
        _unique(box_id, box_ids, f"{where}.id")

        def component(v, w):
            if _name(v, w) not in component_names:
                raise ConfigError(f"{w}: {v!r} is not a component")
            return v

        description = b.get("description")
        boxes.append(Box(
            box_id,
            _text(b["label"], f"{where}.label"),
            _name(b["kind"], f"{where}.kind"),
            None if description is None else _text(description, f"{where}.description"),
            _no_repeats(_list(b.get("components", []), f"{where}.components", component),
                        f"{where}.components"),
        ))
    arrows = []
    for i, a in enumerate(_tables(system, "arrow", "system.arrow")):
        where = f"system.arrow[{i}]"
        _table(a, where, {"from", "to", "label"}, set())
        ends = []
        for end in ("from", "to"):
            name = _name(a[end], f"{where}.{end}")
            if name not in box_ids:
                raise ConfigError(f"{where}.{end}: {name!r} is not a box")
            ends.append(name)
        arrows.append(Arrow(ends[0], ends[1], _text(a["label"], f"{where}.label")))
    _no_repeated_tables(arrows, "system.arrow", "from, to and label")

    return Config(
        root=root,
        name=_text(p["name"], "project.name"),
        language=language,
        roots=roots,
        exclude=_globs(p.get("exclude", []), "project.exclude"),
        complexity_threshold=threshold,
        components=tuple(components),
        tags=tuple(tags),
        rules=tuple(rules),
        boxes=tuple(boxes),
        arrows=tuple(arrows),
    )
