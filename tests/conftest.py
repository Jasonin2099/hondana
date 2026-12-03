import importlib

import pytest


@pytest.fixture(autouse=True)
def no_real_sleep_on_429(monkeypatch):
    """The one retry after an NDL HTTP 429 must never really wait in tests.

    Returns the list of waits asked for. (``hondana.lookup`` as an attribute
    is the function, so the module is imported by name.)
    """
    module = importlib.import_module("hondana.lookup")
    waited = []
    monkeypatch.setattr(module, "_sleep_for_retry", waited.append)
    return waited
