"""The command line."""

import sys

from sprout.core.schedule import run


def main() -> int:
    run(sys.argv[1:])
    return 0
