"""Command-line entry point: `shapeof <command> ...`.

Exit codes (SPEC FR-1.7, FR-4.1): 0 when the file is written; for `extract`, 1 when it is written
but `--strict` was given and some file has an entry under `errors`; 2 when nothing can be written
(a usage error, a config or data file that cannot be used, an output that cannot be written)."""

import argparse
import sys
from pathlib import Path

from shapeof import __version__, dataformat, render
from shapeof.config import ConfigError, load
from shapeof.extract import extract


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shapeof",
        description="An architecture view of a codebase, for people who do not read its code.",
    )
    parser.add_argument("--version", action="version", version=f"shapeof {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command", required=True)
    run = commands.add_parser("extract", help="read a codebase and write its data file",
                              description="Read the codebase a shapeof.toml describes, without running it, "
                                          "and write its data file.")
    run.add_argument("--config", required=True, type=Path, help="the project's shapeof.toml")
    run.add_argument("--out", required=True, type=Path, help="the data file to write")
    run.add_argument("--strict", action="store_true", help="exit 1 when any file is listed under errors")
    run.add_argument("--no-docstrings", action="store_true", help="leave out the first line of each docstring")
    page = commands.add_parser("render", help="turn a data file into one offline HTML page",
                               description="Turn a data file into one self-contained HTML page that opens from disk.")
    page.add_argument("data", type=Path, help="the data file shapeof extract wrote")
    page.add_argument("--out", required=True, type=Path, help="the HTML file to write")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "render":
        return _render(args)
    return _extract(args)


def _extract(args) -> int:
    try:
        doc = extract(load(args.config), docstrings=not args.no_docstrings)
    except ConfigError as error:
        return _fail(str(error))
    if not _write(args.out, dataformat.dumps(doc)):
        return 2
    count = len(doc["errors"])
    if count:
        print(f"shapeof: {count} error{'s' * (count != 1)}, listed under errors in {args.out}", file=sys.stderr)
    return 1 if count and args.strict else 0


def _render(args) -> int:
    try:
        raw = args.data.read_bytes()
    except OSError as error:
        return _fail(f"cannot read {args.data}: {error.strerror}")
    try:
        page = render.render(render.load(raw.decode("utf-8")))
    except UnicodeDecodeError:
        return _fail(f"{args.data} is not a shapeof data file: not UTF-8")
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        reason = str(error) if isinstance(error, ValueError) else f"the data does not match the format's shape: {error!r}"
        return _fail(f"{args.data} is not a shapeof data file: {reason}")
    return 0 if _write(args.out, page) else 2


def _write(out: Path, text: str) -> bool:
    try:
        out.write_bytes(text.encode("utf-8"))
    except OSError as error:
        _fail(f"cannot write {out}: {error.strerror}")
        return False
    return True


def _fail(message: str) -> int:
    print("shapeof: " + " ".join(message.splitlines()), file=sys.stderr)
    return 2
