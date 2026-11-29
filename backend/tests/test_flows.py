import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import get_sessionmaker
from app.services.yard import generate_demurrage
from tests.factory import PASSWORD, auth, evidence_set, login, png_bytes, seed_world, sha256


@pytest.mark.asyncio(loop_scope="session")
async def test_ping_is_tiny(client):
    response = await client.get("/api/v1/health/ping")
    assert response.status_code == 200
    assert response.content == b'{"ok":true}'
    assert len(response.content) < 50


@pytest.mark.asyncio(loop_scope="session")
async def test_login_lock_refresh_and_reuse(client, app):
    await seed_world()
    for _ in range(5):
        failed = await client.post("/api/v1/auth/login", json={"email": "guard@test.local", "password": "wrong-password"})
        assert failed.status_code == 401
    locked = await client.post("/api/v1/auth/login", json={"email": "guard@test.local", "password": PASSWORD})
    assert locked.status_code == 429
    assert locked.json()["detail"]["code"] == "LOGIN_LOCKED"

    # El bloqueo también es por IP. Se limpia para seguir con otra cuenta en el mismo cliente de prueba.
    await app.state.redis.flushall()
    token = await login(client, "director@test.local")
    me = await client.get("/api/v1/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["role"] == "DIRECTOR"
    assert "refresh_token" not in me.json()

    first = await client.post("/api/v1/auth/login", json={"email": "supervisor@test.local", "password": PASSWORD})
    old_refresh = first.cookies["wms_refresh"]
    rotated = await client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200
    new_refresh = rotated.cookies["wms_refresh"]
    assert new_refresh != old_refresh
    access = rotated.json()["access_token"]
    assert "refresh_token" not in rotated.json()

    from httpx import ASGITransport, AsyncClient

    async def refresh_with(token: str):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test", cookies={"wms_refresh": token}) as bare:
            return await bare.post("/api/v1/auth/refresh")

    reused = await refresh_with(old_refresh)
    assert reused.status_code == 401
    assert reused.json()["detail"]["code"] == "REFRESH_REUSE"
    killed = await refresh_with(new_refresh)
    assert killed.status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=auth(access))).status_code == 200


