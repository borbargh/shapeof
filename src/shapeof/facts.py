"""Per-module facts from a module's text: its lines, its docstring, its imports, and its classes
and functions (docs/format.md: Lines, Imports, Classes and functions, Parsing).

The text is parsed with `ast` and read with `tokenize`; nothing is imported or run."""

import ast
import io
import tokenize
import warnings
from collections import Counter
from dataclasses import dataclass

from shapeof.discover import MESSAGE_MAX, SourceFile

DOC_MAX = 120
ELLIPSIS = "…"
_DEFINITIONS = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
_ABSTRACT_BASES = {"ABC", "Protocol"}
_ABSTRACT_DECORATORS = {"abstractmethod", "abstractproperty", "abstractclassmethod", "abstractstaticmethod"}
_LAYOUT = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
           tokenize.ENDMARKER}


@dataclass(frozen=True)
class ModuleFacts:
    tree: ast.Module  # for the class and function facts of later steps
    lines: dict  # total, code, comment, doc, blank
    doc: str | None
    imports: list  # data-format import entries, sorted by line, then module
    classes: list  # data-format class entries, sorted by id
    functions: list  # data-format function entries, sorted by id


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
    lines, code_lines = _count_lines(text, tree, tokens)
    classes, functions = _definitions_of(source.name, tree, code_lines, docstrings)
    module_facts = ModuleFacts(
        tree=tree,
        lines=lines,
        doc=first_doc_line(tree) if docstrings else None,
        imports=imports,
        classes=classes,
        functions=functions,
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


def _count_lines(text: str, tree: ast.Module, tokens: list) -> tuple[dict, set[int]]:
    """Each line once: code, else doc, else comment, else blank (docs/format.md, Lines).

    Also returns the set of code lines, which a function's loc counts within its span."""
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
    return {"total": total, **counts, "blank": total - sum(counts.values())}, code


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


# --- Classes and functions -------------------------------------------------------------------


def _scope_definitions(body: list) -> list:
    """The classes and functions defined in a scope's body, at any depth of if, for, try, with or
    match, in source order, without looking inside them."""
    found = []

    def visit(node):
        if isinstance(node, _DEFINITIONS):
            found.append(node)
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    for statement in body:
        visit(statement)
    return sorted(found, key=lambda n: (n.lineno, n.col_offset))


def _definitions_of(module: str, tree: ast.Module, code_lines: set[int], docstrings: bool):
    """The module's class and function entries (docs/format.md, Classes and functions)."""
    classes, functions = [], []
    seen = Counter()  # qualified name -> definitions so far, for the #n of a repeated name

    def walk(scope, prefix: str, owner: dict | None):
        for node in _scope_definitions(scope.body):
            qualname = prefix + node.name
            seen[qualname] += 1
            if seen[qualname] > 1:
                qualname += f"#{seen[qualname]}"
            entry_id = f"{module}:{qualname}"
            span = [node.lineno, node.end_lineno]
            doc = first_doc_line(node) if docstrings else None
            if isinstance(node, ast.ClassDef):
                entry = {"id": entry_id, "lines": span, "abstract": _is_abstract(node),
                         "bases": [_base_name(b) for b in node.bases], "methods": [], "doc": doc}
                classes.append(entry)
                walk(node, qualname + ".", entry)
            else:
                functions.append({
                    "id": entry_id, "lines": span,
                    "loc": sum(1 for line in code_lines if span[0] <= line <= span[1]),
                    "params": _params(node.args), "complexity": complexity(node), "doc": doc,
                })
                if owner is not None:
                    owner["methods"].append(entry_id)
                walk(node, qualname + ".<locals>.", None)

    walk(tree, "", None)
    for entry in classes:
        entry["methods"].sort()
    return sorted(classes, key=lambda c: c["id"]), sorted(functions, key=lambda f: f["id"])


def complexity(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """McCabe's number for the function's own body: 1, plus one per decision point of SPEC
    FR-1.4, counted as radon and mccabe count them. A nested function or class counts for
    itself, not here; a lambda counts here."""
    count = 1
    stack = list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(node, _DEFINITIONS):
            continue
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith,
                             ast.Assert, ast.ExceptHandler, ast.match_case, ast.IfExp)):
            count += 1
        elif isinstance(node, ast.BoolOp):
            count += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            count += 1 + len(node.ifs)  # its for clause, and each of its ifs
        stack.extend(ast.iter_child_nodes(node))
    return count


def _params(args: ast.arguments) -> int:
    return (len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
            + (args.vararg is not None) + (args.kwarg is not None))


def _dotted(node) -> str | None:
    """a.b.c for a chain of names and attributes; None for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    return ".".join([node.id, *reversed(parts)])


def _base_name(base) -> str:
    """The dotted name of a base, Generic[T] giving Generic; <expr> without one."""
    return _dotted(base.value if isinstance(base, ast.Subscript) else base) or "<expr>"


def _last(name: str | None) -> str | None:
    return name.rsplit(".", 1)[-1] if name else None


def _is_abstract(node: ast.ClassDef) -> bool:
    """A Protocol or ABC base, an ABCMeta metaclass, or a method with an abc.abstract* decorator.
    Names are matched on their last part, as written: nothing is resolved."""
    if any(_last(_base_name(b)) in _ABSTRACT_BASES for b in node.bases):
        return True
    if any(k.arg == "metaclass" and _last(_dotted(k.value)) == "ABCMeta" for k in node.keywords):
        return True
    return any(
        _last(_dotted(decorator)) in _ABSTRACT_DECORATORS
        for method in _scope_definitions(node.body)
        if not isinstance(method, ast.ClassDef)
        for decorator in method.decorator_list
    )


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
