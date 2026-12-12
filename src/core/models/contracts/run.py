"""Contrats de préparation des données d'un run."""
from __future__ import annotations

from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)


type JsonScalar = StrictStr | StrictInt | StrictFloat | StrictBool | None
type JsonDataset = list[dict[str, JsonScalar]]


class RunSource(BaseModel):
    """Source d'un côté, fournie directement ou référencée en Bronze."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    bronze_id: UUID | None = None
    data: JsonDataset | None = None

    @model_validator(mode="after")
    def validate_source(self) -> RunSource:
        """Vérifie qu'une seule source est fournie."""
        if (self.bronze_id is None) == (self.data is None):
            raise ValueError("Fournir soit bronze_id, soit data.")
        return self


class TransformRequest(BaseModel):
    """Paramètres de préparation des deux jeux d'un run."""

    model_config = ConfigDict(extra="forbid")

    model_id: str
    model_version: str
    left: RunSource
    right: RunSource


class TransformSideResult(BaseModel):
    """Identifiants et données d'un jeu préparé."""

    bronze_id: UUID
    silver_id: UUID
    data: JsonDataset


class TransformResult(BaseModel):
    """Résultat de la préparation des deux côtés."""

    left: TransformSideResult
    right: TransformSideResult
