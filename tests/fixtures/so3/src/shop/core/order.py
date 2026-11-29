"""Orders."""

import json

from shop.core import price
from shop.adapters import mail


def total(items):
    return price.sum_of(items)


def confirm(order):
    mail.send(json.dumps(order))
