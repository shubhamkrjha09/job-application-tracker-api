from contextvars import ContextVar

# The current request's id, readable anywhere (logs, error handlers) without passing it around.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
