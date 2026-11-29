"""Per-module facts from a module's text: its lines, its docstring and its imports
(docs/format.md: Lines, Docstrings, Imports, Parsing).

The text is parsed with `ast` and read with `tokenize`; nothing is imported or run."""

import ast
import io
import tokenize
import warnings
from dataclasses import dataclass

from shapeof.discover import MESSAGE_MAX, SourceFile

DOC_MAX = 120
ELLIPSIS = "…"
_LAYOUT = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
           tokenize.ENDMARKER}


@dataclass(frozen=True)
class ModuleFacts:
    tree: ast.Module  # for the class and function facts of later steps
    lines: dict  # total, code, comment, doc, blank
    doc: str | None
    imports: list  # data-format import entries, sorted by line, then module


def analyze(source: SourceFile, internal: frozenset[str], *, docstrings: bool = True):
    """(facts, errors) for one module; facts is None when the text does not parse.

    internal holds every module name in the project, to tell internal imports from external."""
    text = source.text.replace("\r\n", "\n").replace("\r", "\n")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # SyntaxWarning, DeprecationWarning: not ours to show
            tree = ast.parse(text, filename=source.path)
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError) as error:
        return None, [_error(source.path, getattr(error, "lineno", None), _message(error))]
    errors: list[dict] = []
    imports = _imports(tree, source, internal, errors)
    module_facts = ModuleFacts(
        tree=tree,
        lines=_count_lines(text, tree, tokens),
        doc=first_doc_line(tree) if docstrings else None,
        imports=imports,
    )
    return module_facts, errors


# --- Lines -------------------------------------------------------------------------------------


def _docstring_nodes(tree: ast.Module):
    """The expression statements that are docstrings: of the module, each class and function."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and _is_docstring(node.body[0]):
                yield node.body[0]


def _is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _count_lines(text: str, tree: ast.Module, tokens: list) -> dict:
    """Each line once: code, else doc, else comment, else blank (docs/format.md, Lines)."""
    total = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
    spans = [((n.lineno, n.col_offset), (n.end_lineno, n.end_col_offset)) for n in _docstring_nodes(tree)]
    doc = {line for (start, _), (end, _) in spans for line in range(start, end + 1)}
    code, comment = set(), set()
    for token in tokens:
        if token.type == tokenize.COMMENT:
            comment.add(token.start[0])
        elif token.type not in _LAYOUT and not any(s <= token.start and token.end <= e for s, e in spans):
            code.update(range(token.start[0], token.end[0] + 1))
    doc -= code
    comment -= code | doc
    counts = {"code": len(code), "doc": len(doc), "comment": len(comment)}
    return {"total": total, **counts, "blank": total - sum(counts.values())}


# --- Docstrings --------------------------------------------------------------------------------


def first_doc_line(node) -> str | None:
    """The first non-blank line of a module, class or function docstring, stripped and cut to
    DOC_MAX code points (ending in an ellipsis when cut); None without one."""
    text = ast.get_docstring(node, clean=True)
    for line in (text or "").split("\n"):
        line = line.strip()
        if line:
            if len(line) > DOC_MAX:
                line = line[: DOC_MAX - 1].rstrip() + ELLIPSIS
            return line
    return None


# --- Imports -----------------------------------------------------------------------------------


def _imports(tree: ast.Module, source: SourceFile, internal: frozenset[str], errors: list) -> list:
    is_package = source.path.endswith("/__init__.py") or source.path == "__init__.py"
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module == "__future__":
                continue  # a compiler directive, not a dependency
            base = _base(node, source.name, is_package)
            if base is None:
                errors.append(_error(source.path, node.lineno, "relative import climbs above the top-level package"))
                continue
            targets = [
                base if alias.name == "*" or f"{base}.{alias.name}" not in internal else f"{base}.{alias.name}"
                for alias in node.names
            ]
        else:
            continue
        for target in targets:
            module, is_internal = _resolve(target, internal)
            if module != source.name:
                found.add((node.lineno, module, is_internal))
    return [{"module": m, "line": line, "internal": i} for line, m, i in sorted(found)]


def _base(node: ast.ImportFrom, name: str, is_package: bool) -> str | None:
    """The absolute module a from-import reads from, or None when it climbs too far."""
    if node.level == 0:
        return node.module
    package = name.split(".") if is_package else name.split(".")[:-1]
    keep = len(package) - (node.level - 1)
    if keep < 1:
        return None
    return ".".join(package[:keep] + ([node.module] if node.module else []))


def _resolve(target: str, internal: frozenset[str]) -> tuple[str, bool]:
    """The longest internal prefix of target, else its top-level name as an external module."""
    parts = target.split(".")
    for n in range(len(parts), 0, -1):
        prefix = ".".join(parts[:n])
        if prefix in internal:
            return prefix, True
    return parts[0], False


# --- Errors ------------------------------------------------------------------------------------


def _message(error: Exception) -> str:
    if isinstance(error, SyntaxError):
        return error.msg
    if isinstance(error, RecursionError):
        return "too deeply nested to parse"
    if isinstance(error, MemoryError):
        return "too large to parse"
    return str(error)


def _error(path: str, line: int | None, message: str) -> dict:
    one_line = " ".join(message.split()) or "does not parse"
    return {"path": path, "line": line if line and line >= 1 else None, "message": one_line[:MESSAGE_MAX]}
