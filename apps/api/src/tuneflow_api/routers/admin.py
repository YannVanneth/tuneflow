"""Admin tools: backup key download and the current public address."""

from fastapi import APIRouter, Request, Response

from tuneflow_api import connection_tests
from tuneflow_api.auth import AdminUser, Settings
from tuneflow_api.core.brand import PRODUCT_NAME
from tuneflow_api.core.instance_key import KEY_FILENAME

router = APIRouter(prefix="/api", tags=["admin"])


@router.get("/admin/backup-key")
def backup_key(_: AdminUser, request: Request):
    data = (request.app.state.data_dir / KEY_FILENAME).read_bytes()
    filename = f"{PRODUCT_NAME.lower()}-{KEY_FILENAME}"
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/public-url")
def public_url(_: AdminUser, settings: Settings):
    values = settings.get_group("public_url")
    return {"url": connection_tests.resolve_public_url(values)}
