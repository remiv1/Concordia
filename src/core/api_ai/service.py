"""Interface commune aux connecteurs d'assistance IA."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from json import JSONDecodeError
from pathlib import Path
from typing import Any, Literal

import anthropic
import openai
from openai.types.chat import ChatCompletion
from openai.types.shared_params import ResponseFormatJSONSchema
from pydantic import ValidationError

from .config import (
    DEFAULT_CONFIG_PATH,
    AIConfigurationError,
    AISecretError,
    AISettings,
    load_ai_settings,
)


logger = logging.getLogger(__name__)

type AIWarningCode = Literal[
    "disabled",
    "invalid_configuration",
    "missing_secret",
    "timeout",
    "unavailable",
    "authentication_failed",
    "rate_limited",
    "provider_error",
    "invalid_response",
]


@dataclass(frozen=True)
class AIWarning:
    """Avertissement destiné au workflow appelant."""

    code: AIWarningCode
    message: str
    details: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class AIResult:
    """Réponse textuelle ou avertissement lorsque l'étape IA est ignorée."""

    text: str | None = None
    warning: AIWarning | None = None


def _warning(code: AIWarningCode, message: str) -> AIResult:
    logger.warning("Étape IA ignorée : %s (%s)", message, code)
    return AIResult(warning=AIWarning(code=code, message=message))


def _status_warning(status: int) -> AIResult:
    if status in (401, 403):
        return _warning("authentication_failed", "Authentification IA refusée.")
    if status == 429:
        return _warning("rate_limited", "Limite du fournisseur IA atteinte.")
    if status >= 500:
        return _warning("unavailable", "Service IA indisponible.")
    return _warning("provider_error", "Le fournisseur IA a refusé la requête.")


def _openai_text(response: object) -> str | None:
    if not isinstance(response, ChatCompletion):
        return None
    response = ChatCompletion.model_validate(response.model_dump())
    if not response.choices:
        return None
    choice = response.choices[0]
    if choice.finish_reason != "stop" or choice.message.refusal:
        return None
    return choice.message.content


def _anthropic_text(response: object) -> str | None:
    if not isinstance(response, anthropic.types.Message):
        return None
    response = anthropic.types.Message.model_validate(response.model_dump())
    if response.stop_reason != "end_turn":
        return None
    return "".join(block.text for block in response.content if block.type == "text")


def _openai_generate(
    settings: AISettings, prompt: str, secret: str | None,
    response_schema: dict[str, Any] | None = None,
) -> str | None:
    assert settings.model is not None
    assert settings.base_url is not None
    with openai.OpenAI(
        api_key=secret or "unused",
        base_url=str(settings.base_url),
        timeout=settings.timeout_seconds,
        max_retries=0,
    ) as client:
        response_format: ResponseFormatJSONSchema | openai.Omit = openai.omit
        if response_schema is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "concordia_proposal", "strict": True, "schema": response_schema,
                },
            }
        response = client.chat.completions.create(
            model=settings.model,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=settings.max_output_tokens,
            response_format=response_format,
        )
    return _openai_text(response)


def _anthropic_generate(settings: AISettings, prompt: str, secret: str) -> str | None:
    assert settings.model is not None
    with anthropic.Anthropic(
        api_key=secret,
        base_url=str(settings.base_url) if settings.base_url else "https://api.anthropic.com",
        timeout=settings.timeout_seconds,
        max_retries=0,
    ) as client:
        response = client.messages.create(
            model=settings.model,
            max_tokens=settings.max_output_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
    return _anthropic_text(response)


def generate(
    prompt: str, config_path: Path = DEFAULT_CONFIG_PATH, *,
    response_schema: dict[str, Any] | None = None,
) -> AIResult:
    """Exécute une demande IA ou retourne un avertissement au workflow appelant.

    Args:
        prompt: Instructions préparées par le workflow appelant.
        config_path: Chemin du fichier de configuration YAML.
        response_schema: Schéma de réponse strict pour le connecteur compatible OpenAI.

    Returns:
        Texte produit ou avertissement décrivant l'étape ignorée.
    """
    try:
        settings = load_ai_settings(config_path)
    except AIConfigurationError:
        return _warning("invalid_configuration", "Configuration IA invalide ou inaccessible.")
    if not settings.enabled:
        return _warning("disabled", "Assistance IA désactivée ou non configurée.")
    try:
        secret = settings.secret.resolve() if settings.secret is not None else None
    except AISecretError:
        return _warning("missing_secret", "Secret IA absent ou inaccessible.")
    if settings.provider == "anthropic" and secret is None:
        return _warning("missing_secret", "Secret IA absent ou inaccessible.")
    try:
        if settings.provider == "openai_compatible":
            text = _openai_generate(settings, prompt, secret, response_schema)
        else:
            assert secret is not None
            text = _anthropic_generate(settings, prompt, secret)
    except (openai.APITimeoutError, anthropic.APITimeoutError):
        return _warning("timeout", "Délai de réponse du service IA dépassé.")
    except (openai.APIConnectionError, anthropic.APIConnectionError):
        return _warning("unavailable", "Service IA inaccessible.")
    except (openai.APIStatusError, anthropic.APIStatusError) as error:
        return _status_warning(error.status_code)
    except (
        openai.APIResponseValidationError, anthropic.APIResponseValidationError,
        ValidationError, JSONDecodeError,
    ):
        return _warning("invalid_response", "Réponse IA invalide.")
    except (openai.APIError, anthropic.APIError):
        return _warning("provider_error", "Erreur du fournisseur IA.")
    if text is None or not text.strip():
        return _warning("invalid_response", "Réponse IA vide, incomplète ou inexploitable.")
    return AIResult(text=text)
