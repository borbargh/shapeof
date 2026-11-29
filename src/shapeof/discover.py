"""Finding, naming and reading the modules under a config's source roots (docs/format.md, Modules).

Nothing here imports or runs project code: files are listed, named from their paths, and read as
text, honouring a PEP 263 coding line and a byte-order mark."""

import io
import os
import tokenize
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from shapeof.config import Config, ConfigError

MESSAGE_MAX = 500  # the data format's cap on one line of text


@dataclass(frozen=True)
class SourceFile:
    name: str  # the dotted module name
    path: str  # POSIX, relative to the project root
    component: str | None
    tags: tuple[str, ...]
    text: str = field(repr=False)


@dataclass(frozen=True)
class Discovery:
    modules: tuple[SourceFile, ...]  # sorted by name
    errors: tuple[dict, ...]  # data-format error entries, sorted by path, line, message


def discover(cfg: Config) -> Discovery:
    """Every module under the config's roots, and an error entry for each file left out."""
    errors: list[dict] = []
    winners: dict[str, tuple[str, Path]] = {}  # module name -> (path, file)
    for i, root in enumerate(cfg.roots):
        folder = _root_folder(cfg, root, f"project.roots[{i}]")
        prefix = "" if root == "." else root + "/"
        here: dict[str, tuple[str, Path, bool]] = {}  # this root: name -> (path, file, is_package)
        for rel in _walk(folder, prefix, cfg, errors):
            parts = [_normal(p) for p in rel[len(prefix):].split("/")]
            is_package = parts[-1] == "__init__.py"
            dotted = parts[:-1] if is_package else parts[:-1] + [parts[-1][: -len(".py")]]
            if not dotted:
                errors.append(_error(rel, f"an __init__.py directly in the source root {root!r} has no module name"))
                continue
            name = ".".join(dotted)
            if name in here:
                kept, lost = _prefer(here[name], (rel, cfg.root / rel, is_package))
                here[name] = kept
                errors.append(_error(lost[0], _same_name(name, kept)))
            else:
                here[name] = (rel, cfg.root / rel, is_package)
        for name, (rel, file, _) in sorted(here.items()):
            if name in winners:
                errors.append(_error(rel, f"{name} is also {winners[name][0]}, under an earlier source root, which Python imports instead"))
            else:
                winners[name] = (rel, file)

    modules = []
    for name, (rel, file) in sorted(winners.items()):
        text, problem = _read(file)
        if problem:
            errors.append(_error(rel, problem))
            continue
        modules.append(SourceFile(name, rel, cfg.component_for(rel), tuple(cfg.tags_for(rel)), text))
    errors.sort(key=lambda e: (e["path"], e["line"] is not None, e["line"] or 0, e["message"]))
    return Discovery(tuple(modules), tuple(errors))


def _root_folder(cfg: Config, root: str, where: str) -> Path:
    folder = cfg.root if root == "." else cfg.root / root
    if folder.is_symlink():
        raise ConfigError(f"{where}: {root!r} is a symlink; a source root must be a real folder")
    if not folder.is_dir():
        raise ConfigError(f"{where}: {root!r} is not a folder under {cfg.root}")
    try:
        os.scandir(folder).close()
    except OSError as error:
        raise ConfigError(f"{where}: {root!r} cannot be read: {error.strerror}") from error
    return folder


def _walk(folder: Path, rel: str, cfg: Config, errors: list[dict]):
    """The project-relative paths of the .py files under folder, in a fixed order.

    Hidden entries and wholly excluded folders are skipped without being entered; symlinks are
    never followed; a folder or file whose name is not a Python name is reported, unless the
    config excludes it."""
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name)
    except OSError as error:
        errors.append(_error(rel.rstrip("/"), f"cannot be read: {error.strerror}"))
        return
    for entry in entries:
        path = rel + entry.name
        if entry.name.startswith("."):
            continue
        if entry.is_symlink():
            if not (cfg.excluded(path) or cfg.excludes_folder(path)):
                errors.append(_error(path, "a symlink, not followed"))
        elif entry.is_dir(follow_symlinks=False):
            if cfg.excludes_folder(path):
                continue
            if _normal(entry.name).isidentifier():
                yield from _walk(Path(entry.path), path + "/", cfg, errors)
            else:
                errors.append(_error(path, f"{entry.name} is not a Python name, so nothing under it is a module"))
        elif entry.is_file(follow_symlinks=False) and entry.name.endswith(".py"):
            if cfg.excluded(path):
                continue
            stem = entry.name[: -len(".py")]
            if _normal(stem).isidentifier():
                yield path
            else:
                errors.append(_error(path, f"{stem} is not a Python name, so the file is not a module"))


def _normal(part: str) -> str:
    """Python normalizes identifiers to NFKC (PEP 3131), so a module's name does too."""
    return unicodedata.normalize("NFKC", part)


def _prefer(a: tuple, b: tuple) -> tuple[tuple, tuple]:
    """Of two files with one name in one root, Python imports the package; else the first path."""
    ordered = sorted([a, b], key=lambda f: (not f[2], f[0]))
    return ordered[0], ordered[1]


def _same_name(name: str, kept: tuple) -> str:
    if kept[2]:
        return f"{name} is also the package {kept[0]}, which Python imports instead"
    return f"{name} is also {kept[0]}, which has the same name"


def _read(file: Path) -> tuple[str | None, str | None]:
    """The file's text, decoded as Python does (PEP 263 line, BOM, else UTF-8), or a problem."""
    try:
        data = file.read_bytes()
    except OSError as error:
        return None, f"cannot be read: {error.strerror}"
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    except SyntaxError as error:  # Python refuses to import such a file too
        return None, f"has an encoding Python refuses: {error}"
    try:
        return data.decode(encoding), None
    except UnicodeDecodeError as error:
        shown = "utf-8" if encoding == "utf-8-sig" else encoding
        return None, f"cannot be decoded as {shown}: {error.reason} at byte {error.start}"


def _error(path: str, message: str) -> dict:
    one_line = " ".join(message.split())
    return {"path": path, "line": None, "message": one_line[:MESSAGE_MAX]}
