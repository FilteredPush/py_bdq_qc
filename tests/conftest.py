import pytest

from bdq_qc.sciname import ipni


@pytest.fixture(autouse=True)
def _no_live_ipni(monkeypatch):
    """Tests never reach IPNI unless they install a lookup with ipni.set_lookup."""
    monkeypatch.setenv(ipni.ENABLED_VARIABLE, "false")
    yield
    ipni.set_lookup(None)
