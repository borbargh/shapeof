"""Rules over entities."""
from typing import Protocol

from core import model


class Rule(Protocol):
    def check(self, entity: model.Entity) -> bool: ...


class Limit:
    pass


class Window:
    pass
