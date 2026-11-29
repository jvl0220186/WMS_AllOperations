from __future__ import annotations

from app.core.errors import AppError
from app.schemas.dto import EvidenceIn


async def stored_evidence(storage, items: list[EvidenceIn]) -> list[dict]:
    rows: list[dict] = []
    for item in items:
        digest = await storage.sha256(item.object_key)
        if digest is None:
            raise AppError(422, "EVIDENCE_MISSING", "La evidencia no está en el almacén")
        if digest.lower() != item.sha256.lower():
            raise AppError(422, "EVIDENCE_HASH_MISMATCH", "El hash de la evidencia no coincide")
        rows.append(
            {
                "object_key": item.object_key,
                "sha256": item.sha256.lower(),
                "kind": item.kind,
            }
        )
    return rows
