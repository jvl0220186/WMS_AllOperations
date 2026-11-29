from __future__ import annotations

import time

from app.core.config import get_settings
from app.core.errors import AppError


class CircuitBreaker:
    """Corta llamadas externas cuando fallan seguido. En este corte Vertex no se invoca."""

    def __init__(self, fail_max: int = 5, reset_seconds: int = 60) -> None:
        self.fail_max = fail_max
        self.reset_seconds = reset_seconds
        self.failures = 0
        self.opened_at: float | None = None

    def allow(self) -> bool:
        if self.opened_at is None:
            return True
        if time.monotonic() - self.opened_at >= self.reset_seconds:
            self.opened_at = None
            self.failures = 0
            return True
        return False

    def record_success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.fail_max:
            self.opened_at = time.monotonic()


class VertexNotConfigured(AppError):
    def __init__(self) -> None:
        super().__init__(
            503,
            "VERTEX_NOT_CONFIGURED",
            "Vertex AI no está configurado. El documento queda en extracción pendiente.",
        )


class VertexClient:
    def __init__(self) -> None:
        self.breaker = CircuitBreaker()

    def ensure_ready(self) -> None:
        settings = get_settings()
        if not settings.vertex_project:
            raise VertexNotConfigured()
        if not self.breaker.allow():
            raise AppError(503, "VERTEX_CIRCUIT_OPEN", "Vertex AI está en pausa por fallos recientes")
