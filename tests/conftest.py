import pytest

from bdq_qc.sciname import global_names, ipni


@pytest.fixture(autouse=True)
def _no_live_ipni(monkeypatch):
    """Tests never reach IPNI unless they install a lookup with ipni.set_lookup."""
    monkeypatch.setenv(ipni.ENABLED_VARIABLE, "false")
    yield
    ipni.set_lookup(None)


@pytest.fixture(autouse=True)
def _no_live_global_names(monkeypatch):
    """Tests never reach the Global Names parser unless they install one with set_parser."""
    monkeypatch.setenv(global_names.ENABLED_VARIABLE, "false")
    yield
    global_names.set_parser(None)
