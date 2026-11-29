"""Sends mail. An adapter may import the core."""

from shop.core.order import total


def send(text):
    return len(text), total
