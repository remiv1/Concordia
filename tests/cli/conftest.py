"""Fixtures partagées des tests de la CLI."""
import pytest


@pytest.fixture(name="default_ports")
def default_ports_fixture() -> dict[str, int]:
    """Retourne les ports par défaut de chaque service."""
    return {"core": 39000, "input": 39270, "output": 39271, "ia": 39272, "config": 39273}
