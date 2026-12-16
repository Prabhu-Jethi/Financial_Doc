import psycopg
import uuid, os, tempfile, re, time
import hashlib
import json
import logging
from collections.abc import Iterable
from contextlib import contextmanager
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, status, Depends, UploadFile, File, Form, BackgroundTasks
from ...core.config import settings
from ...integrations.storage import SupabaseStorageService
from ...integrations.models import ModelService
from ...core.security import get_current_user, get_optional_user, AuthenticatedUser
from ...core.rate_limit import rate_limit
from ...schemas import DocumentMetadataResponse, DocumentStatusResponse
from ...parsers.factory import ParserFactory

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents"])
storage_service = SupabaseStorageService()

MAX_PDF_UPLOAD_BYTES = 30 * 1024 * 1024
UPLOAD_READ_CHUNK_BYTES = 1024 * 1024
INGESTION_STATUS_TTL_SECONDS = 3600

_limit_upload = rate_limit(5, 300, "upload")
_limit_sign = rate_limit(5, 300, "sign_upload")
_limit_pdf = rate_limit(60, 60, "pdf")

# In-memory progress tracker for live async ingestion status
ingestion_status: Dict[str, Dict[str, Any]] = {}


def _is_public_document(document_id: str, source_url: Optional[str], doc_user_id: Optional[str]) -> bool:
    """Returns True only for built-in public SEC filings, never user-uploaded documents."""
    return (
        doc_user_id is None
        and source_url != "user_upload"
        and not str(document_id).startswith("doc_")
    )


def _authorize_document_access(
    document_id: str,
    source_url: Optional[str],
    doc_user_id: Optional[str],
    user: Optional[AuthenticatedUser],
) -> None:
    """Enforces strict owner-only access for user-uploaded documents."""
    if _is_public_document(document_id, source_url, doc_user_id):
        return
    if not user or not user.user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to access this document.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if doc_user_id != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )


