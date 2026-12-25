import importlib.metadata

import orjson
import pytest
from discord import utils


def test_the_unpatched_orjson_is_not_installed():
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.version('orjson')


def test_orjson_imports_resolve_to_the_patched_fork():
    assert orjson.loads.__module__ == 'meteorjson'


def test_discord_parses_with_the_patched_fork():
    assert utils._from_json is orjson.loads
