from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    tax_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(Text, unique=True)
    full_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    client_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class UserPermission(Base):
    __tablename__ = "user_permissions"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    permission: Mapped[str] = mapped_column(Text, primary_key=True)


class YardRule(Base):
    __tablename__ = "yard_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"), unique=True)
    max_trailers_allowed: Mapped[int] = mapped_column(Integer, default=5, server_default=text("5"))
    warning_threshold_pct: Mapped[int] = mapped_column(Integer, default=80, server_default=text("80"))
    free_stay_hours: Mapped[int] = mapped_column(Integer, default=24, server_default=text("24"))
    daily_demurrage_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    auto_block_on_limit: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    auto_generate_os: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class YardEntry(Base):
    __tablename__ = "yard_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"))
    operation_type: Mapped[str] = mapped_column(Text)
    transport_mode: Mapped[str] = mapped_column(Text)
    tractor_plate: Mapped[str | None] = mapped_column(Text, nullable=True)
    trailer_number: Mapped[str] = mapped_column(Text)
    seal_number_in: Mapped[str | None] = mapped_column(Text, nullable=True)
    seal_number_out: Mapped[str | None] = mapped_column(Text, nullable=True)
    dock_door: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="IN_YARD")
    check_in_at: Mapped[datetime] = mapped_column()
    free_stay_expires_at: Mapped[datetime] = mapped_column()
    check_out_at: Mapped[datetime | None] = mapped_column(nullable=True)
    guard_evidence_json: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    device_captured_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class WarehouseZone(Base):
    __tablename__ = "warehouse_zones"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    zone_type: Mapped[str] = mapped_column(Text)
    dedicated_client_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    zone_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("warehouse_zones.id"))
    barcode: Mapped[str] = mapped_column(Text, unique=True)
    aisle: Mapped[str] = mapped_column(Text)
    rack: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text)
    pick_sequence: Mapped[int] = mapped_column(Integer)
    max_pallets: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    current_pallets: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class SkuMaster(Base):
    __tablename__ = "sku_master"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"))
    part_number: Mapped[str] = mapped_column(Text)
    description_en: Mapped[str] = mapped_column(Text)
    description_es: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_uom: Mapped[str] = mapped_column(Text)
    country_of_origin: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_hazmat: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    hazmat_un_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    hts_code_usa: Mapped[str | None] = mapped_column(Text, nullable=True)
    tigie_code_mx: Mapped[str | None] = mapped_column(Text, nullable=True)
    compliance_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    reference_images: Mapped[list] = mapped_column(JSONB, default=list)


class Operation(Base):
    __tablename__ = "operations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    folio: Mapped[str] = mapped_column(Text, unique=True)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"))
    yard_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("yard_entries.id"), nullable=True)
    flow_type: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="RECEIVING")
    glosa_match_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_ready_for_pedimento: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class ServiceOrder(Base):
    __tablename__ = "service_orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    os_number: Mapped[str] = mapped_column(Text, unique=True)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"))
    yard_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("yard_entries.id"), nullable=True)
    operation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("operations.id"), nullable=True)
    charge_type: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(Text, default="USD")
    status: Mapped[str] = mapped_column(Text, default="PENDING_APPROVAL")
    generated_by_ai: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class InventoryUnit(Base):
    __tablename__ = "inventory_units"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    lpn_barcode: Mapped[str] = mapped_column(Text, unique=True)
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("operations.id"))
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clients.id"))
    sku_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("sku_master.id"), nullable=True)
    location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id"), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    uom: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="RECEIVED")
    is_hazmat: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    is_inbond: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    has_damage: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    origin_label_present: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    evidence_photos: Mapped[list] = mapped_column(JSONB, default=list)
    device_captured_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class InventoryLedger(Base):
    """Kardex de solo alta. Un trigger de Postgres rechaza UPDATE y DELETE."""

    __tablename__ = "inventory_ledger"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    inventory_unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("inventory_units.id"))
    event_type: Mapped[str] = mapped_column(Text)
    from_location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id"), nullable=True)
    to_location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id"), nullable=True)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    performed_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class OperationDocument(Base):
    __tablename__ = "operation_documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("operations.id"))
    doc_type: Mapped[str] = mapped_column(Text)
    file_url: Mapped[str] = mapped_column(Text)
    file_sha256: Mapped[str] = mapped_column(Text)
    original_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumbnail_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    gemini_model_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_status: Mapped[str] = mapped_column(Text, default="PENDING")
    extracted_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class QuarantineIncident(Base):
    __tablename__ = "quarantine_incidents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("operations.id"))
    inventory_unit_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("inventory_units.id"), nullable=True)
    incident_type: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="OPEN")
    ai_orchestration_log: Mapped[list] = mapped_column(JSONB, default=list)
    current_escalation_level: Mapped[int] = mapped_column(Integer, default=1)
    sla_due_at: Mapped[datetime] = mapped_column()
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_evidence_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    device_captured_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))


class NotificationRule(Base):
    __tablename__ = "notification_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    event_code: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    target_role: Mapped[str] = mapped_column(Text)
    sla_minutes: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    request_hash: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    response_status: Mapped[int] = mapped_column(Integer, default=0)
    response_body: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=text("NOW()"))
