"""Load the core package under the alias `hm_core`.

Importing `custom_components.hamburg_mobility.core` would run the integration's
`__init__.py`, which imports homeassistant; the core must be testable without it.
"""
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CORE = ROOT / "custom_components" / "hamburg_mobility" / "core"
FIXTURES = ROOT / "tests" / "fixtures"

if "hm_core" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "hm_core", CORE / "__init__.py", submodule_search_locations=[str(CORE)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hm_core"] = mod
    spec.loader.exec_module(mod)


def pytest_collection_modifyitems(config, items):
    # live tests only run when selected explicitly: pytest -m live
    if "live" in (config.getoption("markexpr") or ""):
        return
    skip = pytest.mark.skip(reason="live test, run with: pytest -m live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def fixture():
    return lambda name: json.loads((FIXTURES / name).read_text())


@pytest.fixture(autouse=True)
def _clear_caches():
    import hm_core.cambio as cambio
    import hm_core.transitous as tr
    cambio._CACHE.clear()
    tr._GEOCODE_CACHE.clear()
    import hm_core.google as google
    google._PLACE_CACHE.clear(); google._PLACE_TYPES.clear()
    import hm_core.db_booking as db_booking
    db_booking._STATIONS.clear()