@pytest.mark.asyncio(loop_scope="session")
async def test_mobile_receives_refresh_in_body(client):
    await seed_world()
    response = await client.post(
        "/api/v1/auth/login",
        headers={"X-Client-Type": "mobile"},
        json={"email": "guard@test.local", "password": PASSWORD},
    )
    body = response.json()
    assert body["refresh_token"]
    refreshed = await client.post(
        "/api/v1/auth/refresh",
        headers={"X-Client-Type": "mobile"},
        json={"refresh_token": body["refresh_token"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != body["refresh_token"]


@pytest.mark.asyncio(loop_scope="session")
async def test_yard_limit_idempotency_and_checkout(client):
    world = await seed_world()
    guard = await login(client, "guard@test.local")
    supervisor = await login(client, "supervisor@test.local")
    warehouse = await login(client, "warehouse@test.local")
    customer = await login(client, "client@test.local")
    photos = await evidence_set(client, guard, 3)

    def checkin(trailer: str, key: str | None = None):
        headers = auth(guard)
        headers["X-Idempotency-Key"] = key or str(uuid.uuid4())
        return client.post(
            "/api/v1/yard/entries",
            headers=headers,
            json={
                "client_id": world["client_id"],
                "operation_type": "IMPORT",
                "transport_mode": "FTL",
                "tractor_plate": "TX1234",
                "trailer_number": trailer,
                "seal_number_in": "SL-100",
                "evidence": photos,
            },
        )

    key = str(uuid.uuid4())
    first = await checkin("TR-1", key)
    assert first.status_code == 201, first.text
    assert first.json()["entry"]["status"] == "IN_YARD"
    assert first.json()["blocked"] is False
    again = await checkin("TR-1", key)
    assert again.status_code == 201
    assert again.json()["entry"]["id"] == first.json()["entry"]["id"]
    listed = await client.get("/api/v1/yard/entries", headers=auth(guard))
    assert len(listed.json()) == 1

    blocked = await checkin("TR-2")
    assert blocked.status_code == 201, blocked.text
    assert blocked.json()["blocked"] is True
    assert blocked.json()["entry"]["status"] == "BLOCKED_OVERLIMIT"
    assert blocked.json()["external_channels"] == "not_configured"
    order_id = blocked.json()["service_order_id"]
    approved = await client.post(
        f"/api/v1/service-orders/{order_id}/approve",
        headers=auth(supervisor, idem=True),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    released = await client.get(f"/api/v1/yard/entries/{blocked.json()['entry']['id']}", headers=auth(supervisor))
    assert released.json()["status"] == "IN_YARD"

    hidden = await client.get("/api/v1/yard/entries", headers=auth(customer))
    assert hidden.status_code == 200
    assert all(row["client_id"] == world["client_id"] for row in hidden.json())
    other_try = await client.post(
        "/api/v1/yard/entries",
        headers=auth(guard, idem=True),
        json={
            "client_id": world["other_client_id"],
            "operation_type": "DISTRIBUTION_USA",
            "transport_mode": "LTL",
            "trailer_number": "TR-OTHER",
            "seal_number_in": "SL-9",
            "evidence": photos,
        },
    )
    assert other_try.status_code == 201
    denied = await client.get(f"/api/v1/yard/entries/{other_try.json()['entry']['id']}", headers=auth(customer))
    assert denied.status_code == 404

    entry_id = first.json()["entry"]["id"]
    docked = await client.post(
        f"/api/v1/yard/entries/{entry_id}/dock",
        headers=auth(guard, idem=True),
        json={"dock_door": "D-04"},
    )
    assert docked.json()["status"] == "AT_DOCK"
    opened = await client.post(
        "/api/v1/operations",
        headers=auth(warehouse, idem=True),
        json={"yard_entry_id": entry_id, "seal_number": "SL-999"},
    )
    assert opened.status_code == 201, opened.text
    assert opened.json()["flow_type"] == "IMPO_MX_USA"
    assert opened.json()["status"] == "QUARANTINE_STOPPER"
    incidents = await client.get("/api/v1/incidents", headers=auth(supervisor))
    assert any(row["incident_type"] == "SEAL_MISMATCH" for row in incidents.json())

    operation_id = opened.json()["id"]
    received = await client.post(
        "/api/v1/inventory/receipts",
        headers=auth(warehouse, idem=True),
        json={
            "operation_id": operation_id,
            "quantity": "10",
            "uom": "PCS",
            "is_hazmat": True,
        },
    )
    assert received.status_code == 201, received.text
    lpn = received.json()["lpn_barcode"]
    assert received.json()["status"] == "RECEIVED"
    bad_slot = await client.post(
        "/api/v1/inventory/putaway",
        headers=auth(warehouse, idem=True),
        json={"lpn_barcode": lpn, "location_barcode": "Z-GEN-01"},
    )
    assert bad_slot.status_code == 422
    assert bad_slot.json()["detail"]["code"] == "ZONE_NOT_ALLOWED"
    suggestion = await client.get(f"/api/v1/inventory/lpn/{lpn}/slotting", headers=auth(warehouse))
    assert suggestion.json()["location"]["barcode"] == "Z-HAZ-01"
    placed = await client.post(
        "/api/v1/inventory/putaway",
        headers=auth(warehouse, idem=True),
        json={"lpn_barcode": lpn, "location_barcode": "Z-HAZ-01"},
    )
    assert placed.status_code == 200, placed.text
    assert placed.json()["status"] == "PUTAWAY_DONE"

    early_exit = await client.post(
        f"/api/v1/yard/entries/{entry_id}/checkout",
        headers=auth(guard, idem=True),
        json={"seal_number_out": "SL-OUT"},
    )
    assert early_exit.status_code == 409
    assert early_exit.json()["detail"]["code"] == "LOAD_NOT_CLOSED"
    shipped = await client.post(
        "/api/v1/inventory/ship",
        headers=auth(warehouse, idem=True),
        json={"lpn_barcode": lpn},
    )
    assert shipped.json()["status"] == "SHIPPED"
    departed = await client.post(
        f"/api/v1/yard/entries/{entry_id}/checkout",
        headers=auth(guard, idem=True),
        json={"seal_number_out": "SL-OUT"},
    )
    assert departed.status_code == 200, departed.text
    assert departed.json()["status"] == "EXITED"

    ledger = await client.get(f"/api/v1/inventory/ledger?unit_id={received.json()['id']}", headers=auth(warehouse))
    events = [row["event_type"] for row in ledger.json()["items"]]
    assert events[0] == "SHIP"
    assert "PUTAWAY" in events
    assert "RECEIPT" in events
    ledger_id = next(row["id"] for row in ledger.json()["items"] if row["event_type"] == "RECEIPT")
    maker = get_sessionmaker()
    async with maker() as session:
        with pytest.raises(DBAPIError, match="append-only"):
            await session.execute(text("UPDATE inventory_ledger SET notes = 'no' WHERE id = :id"), {"id": ledger_id})
            await session.commit()
        await session.rollback()


@pytest.mark.asyncio(loop_scope="session")
async def test_damage_quarantine_relocate_and_documents(client):
    world = await seed_world()
    warehouse = await login(client, "warehouse@test.local")
    supervisor = await login(client, "supervisor@test.local")
    guard = await login(client, "guard@test.local")
    photos = await evidence_set(client, guard, 3)
    entry = await client.post(
        "/api/v1/yard/entries",
        headers=auth(guard, idem=True),
        json={
            "client_id": world["client_id"],
            "operation_type": "EXPORT",
            "transport_mode": "FTL",
            "trailer_number": "TR-DMG",
            "seal_number_in": "SL-1",
            "evidence": photos,
        },
    )
    assert entry.status_code == 201, entry.text
    operation = await client.post(
        "/api/v1/operations",
        headers=auth(warehouse, idem=True),
        json={"yard_entry_id": entry.json()["entry"]["id"], "seal_number": "SL-1"},
    )
    assert operation.json()["flow_type"] == "EXPO_MX_USA_DIST"
    damage_photos = await evidence_set(client, warehouse, 2)
    received = await client.post(
        "/api/v1/inventory/receipts",
        headers=auth(warehouse, idem=True),
        json={
            "operation_id": operation.json()["id"],
            "quantity": "1",
            "uom": "PLT",
            "has_damage": True,
            "evidence": damage_photos,
        },
    )
    assert received.status_code == 201, received.text
    assert received.json()["status"] == "DAMAGED"
    lpn = received.json()["lpn_barcode"]
    rejected = await client.post(
        "/api/v1/inventory/putaway",
        headers=auth(warehouse, idem=True),
        json={"lpn_barcode": lpn, "location_barcode": "Z-GEN-01"},
    )
    assert rejected.status_code == 422
    placed = await client.post(
        "/api/v1/inventory/putaway",
        headers=auth(warehouse, idem=True),
        json={"lpn_barcode": lpn, "location_barcode": "Z-DMG-01"},
    )
    assert placed.status_code == 200, placed.text
    assert placed.json()["status"] == "DAMAGED"
    moved = await client.post(
        "/api/v1/inventory/relocate",
        headers=auth(warehouse, idem=True),
        json={"lpn_barcode": lpn, "location_barcode": "Z-GEN-01"},
    )
    assert moved.status_code == 409
    assert moved.json()["detail"]["code"] == "MOVE_BLOCKED"
    released = await client.post(
        "/api/v1/inventory/release",
        headers=auth(supervisor, idem=True),
        json={"lpn_barcode": lpn, "notes": "Daño aceptado por supervisión"},
    )
    assert released.json()["status"] == "PUTAWAY_DONE"

    data = png_bytes()
    bad = await client.post(
        f"/api/v1/operations/{operation.json()['id']}/documents",
        headers={**auth(warehouse, idem=True), "X-File-SHA256": "a" * 64},
        data={"doc_type": "PACKING_LIST"},
        files={"file": ("list.png", data, "image/png")},
    )
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "CHECKSUM_MISMATCH"
    uploaded = await client.post(
        f"/api/v1/operations/{operation.json()['id']}/documents",
        headers={**auth(warehouse, idem=True), "X-File-SHA256": sha256(data)},
        data={"doc_type": "PACKING_LIST"},
        files={"file": ("list.png", data, "image/png")},
    )
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["extraction_status"] == "PENDING"
    assert body["gemini_model_used"] is None
    assert body["thumbnail_ready"] is True
    signed = await client.get(f"/api/v1/documents/{body['id']}/url", headers=auth(warehouse))
    assert signed.status_code == 200
    assert signed.json()["url"].startswith("http://memory.local/")
    assert signed.json()["expires_in"] == 900


@pytest.mark.asyncio(loop_scope="session")
async def test_demurrage_runs_once(client):
    world = await seed_world()
    guard = await login(client, "guard@test.local")
    photos = await evidence_set(client, guard, 3)
    created = await client.post(
        "/api/v1/yard/entries",
        headers=auth(guard, idem=True),
        json={
            "client_id": world["client_id"],
            "operation_type": "IMPORT",
            "transport_mode": "PARCEL",
            "trailer_number": "TR-STAY",
            "evidence": photos,
            "device_captured_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    entry_id = created.json()["entry"]["id"]
    maker = get_sessionmaker()
    async with maker() as session:
        await session.execute(
            text("UPDATE yard_entries SET free_stay_expires_at = NOW() - interval '30 hours' WHERE id = :id"),
            {"id": entry_id},
        )
        await session.commit()
        first = await generate_demurrage(session)
        await session.commit()
        second = await generate_demurrage(session)
        await session.commit()
    assert first == 1
    assert second == 0
    orders = await client.get("/api/v1/service-orders", headers=auth(guard))
    demurrage = [row for row in orders.json() if row["charge_type"] == "YARD_DEMURRAGE"]
    assert len(demurrage) == 1
    assert demurrage[0]["generated_by_ai"] is False
    assert demurrage[0]["amount"] == "20.00"