def process_document_background(
    doc_id: str,
    temp_file_path: str,
    file_name: str,
    doc_type: str,
    file_hash: str,
    user_id: str,
    storage_key: Optional[str] = None
):
    """
    Asynchronous background ingestion pipeline.
    Extracts text/tables, generates embeddings, stores pgvector chunks,
    and updates live progress without holding the client HTTP connection.
    """
    try:
        # Stage 1: Parse layout and tabular structures
        if doc_id in ingestion_status:
            ingestion_status[doc_id]["progress"] = 25
            ingestion_status[doc_id]["current_step"] = "Extracting tabular structures and narrative blocks with pdfplumber..."
            ingestion_status[doc_id]["updated_at"] = time.time()

        parser = ParserFactory.get_parser(doc_type)
        parsed_doc = parser.parse(file_path=temp_file_path, document_id=doc_id)

        if len(parsed_doc.chunks) == 0:
            raise ValueError("No readable text or tables could be extracted from this PDF.")

        # Stage 2: Generate dense vector embeddings
        if doc_id in ingestion_status:
            ingestion_status[doc_id]["total_pages"] = parsed_doc.total_pages
            ingestion_status[doc_id]["chunks_ingested"] = len(parsed_doc.chunks)
            ingestion_status[doc_id]["progress"] = 55
            ingestion_status[doc_id]["current_step"] = (
                f"Extracted {len(parsed_doc.chunks)} sections across {parsed_doc.total_pages} pages. "
                "Generating 1536-dimensional semantic embeddings with text-embedding-3-small..."
            )
            ingestion_status[doc_id]["updated_at"] = time.time()

        model_service = ModelService()
        texts = [c.content for c in parsed_doc.chunks]
        vectors = model_service.embed_texts(texts)

        if len(vectors) != len(parsed_doc.chunks):
            raise ValueError("Embedding service returned incomplete results.")

        # Store only verified bytes, outside the database transaction. A failed
        # write must never leave a ready record with missing PDF provenance.
        storage_service.upload_document(
            temp_file_path, remote_filename=storage_key or f"uploads/{user_id}/{doc_id}.pdf"
        )

        # Stage 3: Commit pages, chunks, and embeddings to pgvector
        if doc_id in ingestion_status:
            ingestion_status[doc_id]["progress"] = 80
            ingestion_status[doc_id]["current_step"] = "Committing semantic chunks and vectors to Supabase pgvector..."
            ingestion_status[doc_id]["updated_at"] = time.time()

        with psycopg.connect(settings.database_url) as conn:
            with conn.cursor() as cur:
                # 3a. Insert physical pages
                page_query = """
                INSERT INTO pages (
                    page_id, document_id, physical_page_index, printed_page, raw_text
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (document_id, physical_page_index) DO NOTHING;
                """
                distinct_pages = set(range(1, parsed_doc.total_pages + 1))
                for chk in parsed_doc.chunks:
                    if chk.page_number:
                        distinct_pages.add(chk.page_number)

                for p_num in sorted(distinct_pages):
                    cur.execute(
                        page_query,
                        (f"{doc_id}_p{p_num}", doc_id, p_num, str(p_num), "")
                    )

                # 3b. Insert chunks with vector embeddings
                chunk_query = """
                INSERT INTO chunks (
                    chunk_id, document_id, page_id, table_id, chunk_type, content, embedding, metadata
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (chunk_id) DO NOTHING;
                """
                for chk, vec in zip(parsed_doc.chunks, vectors):
                    vec_str = f"[{','.join(str(x) for x in vec)}]"
                    db_chunk_type = "table_row_group" if chk.chunk_type == "table" else "narrative"
                    meta = {
                        **chk.metadata,
                        "user_id": user_id,
                        "document_id": doc_id,
                        "printed_page": str(chk.page_number),
                        "page_number": chk.page_number,
                        "doc_type": doc_type,
                        "file_name": file_name
                    }
                    cur.execute(
                        chunk_query,
                        (
                            chk.chunk_id,
                            doc_id,
                            f"{doc_id}_p{chk.page_number}" if chk.page_number else None,
                            None,
                            db_chunk_type,
                            chk.content,
                            vec_str,
                            json.dumps(meta)
                        )
                    )

                # 3c. Mark document status as 'ready'
                cur.execute(
                    "UPDATE documents SET status = 'ready' WHERE document_id = %s;",
                    (doc_id,)
                )
                conn.commit()

        # Stage 4: Ingestion Complete
        if doc_id in ingestion_status:
            ingestion_status[doc_id]["status"] = "ready"
            ingestion_status[doc_id]["progress"] = 100
            ingestion_status[doc_id]["current_step"] = (
                f"Ingested {len(parsed_doc.chunks)} chunks across {parsed_doc.total_pages} pages successfully!"
            )
            ingestion_status[doc_id]["updated_at"] = time.time()

    except Exception as exc:
        logger.error("Ingestion failed for %s (%s)", doc_id, type(exc).__name__)
        safe_error = str(exc) if isinstance(exc, ValueError) else "Document processing failed."
        if doc_id in ingestion_status:
            ingestion_status[doc_id]["status"] = "failed"
            ingestion_status[doc_id]["progress"] = 0
            ingestion_status[doc_id]["error"] = safe_error
            ingestion_status[doc_id]["current_step"] = f"Ingestion failed: {safe_error}"
            ingestion_status[doc_id]["updated_at"] = time.time()
        try:
            with psycopg.connect(settings.database_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE documents SET status = 'failed' WHERE document_id = %s;",
                        (doc_id,)
                    )
                    conn.commit()
        except Exception:
            pass
    finally:
        if os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
            except OSError:
                pass


