import logging
import re
import time
import uuid

from fastapi import FastAPI, Request

from app.core.errors import error_response
from app.core.request_context import request_id_var

logger = logging.getLogger("app.access")

# Accept a caller's id (e.g. from a load balancer) only if it looks safe to put in logs.
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_and_access_log(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception:
                # Never leak a stack trace to the client; log it with the request id instead.
                logger.exception("unhandled error")
                response = error_response(500, "Internal server error")
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_var.reset(token)
