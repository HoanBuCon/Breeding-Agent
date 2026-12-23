"""The simulated phone page (demo mode only), opened with the token of one device."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from helpdesk.api.deps import Core
from helpdesk.api.schemas.phone import PhoneMessageOut, PhoneOut
from helpdesk.models.enums import DeviceMessageKind
from helpdesk.services.identity import phone

router = APIRouter(prefix="/phone", tags=["phone"])


@router.get("/{token}", operation_id="phone_read", response_model=PhoneOut)
def read_phone(token: str, core: Core, after_id: Annotated[int, Query(ge=0)] = 0):
    """Messages of the device that owns ``token``, oldest first; ``after_id`` skips the ones the
    page already shows. An unknown token and demo mode being off look the same: 404."""
    if not core.rc.settings.demo_mode:
        raise HTTPException(status_code=404, detail="not_found")
    with core.rc.session_factory() as session:
        view = phone.read_phone(session, token, after_id=after_id)
    if view is None:
        raise HTTPException(status_code=404, detail="not_found")
    return PhoneOut(
        owner_code=view.owner_code,
        owner_name=view.owner_name,
        messages=[
            PhoneMessageOut(
                id=m.id, kind=DeviceMessageKind(m.kind), body=m.body, created_at=m.created_at
            )
            for m in view.messages
        ],
    )