@router.get("", response_model=List[DocumentMetadataResponse])
def list_document(user: Optional[AuthenticatedUser] = Depends(get_optional_user)):
    """
    Lists curated documents accessible to the requester.
    - Unauthenticated guests: Returns ONLY public SEC Form 10-K benchmark filings (uploaded documents section is empty).
    - Authenticated users: Returns public SEC Form 10-K benchmark filings PLUS only their own uploaded documents.
    """
    if user is None or not user.user_id:
        query = """
        SELECT document_id, company, ticker, report_type, report_fiscal_year,
               period_ended::text, filing_date::text, source_url, file_name, status, created_at::text, user_id
        FROM documents
        WHERE (source_url != 'user_upload' AND document_id NOT LIKE 'doc_%%' AND user_id IS NULL)
        ORDER BY created_at DESC;
        """
        params = ()
    else:
        query = """
        SELECT document_id, company, ticker, report_type, report_fiscal_year,
               period_ended::text, filing_date::text, source_url, file_name, status, created_at::text, user_id
        FROM documents
        WHERE (source_url != 'user_upload' AND document_id NOT LIKE 'doc_%%' AND user_id IS NULL)
           OR user_id = %s
        ORDER BY created_at DESC;
        """
        params = (user.user_id,)

    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        
    return [
        DocumentMetadataResponse(
            document_id=r[0], company=r[1], ticker=r[2], report_type=r[3], report_fiscal_year=r[4],
            period_ended=r[5], filing_date=r[6], source_url=r[7], file_name=r[8], status=r[9], created_at=r[10],
            user_id=r[11] if len(r) > 11 else None
        )
            for r in rows
    ]


@router.get('/{document_id}/status', response_model=DocumentStatusResponse)
def get_document_status(document_id: str, user: Optional[AuthenticatedUser] = Depends(get_optional_user)):
    """Pollable endpoint returning live progress of asynchronous document ingestion."""
    # 1. Check in-memory live status (owner-restricted)
    if document_id in ingestion_status:
        st = ingestion_status[document_id]
        _authorize_document_access(document_id, "user_upload", st.get("user_id"), user)
        return DocumentStatusResponse(
            document_id=document_id,
            status=st["status"],
            progress=st["progress"],
            current_step=st["current_step"],
            total_pages=st.get("total_pages", 0),
            chunks_ingested=st.get("chunks_ingested", 0),
            error=st.get("error"),
            file_name=st.get("file_name"),
            doc_type=st.get("doc_type")
        )

    # 2. Fallback to database record if worker restarted or older document
    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT d.document_id, d.status, d.file_name, d.report_type,
                       (SELECT count(*) FROM chunks c WHERE c.document_id = d.document_id),
                       d.user_id, d.source_url
                FROM documents d
                WHERE d.document_id = %s;
                """,
                (document_id,)
            )
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    _authorize_document_access(document_id, row[6], row[5], user)

    db_status = row[1]
    chunks_count = row[4] or 0
    is_ready = db_status == "ready"
    is_failed = db_status == "failed"

    return DocumentStatusResponse(
        document_id=document_id,
        status=db_status,
        progress=100 if is_ready else (0 if is_failed else 50),
        current_step="Document ready for querying." if is_ready else ("Processing in background..." if db_status == "parsing" else "Document ingestion failed."),
        total_pages=1,
        chunks_ingested=chunks_count,
        error="Document processing failed." if is_failed else None,
        file_name=row[2],
        doc_type=row[3]
    )


@router.get('/{document_id}/pdf_url', dependencies=[Depends(_limit_pdf)])
def get_document_pdf_url(document_id: str, user: Optional[AuthenticatedUser] = Depends(get_optional_user)):
    """Generates signed URL for document PDF. Protected by document ownership authorization."""
    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT file_name, storage_path, user_id, source_url FROM documents WHERE document_id = %s;",
                (document_id,)
            )
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    file_name, storage_path, doc_user_id, source_url = row
    _authorize_document_access(document_id, source_url, doc_user_id, user)

    is_public = _is_public_document(document_id, source_url, doc_user_id)
    remote_key = file_name if is_public else storage_path
    if not remote_key:
        raise HTTPException(status_code=404, detail="Document PDF not found")

    try:
        signed_url = storage_service.get_signed_url(remote_filename=remote_key, expires_in_seconds=3600)
    except Exception:
        # Never fall back to another object's unscoped display name.
        raise HTTPException(status_code=404, detail="Document PDF not found") from None

    return {"document_id": document_id, "file_name": file_name, "signed_url": signed_url}


class UploadMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_name: str = Field(min_length=1, max_length=255)
    doc_type: str = "general"
    size: int = Field(gt=0, le=MAX_PDF_UPLOAD_BYTES, strict=True)


class CompletedUpload(UploadMetadata):
    upload_id: str = Field(pattern=r"^[a-f0-9]{32}$")


def _upload_name(name: str, doc_type: str) -> str:
    ParserFactory.get_parser(doc_type)
    name = re.split(r"[\\/]", name)[-1]
    if not name.lower().endswith(".pdf") or re.search(r"[\x00-\x1f]", name):
        raise HTTPException(400, "Only PDF files are supported.")
    return name


def _incoming_path(user: AuthenticatedUser, upload_id: str) -> str:
    # Only the verified subject determines the tenant. The client cannot supply a path.
    return f"incoming/{user.user_id}/{upload_id}.pdf"


def _clean_abandoned_uploads():
    """Remove a bounded batch of abandoned staging files on subsequent uploads."""
    try:
        with psycopg.connect(settings.database_url) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT name FROM storage.objects
                WHERE bucket_id = %s AND name LIKE 'incoming/%%'
                  AND name ~ '^incoming/[a-f0-9-]{36}/[a-f0-9]{32}[.]pdf$'
                  AND created_at < now() - interval '24 hours'
                ORDER BY created_at LIMIT 20
                """,
                (storage_service.bucket_name,),
            )
            paths = [row[0] for row in cur.fetchall()]
        if paths:
            storage_service.remove_staged(paths)
    except Exception:
        logger.warning("Temporary upload cleanup unavailable.")


