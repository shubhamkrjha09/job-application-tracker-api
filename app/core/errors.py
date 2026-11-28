"""One error shape for every error the API returns:

    {"error": {"code": "not_found", "message": "Application not found", "request_id": "..."}}

422 responses also carry "details" (which field failed and why).
"""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import request_id_var


def _code_for(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase.lower().replace(" ", "_")
    except ValueError:
        return "error"


def error_response(status_code: int, message: str, details=None, headers=None) -> JSONResponse:
    body = {"code": _code_for(status_code), "message": message, "request_id": request_id_var.get()}
    if details is not None:
        body["details"] = details
    return JSONResponse(status_code=status_code, content={"error": body}, headers=headers)


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    # Keeps headers such as WWW-Authenticate on 401.
    return error_response(exc.status_code, str(exc.detail), headers=getattr(exc, "headers", None))


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"field": ".".join(str(p) for p in err["loc"] if p != "body"), "message": err["msg"]}
        for err in jsonable_encoder(exc.errors())
    ]
    return error_response(422, "Request validation failed", details=details)


async def pool_timeout_handler(request: Request, exc: PoolTimeoutError) -> JSONResponse:
    # Every database connection is busy: we're overloaded, not broken. Tell the client to retry.
    return error_response(503, "Service is busy, please retry shortly", headers={"Retry-After": "2"})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(PoolTimeoutError, pool_timeout_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
