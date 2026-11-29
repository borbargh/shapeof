"""Ids: one case each (docs/format.md, Classes and functions). Parsed, never run."""

from typing import overload


def plain():
    def inner():
        class Local:
            def method(self):
                pass

        return Local

    return inner


class Outer:
    class Inner:
        def deep(self):
            pass

    @property
    def size(self):
        return 1

    @size.setter
    def size(self, value):
        pass


@overload
def parse(text: str) -> int: ...
@overload
def parse(text: bytes) -> int: ...
def parse(text):
    return 0


if True:
    def main():
        def helper():
            pass
else:
    def main():
        def helper():
            pass


async def fetch():
    return 1


square = lambda x: x * x


@staticmethod
@overload
def decorated():
    """Decorated twice; its span starts at the def line."""
