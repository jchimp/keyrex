"""Keyrex: terminal password, passphrase and key generator."""

from importlib.metadata import version

# Read from the installed package so pyproject.toml is the only place the number lives.
__version__ = version("keyrex")
