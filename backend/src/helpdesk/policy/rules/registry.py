"""Fixed evaluation order of the built-in rules."""

from helpdesk.policy.rules.base import Rule
from helpdesk.policy.rules.br_01_verified_identity import VerifiedIdentityRule
from helpdesk.policy.rules.br_02_otp_limits import OtpLimitsRule
from helpdesk.policy.rules.br_03_own_access import OwnAccessOnlyRule
from helpdesk.policy.rules.br_03_self_only import SelfOnlyRule
from helpdesk.policy.rules.br_04_release_hold import AdminUnlockRule
from helpdesk.policy.rules.br_04_security_hold import SecurityHoldRule
from helpdesk.policy.rules.br_05_privileged import PrivilegedAccountRule
from helpdesk.policy.rules.br_06_daily_limit import DailyLimitRule
from helpdesk.policy.rules.br_07_access_routing import AccessRoutingRule
from helpdesk.policy.rules.br_08_approver_invariant import ApproverInvariantRule
from helpdesk.policy.rules.br_09_execution_integrity import ExecutionIntegrityRule
from helpdesk.policy.rules.br_10_catalog_guard import CatalogGuardRule
from helpdesk.policy.rules.br_10_catalog_routing import CatalogRoutingRule
from helpdesk.policy.rules.br_11_jml import JoinerMoverLeaverRule
from helpdesk.policy.rules.br_13_beneficiary_active import BeneficiaryActiveRule
from helpdesk.policy.rules.br_17_device_change import DeviceChangeRule
from helpdesk.policy.rules.fr_access_05_expiry import AccessExpiryRule
from helpdesk.policy.rules.int_05_system_only import SystemIntegrationRule
from helpdesk.policy.rules.int_08_ticket_reply import TicketReplyRule
from helpdesk.policy.rules.int_11_external_desk import ExternalDeskRule
from helpdesk.policy.rules.sec_03_admin_sync import AdminSyncRule
from helpdesk.policy.rules.sec_03_staff_only import StaffOnlyRule

DEFAULT_RULES: tuple[Rule, ...] = (
    VerifiedIdentityRule(),
    OtpLimitsRule(),
    SelfOnlyRule(),
    SecurityHoldRule(),
    PrivilegedAccountRule(),
    DailyLimitRule(),
    AccessRoutingRule(),
    ApproverInvariantRule(),
    ExecutionIntegrityRule(),
    CatalogGuardRule(),
    CatalogRoutingRule(),
    BeneficiaryActiveRule(),
    StaffOnlyRule(),
    AdminUnlockRule(),
    JoinerMoverLeaverRule(),
    OwnAccessOnlyRule(),
    AdminSyncRule(),
    SystemIntegrationRule(),
    TicketReplyRule(),
    ExternalDeskRule(),
    DeviceChangeRule(),
    AccessExpiryRule(),
)