@router.post("/upload/sign", dependencies=[Depends(_limit_sign)])
def sign_upload(metadata: UploadMetadata, background_tasks: BackgroundTasks,
                user: AuthenticatedUser = Depends(get_current_user)):
    _upload_name(metadata.file_name, metadata.doc_type)
    upload_id = uuid.uuid4().hex
    path = _incoming_path(user, upload_id)
    try:
        token = storage_service.create_upload_token(path)
    except Exception:
        raise HTTPException(503, "Unable to authorize PDF upload.") from None
    background_tasks.add_task(_clean_abandoned_uploads)
    return {"upload_id": upload_id, "path": path, "bucket": storage_service.bucket_name, "token": token}


@contextmanager
def _validated_pdf(chunks: Iterable[bytes], expected_size: Optional[int] = None):
    """Bound both upload paths in memory and give the worker only validated bytes."""
    digest = hashlib.sha256()
    size = 0
    header = bytearray()
    dest = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    try:
        with dest:
            for chunk in chunks:
                size += len(chunk)
                if size > MAX_PDF_UPLOAD_BYTES:
                    raise HTTPException(413, "File too large. Maximum supported PDF size is 30 MB.")
                header.extend(chunk[:5 - len(header)])
                digest.update(chunk)
                dest.write(chunk)
        if header != b"%PDF-":
            raise HTTPException(400, "Invalid PDF header.")
        if expected_size is not None and size != expected_size:
            raise HTTPException(400, "Uploaded file size does not match the selected PDF.")
        yield dest.name, digest.hexdigest()
    except BaseException:
        Path(dest.name).unlink(missing_ok=True)
        raise


@router.post("/upload/complete", status_code=202, dependencies=[Depends(_limit_upload)])
def complete_upload(
    metadata: CompletedUpload, background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
):
    name = _upload_name(metadata.file_name, metadata.doc_type)
    path = _incoming_path(user, metadata.upload_id)
    try:
        with storage_service.read_upload(path) as chunks:
            with _validated_pdf(chunks, metadata.size) as (temp_path, digest):
                return _register_upload(background_tasks, temp_path, digest, name, metadata.doc_type, user)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Could not complete PDF upload (%s)", type(exc).__name__)
        raise HTTPException(503, "Unable to process the uploaded file. Please upload again.") from None
    finally:
        try:
            storage_service.remove_staged([path])
        except Exception:
            logger.warning("Temporary PDF cleanup deferred.")


