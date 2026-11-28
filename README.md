# WMS Laredo

Primer corte usable del WMS de Laredo: acceso, patio, órdenes de servicio, inventario con kardex y documentos. El portal corre en el huso `America/Chicago`.

## Qué incluye

- API FastAPI (Python 3.12, Pydantic v2, SQLAlchemy 2 async, Alembic) con JWT HS256 y RBAC.
- PostgreSQL 16 con las 12 tablas del modelo de negocio, más usuarios, permisos, matriz de alertas e idempotencia.
- Portal React (Vite, TanStack Query, TanStack Table, Tailwind).
- Esqueleto Flutter con Drift y SQLCipher, tres sabores (`guardia`, `recibo`, `bodega`) y cola local `PENDING_SYNC`.
- Worker y scheduler Celery con Redis. El barrido de patio abre la orden de demora y escala incidentes en la bitácora.
- MinIO para evidencia y documentos. `file_url` guarda la clave del objeto y el SHA-256, no la URL firmada. La URL de lectura dura 15 minutos.

## Qué no incluye

No hay proveedor de WhatsApp, voz ni push. No hay llamada a Vertex: la extracción de documentos queda en `PENDING` hasta que exista un proyecto de Google Cloud. Glosa, aprobación de clasificación, exportación de pedimento e instrucciones de picking y carga quedan para un corte posterior. `is_ready_for_pedimento` permanece en falso y el cliente no puede escribirlo.

## Levantar el stack

Hace falta Docker Compose. Los puertos se publican solo en `127.0.0.1`.

```bash
cp .env.example .env
docker compose up --build
```

El secreto y la contraseña de `.env.example` son solo para esta máquina. Cámbialos antes de exponer el servicio.

| Servicio | Dirección |
| --- | --- |
| Portal | http://127.0.0.1:8080 |
| API | http://127.0.0.1:8000 |
| PostgreSQL | 127.0.0.1:5432 (`wms` / `wms`, base `wms`) |
| Redis | 127.0.0.1:6379 |
| MinIO | http://127.0.0.1:9000 (consola en el puerto 9001, `minioadmin` / `minioadmin-local`) |

El contenedor `api` aplica las migraciones y carga datos de demostración si todavía no existen. La contraseña de esos usuarios es `SEED_PASSWORD` (por defecto `WmsLaredo-Local-2026`).

| Correo | Rol |
| --- | --- |
| director@laredo.local | Director, todos los permisos de puesto |
| supervisor@laredo.local | Supervisor |
| guardia@laredo.local | Operador, caseta |
| bodega@laredo.local | Operador, recibo y bodega |
| cliente@laredo.local | Cliente del código `CLI-DEMO` |

El portal guarda el refresh en una cookie `httpOnly` y el access solo en memoria. En local la cookie no lleva `Secure` porque el sitio es HTTP. La app móvil, cuando deje de ser esqueleto, pedirá ambos tokens con `X-Client-Type: mobile` y los guardará en `flutter_secure_storage`.

## Desarrollo sin Compose

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
pytest -q

cd ../web-portal
npm ci
npm run dev

cd ../mobile-app
flutter pub get
dart run build_runner build --delete-conflicting-outputs
flutter test
```

Variables mínimas del API: `DATABASE_URL`, `JWT_SECRET` de al menos 32 bytes, `REDIS_URL=memory` y `STORAGE_BACKEND=memory` si no hay Redis ni MinIO. El algoritmo es HS256.

## Copia de la base

Programa un `pg_dump` diario fuera de este corte, por ejemplo:

```bash
docker compose exec -T db pg_dump -U wms wms > wms-$(date -u +%F).sql
```
