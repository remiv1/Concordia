"""Interface graphique Concordia et accès serveur aux services."""
from __future__ import annotations

from typing import Any, cast

import requests
from flask import Response, current_app, render_template, request, url_for

from . import editor


class APIError(Exception):
    """Erreur présentable renvoyée par un service Concordia."""

    def __init__(self, status: int, details: list[str],
                 locations: list[list[str]] | None = None) -> None:
        super().__init__(*details)
        self.status = status
        self.details = details
        self.locations = locations or []


def _locations(data: Any) -> list[list[str]]:
    if not isinstance(data, list):
        return []
    return [
        [str(part) for part in cast(dict[str, Any], item).get("loc", []) if part != "body"]
        for item in cast(list[object], data) if isinstance(item, dict)
    ]


def format_details(data: Any) -> list[str]:
    """Formate les diagnostics d'un service pour l'interface."""
    if isinstance(data, list):
        messages: list[str] = []
        for item in cast(list[object], data):
            if not isinstance(item, dict):
                continue
            issue = cast(dict[str, Any], item)
            if "msg" in issue:
                location = " › ".join(
                    editor.LABELS.get(str(part), str(part)) for part in issue.get("loc", [])
                    if part != "body"
                )
                messages.append(f"{location} : {issue['msg']}")
        return messages or ["Le document a été refusé."]
    if isinstance(data, dict):
        body = cast(dict[str, object], data)
        return [str(body.get("message") or body.get("code") or "Requête refusée.")]
    return [data] if isinstance(data, str) else ["Le service a refusé la requête."]


def api(method: str, path: str, service: str = "core", **kwargs: Any) -> requests.Response:
    """Interroge un service et traduit ses erreurs pour l'interface."""
    config = current_app.config
    base_url = cast(object, config[f"{service.upper()}_URL"])
    if not isinstance(base_url, str) or not base_url:
        raise RuntimeError(f"Adresse du service {service} non configurée.")
    try:
        response = requests.request(
            method, base_url.rstrip("/") + path,
            headers={"Authorization": f"Bearer {config['CORE_TOKEN']}"},
            timeout=(5, cast(float, config["AI_READ_TIMEOUT"]) if service == "ai" else 120),
            allow_redirects=False, **kwargs,
        )
    except requests.RequestException as error:
        raise APIError(502, [f"Le service {service} est injoignable."]) from error
    if not 200 <= response.status_code < 300:
        try:
            data = response.json()
        except ValueError:
            data = None
        detail = cast(dict[str, object], data).get("detail") if isinstance(data, dict) else None
        raise APIError(
            response.status_code if 400 <= response.status_code < 600 else 502,
            format_details(detail), _locations(detail),
        )
    return response


def api_json(method: str, path: str, service: str = "core", **kwargs: Any) -> Any:
    """Lit la réponse JSON d'un service."""
    try:
        return api(method, path, service, **kwargs).json()
    except ValueError as error:
        raise APIError(502, ["Réponse illisible du service."]) from error


def page(template: str, **context: Any) -> str:
    """Rend une page complète ou un fragment HTMX."""
    return render_template(
        template, partial=request.headers.get("HX-Request") == "true",
        choice_labels=editor.CHOICES, **context,
    )


def redirect(endpoint: str, **values: Any) -> Response:
    """Redirige le navigateur après une action."""
    target = url_for(endpoint, **values)
    if request.headers.get("HX-Request") == "true":
        return Response(status=200, headers={"HX-Redirect": target})
    return Response(status=303, headers={"Location": target})
