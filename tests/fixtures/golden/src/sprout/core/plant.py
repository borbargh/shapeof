"""Plants and how thirsty they are."""

from abc import ABC, abstractmethod


class Plant(ABC):
    """A plant in a pot."""

    @abstractmethod
    def thirst(self) -> float: ...


class Fern(Plant):
    # Ferns like it damp.
    def thirst(self):
        return 0.8
