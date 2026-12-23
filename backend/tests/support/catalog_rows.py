"""The access world plus a small catalogue, for the catalogue tests.

Alice (KT, manager and department head Bob) asks; Carol (head of IT) is the specialist approver
of the devices; Dana is the director.
"""

from dataclasses import dataclass
from typing import Any

from access_rows import AccessWorld, build_access_world
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.catalog import CatalogItem, CatalogRequest
from helpdesk.models.enums import CatalogRequestStatus
from helpdesk.models.itsm import Ticket
from helpdesk.services.requests import catalog_state


@dataclass
class CatalogWorld:
    access: AccessWorld
    items: dict[str, CatalogItem]

    @property
    def alice(self):
        return self.access.alice

    @property
    def bob(self):
        return self.access.bob

    @property
    def carol(self):
        return self.access.world.carol


def add_item(session: Session, code: str, **kw: Any) -> CatalogItem:
    values: dict[str, Any] = {
        "code": code,
        "kind": "software",
        "name": f"Món {code}",
        "vendor": "Nhà cung cấp",
        "aliases": "",
        "policy": "allowed",
        "policy_note": f"Ghi chú của {code}.",
        "subcategory": "install_request",
        **kw,
    }
    row = CatalogItem(**values)
    session.add(row)
    session.flush()
    return row


def build_catalog_world(session: Session) -> CatalogWorld:
    access = build_access_world(session)
    carol = access.world.carol
    items = {
        "SW-FREE": add_item(session, "SW-FREE", name="Trình nén 7-Zip", aliases="7zip, giải nén"),
        "SW-PAID": add_item(
            session,
            "SW-PAID",
            name="Adobe Photoshop",
            aliases="photoshop, chỉnh sửa ảnh",
            policy="approval_required",
            subcategory="license",
        ),
        "SW-PAID-2": add_item(
            session, "SW-PAID-2", policy="approval_required", subcategory="license"
        ),
        "SW-BANNED": add_item(
            session, "SW-BANNED", name="Ứng dụng torrent", policy="banned", aliases="torrent"
        ),
        "HW-MON-24": add_item(
            session,
            "HW-MON-24",
            kind="hardware",
            name="Màn hình 24 inch",
            aliases="màn hình, monitor",
            policy="approval_required",
            subcategory="monitor",
            limit_group="monitor",
            owner_employee_id=carol.id,
        ),
        "HW-MON-27": add_item(
            session,
            "HW-MON-27",
            kind="hardware",
            name="Màn hình 27 inch",
            policy="approval_required",
            subcategory="monitor",
            limit_group="monitor",
            owner_employee_id=carol.id,
        ),
        "HW-HEADSET": add_item(
            session,
            "HW-HEADSET",
            kind="hardware",
            name="Tai nghe có micro",
            aliases="tai nghe, headset",
            subcategory="peripheral",
            limit_group="headset",
        ),
        "HW-HEADSET-2": add_item(
            session,
            "HW-HEADSET-2",
            kind="hardware",
            name="Tai nghe chụp tai",
            subcategory="peripheral",
            limit_group="headset",
        ),
    }
    session.commit()
    return CatalogWorld(access, items)


def catalog_requests_of(session: Session) -> list[CatalogRequest]:
    session.expire_all()
    return list(session.scalars(select(CatalogRequest).order_by(CatalogRequest.id)))


def ticket_of(session: Session, request: CatalogRequest) -> Ticket:
    return session.get_one(Ticket, request.ticket_id)


def assert_requests_in_sync(session: Session) -> None:
    """ERD invariant 14 for every catalogue request, and no ticket shared by two of them."""
    session.expire_all()
    requests = catalog_requests_of(session)
    assert len({request.ticket_id for request in requests}) == len(requests)
    for request in requests:
        allowed = catalog_state.CONSISTENT_TICKET_STATUSES[CatalogRequestStatus(request.status)]
        assert ticket_of(session, request).status in {s.value for s in allowed}, (
            request.status,
            ticket_of(session, request).status,
        )
