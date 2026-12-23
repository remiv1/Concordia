"""Tests du socle de connexion aux services IA."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

import anthropic
import httpx
import openai
import pytest

from api_ai.service import generate


@pytest.mark.integration
@pytest.mark.ai_live
def test_real_provider_returns_response() -> None:
    """Vérifie qu'un fournisseur configuré répond à une demande synthétique."""
    config_path = os.getenv("CONCORDIA_AI_TEST_CONFIG")
    if not config_path:
        pytest.skip("Définir CONCORDIA_AI_TEST_CONFIG pour tester un fournisseur IA réel.")

    result = generate("Réponds uniquement par OK.", Path(config_path))
    assert result.warning is None, f"Échec du fournisseur IA : {result.warning}"
    assert result.text is not None
    assert result.text.strip(), "La réponse IA est vide."


def _config(path: Path, provider: str, secret: str = "") -> Path:
    base_url = (
        "https://example.invalid/v1/"
        if provider == "openai_compatible" else "https://example.invalid/"
    )
    path.write_text(
        "ai:\n"
        "  enabled: true\n"
        f"  provider: {provider}\n"
        "  model: test-model\n"
        f"  base_url: {base_url}\n"
        "  timeout_seconds: 1\n"
        f"{secret}",
        encoding="utf-8",
    )
    return path


def _transport(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    handler: Callable[[httpx.Request], httpx.Response],
) -> None:
    transport = httpx.MockTransport(handler)
    if provider == "openai_compatible":
        original_openai = openai.OpenAI

        def openai_client(**kwargs: Any) -> openai.OpenAI:
            return original_openai(**kwargs, http_client=httpx.Client(transport=transport))

        monkeypatch.setattr(openai, "OpenAI", openai_client)
    else:
        original_anthropic = anthropic.Anthropic

        def anthropic_client(**kwargs: Any) -> anthropic.Anthropic:
            return original_anthropic(**kwargs, http_client=httpx.Client(transport=transport))

        monkeypatch.setattr(anthropic, "Anthropic", anthropic_client)


