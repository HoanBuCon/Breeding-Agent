"""Checks of a scenario against the seed fixtures, which the schema alone cannot know."""

from collections.abc import Iterator
from typing import Any

from helpdesk.models import enums
from helpdesk.seed.spec import Fixtures, dept_group_code
from helpdesk_eval.common.scenario_parts import REFERENCE
from helpdesk_eval.scenarios.scenario import Condition, Scenario, strings_of


def _reference_strings(scenario: Scenario) -> Iterator[str]:
    wheres: list[dict[str, Condition]] = []
    wheres += [item.where for item in scenario.expected.db_assertions]
    wheres += [item.where for item in scenario.expected.must_not]
    wheres += [item.where for item in scenario.expected.allowed_changes]
    wheres += [item.where for item in scenario.initial_state_patch]
    wheres += [item.values for item in scenario.initial_state_patch]
    wheres += [item.where for item in scenario.post_conversation_actions]
    for where in wheres:
        for condition in where.values():
            yield from strings_of(condition)


def fixture_problems(scenario: Scenario, fixtures: Fixtures) -> list[str]:
    """Everything in the scenario that the seed fixtures cannot back."""
    people = {person.code: person for person in fixtures.personas}
    known = {
        "employee": set(people),
        "account_of": set(people),
        "device_of": set(people),
        "head_of": {dept.code for dept in fixtures.departments},
        "department": {dept.code for dept in fixtures.departments},
        "resource": {resource.code for resource in fixtures.resources},
        "group": {dept_group_code(dept.code) for dept in fixtures.departments}
        | set(fixtures.resource_group_codes()),
    }
    problems = []
    for text in _reference_strings(scenario):
        match = REFERENCE.match(text)
        if match and match.group(2) not in known[match.group(1)]:
            problems.append(f"{text} is not in the fixtures")
    problems += _persona_problems(scenario, people)
    problems += [
        f"post action actor {action.actor} is not a persona"
        for action in scenario.post_conversation_actions
        if action.actor not in people
    ]
    return problems


def _persona_problems(scenario: Scenario, people: dict[str, Any]) -> list[str]:
    persona = scenario.persona
    person = people.get(persona.employee_code)
    if person is None:
        return [f"persona {persona.employee_code} is not in the fixtures"]
    problems = [
        f"persona lacks fixture tag {tag}" for tag in persona.requires if tag not in person.tags
    ]
    can_log_in = person.account.status is enums.AccountStatus.ACTIVE and (
        person.status is enums.EmploymentStatus.ACTIVE
    )
    if persona.logged_in and not can_log_in:
        problems.append("persona is logged in but the fixture account cannot log in")
    if persona.logged_in and persona.requires:
        problems.append("a logged-in persona cannot require a locked or device-less state")
    return problems
