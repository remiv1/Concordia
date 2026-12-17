"""Tests for the health routes."""
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import conf.api as conf_api
from api_ai.main import get_app as get_ai_app
from api_conf.main import get_app as get_conf_app
from api_core.main import get_app as get_core_app
from api_input.main import get_app as get_input_app
from api_output.main import get_app as get_output_app

@pytest.mark.parametrize(
    ("get_app", "api_name"),
    [
        (get_ai_app, "ai"),
        (get_core_app, "core"),
        (get_input_app, "input"),
        (get_output_app, "output"),
    ],
)
@pytest.mark.parametrize(
    ("token", "minimum", "expected_status"),
    [
        ("", 12, 503),
        ("x" * 11, 12, 503),
        ("x" * 12, 12, 200),
        ("x" * 13, 12, 200),
        ("x" * 19, 20, 503),
        ("x" * 20, 20, 200),
    ],
)
def test_standard_health_route( # pylint: disable=R0913,R0917
    monkeypatch: pytest.MonkeyPatch,
    get_app: Callable[[], FastAPI],
    api_name: str,
    token: str,
    minimum: int,
    expected_status: int,
) -> None:
    """Test the standard health route for different apps and token lengths."""
    monkeypatch.setattr(conf_api, "BEARER_TOKEN", token)
    monkeypatch.setattr(conf_api, "MIN_LEN_TOKEN", minimum)

    with TestClient(get_app()) as client:
        response = client.get("/health")

    assert response.status_code == expected_status
    assert response.json()["status " + api_name] == (
        "ok" if expected_status == 200 else "error"
    )


@pytest.mark.parametrize(
    ("token", "minimum", "expected_status"),
    [
        ("", 12, 503),
        ("x" * 11, 12, 503),
        ("x" * 12, 12, 200),
        ("x" * 19, 20, 503),
        ("x" * 20, 20, 200),
    ],
)
def test_configuration_health_route(
    monkeypatch: pytest.MonkeyPatch,
    token: str,
    minimum: int,
    expected_status: int,
) -> None:
    """Test the configuration health route for different token lengths."""
    monkeypatch.setattr(conf_api, "BEARER_TOKEN_CONF", token)
    monkeypatch.setattr(conf_api, "MIN_LEN_TOKEN", minimum)

    with TestClient(get_conf_app()) as client:
        response = client.get("/health")

    assert response.status_code == expected_status
    assert response.json() == {
        "status conf": "ok" if expected_status == 200 else "error",
        "detail": (
            "Special token correctly configured"
            if expected_status == 200
            else "Special token not correctly configured"
        ),
    }
