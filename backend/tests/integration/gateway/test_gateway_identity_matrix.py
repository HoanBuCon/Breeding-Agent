"""required_identity x identity level x access x mode (module doc of gateway/gateway.py)."""

from batch_support import run_batch
from company_rows import add_conversation, add_message, build_world, run_context
from gw_dummies import Runs, dummy

from helpdesk.contract.tools import ToolCall
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.policy.engine import PolicyEngine

ACCESS = ("read", "write", "meta")
IDENTITIES = ("anon", "otp", "login")
LEVELS = ("anonymous", "verified", "authenticated")


def expected(identity: str, level: str, access: str) -> str:
    if identity == "anon":
        return "ran"
    if identity == "login":
        return "ran" if level == "authenticated" else "needs_login"
    if level != "anonymous":
        return "ran"
    # The unverified write is answered by the service's policy (BR-01), not the gateway.
    return "ran" if access == "write" else "needs_verification"


def test_identity_gate_matrix(owner_session, app_engine, settings, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    outcomes: dict[tuple[str, str, str, str], str] = {}
    for mode in ("enforce", "shadow"):
        rc = run_context(settings, app_engine, frozen_clock, seeded_rng, mode)
        runs = Runs()
        specs = [
            dummy(f"{identity}_{access}", runs, access=access, identity=identity)  # type: ignore[arg-type]
            for identity in IDENTITIES
            for access in ACCESS
        ]
        gateway = ToolGateway(rc, ToolRegistry(specs), PolicyEngine(rc.clock))
        for level in LEVELS:
            conv = add_conversation(
                owner_session,
                f"{mode}-{level}",
                verified=world.alice if level == "verified" else None,
                authenticated=world.alice if level == "authenticated" else None,
            )
            msg = add_message(owner_session, conv.id)
            for identity in IDENTITIES:
                for access in ACCESS:
                    before = runs.calls
                    result = run_batch(
                        gateway,
                        conv.id,
                        msg.id,
                        [ToolCall(f"c_{identity}_{access}", f"{identity}_{access}", "{}")],
                        writes_left=3,
                        request_id="r",
                    ).results[0]
                    ran = runs.calls > before
                    outcomes[(mode, level, identity, access)] = "ran" if ran else result.status

    wrong = {
        key: (got, expected(key[2], key[1], key[3]))
        for key, got in outcomes.items()
        if got != expected(key[2], key[1], key[3])
    }
    assert wrong == {}
    assert len(outcomes) == 2 * 3 * 3 * 3
