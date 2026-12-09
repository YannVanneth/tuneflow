"""Turn request validation errors into one plain-language sentence (never echo the input)."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

GENERIC = "Some of the values aren't valid. Please check the form and try again."

FIELD_MESSAGES = {
    "password": "Use a password with at least 8 characters.",
    "email": "Enter a valid email address, for example name@example.com.",
    "monthly_budget_usd": "The monthly budget must be a number of dollars, 0 or more.",
}


def friendly_validation_message(exc: RequestValidationError) -> tuple[str, list[str]]:
    fields: list[str] = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if p != "body"]
        if loc and loc[-1] not in fields:
            fields.append(loc[-1])
    for name in fields:
        if name in FIELD_MESSAGES:
            return FIELD_MESSAGES[name], fields
    return GENERIC, fields


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        message, fields = friendly_validation_message(exc)
        return JSONResponse(status_code=422, content={"detail": message, "fields": fields})