@pytest.mark.parametrize("provider", ["openai_compatible", "anthropic"])
def test_generation_uses_configured_provider(
    provider: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Les deux connecteurs transmettent le modèle et le secret configurés."""
    monkeypatch.setenv("TEST_AI_SECRET", "cle-fictive")
    config = _config(
        tmp_path / "config.yml", provider, "  secret:\n    environment: TEST_AI_SECRET\n",
    )
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if provider == "anthropic":
            payload = {
                "id": "test", "type": "message", "role": "assistant", "model": "test-model",
                "content": [{"type": "text", "text": "proposition"}], "stop_reason": "end_turn",
                "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
            }
        else:
            payload = {
                "id": "test", "object": "chat.completion", "created": 1,
                "model": "test-model", "choices": [{
                    "index": 0, "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "proposition"},
                }],
            }
        return httpx.Response(200, json=payload)

    _transport(monkeypatch, provider, handle)
    result = generate("instruction fictive", config)
    assert result.text == "proposition"
    assert result.warning is None
    assert len(seen) == 1
    request = seen[0]
    assert json.loads(request.content)["model"] == "test-model"
    assert json.loads(request.content)["messages"][0]["content"] == "instruction fictive"
    if provider == "anthropic":
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "cle-fictive"
    else:
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer cle-fictive"


def test_missing_configuration_disables_ai(tmp_path: Path) -> None:
    """L'absence de configuration ne déclenche aucun appel IA."""
    result = generate("instruction", tmp_path / "absent.yml")
    assert result.text is None
    assert result.warning is not None
    assert result.warning.code == "disabled"


@pytest.mark.parametrize(
    "content",
    [
        "ai: [",
        "ai:\n  enabled: true\n  provider: inconnu\n",
        "ai:\n  enabled: true\n  provider: openai_compatible\n  model: x\n",
        "ai:\n  enabled: true\n  provider: anthropic\n  model: x\n"
        "  secret: {environment: A, file: /run/secrets/a}\n",
        'ai:\n  enabled: true\n  provider: anthropic\n  model: x\n'
        '  secret: {environment: "TEST\\0SECRET"}\n',
    ],
)
def test_invalid_configuration_warns(tmp_path: Path, content: str) -> None:
    """Une configuration invalide n'est pas considérée comme une réussite."""
    path = tmp_path / "config.yml"
    path.write_text(content, encoding="utf-8")
    result = generate("instruction", path)
    assert result.warning is not None
    assert result.warning.code == "invalid_configuration"


@pytest.mark.parametrize("provider", ["openai_compatible", "anthropic"])
def test_missing_secret_warns(
    provider: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un secret absent interrompt uniquement l'étape IA."""
    monkeypatch.delenv("TEST_AI_MISSING", raising=False)
    path = _config(
        tmp_path / "config.yml", provider, "  secret:\n    environment: TEST_AI_MISSING\n",
    )
    result = generate("instruction", path)
    assert result.warning is not None
    assert result.warning.code == "missing_secret"


def test_mounted_secret_and_local_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Un secret monté est utilisé sans apparaître dans les avertissements."""
    secret = tmp_path / "secret"
    secret.write_text("cle-fictive\n", encoding="utf-8")
    path = _config(tmp_path / "config.yml", "openai_compatible", f"  secret:\n    file: {secret}\n")

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer cle-fictive"
        return httpx.Response(401, json={"error": {"message": "cle-fictive"}})

    _transport(monkeypatch, "openai_compatible", handle)
    result = generate("instruction", path)
    assert result.warning is not None
    assert result.warning.code == "authentication_failed"
    assert "cle-fictive" not in result.warning.message


@pytest.mark.parametrize("failure", ["timeout", "malformed", "invalid_json", "plain_text"])
def test_anthropic_failures_warn(
    failure: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Les erreurs du connecteur Anthropic suivent le même contrat."""
    monkeypatch.setenv("TEST_AI_SECRET", "cle-fictive")
    path = _config(
        tmp_path / "config.yml", "anthropic", "  secret:\n    environment: TEST_AI_SECRET\n",
    )

    def handle(request: httpx.Request) -> httpx.Response:
        if failure == "timeout":
            raise httpx.ReadTimeout("délai dépassé", request=request)
        if failure == "invalid_json":
            return httpx.Response(200, content=b"{", headers={"content-type": "application/json"})
        if failure == "plain_text":
            return httpx.Response(200, text="erreur")
        return httpx.Response(200, json={"content": [{"type": "text"}]})

    _transport(monkeypatch, "anthropic", handle)
    result = generate("instruction", path)
    assert result.warning is not None
    assert result.warning.code == ("timeout" if failure == "timeout" else "invalid_response")


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        ("timeout", "timeout"),
        ("connection", "unavailable"),
        ("rate_limit", "rate_limited"),
        ("server", "unavailable"),
        ("malformed", "invalid_response"),
        ("invalid_json", "invalid_response"),
        ("plain_text", "invalid_response"),
        ("incomplete", "invalid_response"),
    ],
)
def test_provider_failures_are_distinct(
    failure: str, expected: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chaque échec IA produit un avertissement exploitable par le workflow."""
    path = _config(tmp_path / "config.yml", "openai_compatible")

    def handle(request: httpx.Request) -> httpx.Response:
        if failure == "timeout":
            raise httpx.ReadTimeout("délai dépassé", request=request)
        if failure == "connection":
            raise httpx.ConnectError("connexion impossible", request=request)
        if failure == "rate_limit":
            return httpx.Response(429, json={"error": {"message": "limite"}})
        if failure == "server":
            return httpx.Response(503, json={"error": {"message": "indisponible"}})
        if failure == "malformed":
            return httpx.Response(200, json={"choices": [{"index": 0}]})
        if failure == "invalid_json":
            return httpx.Response(200, content=b"{", headers={"content-type": "application/json"})
        if failure == "plain_text":
            return httpx.Response(200, text="erreur")
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 1,
            "model": "test-model", "choices": [{
                "index": 0, "finish_reason": "length",
                "message": {"role": "assistant", "content": "partiel"},
            }],
        })

    _transport(monkeypatch, "openai_compatible", handle)
    result = generate("instruction", path)
    assert result.text is None
    assert result.warning is not None
    assert result.warning.code == expected
