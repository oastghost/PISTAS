from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# Codes match ApiErrorCode in the frontend (src/api/client.ts).
STATUS = {
    "INVALID_CREDENTIALS": 401,
    "SESSION_EXPIRED": 401,
    "FORBIDDEN": 403,
    "PASSWORD_CHANGE_REQUIRED": 403,
    "NOT_FOUND": 404,
    "INVALID_INPUT": 400,
    "CONFLICT": 409,
    "STAND_TOO_SMALL": 409,
    "STAND_UNAVAILABLE": 409,
    "READ_ONLY": 409,
    "UNAVAILABLE": 503,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details  # extra JSON fields, e.g. the alternatives of a refused request


async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=STATUS.get(exc.code, 400),
        content={"code": exc.code, "message": exc.message, **exc.details},
    )


async def database_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """The database (or the whole cluster) is not answering: refuse cleanly, write nothing."""
    return JSONResponse(
        status_code=503,
        content={"code": "UNAVAILABLE", "message": "Serviço temporariamente indisponível. Tente novamente."},
    )


async def read_only_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Only one database node is left and it has no quorum: reads work, writes are refused.
    409, not 503, so that the load balancers do not take the backend out or resend the write."""
    return JSONResponse(
        status_code=409,
        content={
            "code": "READ_ONLY",
            "message": "O sistema está em modo só de consulta (base de dados sem quórum). "
            "Não é possível gravar alterações agora. Tente novamente mais tarde.",
        },
    )


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400, content={"code": "INVALID_INPUT", "message": "Dados do pedido inválidos."}
    )
