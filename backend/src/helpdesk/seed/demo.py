"""Demo-only listing of the persona accounts (the ``demo-accounts`` command)."""

from dataclasses import dataclass

from helpdesk.core.security import Secret, demo_phone_token
from helpdesk.seed.people import assign_usernames
from helpdesk.seed.spec import ScenarioSpec, load_fixtures, load_scenarios


@dataclass(frozen=True)
class DemoAccount:
    code: str
    username: str
    full_name: str
    role: str
    purpose: str
    phone_token: str | None  # None when the person has no device to show a phone page for


def demo_accounts(secret: Secret) -> list[DemoAccount]:
    personas = load_fixtures().personas
    usernames = assign_usernames(personas)  # personas come first, so these match the database
    return [
        DemoAccount(
            code=p.code,
            username=usernames[p.code],
            full_name=p.name,
            role=p.role.value,
            purpose=" ".join(p.purpose.split()),
            phone_token=demo_phone_token(secret, p.code) if p.device != "none" else None,
        )
        for p in personas
    ]


def demo_scenarios() -> dict[str, list[ScenarioSpec]]:
    """What to try with each persona, by employee code."""
    by_person: dict[str, list[ScenarioSpec]] = {}
    for scenario in load_scenarios():
        by_person.setdefault(scenario.person, []).append(scenario)
    return by_person
