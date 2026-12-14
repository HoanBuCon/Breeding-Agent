import pytest

from helpdesk.agent.nodes.citations import (
    cited_refs,
    invalid_refs,
    retrieved_refs,
    strip_refs,
)


def test_refs_are_found_once_in_order() -> None:
    text = "Quy định A [IT-POL-01#2], xem thêm [IT-POL-01#2] và [HR-KB-7#10; IT-POL-01#3]."

    assert cited_refs(text) == ["IT-POL-01#2", "HR-KB-7#10", "IT-POL-01#3"]


@pytest.mark.parametrize("text", ["[#1]", "[ghi chú]", "[IT-POL#x]", "[1]", "mảng a[0]"])
def test_brackets_that_are_not_citations_are_ignored(text: str) -> None:
    assert cited_refs(text) == []


def test_only_refs_outside_the_allowed_set_are_invalid() -> None:
    text = "Có [A-1#1] và bịa [B-2#9]."

    assert invalid_refs(text, {"A-1#1"}) == ["B-2#9"]
    assert invalid_refs(text, {"A-1#1", "B-2#9"}) == []


def test_stripping_removes_invalid_refs_and_keeps_valid_ones() -> None:
    text = "Một [A-1#1] hai [B-2#9] ba [A-1#1, B-2#9]."

    stripped = strip_refs(text, {"B-2#9"})

    assert stripped == "Một [A-1#1] hai ba [A-1#1]."


def test_the_codes_of_a_lookup_result_are_collected() -> None:
    content = {
        "status": "ok",
        "data": {
            "retrieved": [{"ref": "A-1#1", "score": 1.0}, {"ref": "B-2#4", "score": 0.5}],
            "citations": [{"ref": "A-1#1"}, {"ref": "not a ref"}, "B-2#4"],
        },
    }

    assert retrieved_refs("consult_documents", content) == ["A-1#1", "B-2#4"]
    assert retrieved_refs("create_ticket", content) == []
    assert retrieved_refs("consult_documents", {"status": "error", "data": {}}) == []
