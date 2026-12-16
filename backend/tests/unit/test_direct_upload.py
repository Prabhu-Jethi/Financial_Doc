"""Offline checks for signed, tenant-bound document uploads."""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import document as docs
from app.core.security import AuthenticatedUser, get_current_user, get_optional_user
from app.main import app

BASE = "/api/v1/documents/upload/"
PDF = b"%PDF-1.7 example"
META = {"file_name": "report.pdf", "size": len(PDF), "doc_type": "general"}
COMPLETE = {**META, "upload_id": "a" * 32}


@pytest.fixture
def upload(monkeypatch, tmp_path):
    user = AuthenticatedUser(user_id=str(uuid4()))
    for dependency in (get_current_user, get_optional_user):
        monkeypatch.setitem(app.dependency_overrides, dependency, lambda: user)
    storage = MagicMock(bucket_name="original-documents")
    storage.create_upload_token.return_value = "one-object-token"
    storage.read_upload.return_value = nullcontext([PDF[:2], PDF[2:]])
    monkeypatch.setattr(docs, "storage_service", storage)
    monkeypatch.setattr(docs, "ingestion_status", {})
    monkeypatch.setattr(docs.tempfile, "tempdir", str(tmp_path))
    db = MagicMock()
    cur = db.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cur.fetchone.return_value = None
    monkeypatch.setattr(docs.psycopg, "connect", db)
    return SimpleNamespace(client=TestClient(app), user=user, storage=storage, cur=cur, db=db)


@pytest.mark.parametrize("action", ["sign", "complete"])
def test_upload_requires_login(action):
    response = TestClient(app).post(BASE + action, json=META if action == "sign" else COMPLETE)
    assert response.status_code == 401


def test_create_only_ticket_uses_verified_subject(upload):
    response = upload.client.post(BASE + "sign", json={**META, "size": 30 * 1024 * 1024})
    assert response.status_code == 200
    ticket = response.json()
    path = f"incoming/{upload.user.user_id}/{ticket['upload_id']}.pdf"
    assert ticket == {"path": path, "bucket": "original-documents", "token": "one-object-token",
                      "upload_id": ticket["upload_id"]}
    assert "no-store" in response.headers["cache-control"]
    upload.storage.create_upload_token.assert_called_once_with(path)


@pytest.mark.parametrize("invalid", [{"size": 0}, {"size": 31457281}, {"path": "uploads/other/secret.pdf"},
                                     {"file_name": "malware.exe"}, {"doc_type": "unsupported"}])
def test_no_ticket_for_invalid_metadata(upload, invalid):
    assert upload.client.post(BASE + "sign", json={**META, **invalid}).status_code in (400, 415, 422)
    upload.storage.create_upload_token.assert_not_called()


def test_completion_rejects_foreign_path(upload):
    assert upload.client.post(BASE + "complete", json={**COMPLETE, "upload_id": "../other"}).status_code == 422
    upload.storage.read_upload.assert_not_called()
    upload.storage.remove_staged.assert_not_called()


@pytest.mark.parametrize("payload,limit,code", [(b"not PDF", 100, 400), (PDF, 10, 413), (PDF + b"1", 100, 400)])
def test_revalidates_actual_bytes_and_cleans_up(upload, tmp_path, monkeypatch, payload, limit, code):
    monkeypatch.setattr(docs, "MAX_PDF_UPLOAD_BYTES", limit)
    upload.storage.read_upload.return_value = nullcontext([payload])
    assert upload.client.post(BASE + "complete", json=COMPLETE).status_code == code
    upload.db.assert_not_called()
    path = f"incoming/{upload.user.user_id}/{COMPLETE['upload_id']}.pdf"
    upload.storage.read_upload.assert_called_once_with(path)
    upload.storage.remove_staged.assert_called_once_with([path])
    assert not list(tmp_path.glob("*.pdf"))


def test_completed_upload_deduplicates_only_for_owner(upload, tmp_path):
    upload.cur.fetchone.return_value = ("doc_known", "report.pdf", "general", "ready", 4)
    response = upload.client.post(BASE + "complete", json=COMPLETE)
    assert response.status_code == 202 and response.json()["document_id"] == "doc_known"
    assert upload.cur.execute.call_args.args[1] == (sha256(PDF).hexdigest(), upload.user.user_id)
    upload.storage.remove_staged.assert_called_once()
    assert not list(tmp_path.glob("*.pdf"))


@pytest.mark.parametrize("fail", [False, True])
def test_verified_original_required_before_ready(upload, tmp_path, monkeypatch, fail):
    parser = MagicMock()
    chunk = SimpleNamespace(chunk_id="item", content="sample", page_number=1, chunk_type="text", metadata={})
    parser.parse.return_value = SimpleNamespace(chunks=[chunk], total_pages=1)
    monkeypatch.setattr(docs.ParserFactory, "get_parser", lambda _: parser)
    model = MagicMock()
    model.embed_texts.return_value = [[0.1]]
    monkeypatch.setattr(docs, "ModelService", lambda: model)
    stored = []

    def store(path, remote_filename):
        stored.append((Path(path).read_bytes(), remote_filename))
        if fail:
            raise RuntimeError("private provider error")

    upload.storage.upload_document.side_effect = store
    result = upload.client.post(BASE + "complete", json=COMPLETE)
    assert result.status_code == 202
    doc_id = result.json()["document_id"]
    assert stored == [(PDF, f"uploads/{upload.user.user_id}/{doc_id}.pdf")]
    status = upload.client.get(f"/api/v1/documents/{doc_id}/status").json()
    assert status["status"] == ("failed" if fail else "ready")
    assert "private provider error" not in str(status)
    assert ("status = 'ready'" in str(upload.cur.execute.call_args_list)) == (not fail)
    assert not list(tmp_path.glob("*.pdf"))
