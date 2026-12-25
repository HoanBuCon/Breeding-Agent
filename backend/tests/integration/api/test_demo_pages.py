"""The demo pages: who may do what, and where they exist at all."""

import pytest
from api_support import build_harness

from helpdesk.sample_data import read_documents
from helpdesk.seed.demo import demo_scenarios
from helpdesk.seed.spec import load_fixtures

PAGES = ("/demo/company", "/demo/documents")


@pytest.mark.parametrize("path", PAGES)
def test_the_pages_do_not_exist_outside_demo_mode(rc, world, path):
    assert build_harness(rc, demo_mode=False).browser().get(path).status_code == 404
    assert build_harness(rc).browser().get(path).status_code == 200


def test_every_scenario_belongs_to_a_persona():
    assert demo_scenarios().keys() <= {p.code for p in load_fixtures().personas}


def test_sections_are_numbered_as_the_assistant_cites_them(settings):
    documents = {d.code: d for d in read_documents(settings)}

    assert len(documents) >= 42
    assert [s.number for s in documents["KB-001"].sections][:2] == [1, 2]
    assert [(a.type, a.value) for a in documents["CS-011"].audience] == [
        ("department", "KT"),
        ("role", "executive"),
    ]
