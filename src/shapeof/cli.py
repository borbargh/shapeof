"""Command-line entry point: `shapeof <command> ...`.

Exit codes (SPEC FR-1.7): 0 when the data file is written; 1 when it is written but `--strict`
was given and some file has an entry under `errors`; 2 when nothing can be written (a usage
error, a config that cannot be used, an output that cannot be written)."""

import argparse
import sys
from pathlib import Path

from shapeof import __version__, dataformat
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        doc = extract(load(args.config), docstrings=not args.no_docstrings)
    except ConfigError as error:
        return _fail(str(error))
    try:
        args.out.write_bytes(dataformat.dumps(doc).encode("utf-8"))
    except OSError as error:
        return _fail(f"cannot write {args.out}: {error.strerror}")
    count = len(doc["errors"])
    if count:
        print(f"shapeof: {count} error{'s' * (count != 1)}, listed under errors in {args.out}", file=sys.stderr)
    return 1 if count and args.strict else 0


def _fail(message: str) -> int:
    print("shapeof: " + " ".join(message.splitlines()), file=sys.stderr)
    return 2
