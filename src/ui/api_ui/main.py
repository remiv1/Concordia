"""Fabrique de l'interface graphique Concordia."""
from math import isfinite
from os import getenv
from typing import Any, cast

from flask import Flask, Response, abort, request
from flask_wtf.csrf import CSRFError, CSRFProtect

from . import models, runs
from .http import APIError, page

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _require_supported_method() -> None:
    if request.method not in SAFE_METHODS | CSRF_METHODS and request.url_rule is not None:
        abort(405, valid_methods=sorted(request.url_rule.methods or ()))


def _set_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.vary.add("HX-Request")
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


def _service_error(error: APIError) -> tuple[str, int]:
    return page("error.html", messages=error.details), error.status


def _csrf_error(_error: CSRFError) -> tuple[str, int]:
    return page("error.html", messages=[
        "Session ou jeton de formulaire invalide. Rechargez la page."
    ]), 403


def create_app(config: dict[str, Any] | None = None) -> Flask:
    """Crée le service Flask indépendant du Core."""
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=getenv("CONCORDIA_UI_SECRET"),
        CORE_TOKEN=getenv("CONCORDIA_BEARER_TOKEN"),
        CORE_URL=getenv("CONCORDIA_CORE_URL", "http://127.0.0.1:39000"),
        INPUT_URL=getenv("CONCORDIA_INPUT_URL", "http://127.0.0.1:39270"),
        OUTPUT_URL=getenv("CONCORDIA_OUTPUT_URL", "http://127.0.0.1:39271"),
        AI_URL=getenv("CONCORDIA_AI_URL", "http://127.0.0.1:39272"),
        AI_READ_TIMEOUT=float(getenv("CONCORDIA_UI_AI_TIMEOUT", "300")),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=getenv("CONCORDIA_UI_HTTPS") == "true",
        MAX_CONTENT_LENGTH=64 * 1024 * 1024, MAX_FORM_MEMORY_SIZE=2 * 1024 * 1024,
        MAX_FORM_PARTS=2000,
    )
    if config is not None:
        app.config.from_mapping(config)
    if not app.secret_key or not app.config["CORE_TOKEN"]:
        raise RuntimeError("Configurer CONCORDIA_UI_SECRET et CONCORDIA_BEARER_TOKEN.")
    ai_timeout = cast(object, app.config["AI_READ_TIMEOUT"])
    if not isinstance(ai_timeout, (int, float)) or not isfinite(ai_timeout) or ai_timeout <= 0:
        raise RuntimeError("CONCORDIA_UI_AI_TIMEOUT doit être un nombre positif et fini.")
    app.config["WTF_CSRF_METHODS"] = CSRF_METHODS
    app.config["WTF_CSRF_FIELD_NAME"] = "csrf"
    app.before_request(_require_supported_method)
    CSRFProtect(app)
    app.after_request(_set_headers)
    app.register_error_handler(APIError, _service_error)
    app.register_error_handler(CSRFError, _csrf_error)
    app.register_blueprint(runs.blueprint)
    app.register_blueprint(models.blueprint)
    return app
