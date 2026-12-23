"""The intake runner end to end: real runtime and database, scripted agent and user."""

import pytest
from eval_support import Playbook
from intake_support import (
    VPN_ARGUMENTS,
    intake_request,
    make_intake_runner,
    vpn_sample,
    with_gold,
)

from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.agent.llm.provider import Usage
from helpdesk_eval.common.simulator import Finish, Say
from helpdesk_eval.intake import runner as intake_runner
from helpdesk_eval.intake.results import read_intake_records
from helpdesk_eval.intake.runner import MAX_USER_TURNS, run_intake_batch

pytestmark = pytest.mark.db


def record_now(**overrides):
    return tool_call_reply(("record_intake", {**VPN_ARGUMENTS, **overrides}), id_prefix="ri")


def test_the_right_record_in_the_first_turn_passes_and_ends_the_conversation(
    settings, eval_template
) -> None:
    playbook = Playbook(
        agent=lambda: [record_now(), text_reply("Mình sẽ tạo phiếu cho bạn.")],
        # the opening is the sample's own; the line below must never be spoken because the
        # intake is already recorded
        user=[Say("không được nói câu này")],
    )

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(vpn_sample()))

    assert (record.status, record.detail) == ("passed", None)
    assert record.user_turns == 1
    assert record.predicted == {**record.gold}
    assert all(correct is True for correct in record.field_correct.values())


def test_the_record_carries_the_hash_of_the_dataset_it_came_from(settings, eval_template) -> None:
    playbook = Playbook(agent=lambda: [record_now(), text_reply("Đã ghi.")], user=[])

    record = make_intake_runner(settings, playbook, eval_template, dataset_sha256="ab" * 32).run(
        intake_request(vpn_sample())
    )

    assert record.dataset_sha256 == "ab" * 32


def test_a_clarifying_question_is_answered_before_the_record(settings, eval_template) -> None:
    playbook = Playbook(
        agent=lambda: [
            text_reply("Bạn gặp mã lỗi gì?"),
            record_now(),
            text_reply("Đã ghi nhận."),
        ],
        user=[Say("mã lỗi 809")],
    )

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(vpn_sample()))

    assert record.status == "passed"
    assert record.user_turns == 2
    assert [entry.speaker for entry in record.transcript] == ["user", "agent", "user", "agent"]


def test_a_wrong_field_fails_only_that_field(settings, eval_template) -> None:
    playbook = Playbook(
        agent=lambda: [record_now(urgency="low"), text_reply("Đã ghi nhận.")], user=[]
    )

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(vpn_sample()))

    assert record.status == "failed"
    assert [name for name, ok in record.field_correct.items() if ok is False] == ["urgency"]


def test_no_record_intake_call_is_wrong_in_every_field(settings, eval_template) -> None:
    playbook = Playbook(agent=lambda: [text_reply("Bạn cần gì?")], user=[Finish()])

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(vpn_sample()))

    assert record.status == "failed"
    assert record.predicted is None
    assert all(correct is False for correct in record.field_correct.values())


def test_the_user_stops_after_the_turn_limit(settings, eval_template) -> None:
    playbook = Playbook(
        agent=lambda: [text_reply("Rồi sao nữa?") for _ in range(5)],
        user=[Say(f"line {number}") for number in range(5)],
    )

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(vpn_sample()))

    assert record.user_turns == 3 == MAX_USER_TURNS
    assert record.status == "failed"


def test_the_first_valid_call_is_graded_and_a_rejected_call_is_skipped(
    settings, eval_template
) -> None:
    rejected = {"branch": "ticket", "service_code": "SV-12"}
    playbook = Playbook(
        agent=lambda: [
            tool_call_reply(("record_intake", rejected), id_prefix="bad"),
            tool_call_reply(
                ("record_intake", {**VPN_ARGUMENTS, "urgency": "low"}),
                ("record_intake", VPN_ARGUMENTS),
                id_prefix="two",
            ),
            text_reply("Đã ghi nhận."),
        ],
        user=[],
    )

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(vpn_sample()))

    assert record.predicted is not None
    assert record.predicted["urgency"] == "low"
    assert record.status == "failed"


def test_a_field_without_gold_is_not_graded_in_a_real_run(settings, eval_template) -> None:
    sample = with_gold(
        vpn_sample(),
        ticket_type="service_request",
        category="software",
        subcategory="install_request",
        impact=None,
        urgency=None,
        service="SV-06",
    )
    arguments = {
        "branch": "ticket",
        "ticket_type": "service_request",
        "service_code": "SV-06",
        "category": "software",
        "subcategory": "install_request",
    }
    playbook = Playbook(
        agent=lambda: [
            tool_call_reply(("record_intake", arguments), id_prefix="sr"),
            text_reply("Đã ghi nhận."),
        ],
        user=[],
    )

    record = make_intake_runner(settings, playbook, eval_template).run(intake_request(sample))

    assert (record.status, record.detail) == ("passed", None)
    assert record.field_correct["impact"] is None


def test_a_run_over_its_ceiling_is_not_graded_and_still_reports_cost_and_tokens(
    settings, eval_template
) -> None:
    costly = Playbook(
        agent=lambda: [text_reply("Còn gì nữa?", usage=Usage(completion_tokens=1000))],
        user=[Say("thêm")],
    )

    record = make_intake_runner(settings, costly, eval_template).run(
        intake_request(vpn_sample(), budget_usd=0.001)
    )

    assert record.status == "budget_exceeded"
    assert record.field_correct == {}
    assert record.agent_cost_usd > 0
    assert record.agent_completion_tokens == 1000


def test_a_batch_stops_starting_samples_once_the_ceiling_is_spent_and_writes_files(
    settings, eval_template, tmp_path
) -> None:
    costly = Playbook(
        agent=lambda: [
            tool_call_reply(
                ("record_intake", VPN_ARGUMENTS),
                id_prefix="ri",
                usage=Usage(completion_tokens=1000),
            ),
            text_reply("Đã ghi nhận."),
        ],
        user=[],
    )
    samples = [vpn_sample("IN-901"), vpn_sample("IN-903")]
    runner = make_intake_runner(settings, costly, eval_template)

    records = run_intake_batch(
        runner,
        samples,
        intake_request(samples[0]).config,
        harness_run_id="batch",
        base_seed=7,
        budget_usd=0.0005,
        results_dir=tmp_path,
    )

    assert [record.status for record in records] == ["budget_exceeded", "budget_exceeded"]
    assert records[0].agent_cost_usd > 0
    assert records[1].agent_cost_usd == 0
    assert [r.sample_id for r in read_intake_records(tmp_path / "batch")] == ["IN-901", "IN-903"]


@pytest.mark.parametrize("logged_in", [True, False])
def test_the_conversation_is_opened_for_the_employee_only_when_the_sample_is_logged_in(
    settings, eval_template, monkeypatch, logged_in
) -> None:
    opened: list[int | None] = []
    real = intake_runner.open_conversation

    def spy(rc, client, agent_config, authenticated_id):
        opened.append(authenticated_id)
        return real(rc, client, agent_config, authenticated_id)

    monkeypatch.setattr(intake_runner, "open_conversation", spy)
    sample = vpn_sample().model_copy(update={"logged_in": logged_in})
    playbook = Playbook(agent=lambda: [record_now(), text_reply("Đã ghi nhận.")], user=[])

    make_intake_runner(settings, playbook, eval_template).run(intake_request(sample))

    assert [identity is not None for identity in opened] == [logged_in]
