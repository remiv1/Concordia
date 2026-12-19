"""Module pour la gestion des inputs via l'API.

.. functions::
    - `submit_input`: Enregistre les données soumises et renvoie leur identifiant.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

from fastapi import APIRouter

from conf.api import SessionDep
from models.contracts.input import Input as ContractInput, InputRequest, InputReturn
from repositories.input import InputRepository

router = APIRouter(
    prefix="/input",
    tags=[
        "input",
        "ports",
    ],
)

@router.post("/submit")
def submit_input(session: SessionDep, input_data: InputRequest) -> InputReturn:
    """Soumet un input via l'API.

    :param session: La session de la base de données
    :type session: SessionDep
    :param input_data: L'input à soumettre
    :type input_data: InputRequest

    :returns: Les informations de l'input soumis
    :rtype: InputReturn
    """
    repo = InputRepository(session)
    repo.add(ContractInput(metadata=input_data.metadata, data=input_data.data))
    repo.commit()
    return repo.return_data
