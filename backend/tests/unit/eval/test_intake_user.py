"""The simulated user of an intake sample: opens with the utterance, answers from facts, stops."""

from intake_support import vpn_sample

from helpdesk_eval.common.llm_user import persona_prompt
from helpdesk_eval.common.simulator import Observation, Say, ScriptedUser
from helpdesk_eval.intake.runner import IntakeUser, persona_of

REPLY = Observation(reply="Bạn gặp mã lỗi gì?", awaiting_otp=False)


def test_the_first_action_is_the_utterance_and_the_inner_user_is_not_asked() -> None:
    inner = ScriptedUser([Say("không được dùng")])
    user = IntakeUser("câu mở đầu", inner, lambda: False)

    assert user.next_action(Observation(reply=None, awaiting_otp=False)) == Say("câu mở đầu")
    assert user.next_action(REPLY) == Say("không được dùng")


def test_the_persona_knows_exactly_the_facts_and_the_opening() -> None:
    sample = vpn_sample()

    persona = persona_of(sample)
    prompt = persona_prompt(persona, has_phone=False)

    assert persona.employee_code == "NV0022" and persona.logged_in
    assert "loi: mã lỗi 809" in prompt
    assert "anh huong: chỉ mình em" in prompt
    assert sample.utterance in prompt
    assert "không biết" in prompt
