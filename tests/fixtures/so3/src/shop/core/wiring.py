"""Wires the adapters into the core: the one core module the rule leaves out."""

from shop.adapters.mail import send

SENDER = send
