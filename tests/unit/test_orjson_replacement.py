import importlib.metadata

import orjson
import pytest


def test_the_unpatched_orjson_is_not_installed():
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.version('orjson')


def test_orjson_imports_resolve_to_the_patched_fork():
    assert orjson.loads.__module__ == 'meteorjson'
