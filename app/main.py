import logging

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from app.data_loader import DataLoader
from app.registry import ToolRegistry
from app.schemas import ToolRequest
from app.utils import DataError, ForbiddenError, NeedsClarificationError, NotFoundError, ValidationDataError


app = FastAPI(title="Alcovia AI Assistant", version="0.2.0")
logger = logging.getLogger(__name__)
data_loader = DataLoader()
tool_registry = ToolRegistry(data_loader)


@app.exception_handler(DataError)
async def data_error_handler(_, exc: DataError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    if isinstance(exc, ForbiddenError):
        status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, NotFoundError):
        status_code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, (ValidationDataError, NeedsClarificationError)):
        status_code = status.HTTP_400_BAD_REQUEST
    return JSONResponse(
        status_code=status_code,
        content={"ok": False, "error": {"code": exc.code, "message": str(exc)}},
    )


@app.exception_handler(RequestValidationError)
async def request_validation_handler(_, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"ok": False, "error": {"code": "invalid_request", "message": "Invalid request"}},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(_, exc: Exception):
    logger.error(
        "Unhandled API exception",
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"ok": False, "error": {"code": "needs_clarification", "message": "The request could not be completed"}},
    )


@app.get("/health")
def health():
    return {"ok": True, "service": "alcovia-ai-assistant"}


@app.get("/tools")
def list_tools():
    return {"ok": True, "data": {"tools": tool_registry.names()}}


@app.post("/tools/{tool_name}")
def invoke_tool(tool_name: str, request: ToolRequest):
    return tool_registry.invoke(tool_name, request)


@app.post("/reset")
def reset_runtime_data():
    data_loader.reset()
    return {"ok": True, "data": {"reset": True}}
