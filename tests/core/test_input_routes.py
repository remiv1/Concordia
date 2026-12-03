"""Tests HTTP des routes input."""
from collections.abc import Iterator
from base64 import b64encode
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api_input.main import get_app
from conf.database import get_session
from functions.normalize import convert_input
from models.database.input import Input as DBInput

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.parametrize(
    ("filename", "format_file"),
    [
        ("input.json", "json"),
        ("input.csv", "csv"),
        ("input.xlsx", "xlsx"),
    ],
)
def test_submit_input_persists_data_and_requires_bearer(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    format_file: str,
) -> None:
    """Vérifie l'envoi, la persistance et la protection Bearer de la route."""
    token = "input-test-token"
    monkeypatch.setenv("CONCORDIA_BEARER_TOKEN", token)
    app = get_app()

    def override_session() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = override_session
    input_data = (FIXTURES_DIR / filename).read_bytes()
    payload = {
        "metadata": {
            "side": "left",
            "format_file": format_file,
            "source_sha256": "a" * 64,
        },
        "data": b64encode(input_data).decode("ascii"),
    }

    try:
        with TestClient(app) as client:
            response = client.post(
                "/input/submit",
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            rejected_without_token = client.post("/input/submit", json=payload)
            rejected_with_invalid_token = client.post(
                "/input/submit",
                headers={"Authorization": "Bearer invalid-input-token"},
                json=payload,
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    response_data = response.json()
    assert response_data["side"] == "left"
    input_id = UUID(response_data["id"])
    stored = db_session.scalar(select(DBInput).where(DBInput.id == input_id))
    assert stored is not None
    assert stored.data == convert_input(format_file=format_file, data=input_data)
    assert rejected_without_token.status_code == 401
    assert rejected_with_invalid_token.status_code == 401
