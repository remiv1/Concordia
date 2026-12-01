"""Tests for the configuration API."""
import pytest

import conf.api as conf_api
from conf.api import get_min_len_token
from exc import APIException

@pytest.mark.parametrize(
    ("environment", "expected"),
    [
        (None, 12),
        ("8", 8),
        ("20", 20),
    ],
)
def test_minimum_token_length(
    monkeypatch: pytest.MonkeyPatch,
    environment: str | None,
    expected: int,
) -> None:
    """Test the minimum token length based on the environment variable."""
    if environment is None:
        monkeypatch.delenv("CONCORDIA_MIN_LEN_TOKEN", raising=False)
    else:
        monkeypatch.setenv("CONCORDIA_MIN_LEN_TOKEN", environment)

    assert get_min_len_token() == expected


def test_minimum_token_length_rejects_invalid_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that an invalid minimum token length raises an APIException."""
    monkeypatch.setenv("CONCORDIA_MIN_LEN_TOKEN", "douze")

    with pytest.raises(APIException, match="longueur minimale"):
        get_min_len_token()

@pytest.mark.parametrize(
    ("minimum", "token"),
    [
        (12, ""),
        (12, "x" * 11),
        (12, "x" * 12),
        (12, "x" * 13),
        (20, "x" * 19),
        (20, "x" * 20),
    ],
)
@pytest.mark.parametrize("api", ["core", "input", "output", "ai"])
def test_health_standard_token(
    monkeypatch: pytest.MonkeyPatch,
    minimum: int,
    token: str,
    api: str,
) -> None:
    """Test the health of a standard token based on the minimum length."""
    monkeypatch.setattr(conf_api, "MIN_LEN_TOKEN", minimum)
    monkeypatch.setattr(conf_api, "BEARER_TOKEN", token)

    response = conf_api.build_health_response(api)
    expected_status = 200 if len(token) >= minimum else 503
    assert response.status_code == expected_status

@pytest.mark.parametrize(
    ("token", "expected_status"),
    [
        ("", 503),
        ("x" * 11, 503),
        ("x" * 12, 200),
    ],
)
def test_health_special_token(
    monkeypatch: pytest.MonkeyPatch,
    token: str,
    expected_status: int,
) -> None:
    """Test the health of a special token based on the minimum length."""
    monkeypatch.setattr(conf_api, "MIN_LEN_TOKEN", 12)
    monkeypatch.setattr(conf_api, "BEARER_TOKEN_CONF", token)

    response = conf_api.build_health_response("conf", special_token=True)
    assert response.status_code == expected_status
