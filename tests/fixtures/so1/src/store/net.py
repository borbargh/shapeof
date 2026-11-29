"""Fetching over the network."""
from core.model import Entity
from store import files


def fetch():
    from core import model
    return Entity, files, model
