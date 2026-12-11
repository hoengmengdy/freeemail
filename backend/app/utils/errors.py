"""Consistent JSON error responses."""
from flask import jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "bad_request", details=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.details = details


def error_response(message: str, status: int, code: str, details=None):
    payload = {"error": {"code": code, "message": message}}
    if details:
        payload["error"]["details"] = details
    return jsonify(payload), status


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def _api_error(err: APIError):
        return error_response(err.message, err.status, err.code, err.details)

    @app.errorhandler(ValidationError)
    def _validation_error(err: ValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in err.errors()
        ]
        return error_response("Invalid request data.", 422, "validation_error", details)

    @app.errorhandler(HTTPException)
    def _http_error(err: HTTPException):
        code = (err.name or "error").lower().replace(" ", "_")
        return error_response(err.description or err.name, err.code or 500, code)

    @app.errorhandler(Exception)
    def _unhandled(err: Exception):
        app.logger.exception("Unhandled error: %s", err)
        return error_response("Internal server error.", 500, "internal_error")
