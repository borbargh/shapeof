"""When to water."""

from sprout.core.plant import Plant
from sprout.io import pump


def due(plant: Plant, hours: int, raining: bool) -> bool:
    """Whether the plant needs water now."""
    if raining:
        return False
    if hours > 48 or plant.thirst() > 0.9:
        return True
    for _ in range(hours):
        if plant.thirst() > 0.5:
            return True
    return False


def run(plants):
    for plant in plants:
        if due(plant, 12, False):
            pump.water(plant)
