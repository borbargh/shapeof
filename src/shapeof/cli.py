"""Command-line entry point: `shapeof <command> ...`."""

import argparse

from shapeof import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shapeof",
        description="An architecture view of a codebase, for people who do not read its code.",
    )
    parser.add_argument("--version", action="version", version=f"shapeof {__version__}")
    parser.add_subparsers(dest="command", metavar="command", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
