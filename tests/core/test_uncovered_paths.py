"""Tests des branches de sécurité et des points d'entrée API."""
import runpy
import warnings

import pytest
from fastapi import APIRouter, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.requests import Request

from conf.api import BEARER_TOKEN_CONF_ENV_VAR, BEARER_TOKEN_ENV_VAR
from conf.app import create_app
from models.contracts.input import Input as ContractInput
from models.contracts.input import InputMetadata, InputRun, Side
from security.main import verify_bearer_token, verify_conf_bearer_token

STANDARD_TOKEN = "standard-token-value"
CONF_TOKEN = "configuration-token"


def _client(special_token: bool) -> TestClient:
    router = APIRouter()

    @router.get("/protected")
    def protected() -> dict[str, bool]:  # pyright: ignore[reportUnusedFunction]
        return {"ok": True}

    return TestClient(create_app("Test", "test", (router,), special_token=special_token))


@pytest.mark.parametrize(
    ("special_token", "token", "query", "expected_status"),
    [
        (False, STANDARD_TOKEN, "", 200),
        (False, CONF_TOKEN, "", 401),
        (False, CONF_TOKEN, "?conf=true", 401),
        (True, CONF_TOKEN, "", 200),
        (True, STANDARD_TOKEN, "", 401),
    ],
)
def test_each_api_only_accepts_its_own_token(  # pylint: disable=R0913,R0917
    monkeypatch: pytest.MonkeyPatch,
    special_token: bool,
    token: str,
    query: str,
    expected_status: int,
) -> None:
    """Vérifie qu'aucun paramètre de requête ne permet de changer de jeton attendu."""
    monkeypatch.setenv(BEARER_TOKEN_ENV_VAR, STANDARD_TOKEN)
    monkeypatch.setenv(BEARER_TOKEN_CONF_ENV_VAR, CONF_TOKEN)

    with _client(special_token) as client:
        response = client.get(
            f"/protected{query}", headers={"Authorization": f"Bearer {token}"}
        )

    assert response.status_code == expected_status


def _build_input(side: Side) -> ContractInput:
    return ContractInput(
        metadata=InputMetadata(
            side=side,
            format_file="json",
            source_sha256="a" * 64,
        ),
        data=b"[]",
    )


@pytest.mark.parametrize(
    ("use_conf_token", "environment_variable"),
    [
        (False, BEARER_TOKEN_ENV_VAR),
        (True, BEARER_TOKEN_CONF_ENV_VAR),
    ],
)
def test_verify_bearer_token_rejects_unconfigured_token(
    monkeypatch: pytest.MonkeyPatch,
    use_conf_token: bool,
    environment_variable: str,
) -> None:
    """Vérifie le rejet des requêtes quand le jeton attendu n'est pas configuré."""
    monkeypatch.delenv(environment_variable, raising=False)
    request = Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/input/submit",
            "raw_path": b"/input/submit",
            "query_string": b"",
            "headers": [],
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        }
    )

    with pytest.raises(HTTPException) as error:
        if use_conf_token:
            verify_conf_bearer_token(request, credentials=None)
        else:
            verify_bearer_token(request, credentials=None)

    assert error.value.status_code == 503
    assert error.value.detail == "Le jeton d'API n'est pas configuré"


def test_input_run_accepts_matching_sides() -> None:
    """Vérifie qu'un input gauche/droit correctement orienté est accepté."""
    input_run = InputRun(
        left=_build_input(Side.LEFT),
        right=_build_input(Side.RIGHT),
    )

    assert input_run.left.metadata.side is Side.LEFT
    assert input_run.right.metadata.side is Side.RIGHT


@pytest.mark.parametrize(
    ("left_side", "right_side", "expected_message"),
    [
        (
            Side.RIGHT,
            Side.RIGHT,
            "L'input gauche doit avoir le côté 'left'.",
        ),
        (
            Side.LEFT,
            Side.LEFT,
            "L'input droit doit avoir le côté 'right'.",
        ),
    ],
)
def test_input_run_rejects_mismatched_sides(
    left_side: Side,
    right_side: Side,
    expected_message: str,
) -> None:
    """Vérifie que chaque côté doit respecter sa position dans le run."""
    with pytest.raises(ValidationError) as error:
        InputRun(
            left=_build_input(left_side),
            right=_build_input(right_side),
        )

    assert expected_message in str(error.value)


@pytest.mark.parametrize(
    "module_name",
    [
        "api_ai.main",
        "api_conf.main",
        "api_core.main",
        "api_input.main",
        "api_output.main",
    ],
)
def test_api_main_entrypoint_runs(module_name: str) -> None:
    """Vérifie que le point d'entrée de chaque API s'exécute sous __main__."""
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=".*found in sys.modules.*",
            category=RuntimeWarning,
        )
        runpy.run_module(module_name, run_name="__main__")
