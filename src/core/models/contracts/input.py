"""Modèle représentant un input pour la réconciliation.

.. class::
    - `Side`: Énumération du côté associé à un input.
    - `InputMetadata`: Métadonnées de provenance d'un input.
    - `Input`: Données binaires et métadonnées d'un input.
    - `InputRequest`: Corps HTTP d'une soumission encodée en Base64.
    - `InputRun`: Inputs gauche et droit d'un rapprochement.
    - `InputReturn`: Identifiant, date et côté d'un input enregistré.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID
from enum import StrEnum

from pydantic import BaseModel, Base64Bytes, Field, model_validator

class Side(StrEnum):
    """Enum représentant les côtés d'un input pour la réconciliation.

    .. methods::
        - `as_sql_values`: Formate les valeurs d'énumération pour une contrainte SQL.
    """
    LEFT = "left"
    RIGHT = "right"

    @classmethod
    def as_sql_values(cls) -> str:
        """Formate les valeurs pour la contrainte SQL ``CHECK`` du modèle db."""
        return ','.join(f"'{st.value}'" for st in cls)


class InputMetadata(BaseModel):
    """Modèle représentant les données d'un input pour la réconciliation."""
    side: Side = Field(..., description="Côté de l'input (left ou right)")
    format_file: str = Field(..., description="Format du fichier source")
    source_sha256: str = Field(
        ...,
        pattern=r"^[a-f0-9]{64}$",
        description="SHA-256 du fichier source",
    )


class Input(BaseModel):
    """Modèle représentant un input pour la réconciliation."""
    metadata: InputMetadata = Field(..., description="Métadonnées de l'input")
    data: bytes = Field(..., description="Données de l'input")


class InputRequest(BaseModel):
    """Modèle HTTP d'un fichier input dont les octets sont encodés en Base64."""
    metadata: InputMetadata = Field(..., description="Métadonnées de l'input")
    data: Base64Bytes = Field(..., description="Données de l'input encodées en Base64")


class InputRun(BaseModel):
    """Modèle représentant les inputs gauche et droit pour la réconciliation.

    .. methods::
        - `validate_sides`: Vérifie que chaque input correspond à son côté.
    """
    left: Input
    right: Input

    @model_validator(mode="after")
    def validate_sides(self) -> InputRun:
        """Valide que les côtés des inputs sont corrects.

        Lève une ValueError si l'input gauche n'a pas le côté 'left' ou si l'input droit n'a pas
        le côté 'right'.
        """
        if self.left.metadata.side != Side.LEFT:
            raise ValueError("L'input gauche doit avoir le côté 'left'.")
        if self.right.metadata.side != Side.RIGHT:
            raise ValueError("L'input droit doit avoir le côté 'right'.")
        return self


class InputReturn(BaseModel):
    """Modèle représentant le retour d'un input pour la réconciliation."""
    id: UUID = Field(..., description="Identifiant unique de l'input")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Date de création de l'input",
    )
    side: Side = Field(..., description="Côté de l'input (left ou right)")
