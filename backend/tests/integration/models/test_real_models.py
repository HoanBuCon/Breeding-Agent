"""The real ONNX models, from the local cache. Run with ``pytest -m models`` after ``make models``.

They skip when the package or the files are absent. Load one model at a time: the base embedder
needs more than a gigabyte of memory.
"""

import math

import pytest
from knowledge_corpus import add_departments, write_doc

from helpdesk.core.config import Settings
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge import onnx_models
from helpdesk.services.knowledge.acl import allowed_document_ids
from helpdesk.services.knowledge.ingest import embed_chunks, ingest_knowledge
from helpdesk.services.knowledge.onnx_models import (
    EMBEDDING_MODELS,
    ModelUnavailable,
    load_embedder,
    load_reranker,
    load_retrieval_models,
)
from helpdesk.services.knowledge.search import search

pytestmark = pytest.mark.models

QUERY = "Làm thế nào để đặt lại mật khẩu khi bị quên?"
RELEVANT = (
    "Mật khẩu > Quên mật khẩu\n"
    "Vào cổng tự phục vụ rồi chọn Đặt lại mật khẩu bằng mã gửi về điện thoại."
)
OTHERS = [
    "Nghỉ phép > Số ngày\nNhân viên chính thức được nghỉ phép năm 12 ngày, đăng ký trước 3 ngày.",
    "Máy in > Kết nối\nCài trình điều khiển máy in mạng ở tầng hai rồi thêm vào danh sách.",
    "Thanh toán > Hóa đơn\nPhòng kế toán nhận hóa đơn điện tử trước ngày 25 hằng tháng.",
]


def settings_for(**changes) -> Settings:
    base = {
        "db_admin_password": "x",
        "db_owner_password": "x",
        "db_app_password": "x",
        "app_secret_key": "k" * 32,
    }
    return Settings(_env_file=None, **{**base, **changes})  # type: ignore[call-arg]


def load_or_skip(loader, settings: Settings):
    try:
        return loader(settings)
    except ModelUnavailable as error:
        pytest.skip(str(error))


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


@pytest.fixture(scope="module")
def embedder():
    return load_or_skip(load_embedder, settings_for())


@pytest.fixture(scope="module")
def reranker():
    return load_or_skip(load_reranker, settings_for())


def test_the_embedder_name_has_the_model_the_short_revision_and_the_input_format(embedder) -> None:
    spec = EMBEDDING_MODELS["multilingual-e5-base"]

    assert (
        embedder.name
        == f"multilingual-e5-base@{spec.revision[:7]}/{onnx_models.INPUT_FORMAT_VERSION}"
    )


def test_vectors_are_unit_length_with_the_model_dimension(embedder) -> None:
    vector = embedder.embed_query(QUERY)

    assert len(vector) == 768
    assert math.sqrt(dot(vector, vector)) == pytest.approx(1.0, abs=1e-4)


def test_the_relevant_vietnamese_passage_is_the_nearest_to_the_question(embedder) -> None:
    query = embedder.embed_query(QUERY)
    passages = embedder.embed_passages([*OTHERS, RELEVANT])

    similarities = [dot(query, passage) for passage in passages]

    assert similarities.index(max(similarities)) == len(OTHERS)


def test_a_passage_vector_does_not_depend_on_the_batch_it_came_in(embedder) -> None:
    alone = embedder.embed_passages([RELEVANT])[0]
    together = embedder.embed_passages([OTHERS[0], RELEVANT, OTHERS[1]])[1]

    assert dot(alone, together) == pytest.approx(1.0, abs=1e-4)


def test_the_reranker_puts_the_relevant_passage_first(reranker) -> None:
    scores = reranker.score(QUERY, [*OTHERS, RELEVANT])

    assert scores.index(max(scores)) == len(OTHERS)


def test_a_reranker_score_does_not_depend_on_the_other_passages(reranker) -> None:
    alone = reranker.score(QUERY, [RELEVANT])[0]
    together = reranker.score(QUERY, [OTHERS[0], RELEVANT, OTHERS[1]])[1]
    reordered = reranker.score(QUERY, [RELEVANT, *OTHERS])[0]

    assert together == pytest.approx(alone, abs=1e-6)
    assert reordered == pytest.approx(alone, abs=1e-6)


def test_the_reranker_returns_one_score_per_passage_and_none_for_nothing(reranker) -> None:
    assert len(reranker.score(QUERY, OTHERS)) == len(OTHERS)
    assert reranker.score(QUERY, []) == []


def test_the_settings_load_the_models_their_mode_needs() -> None:
    settings = settings_for(retrieval_mode="hybrid", embedding_model="multilingual-e5-small")

    models = load_retrieval_models(settings)

    if models.embedder is None:
        pytest.skip("the small embedder is not in the local cache")
    spec = EMBEDDING_MODELS["multilingual-e5-small"]
    assert models.embedder.name.startswith(f"multilingual-e5-small@{spec.revision[:7]}/")
    assert models.reranker is None


@pytest.mark.db
def test_the_whole_pipeline_with_real_models_puts_the_relevant_chunk_first(
    owner_session, session, tmp_path, frozen_clock
) -> None:
    settings = settings_for(retrieval_mode="hybrid_rerank", embedding_model="multilingual-e5-small")
    models = load_retrieval_models(settings)
    if models.embedder is None or models.reranker is None:
        pytest.skip("the small embedder or the reranker is not in the local cache")
    add_departments(owner_session)
    write_doc(
        tmp_path, "KB-001", f"# {RELEVANT.replace(chr(10), chr(10) * 2)}\n", visibility="public"
    )
    for number, other in enumerate(OTHERS, start=2):
        write_doc(
            tmp_path,
            f"KB-00{number}",
            f"# {other.replace(chr(10), chr(10) * 2)}\n",
            visibility="public",
        )
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    embed_chunks(owner_session, models.embedder)
    owner_session.commit()
    ctx = ActionContext(channel="agent", conversation_id=1)

    result = search(
        session,
        ctx,
        QUERY,
        allowed_ids=allowed_document_ids(session, ctx),
        top_k=3,
        mode="hybrid_rerank",
        models=models,
    )

    assert result.mode == "hybrid_rerank"
    assert result.hits[0].ref == "KB-001#1"
    assert result.hits[0].dense is not None and result.hits[0].rerank is not None
