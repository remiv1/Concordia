"""Point d'entrée du worker exclusif des rapprochements en attente.

.. functions::
   - `main`: Exécute la file SQLite après avoir signalé les runs interrompus.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import fcntl
import logging
from pathlib import Path
from time import sleep

from conf.database import session_factory
from repositories.run import RunRepository


def main() -> None:
    """Exécute la file SQLite après avoir signalé les runs interrompus."""
    logging.basicConfig(level=logging.INFO)
    with Path("/data/concordia-run-worker.lock").open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise SystemExit("Un worker de rapprochement est déjà actif.") from error
        with session_factory() as session:
            RunRepository(session).fail_interrupted()
        while True:
            with session_factory() as session:
                repository = RunRepository(session)
                run_id = repository.claim_next()
                if run_id is not None:
                    repository.execute(run_id)
            if run_id is None:
                sleep(1)


if __name__ == "__main__":
    main()
