"""The one shape every HTTP error has (README: Errors)."""

from starlette.responses import JSONResponse


def error(status: int, code: str, message: str, kind: str = "invalid_request_error", **headers: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": kind, "code": code}}, status, headers=headers or None)
