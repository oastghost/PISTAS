import pymysql
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .admin import router as admin_router
from .config import get_settings
from .db import ReadOnlyError, request_state, transaction
from .errors import (
    ApiError,
    api_error_handler,
    database_error_handler,
    read_only_error_handler,
    validation_error_handler,
)
from .routes import router
from .system import router as system_router


def create_app() -> FastAPI:
    app = FastAPI(title="A PISTAS", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(pymysql.MySQLError, database_error_handler)
    app.add_exception_handler(ReadOnlyError, read_only_error_handler)

    @app.middleware("http")
    async def mark_read_only(request: Request, call_next):
        """Tells the browser when the answer came from a database node without quorum."""
        state: dict = {"read_only": False}
        token = request_state.set(state)
        try:
            response = await call_next(request)
        finally:
            request_state.reset(token)
        if state["read_only"]:
            response.headers["X-Read-Only"] = "1"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(router)
    app.include_router(admin_router)
    app.include_router(system_router)

    @app.get("/health")
    def health() -> JSONResponse:
        """No authentication, for the load balancer. Healthy if the database answers, even if only
        for reads (a lone Galera node without quorum): this backend can still serve the plan."""
        try:
            with transaction() as cur:
                cur.execute("SELECT 1")
                read_only = cur.connection.read_only
        except Exception:
            return JSONResponse(status_code=503, content={"status": "unavailable"})
        return JSONResponse(content={"status": "read_only" if read_only else "ok"})

    return app


app = create_app()
