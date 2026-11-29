"""The whole extraction: config, discovery, per-module facts, metrics and findings, assembled into
one data-format document (SPEC FR-1, FR-5.1; docs/format.md)."""

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from shapeof import __version__, dataformat, discover, facts, findings, metrics
from shapeof.config import Config


def extract(cfg: Config, *, docstrings: bool = True) -> dict:
    """The data file for a loaded config, checked against the format's rules.

    Raises ConfigError when discovery finds the config unusable (a missing root, a file in two
    components)."""
    found = discover.discover(cfg)
    internal = frozenset(m.name for m in found.modules)
    errors = set(_error_key(e) for e in found.errors)
    modules, classes, functions = [], [], []
    for source in found.modules:
        result, problems = facts.analyze(source, internal, docstrings=docstrings)
        errors.update(_error_key(e) for e in problems)
        if result is None:
            continue
        modules.append({
            "name": source.name, "path": source.path, "component": source.component,
            "tags": list(source.tags), "lines": result.lines, "doc": result.doc,
            "imports": result.imports, "classes": [c["id"] for c in result.classes],
            "functions": [f["id"] for f in result.functions],
        })
        classes += result.classes
        functions += result.functions

    names = [c.name for c in cfg.components]
    computed = metrics.compute(modules, classes, functions, names, cfg.complexity_threshold)
    for m in modules:
        m["metrics"] = computed.modules[m["name"]]
    rules = sorted(
        ({"from": r.from_, "to": r.to, "reason": r.reason, "except": sorted(r.except_)} for r in cfg.rules),
        key=lambda r: (r["from"], r["to"], r["reason"]),
    )
    commit, date = commit_of(cfg.root)
    doc = {
        "format": dataformat.FORMAT,
        "tool": {"name": "shapeof", "version": __version__, "python": dataformat.python_version()},
        "project": {"name": cfg.name, "language": cfg.language, "commit": commit, "date": date},
        "components": sorted(
            ({"name": c.name, "description": c.description,
              "modules": [m["name"] for m in modules if m["component"] == c.name],
              "metrics": computed.components[c.name]} for c in cfg.components),
            key=lambda c: c["name"],
        ),
        "modules": modules,  # discovery gives them sorted by name
        "classes": sorted(classes, key=lambda c: c["id"]),
        "functions": sorted(functions, key=lambda f: f["id"]),
        "rules": rules,
        "system": {
            "boxes": sorted(
                ({"id": b.id, "label": b.label, "kind": b.kind, "description": b.description,
                  "components": sorted(b.components)} for b in cfg.boxes),
                key=lambda b: b["id"],
            ),
            "arrows": sorted(
                ({"from": a.from_, "to": a.to, "label": a.label} for a in cfg.arrows),
                key=lambda a: (a["from"], a["to"], a["label"]),
            ),
        },
        "findings": {
            "complexity_threshold": cfg.complexity_threshold,
            "violations": findings.violations(modules, rules),
            "cycles": findings.cycles(modules),
            "complex": computed.complex,
            "unassigned": [m["name"] for m in modules if m["component"] is None],
        },
        "extras": {},
        "errors": [
            {"path": path, "line": line, "message": message}
            for path, _, _, message, line in sorted(errors)
        ],
    }
    dataformat.check(doc)
    return doc


def _error_key(error: dict) -> tuple:
    """An error entry as a sortable, hashable key in the format's order: path, then a null line
    first, then line, then message (the entry's line rides along at the end)."""
    line = error["line"]
    return (error["path"], line is not None, line or 0, error["message"], line)


def commit_of(folder: Path) -> tuple[str | None, str | None]:
    """HEAD's full hash and committer date in UTC for the git repository holding folder, or
    (None, None) when there is none, it has no commit, or git cannot be run.

    Uncommitted changes are not looked at: the files are read as they are on disk."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    try:
        result = subprocess.run(
            ["git", "--no-pager", "-C", str(folder), "show", "-s", "--format=%H %ct", "HEAD"],
            capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
    parts = result.stdout.split()
    if result.returncode != 0 or len(parts) != 2 or len(parts[0]) != 40 or not parts[1].isdigit():
        return None, None
    stamp = datetime.fromtimestamp(int(parts[1]), timezone.utc)
    return parts[0], stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
