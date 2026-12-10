import pytest


@pytest.fixture(autouse=True)
def offline_persistence(monkeypatch):
    """Unit tests stay local even when a developer exports server credentials."""
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
