"""Chargement de la configuration de l'assistance IA."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, cast

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, model_validator


DEFAULT_CONFIG_PATH = Path("/etc/concordia/config.yml")


class AIConfigurationError(ValueError):
    """La configuration de l'assistance IA est invalide."""


class AISecretError(ValueError):
    """Le secret configuré est absent ou inaccessible."""


class AISecret(BaseModel):
    """Référence à un secret fourni par l'environnement ou un fichier monté."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    environment: str | None = Field(default=None, min_length=1)
    file: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_source(self) -> AISecret:
        """Vérifie qu'une seule source de secret est indiquée."""
        if (self.environment is None) == (self.file is None):
            raise ValueError("Indiquer une seule source de secret.")
        if "\0" in (self.environment or self.file or ""):
            raise ValueError("La référence du secret contient un caractère interdit.")
        if self.file is not None and not Path(self.file).is_absolute():
            raise ValueError("Le chemin du secret doit être absolu.")
        return self

    def resolve(self) -> str:
        """Lit le secret sans le conserver dans la configuration.

        Returns:
            Secret dépourvu des espaces de fin et de début.

        Raises:
            AISecretError: Si le secret est absent, vide ou inaccessible.
        """
        environment = self.environment
        if isinstance(environment, str):
            value = os.getenv(environment)
        else:
            try:
                assert self.file is not None
                value = Path(self.file).read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                raise AISecretError("Le fichier de secret IA est inaccessible.") from error
        if value is None or not value.strip():
            raise AISecretError("Le secret IA est absent ou vide.")
        return value.strip()


class AISettings(BaseModel):
    """Paramètres du connecteur IA sélectionné."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    enabled: bool = False
    provider: Literal["openai_compatible", "anthropic"] | None = None
    model: str | None = Field(default=None, min_length=1)
    base_url: HttpUrl | None = None
    secret: AISecret | None = None
    timeout_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)
    max_output_tokens: int = Field(default=2048, gt=0, strict=True)

    @model_validator(mode="after")
    def validate_provider(self) -> AISettings:
        """Vérifie les paramètres nécessaires au connecteur actif."""
        if not self.enabled:
            return self
        if self.provider is None or self.model is None:
            raise ValueError("Le fournisseur et le modèle IA sont obligatoires.")
        if self.provider == "openai_compatible" and self.base_url is None:
            raise ValueError("L'URL du service compatible OpenAI est obligatoire.")
        if self.base_url is not None and (self.base_url.username or self.base_url.password):
            raise ValueError("L'URL ne doit pas contenir d'identifiants.")
        return self


def load_ai_settings(path: Path = DEFAULT_CONFIG_PATH) -> AISettings:
    """Charge la section IA du fichier YAML monté.

    Args:
        path: Chemin de la configuration.

    Returns:
        Paramètres IA ; l'IA reste désactivée si le fichier ou la section manque.

    Raises:
        AIConfigurationError: Si le fichier ou la section IA est invalide.
    """
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return AISettings()
    except (OSError, UnicodeError) as error:
        raise AIConfigurationError("Le fichier de configuration IA est inaccessible.") from error
    try:
        document = yaml.safe_load(content)
        if not isinstance(document, dict):
            raise AIConfigurationError("Le fichier de configuration doit être un objet YAML.")
        return AISettings.model_validate(cast(dict[object, object], document).get("ai", {}))
    except (yaml.YAMLError, ValidationError) as error:
        raise AIConfigurationError("La configuration IA est invalide.") from error
