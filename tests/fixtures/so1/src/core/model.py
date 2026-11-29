"""Entities and values."""
from abc import ABC


class Entity(ABC):
    def key(self):
        return id(self)


class Value:
    pass
