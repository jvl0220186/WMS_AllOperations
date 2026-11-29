from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import folio_var
from app.core.security import Principal
from app.domain.constants import ALLOWED_UPLOAD_TYPES, DOC_TYPES
from app.models import Operation, OperationDocument
from app.services.access import visible_client
from app.services.images import thumbnail_bytes


async def save_evidence(storage, data: bytes, content_type: str, expected_sha: str, filename: str | None) -> dict:
    return await _store_object(storage, data, content_type, expected_sha, filename, prefix="evidence")


async def _store_object(storage, data: bytes, content_type: str, expected_sha: str, filename: str | None, prefix: str) -> dict:
    settings = get_settings()
    if not data:
        raise AppError(400, "EMPTY_FILE", "El archivo está vacío")
    if len(data) > settings.max_upload_bytes:
        raise AppError(413, "FILE_TOO_LARGE", "El archivo supera 10 MB")
    if content_type not in ALLOWED_UPLOAD_TYPES:
        raise AppError(415, "UNSUPPORTED_MEDIA", "Solo se aceptan JPEG, PNG, WebP o PDF")
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected_sha.lower():
        raise AppError(400, "CHECKSUM_MISMATCH", "El SHA-256 no coincide con el archivo")
    ext = Path(filename or "").suffix.lower()[:10]
    key = f"{prefix}/{uuid.uuid4().hex}{ext}"
    await storage.put(key, data, content_type, digest)
    return {"object_key": key, "sha256": digest, "content_type": content_type, "size": len(data)}


async def add_document(
    session: AsyncSession,
    principal: Principal,
    storage,
    operation_id: uuid.UUID,
    doc_type: str,
    data: bytes,
    content_type: str,
    expected_sha: str,
    filename: str | None,
) -> OperationDocument:
    if doc_type not in DOC_TYPES:
        raise AppError(422, "DOC_TYPE_INVALID", "Tipo de documento inválido")
    operation = await session.get(Operation, operation_id)
    if operation is None:
        raise AppError(404, "NOT_FOUND", "La operación no existe")
    visible_client(principal, operation.client_id)
    folio_var.set(operation.folio)
    settings = get_settings()
    if not data:
        raise AppError(400, "EMPTY_FILE", "El archivo está vacío")
    if len(data) > settings.max_upload_bytes:
        raise AppError(413, "FILE_TOO_LARGE", "El archivo supera 10 MB")
    if content_type not in ALLOWED_UPLOAD_TYPES:
        raise AppError(415, "UNSUPPORTED_MEDIA", "Solo se aceptan JPEG, PNG, WebP o PDF")
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected_sha.lower():
        raise AppError(400, "CHECKSUM_MISMATCH", "El SHA-256 no coincide con el archivo")

    prior = await session.scalar(select(OperationDocument).where(OperationDocument.file_sha256 == digest).limit(1))
    if prior is not None:
        key = prior.file_url
        extraction_status = prior.extraction_status if prior.extraction_status == "EXTRACTED" else "PENDING"
        payload = prior.extracted_payload if extraction_status == "EXTRACTED" else None
        model = prior.gemini_model_used if extraction_status == "EXTRACTED" else None
        confidence = prior.confidence_score if extraction_status == "EXTRACTED" else None
        thumb = prior.thumbnail_key
    else:
        ext = Path(filename or "").suffix.lower()[:10]
        key = f"operations/{operation.id}/{uuid.uuid4().hex}{ext}"
        await storage.put(key, data, content_type, digest)
        extraction_status = "PENDING"
        payload = None
        model = None
        confidence = None
        thumb = None

    document = OperationDocument(
        operation_id=operation.id,
        doc_type=doc_type,
        file_url=key,
        file_sha256=digest,
        original_filename=(filename or "")[:255] or None,
        content_type=content_type,
        thumbnail_key=thumb,
        gemini_model_used=model,
        extraction_status=extraction_status,
        extracted_payload=payload,
        confidence_score=confidence,
    )
    session.add(document)
    await session.flush()
    if prior is None and content_type.startswith("image/"):
        await attach_thumbnail(session, storage, document)
    return document


async def attach_thumbnail(session: AsyncSession, storage, document: OperationDocument) -> None:
    if not document.content_type or not document.content_type.startswith("image/"):
        return
    data = await storage.get(document.file_url)
    if not data:
        return
    thumb = thumbnail_bytes(data, document.content_type)
    if thumb is None:
        return
    key = f"{document.file_url}.thumb.webp"
    await storage.put(key, thumb, "image/webp", hashlib.sha256(thumb).hexdigest())
    document.thumbnail_key = key
    await session.flush()


async def list_documents(session: AsyncSession, principal: Principal, operation_id: uuid.UUID):
    operation = await session.get(Operation, operation_id)
    if operation is None:
        raise AppError(404, "NOT_FOUND", "La operación no existe")
    visible_client(principal, operation.client_id)
    rows = (
        await session.execute(
            select(OperationDocument)
            .where(OperationDocument.operation_id == operation_id)
            .order_by(OperationDocument.created_at.desc())
        )
    ).scalars().all()
    return rows


async def presign_document(session: AsyncSession, principal: Principal, storage, document_id: uuid.UUID) -> dict:
    document = await session.get(OperationDocument, document_id)
    if document is None:
        raise AppError(404, "NOT_FOUND", "El documento no existe")
    operation = await session.get(Operation, document.operation_id)
    if operation is None:
        raise AppError(404, "NOT_FOUND", "El documento no existe")
    visible_client(principal, operation.client_id)
    url = await storage.presign(document.file_url)
    thumb_url = await storage.presign(document.thumbnail_key) if document.thumbnail_key else None
    return {
        "url": url,
        "thumbnail_url": thumb_url,
        "expires_in": get_settings().presign_seconds,
    }
