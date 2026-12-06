"""Structured application exceptions and handlers."""

from fastapi import HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class SentinelError(Exception):
    """Base domain error for Sentinel."""

    def __init__(
        self,
        message: str,
        code: str = "sentinel_error",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class ConflictError(SentinelError):
    """Raised on idempotency key payload mismatch or state conflict."""

    def __init__(self, message: str, details: dict | None = None) -> None:
        super().__init__(
            message=message,
            code="idempotency_conflict",
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class NotFoundError(SentinelError):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} '{identifier}' was not found.",
            code="not_found",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"resource": resource, "id": identifier},
        )


async def sentinel_error_handler(_: Request, exc: SentinelError) -> JSONResponse:
    """Render domain errors as structured JSON."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
    )


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Render Pydantic validation errors cleanly."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request payload validation failed.",
                "details": {"errors": jsonable_encoder(exc.errors(), custom_encoder={Exception: str})},
            }
        },
    )


async def http_error_handler(_: Request, exc: HTTPException) -> JSONResponse:
    """Normalize HTTPException into the standard error envelope."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "http_error",
                "message": str(exc.detail),
                "details": {},
            }
        },
    )
