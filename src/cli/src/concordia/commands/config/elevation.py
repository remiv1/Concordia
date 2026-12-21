"""Gestion de l'élévation des privilèges pour la CLI Concordia.

.. functions::
    - `is_windows`: Indique si la plateforme courante est Windows.
    - `is_macos`: Indique si la plateforme courante est macOS.
    - `has_privileges`: Vérifie si le processus dispose de privilèges élevés.
    - `elevate`: Redémarre la CLI avec les privilèges requis.

.. moduleauthor:: Rémi Verschuur <rverschuur@audit-io.fr>
.. version:: 1.0.0
"""
from __future__ import annotations

import os
import subprocess
import sys
import platform
import ctypes

import typer

def is_windows() -> bool:
    """Vérifie si le système d'exploitation est Windows."""
    return platform.system().lower() == "windows" or sys.platform.startswith("win")

def is_macos() -> bool:
    """Vérifie si le système d'exploitation est macOS."""
    return platform.system().lower() == "darwin" or sys.platform == "darwin"

def has_privileges() -> bool:
    """Vérifie si l'utilisateur a les privilèges nécessaires."""
    if is_windows():
        shell32 = ctypes.CDLL("shell32.dll")
        return bool(shell32.IsUserAnAdmin())
    geteuid = getattr(os, "getuid", None)
    return geteuid is not None and geteuid() == 0 # pylint: disable=E1102

def elevate() -> None:
    """Élève les privilèges de l'utilisateur pour la CLI Concordia."""
    if has_privileges():
        return

    if is_windows():
        shell32 = ctypes.CDLL("shell32.dll")
        shell32.ShellExecuteW(
            None,
            "runas",
            sys.executable,
            subprocess.list2cmdline(sys.argv),
            None,
            1,
        )
        raise typer.Exit()

    original_context = [
        f"CONCORDIA_ORIGINAL_UID={os.getuid()}", # pylint: disable=E1101 # type: ignore
        f"CONCORDIA_ORIGINAL_HOME={os.path.expanduser('~')}",
    ]

    for name in ("XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        value = os.environ.get(name)
        if value is not None:
            original_context.append(f"CONCORDIA_{name}={value}")

    result = subprocess.run(
        ["sudo", "env", *original_context, *sys.argv],
        check=False,
    )
    raise typer.Exit(code=result.returncode)
