"""Jedinstven format gresaka.

Svaka greska se vraca kao JSON:

    {"error": {"code": "validation_error", "message": "...", "details": {"email": "..."}}}

`details` je opcioni. Moduli bacaju `ApiError` (ili neku od podklasa) umesto da sami prave odgovor.
"""
from __future__ import annotations

from typing import Any, Optional

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    status_code = 400
    code = "bad_request"
    message = "Zahtev nije ispravan."

    def __init__(self, message: Optional[str] = None, *, code: Optional[str] = None,
                 status_code: Optional[int] = None, details: Optional[Any] = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.details = details


class ValidationError(ApiError):
    status_code = 422
    code = "validation_error"
    message = "Uneti podaci nisu ispravni."


class UnauthorizedError(ApiError):
    status_code = 401
    code = "unauthorized"
    message = "Morate biti prijavljeni."


class ForbiddenError(ApiError):
    status_code = 403
    code = "forbidden"
    message = "Nemate dozvolu za ovu akciju."


class NotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    message = "Trazeni resurs ne postoji."


class ConflictError(ApiError):
    status_code = 409
    code = "conflict"
    message = "Zahtev je u konfliktu sa postojecim podacima."


_HTTP_MESSAGES = {
    400: "Zahtev nije ispravan.",
    404: "Trazeni resurs ne postoji.",
    405: "Metoda nije dozvoljena za ovu adresu.",
    413: "Poslati podaci su preveliki.",
    415: "Tip sadrzaja nije podrzan.",
}


def error_response(status_code: int, code: str, message: str, details: Optional[Any] = None):
    body = {"code": code, "message": message}
    if details is not None:
        body["details"] = details
    return jsonify({"error": body}), status_code


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(err: ApiError):
        return error_response(err.status_code, err.code, err.message, err.details)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        # 404, 405, 413 itd. iz Flask-a/Werkzeug-a, u istom formatu.
        if err.code is not None and err.code < 400:
            return err  # redirekcije (npr. dodavanje zavrsne kose crte) nisu greske
        code = (err.name or "error").lower().replace(" ", "_")
        message = _HTTP_MESSAGES.get(err.code, err.description or err.name)
        return error_response(err.code or 500, code, message)

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        # Stvarni uzrok ide u log, klijent ne dobija interne detalje.
        app.logger.exception("Neobradjena greska: %s", err)
        return error_response(500, "internal_error", "Doslo je do neocekivane greske. Pokusajte ponovo kasnije.")