@router.post("/upload", status_code=202, dependencies=[Depends(_limit_upload)])
def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    doc_type: str = Form("general"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    name = _upload_name(file.filename or "", doc_type)
    chunks = iter(lambda: file.file.read(UPLOAD_READ_CHUNK_BYTES), b"")
    with _validated_pdf(chunks) as (temp_path, digest):
        return _register_upload(background_tasks, temp_path, digest, name, doc_type, user)


def _register_upload(
    background_tasks: BackgroundTasks, temp_file_path: str, file_hash: str,
    safe_display_name: str, doc_type: str, user: AuthenticatedUser,
):
    # Fast path: Check if identical file was already ingested by THIS user
    existing_doc_id = None
    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            # Serialize simultaneous retries for the same user and content hash.
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{user.user_id}:{file_hash}",))
            cur.execute(
                """
                SELECT d.document_id, d.file_name, d.report_type, d.status,
                       (SELECT count(*) FROM chunks c WHERE c.document_id = d.document_id)
                FROM documents d
                WHERE d.file_hash_sha256 = %s
                  AND d.user_id = %s
                LIMIT 1;
                """,
                (file_hash, user.user_id)
            )
            existing = cur.fetchone()
            if existing:
                if existing[3] in ("ready", "parsing"):
                    os.unlink(temp_file_path)
                if existing[3] == "ready":
                    return {
                        "document_id": existing[0],
                        "file_name": existing[1] or safe_display_name,
                        "doc_type": existing[2],
                        "total_pages": 1,
                        "chunks_ingested": existing[4] or 1,
                        "status": "ready",
                        "progress": 100,
                        "current_step": "Document already ingested and ready.",
                        "message": "Document already ingested and ready."
                    }
                if existing[3] == "parsing":
                    st = ingestion_status.get(existing[0], {})
                    return {
                        "document_id": existing[0],
                        "file_name": existing[1] or safe_display_name,
                        "doc_type": existing[2] or doc_type,
                        "status": "parsing",
                        "progress": st.get("progress", 25),
                        "current_step": st.get("current_step", "Document ingestion already in progress."),
                        "message": "Document ingestion already in progress."
                    }
                existing_doc_id = existing[0]

            doc_id = existing_doc_id or f"doc_{uuid.uuid4().hex[:12]}"
            storage_key = f"uploads/{user.user_id}/{doc_id}.pdf"

            if existing_doc_id:
                cur.execute(
                    """
                    UPDATE documents
                    SET report_type = %s,
                        file_name = %s,
                        storage_path = %s,
                        status = 'parsing'
                    WHERE document_id = %s AND user_id = %s;
                    """,
                    (doc_type, safe_display_name, storage_key, doc_id, user.user_id),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO documents (
                        document_id, company, ticker, report_type, report_fiscal_year,
                        source_url, file_name, storage_path, file_hash_sha256, status, user_id
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        doc_id,
                        "General",
                        "DOC",
                        doc_type,
                        2026,
                        "user_upload",
                        safe_display_name,
                        storage_key,
                        file_hash,
                        "parsing",
                        user.user_id
                    )
                )
            conn.commit()

    # Evict expired in-memory progress entries before inserting
    now = time.time()
    expired_ids = [
        k for k, v in ingestion_status.items()
        if now - v.get("updated_at", now) > INGESTION_STATUS_TTL_SECONDS
    ]
    for expired_id in expired_ids:
        ingestion_status.pop(expired_id, None)

    # Initialize live in-memory progress tracker
    ingestion_status[doc_id] = {
        "document_id": doc_id,
        "user_id": user.user_id,
        "file_name": safe_display_name,
        "doc_type": doc_type,
        "status": "parsing",
        "progress": 10,
        "current_step": "Document uploaded. Initializing background extraction worker...",
        "total_pages": 0,
        "chunks_ingested": 0,
        "error": None,
        "updated_at": now
    }

    # Dispatch asynchronous background worker
    background_tasks.add_task(
        process_document_background,
        doc_id=doc_id,
        temp_file_path=temp_file_path,
        file_name=safe_display_name,
        doc_type=doc_type,
        file_hash=file_hash,
        user_id=user.user_id,
        storage_key=storage_key
    )

    return {
        "document_id": doc_id,
        "file_name": safe_display_name,
        "doc_type": doc_type,
        "status": "parsing",
        "progress": 10,
        "current_step": "Document uploaded. Background ingestion running...",
        "message": "Document accepted for asynchronous ingestion."
    }
