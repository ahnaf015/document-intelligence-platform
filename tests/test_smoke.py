"""Smoke test: the package imports and exposes a version.

This exists so M0's `make check` has something green to run before any real code lands.
"""

from docintel import __version__


def test_version_is_a_nonempty_string() -> None:
    assert isinstance(__version__, str)
    assert __version__
