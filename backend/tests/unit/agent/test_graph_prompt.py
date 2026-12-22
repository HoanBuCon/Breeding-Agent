import re

import pytest

from helpdesk.agent.prompts import load_system_prompt
from helpdesk.agent.spotlight import DATA_CLOSE, DATA_OPEN, EVENT_OPEN
from helpdesk.agent.tools.intake import RECORD_INTAKE


def test_the_prompt_loads_with_its_version() -> None:
    prompt = load_system_prompt()

    assert prompt.version == "v4"
    assert prompt.text.startswith("Bạn là trợ lý IT helpdesk")


def test_the_prompt_names_the_markers_the_graph_really_uses() -> None:
    text = load_system_prompt().text

    assert DATA_OPEN in text
    assert DATA_CLOSE in text
    assert EVENT_OPEN in text


def test_the_previous_version_stays_loadable_for_comparison() -> None:
    assert load_system_prompt("v1").text != load_system_prompt("v2").text


def test_v4_changes_only_how_a_confirmed_fix_is_handled() -> None:
    old = load_system_prompt("v3").text.splitlines()
    new = load_system_prompt("v4").text.splitlines()

    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    ((before, after),) = changed
    head, tail = before.split("Chưa xong thì")
    assert after.startswith(head)
    assert after.endswith("Chưa xong thì" + tail)
    assert "`record_self_resolved_incident`" in after[len(head) :]


def test_the_prompt_tells_the_agent_to_record_its_intake_decision() -> None:
    assert f"`{RECORD_INTAKE.name}`" in load_system_prompt().text


def test_the_prompt_is_static_so_the_provider_cache_keeps_hitting() -> None:
    text = load_system_prompt().text

    assert not re.search(r"\d{4}-\d{2}-\d{2}|\{\{|\{[a-z_]+\}", text)
    assert load_system_prompt().text == text


@pytest.mark.parametrize("version", ["", "v", "../x", "v1/../v1", "1"])
def test_a_bad_version_is_refused(version: str) -> None:
    with pytest.raises(ValueError):
        load_system_prompt(version)
