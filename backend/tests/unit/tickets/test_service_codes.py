from typing import get_args

from helpdesk.agent.tools import ticket_arguments
from helpdesk.models.enums import AssignedGroup, TicketCategory
from helpdesk.services import ticket_taxonomy as taxonomy


def test_the_tools_use_the_one_declaration_of_service_codes():
    assert get_args(ticket_arguments.ServiceField)[0] is taxonomy.ServiceCode
    assert not hasattr(taxonomy, "SERVICE_CODES")
    assert get_args(taxonomy.ServiceCode) == tuple(f"SV-{n:02d}" for n in range(1, 14))


def test_items_missing_from_the_catalog_go_to_the_it_admin_queue():
    group = taxonomy.default_group(TicketCategory.SOFTWARE, "install_request", "SV-08")
    assert group is AssignedGroup.IT_ADMIN


def test_other_services_keep_the_queue_of_their_category():
    group = taxonomy.default_group(TicketCategory.SOFTWARE, "install_request", "SV-06")
    assert group is AssignedGroup.L1
