"""Identity routes."""

from fastapi import APIRouter, Depends

from backend.api.dependencies import rate_limited_identity
from backend.identity import IdentityContext

router = APIRouter()


@router.get("/api/me")
async def get_current_identity(
    identity: IdentityContext = Depends(rate_limited_identity),
):
    return {
        "subject": identity.subject,
        "roles": sorted(identity.roles),
        "departments": sorted(identity.departments),
        "is_admin": identity.is_admin,
        "is_employee": identity.is_employee,
    }
