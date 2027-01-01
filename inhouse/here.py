"""Which Discord server is being dealt with right now.

Every server has its own database and its own Server object (see bot.py). Slash commands exist once for all
of them, so each run is told its server here first. There's no fallback on purpose: work that wasn't
told its server fails, rather than touching somebody else's.
"""
from contextvars import ContextVar

HERE = ContextVar("server")


class Current:
    """Stands in for whatever `find` returns at the moment it's used."""

    def __init__(self, find):
        object.__setattr__(self, "_find", find)

    def __getattr__(self, name):
        return getattr(self._find(), name)

    def __setattr__(self, name, value):
        raise AttributeError("Set this on the server itself")


class Unsure(Exception):
    """Discord can't say who someone is right now, which isn't the same as them being signed out."""
