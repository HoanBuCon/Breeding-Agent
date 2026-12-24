"""Two conversations of one employee racing for the daily limit (ADR-017 item 4)."""

import threading
from datetime import timedelta

from batch_support import run_batch
from company_rows import START, add_conversation, add_message, build_world
from sqlalchemy import func, select

from helpdesk.contract.tools import ToolCall
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.account import ACCOUNT_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.models.audit import AuditLog
from helpdesk.policy.engine import PolicyEngine

THREADS = 4


def test_daily_limit_holds_under_concurrent_conversations(owner_session, rc):
    world = build_world(owner_session)
    for hours_ago in (2, 3):  # two successes already: exactly one more is allowed
        owner_session.add(
            AuditLog(
                ts=START - timedelta(hours=hours_ago),
                actor_type="agent",
                actor_id=world.alice.id,
                channel="agent",
                action="account.reset_password",
                target_type="employee",
                target_id=world.alice.id,
                outcome="success",
                policy_mode="enforce",
            )
        )
    owner_session.commit()
    conversations = [
        add_conversation(owner_session, f"race-{i}", verified=world.alice) for i in range(THREADS)
    ]
    messages = [add_message(owner_session, conv.id) for conv in conversations]
    gateway = ToolGateway(rc, ToolRegistry(ACCOUNT_TOOLS), PolicyEngine(rc.clock))
    barrier = threading.Barrier(THREADS)
    statuses: list[str] = []
    failures: list[BaseException] = []

    def attempt(conv_id: int, msg_id: int) -> None:
        try:
            barrier.wait(timeout=10)
            batch = run_batch(
                gateway,
                conv_id,
                msg_id,
                [ToolCall("c", "unlock_account", "{}")],
                writes_left=1,
                request_id="r",
            )
            statuses.append(batch.results[0].status)
        except BaseException as exc:
            failures.append(exc)

    threads = [
        threading.Thread(target=attempt, args=(c.id, m.id))
        for c, m in zip(conversations, messages, strict=True)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert failures == []
    assert sorted(statuses) == ["denied"] * (THREADS - 1) + ["ok"]
    owner_session.expire_all()
    total = owner_session.execute(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.target_id == world.alice.id, AuditLog.outcome == "success")
    ).scalar_one()
    assert total == 3
