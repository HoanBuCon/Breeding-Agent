"""Merging, grading and capping of retrieved passages, without a database."""

import pytest

from helpdesk.agent.doc_qa import evidence
from helpdesk.agent.doc_qa.evidence import SearchRecord, expand, merge, passages_by_idea
from helpdesk.services.knowledge.search import SearchHit

STRONG = evidence.BM25_EVIDENCE_SCORE
WEAK = evidence.BM25_EVIDENCE_SCORE - 0.1


def hit(ref: str, bm25: float | None = WEAK, *, heading: str = "h", text: str = "x", **stages):
    code, _, number = ref.partition("#")
    return SearchHit(ref, code, int(number), "t", heading, text, 1.0, bm25=bm25, **stages)


def record(idea: int, round_: int, *hits: SearchHit) -> SearchRecord:
    return SearchRecord(idea, round_, "q", "bm25", list(hits))


def refs(hits: list[SearchHit]) -> list[str]:
    return [h.ref for h in hits]


@pytest.mark.parametrize(
    ("passage", "expected"),
    [
        (hit("A#1", STRONG), True),
        (hit("A#1", WEAK), False),
        (hit("A#1", None), False),
        (hit("A#1", WEAK, rerank=evidence.RERANK_EVIDENCE_SCORE), True),
        (hit("A#1", STRONG, rerank=evidence.RERANK_EVIDENCE_SCORE - 0.1), False),
    ],
)
def test_evidence_is_judged_by_the_reranker_when_it_ran(passage: SearchHit, expected: bool) -> None:
    assert evidence.is_evidence(passage) is expected


def test_passages_are_ordered_by_idea_then_rank_whatever_finished_first() -> None:
    records = [record(1, 0, hit("B#1"), hit("A#1")), record(0, 0, hit("A#1"), hit("A#2"))]

    merged = merge(passages_by_idea(records, 2, top_k=5))

    assert refs(merged) == ["A#1", "A#2", "B#1"]
    assert refs(merge(passages_by_idea(records[::-1], 2, top_k=5))) == refs(merged)


def test_a_later_search_keeps_its_evidence_within_the_limit_of_an_idea() -> None:
    records = [
        record(0, 1, hit("B#1"), hit("B#2", STRONG), hit("A#1")),
        record(0, 0, hit("A#1"), hit("A#2")),
    ]

    (found,) = passages_by_idea(records, 1, top_k=3)

    assert refs(found) == ["B#2", "B#1", "A#1"]


def test_one_search_keeps_its_own_ranking() -> None:
    (found,) = passages_by_idea([record(0, 0, hit("A#1"), hit("A#2", STRONG))], 1, top_k=5)

    assert refs(found) == ["A#1", "A#2"]


def sections(size: int, text: str = "x"):
    """A reader where every heading holds ``size`` passages of its document."""

    def read(anchor: SearchHit) -> list[SearchHit]:
        return [
            hit(f"{anchor.document_code}#{n}", heading=anchor.heading, text=text)
            for n in range(1, size + 1)
        ]

    return read


def anchors(count: int) -> list[SearchHit]:
    return [hit(f"D{i}#1") for i in range(count)]


def test_only_the_best_sections_are_expanded() -> None:
    found = anchors(evidence.MAX_EXPANDED_SECTIONS + 1)

    expanded = expand(found, found, sections(2))

    assert len(expanded) == len(found) + evidence.MAX_EXPANDED_SECTIONS
    assert refs(expanded)[:2] == ["D0#1", "D0#2"]


def test_a_section_over_the_passage_cap_is_left_as_retrieved() -> None:
    found = anchors(1)

    assert expand(found, found, sections(evidence.MAX_CONTEXT_PASSAGES + 1)) == found
    assert len(expand(found, found, sections(evidence.MAX_CONTEXT_PASSAGES))) == (
        evidence.MAX_CONTEXT_PASSAGES
    )


def test_a_section_over_the_character_cap_is_left_as_retrieved() -> None:
    found = anchors(1)
    half = "x" * (evidence.MAX_CONTEXT_CHARS // 2 + 1)

    assert expand(found, found, sections(3, half)) == found


def test_passages_of_one_section_use_one_of_the_expansions() -> None:
    found = [hit("A#1", heading="a"), hit("A#2", heading="a")]
    found += [hit("B#1"), hit("C#1")]

    expanded = expand(found, found, sections(3))

    assert {h.document_code for h in expanded if h.ord == 3} == {"A", "B", "C"}


def test_every_idea_gets_its_first_passage_expanded_before_a_second_one() -> None:
    by_idea = [[hit("A#1"), hit("B#1"), hit("C#1")], [hit("D#1")]]

    assert refs(evidence.best_first(by_idea)) == ["A#1", "D#1", "B#1", "C#1"]


def test_a_section_that_no_longer_holds_the_passage_is_not_used() -> None:
    found = [hit("A#9")]

    assert expand(found, found, sections(2)) == found
