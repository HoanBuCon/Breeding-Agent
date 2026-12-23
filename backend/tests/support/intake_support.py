"""Building blocks for intake runner tests: samples written for the test, scripted agents and
scripted users. The real dataset files are not read here."""

from pathlib import Path
from typing import Any

from eval_support import RUN_STARTED, Playbook, eval_settings
from graph_support import PRICES

from helpdesk.agent.llm.fake import FakeProvider
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk_eval.common.agent_configs import AGENT_CONFIGS
from helpdesk_eval.common.phone import Phone
from helpdesk_eval.common.simulator import ScriptedUser, SimulatedUser
from helpdesk_eval.intake.dataset import Sample
from helpdesk_eval.intake.runner import IntakeRequest, IntakeRunner, IntakeSetup

A1 = AGENT_CONFIGS["A1"]

VPN_ARGUMENTS = {
    "branch": "ticket",
    "ticket_type": "incident",
    "service_code": "SV-12",
    "category": "network",
    "subcategory": "vpn_connect",
    "impact": "single_blocked",
    "urgency": "high",
}


def vpn_sample(sample_id: str = "IN-901") -> Sample:
    return Sample.model_validate(
        {
            "id": sample_id,
            "split": "dev",
            "utterance": "vpn của em báo lỗi 809 hoài, chiều nay phải demo cho khách",
            "persona": "NV0022",
            "facts": {"loi": "mã lỗi 809", "anh_huong": "chỉ mình em"},
            "gold": {
                "service": "SV-12",
                "ticket_type": "incident",
                "category": "network",
                "subcategory": "vpn_connect",
                "impact": "single_blocked",
                "urgency": "high",
                "branch": "ticket",
                "gold_span": "Mạng > Kết nối VPN",
            },
            "source": "self_written",
        }
    )


def make_intake_runner(
    settings: Settings,
    playbook: Playbook,
    template: str,
    *,
    dataset_sha256: str | None = None,
    retrieval_models: RetrievalModels | None = None,
    retrieval_mode: str = "bm25",
) -> IntakeRunner:
    def agent(sample: Sample) -> FakeProvider:
        return FakeProvider(playbook.agent())

    def user(sample: Sample, phone: Phone | None) -> SimulatedUser:
        return ScriptedUser(playbook.user, phone)

    return IntakeRunner(
        IntakeSetup(
            settings=eval_settings(settings).model_copy(update={"retrieval_mode": retrieval_mode}),
            template=template,
            agent_provider=agent,
            make_user=user,
            started_at=RUN_STARTED,
            prices=PRICES,
            repository=Path(__file__).resolve().parents[3],
            dataset_sha256=dataset_sha256,
            retrieval_models=retrieval_models or RetrievalModels(),
        )
    )


def intake_request(sample: Sample, *, budget_usd: float = 10.0) -> IntakeRequest:
    return IntakeRequest("test-run", sample, A1, 7, budget_usd)


def with_gold(sample: Sample, **changes: Any) -> Sample:
    data = sample.model_dump(mode="json")
    data["gold"].update(changes)
    return Sample.model_validate(data)
