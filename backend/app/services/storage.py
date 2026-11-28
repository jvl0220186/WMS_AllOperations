from __future__ import annotations

import asyncio
import io
from datetime import timedelta

from app.core.config import Settings
from app.core.errors import AppError


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str, sha256: str) -> None:
        self.objects[key] = (data, content_type, sha256)

    async def sha256(self, key: str) -> str | None:
        item = self.objects.get(key)
        return item[2] if item else None

    async def get(self, key: str) -> bytes | None:
        item = self.objects.get(key)
        return item[0] if item else None

    async def presign(self, key: str) -> str:
        if key not in self.objects:
            raise AppError(404, "OBJECT_MISSING", "El archivo no existe")
        return f"http://memory.local/{key}"


class MinioStorage:
    def __init__(self, settings: Settings) -> None:
        from minio import Minio

        self.bucket = settings.minio_bucket
        self.presign_seconds = settings.presign_seconds
        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        self.public = Minio(
            settings.minio_public_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )

    def ensure_bucket(self) -> None:
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    async def put(self, key: str, data: bytes, content_type: str, sha256: str) -> None:
        await asyncio.to_thread(self._put, key, data, content_type, sha256)

    def _put(self, key: str, data: bytes, content_type: str, sha256: str) -> None:
        self.client.put_object(
            self.bucket,
            key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
            metadata={"sha256": sha256},
        )

    async def sha256(self, key: str) -> str | None:
        return await asyncio.to_thread(self._sha256, key)

    def _sha256(self, key: str) -> str | None:
        from minio.error import S3Error

        try:
            stat = self.client.stat_object(self.bucket, key)
        except S3Error:
            return None
        meta = {str(name).lower(): value for name, value in (stat.metadata or {}).items()}
        return meta.get("x-amz-meta-sha256")

    async def get(self, key: str) -> bytes | None:
        return await asyncio.to_thread(self._get, key)

    def _get(self, key: str) -> bytes | None:
        from minio.error import S3Error

        try:
            response = self.client.get_object(self.bucket, key)
        except S3Error:
            return None
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    async def presign(self, key: str) -> str:
        exists = await self.sha256(key)
        if exists is None:
            raise AppError(404, "OBJECT_MISSING", "El archivo no existe")
        return await asyncio.to_thread(
            self.public.presigned_get_object,
            self.bucket,
            key,
            timedelta(seconds=self.presign_seconds),
        )


def build_storage(settings: Settings) -> MemoryStorage | MinioStorage:
    if settings.storage_backend == "memory":
        return MemoryStorage()
    return MinioStorage(settings)
