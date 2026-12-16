"""Use synthetic excerpts only. These checks do not estimate benchmark accuracy."""
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.documents import Document

from app.integrations.models import ModelService
from app.services.answering import AnswerService
from app.services.evidence import EvidenceService
from app.services.retrieval import FinancialRetriever


def test_compare_embeds_once_and_does_not_reuse_vector_for_later_requests():
    model = MagicMock(spec=ModelService)
    model.embed_query.return_value = [0.1, 0.2]
    service = FinancialRetriever(embedding_service=model, search_mode="dense")
    with patch("app.services.retrieval.psycopg.connect") as db:
        db.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value.fetchall.return_value = []
        service.retrieve_comparative("Compare revenues", ["Alpha", "Bravo", "Charlie"])
        model.embed_query.assert_called_once_with("Compare revenues")
        assert db.call_count == 3
        service.invoke("Different question")
        assert model.embed_query.call_count == 2
        model.embed_query.assert_called_with("Different question")


@pytest.mark.parametrize("amount", ["$8888", "$123456M", "9876.25%"])
def test_unformatted_numbers_are_audited(amount):
    result = EvidenceService().audit_numerical_grounding(
        f"Revenue was {amount}.", [Document(page_content="Total revenue 65")], [], []
    )
    assert not result["is_grounded"] and result["unverified_numbers"]


@pytest.mark.parametrize("value,page,expected", [
    ("10,025", "4", True), ("10025", "4", True), ("10025", "8", False),
    ("10026", "4", False), ("-301", "4", True), ("301", "4", False),
])
def test_calculation_values_must_appear_on_the_cited_page(value, page, expected):
    service = AnswerService(retriever=MagicMock(), llm=MagicMock())
    docs = [Document(page_content="Net sales $10,025 and loss (301)", metadata={"printed_page": "4"})]
    assert service._operand_present({"value": value, "printed_page": page}, docs) is expected
