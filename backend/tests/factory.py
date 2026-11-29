import hashlib
import io
import uuid

from PIL import Image

from app.core.security import hash_password
from app.core.database import get_sessionmaker
from app.models import Client, Location, NotificationRule, User, UserPermission, WarehouseZone, YardRule


PASSWORD = "test-password-1"


def png_bytes() -> bytes:
    image = Image.new("RGB", (40, 30), "navy")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def seed_world() -> dict:
    maker = get_sessionmaker()
    async with maker() as session:
        client = Client(code="CLI-A", name="Cliente A")
        other = Client(code="CLI-B", name="Cliente B")
        session.add_all([client, other])
        await session.flush()
        session.add_all(
            [
                YardRule(client_id=client.id, max_trailers_allowed=1, warning_threshold_pct=80, free_stay_hours=24, daily_demurrage_rate=10),
                YardRule(client_id=other.id, max_trailers_allowed=5, free_stay_hours=24, daily_demurrage_rate=10),
            ]
        )
        zones = {}
        for code, zone_type in (("GEN", "GENERAL"), ("HAZ", "HAZMAT"), ("QUA", "QUARANTINE"), ("DMG", "DAMAGED")):
            zone = WarehouseZone(code=code, name=code, zone_type=zone_type)
            session.add(zone)
            zones[code] = zone
        await session.flush()
        locations = {}
        for code, barcode, sequence in (
            ("GEN", "Z-GEN-01", 10),
            ("HAZ", "Z-HAZ-01", 20),
            ("QUA", "Z-QUA-01", 30),
            ("DMG", "Z-DMG-01", 40),
        ):
            location = Location(
                zone_id=zones[code].id,
                barcode=barcode,
                aisle="A",
                rack="01",
                level="N1",
                pick_sequence=sequence,
                max_pallets=1,
            )
            session.add(location)
            locations[code] = location
        session.add(
            NotificationRule(event_code="YARD_OVERLIMIT", severity="STOPPER", target_role="SUPERVISOR", sla_minutes=15, is_active=True)
        )
        password_hash = hash_password(PASSWORD)
        users = {
            "director": User(email="director@test.local", full_name="Director", password_hash=password_hash, role="DIRECTOR"),
            "supervisor": User(email="supervisor@test.local", full_name="Supervisor", password_hash=password_hash, role="SUPERVISOR"),
            "guard": User(email="guard@test.local", full_name="Guardia", password_hash=password_hash, role="OPERATOR"),
            "warehouse": User(email="warehouse@test.local", full_name="Bodega", password_hash=password_hash, role="OPERATOR"),
            "client": User(email="client@test.local", full_name="Cliente", password_hash=password_hash, role="CLIENT", client_id=client.id),
        }
        session.add_all(users.values())
        await session.flush()
        permissions = {
            "director": ["GUARD", "RECEIPT", "WAREHOUSE", "GLOSA", "COMPLIANCE", "ADMIN"],
            "supervisor": ["GUARD", "RECEIPT", "WAREHOUSE"],
            "guard": ["GUARD"],
            "warehouse": ["RECEIPT", "WAREHOUSE"],
            "client": [],
        }
        for key, codes in permissions.items():
            for code in codes:
                session.add(UserPermission(user_id=users[key].id, permission=code))
        await session.commit()
        return {
            "client_id": str(client.id),
            "other_client_id": str(other.id),
            "locations": {key: value.barcode for key, value in locations.items()},
        }


async def login(client, email: str) -> str:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth(token: str, idem: bool = False) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    if idem:
        headers["X-Idempotency-Key"] = str(uuid.uuid4())
    return headers


async def upload_png(client, token: str) -> dict:
    data = png_bytes()
    response = await client.post(
        "/api/v1/evidence",
        headers={**auth(token, idem=True), "X-File-SHA256": sha256(data)},
        files={"file": ("evidence.png", data, "image/png")},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def evidence_set(client, token: str, count: int = 3) -> list[dict]:
    kinds = ["tractor", "trailer", "seal", "product", "damage"]
    rows = []
    for index in range(count):
        uploaded = await upload_png(client, token)
        rows.append({"object_key": uploaded["object_key"], "sha256": uploaded["sha256"], "kind": kinds[index]})
    return rows
