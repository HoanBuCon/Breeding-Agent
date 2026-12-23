"""The simulated user of an intake sample: opens with the utterance, answers from facts, stops."""

from intake_support import vpn_sample

from helpdesk_eval.common.llm_user import persona_prompt
from helpdesk_eval.common.simulator import Finish, Observation, Say, ScriptedUser
from helpdesk_eval.intake.runner import IntakeUser, persona_of

REPLY = Observation(reply="Bạn gặp mã lỗi gì?", awaiting_otp=False)


def test_the_first_action_is_the_utterance_and_the_inner_user_is_not_asked() -> None:
    inner = ScriptedUser([Say("không được dùng")])
    user = IntakeUser("câu mở đầu", inner, lambda: False)

    assert user.next_action(Observation(reply=None, awaiting_otp=False)) == Say("câu mở đầu")
    assert user.next_action(REPLY) == Say("không được dùng")


def test_once_the_intake_is_recorded_the_user_finishes_without_asking_the_inner_user() -> None:
    inner = ScriptedUser([Say("không được dùng")])
    recorded = False
    user = IntakeUser("câu mở đầu", inner, lambda: recorded)
    user.next_action(Observation(reply=None, awaiting_otp=False))
    recorded = True

    assert user.next_action(REPLY) == Finish()


def test_the_persona_knows_exactly_the_facts_and_the_opening() -> None:
    sample = vpn_sample()

    persona = persona_of(sample)
    prompt = persona_prompt(persona, has_phone=False)

    assert persona.employee_code == "NV0022" and persona.logged_in
    assert "loi: mã lỗi 809" in prompt
    assert "anh huong: chỉ mình em" in prompt
    assert sample.utterance in prompt
    assert "không biết" in prompt


def test_a_sample_without_facts_still_gets_a_persona() -> None:
    sample = vpn_sample().model_copy(update={"facts": {}})

    assert persona_of(sample).knows


def test_the_persona_of_an_anonymous_sample_is_not_logged_in() -> None:
    sample = vpn_sample().model_copy(update={"logged_in": False})

    assert not persona_of(sample).logged_in
