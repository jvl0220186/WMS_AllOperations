from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, get_redis, get_storage, require_permission, require_receipt
from app.api.v1.idem import run_idempotent
from app.core.database import get_session
from app.core.errors import AppError
from app.core.security import Principal
from app.present import document_dict
from app.schemas.dto import assert_doc_type
from app.services.documents import add_document, list_documents, presign_document, save_evidence

router = APIRouter()


def _sha_header(request: Request) -> str:
    value = request.headers.get("x-file-sha256")
    if not value or len(value) != 64:
        raise AppError(400, "CHECKSUM_REQUIRED", "Falta el header X-File-SHA256")
    return value


@router.post("/evidence", status_code=201)
async def upload_evidence(
    request: Request,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_permission("GUARD", "RECEIPT", "WAREHOUSE")),
    redis=Depends(get_redis),
    storage=Depends(get_storage),
):
    data = await file.read()
    digest = _sha_header(request)
    canonical = f"{digest}|{file.filename}|{file.content_type}"

    async def produce() -> dict:
        return await save_evidence(storage, data, file.content_type or "", digest, file.filename)

    return await run_idempotent(session, redis, request, user, canonical, 201, produce)


@router.post("/operations/{operation_id}/documents", status_code=201)
async def upload_document(
    operation_id: uuid.UUID,
    request: Request,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(require_receipt),
    redis=Depends(get_redis),
    storage=Depends(get_storage),
):
    try:
        kind = assert_doc_type(doc_type)
    except ValueError as exc:
        raise AppError(422, "DOC_TYPE_INVALID", "Tipo de documento inválido") from exc
    data = await file.read()
    digest = _sha_header(request)
    canonical = f"{operation_id}|{kind}|{digest}|{file.filename}"

    async def produce() -> dict:
        document = await add_document(
            session,
            user,
            storage,
            operation_id,
            kind,
            data,
            file.content_type or "",
            digest,
            file.filename,
        )
        return document_dict(document)

    return await run_idempotent(session, redis, request, user, canonical, 201, produce)


@router.get("/operations/{operation_id}/documents")
async def documents(
    operation_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
):
    rows = await list_documents(session, user, operation_id)
    return [document_dict(row) for row in rows]


@router.get("/documents/{document_id}/url")
async def document_url(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: Principal = Depends(get_current_user),
    storage=Depends(get_storage),
):
    return await presign_document(session, user, storage, document_id)
