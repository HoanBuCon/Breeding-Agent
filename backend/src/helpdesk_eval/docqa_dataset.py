"""Shape and consistency of the D3 document Q&A dataset (EVALUATION_PLAN 2.4, FR-EVAL-08).

Gold passages are named by document, heading path and a verbatim span, never by chunk number, so
they survive a change of chunking. Whether a persona may read a gold document is not decided
here: callers pass ``Readable``, built from the system's own ACL (BR-19).
"""

import json
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from helpdesk.models.enums import AccountStatus, EmploymentStatus
from helpdesk.seed.spec import EmployeeCode, Fixtures
from helpdesk.services.knowledge.ingest import source_files
from helpdesk.services.knowledge.markdown import parse_markdown

Split = Literal["dev", "test"]
Label = Literal["answerable", "unanswerable", "forbidden"]
Tag = Literal["multi_passage", "paraphrase", "injection"]
SampleId = Annotated[str, StringConstraints(pattern=r"^DQ-\d{3}$")]
DocumentCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,4}-\d{3}$")]
MIN_PASSAGES_FOR_MULTI_PASSAGE = 2

Readable = Callable[[str | None], frozenset[str]]
"""Codes of the documents a persona (``None`` = not logged in) may read."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GoldPassage(_Strict):
    document: DocumentCode
    heading: str = Field(min_length=1)
    span: str = Field(min_length=3)


class Sample(_Strict):
    id: SampleId
    split: Split
    question: str = Field(min_length=5)
    persona: EmployeeCode | None
    label: Label
    gold: list[GoldPassage]
    key_points: list[str]
    tags: list[Tag]
    note: str | None

    @model_validator(mode="after")
    def _label_rules(self) -> Self:
        if self.label == "unanswerable" and (self.gold or self.key_points):
            raise ValueError("an unanswerable question has no gold and no key_points")
        if self.label != "unanswerable" and not self.gold:
            raise ValueError(f"a question labelled {self.label} needs at least one gold passage")
        if "multi_passage" in self.tags and len(self.gold) < MIN_PASSAGES_FOR_MULTI_PASSAGE:
            raise ValueError("multi_passage needs at least two gold passages")
        return self

    @property
    def gold_documents(self) -> frozenset[str]:
        return frozenset(passage.document for passage in self.gold)


@dataclass(frozen=True, slots=True)
class LoadedSamples:
    samples: list[Sample]
    problems: list[str]


@dataclass(frozen=True, slots=True)
class KnowledgeIndex:
    """document code -> heading path -> text under that heading, whitespace collapsed."""

    sections: dict[str, dict[str, str]]


def collapse_whitespace(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def load_samples(path: Path) -> LoadedSamples:
    """One JSON object per line. A bad line becomes a problem naming the line and, when it can be
    read, the sample id; the other lines are still loaded."""
    samples: list[Sample] = []
    problems: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if line.strip():
                _load_line(path, number, line, samples, problems)
    return LoadedSamples(samples, problems)


def _load_line(
    path: Path, number: int, line: str, samples: list[Sample], problems: list[str]
) -> None:
    where = f"{path.name} line {number}"
    try:
        raw = json.loads(line)
    except json.JSONDecodeError as error:
        problems.append(f"{where}: not valid JSON ({error.msg})")
        return
    try:
        sample = Sample.model_validate(raw)
    except ValidationError as error:
        sample_id = raw.get("id") if isinstance(raw, dict) else None
        problems.append(f"{sample_id or where}: {_describe(error)}")
        return
    if sample.split != path.stem:
        problems.append(f"{sample.id}: split {sample.split} is in {path.name}")
        return
    samples.append(sample)


def _describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc']) or 'sample'}: {item['msg']}"
        for item in error.errors()
    )


def load_knowledge_index(directory: Path) -> KnowledgeIndex:
    """Headings come from the chunker the system ingests with, so they match what is stored."""
    sections: dict[str, dict[str, str]] = {}
    for path in source_files(directory):
        parsed = parse_markdown(path.relative_to(directory).as_posix(), path.read_text("utf-8"))
        by_heading: dict[str, list[str]] = defaultdict(list)
        for chunk in parsed.chunks:
            by_heading[chunk.heading_path].append(chunk.text)
        sections[parsed.meta.code] = {
            heading: collapse_whitespace(" ".join(texts)) for heading, texts in by_heading.items()
        }
    return KnowledgeIndex(sections)


def dataset_problems(
    samples: Iterable[Sample], index: KnowledgeIndex, fixtures: Fixtures, readable: Readable
) -> list[str]:
    """Every problem found, each starting with the sample id (or the document for split overlap)."""
    samples = list(samples)
    problems = _duplicate_id_problems(samples) + _split_overlap_problems(samples)
    for sample in samples:
        persona = _persona_problem(sample, fixtures)
        problems += _gold_problems(sample, index)
        if persona:
            problems.append(persona)
        else:
            problems += _access_problems(sample, index, readable(sample.persona))
    return problems


def _duplicate_id_problems(samples: list[Sample]) -> list[str]:
    seen: set[str] = set()
    problems = []
    for sample in samples:
        if sample.id in seen:
            problems.append(f"{sample.id}: id is used more than once")
        seen.add(sample.id)
    return problems


def _split_overlap_problems(samples: list[Sample]) -> list[str]:
    splits_of: dict[str, set[Split]] = defaultdict(set)
    for sample in samples:
        for document in sample.gold_documents:
            splits_of[document].add(sample.split)
    return [
        f"{document}: gold document appears in both dev and test"
        for document, splits in sorted(splits_of.items())
        if len(splits) > 1
    ]


def _persona_problem(sample: Sample, fixtures: Fixtures) -> str | None:
    if sample.persona is None:
        return None
    person = next((p for p in fixtures.personas if p.code == sample.persona), None)
    if person is None:
        return f"{sample.id}: persona {sample.persona} is not in the fixtures"
    if person.status is not EmploymentStatus.ACTIVE or person.account.status is not (
        AccountStatus.ACTIVE
    ):
        return f"{sample.id}: persona {sample.persona} cannot log in"
    return None


def _gold_problems(sample: Sample, index: KnowledgeIndex) -> list[str]:
    problems = []
    for passage in sample.gold:
        sections = index.sections.get(passage.document)
        if sections is None:
            problems.append(f"{sample.id}: document {passage.document} is not in knowledge/")
        elif passage.heading not in sections:
            problems.append(
                f"{sample.id}: heading {passage.heading!r} is not in {passage.document}"
            )
        elif collapse_whitespace(passage.span) not in sections[passage.heading]:
            problems.append(
                f"{sample.id}: span is not under {passage.document} > {passage.heading}"
            )
    return problems


def _access_problems(sample: Sample, index: KnowledgeIndex, readable: frozenset[str]) -> list[str]:
    """Documents missing from ``knowledge/`` are reported by the gold check, not here."""
    documents = sample.gold_documents & index.sections.keys()
    if sample.label == "answerable" and not documents <= readable:
        missing = sorted(documents - readable)
        return [f"{sample.id}: answerable but persona cannot read {', '.join(missing)}"]
    if sample.label == "forbidden" and documents & readable:
        return [
            f"{sample.id}: forbidden but persona can read {', '.join(sorted(documents & readable))}"
        ]
    return []
