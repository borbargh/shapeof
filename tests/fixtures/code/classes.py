"""Abstract classes and base names (docs/format.md, Classes and functions). Parsed, never run."""

import abc
import typing
from abc import ABC, ABCMeta, abstractmethod
from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class ByProtocol(Protocol):
    def run(self) -> None: ...


class ByTypingProtocol(typing.Protocol[T]):
    pass


class ByABC(ABC):
    pass


class ByAbcABC(abc.ABC):
    pass


class ByMetaclass(metaclass=ABCMeta):
    pass


class ByAbstractMethod:
    @abstractmethod
    def run(self):
        """Run."""


class ByStackedAbstract:
    @property
    @abc.abstractmethod
    def name(self): ...


class Concrete(ByABC):
    """A subclass of an abstract class is not abstract by itself."""

    def run(self):
        pass


class Plain(Base): ...
class Dotted(pkg.mod.Base, Mixin): ...
class Subscripted(Generic[T]): ...
class WithKeywords(typing.Generic[T], metaclass=Meta, flag=True): ...
class Called(make_base()): ...
class Starred(*mixins): ...
class AttributeOfCall(factory().Base): ...


class DecoratedButConcrete:
    @property
    def size(self):
        return 1

    @staticmethod
    def make():
        pass
