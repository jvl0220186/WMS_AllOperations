from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.constants import (
    CHARGE_TYPES,
    DOC_TYPES,
    INCIDENT_SEVERITIES,
    OPERATION_TYPES,
    ROLES,
    TRANSPORT_MODES,
    ZONE_TYPES,
)


def _upper(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().upper()
    return cleaned or None


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("La fecha debe incluir zona horaria")
    return value


class EvidenceIn(BaseModel):
    object_key: str = Field(min_length=3, max_length=300)
    sha256: str = Field(pattern=r"^[A-Fa-f0-9]{64}$")
    kind: str = Field(min_length=2, max_length=40)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@"):
            raise ValueError("Correo inválido")
        return cleaned


class ClientIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=150)
    tax_id: str | None = Field(default=None, max_length=50)

    @field_validator("code")
    @classmethod
    def upper_code(cls, value: str) -> str:
        return value.strip().upper()


class YardRuleIn(BaseModel):
    max_trailers_allowed: int = Field(ge=0, le=500)
    warning_threshold_pct: int = Field(ge=1, le=100)
    free_stay_hours: int = Field(ge=0, le=720)
    daily_demurrage_rate: Decimal = Field(ge=0, le=Decimal("99999999.99"))
    auto_block_on_limit: bool = True
    auto_generate_os: bool = True


class ZoneIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=100)
    zone_type: Literal["GENERAL", "HAZMAT", "INBOND", "QUARANTINE", "DAMAGED", "CLIENT_DEDICATED"]
    dedicated_client_id: UUID | None = None

    @field_validator("code")
    @classmethod
    def upper_code(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def dedicated(self):
        if self.zone_type == "CLIENT_DEDICATED" and self.dedicated_client_id is None:
            raise ValueError("Una zona dedicada exige cliente")
        if self.zone_type != "CLIENT_DEDICATED" and self.dedicated_client_id is not None:
            raise ValueError("Solo la zona dedicada lleva cliente")
        if self.zone_type not in ZONE_TYPES:
            raise ValueError("Tipo de zona inválido")
        return self


class LocationIn(BaseModel):
    zone_id: UUID
    barcode: str = Field(min_length=3, max_length=50)
    aisle: str = Field(min_length=1, max_length=10)
    rack: str = Field(min_length=1, max_length=10)
    level: str = Field(min_length=1, max_length=10)
    pick_sequence: int = Field(ge=1, le=1_000_000)
    max_pallets: int = Field(default=1, ge=1, le=50)

    @field_validator("barcode", "aisle", "rack", "level")
    @classmethod
    def upper_fields(cls, value: str) -> str:
        return value.strip().upper()


class SkuIn(BaseModel):
    client_id: UUID
    part_number: str = Field(min_length=1, max_length=80)
    description_en: str = Field(min_length=1, max_length=2000)
    description_es: str | None = Field(default=None, max_length=2000)
    default_uom: str = Field(min_length=1, max_length=15)
    country_of_origin: str | None = Field(default=None, min_length=3, max_length=3)
    is_hazmat: bool = False
    hazmat_un_code: str | None = Field(default=None, max_length=20)
    hts_code_usa: str | None = Field(default=None, max_length=20)
    tigie_code_mx: str | None = Field(default=None, max_length=20)

    @field_validator("part_number", "default_uom", "country_of_origin", "hazmat_un_code")
    @classmethod
    def upper_opt(cls, value: str | None) -> str | None:
        return _upper(value)


class RuleIn(BaseModel):
    event_code: str = Field(min_length=3, max_length=40)
    severity: Literal["LOW", "MEDIUM", "HIGH", "STOPPER"]
    target_role: Literal["OPERATOR", "TEAM_LEADER", "SUPERVISOR", "MANAGER", "DIRECTOR", "CLIENT"]
    sla_minutes: int = Field(gt=0, le=10080)
    is_active: bool = True

    @field_validator("event_code")
    @classmethod
    def upper_event(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("severity")
    @classmethod
    def known_severity(cls, value: str) -> str:
        if value not in INCIDENT_SEVERITIES:
            raise ValueError("Severidad inválida")
        return value

    @field_validator("target_role")
    @classmethod
    def known_role(cls, value: str) -> str:
        if value not in ROLES:
            raise ValueError("Rol inválido")
        return value


class CheckIn(BaseModel):
    client_id: UUID
    operation_type: Literal["IMPORT", "EXPORT", "DISTRIBUTION_USA"]
    transport_mode: Literal["FTL", "LTL", "PARCEL"]
    tractor_plate: str | None = Field(default=None, max_length=30)
    trailer_number: str = Field(min_length=1, max_length=50)
    seal_number_in: str | None = Field(default=None, max_length=50)
    evidence: list[EvidenceIn] = Field(min_length=3, max_length=8)
    device_captured_at: datetime | None = None

    @field_validator("operation_type")
    @classmethod
    def op(cls, value: str) -> str:
        if value not in OPERATION_TYPES:
            raise ValueError("Tipo de operación inválido")
        return value

    @field_validator("transport_mode")
    @classmethod
    def mode(cls, value: str) -> str:
        if value not in TRANSPORT_MODES:
            raise ValueError("Modo de transporte inválido")
        return value

    @field_validator("tractor_plate", "trailer_number", "seal_number_in")
    @classmethod
    def plates(cls, value: str | None) -> str | None:
        return _upper(value)

    @field_validator("device_captured_at")
    @classmethod
    def device_time(cls, value: datetime | None) -> datetime | None:
        return _aware(value)


class DockIn(BaseModel):
    dock_door: str = Field(min_length=1, max_length=20)

    @field_validator("dock_door")
    @classmethod
    def upper_door(cls, value: str) -> str:
        return value.strip().upper()


class CheckoutIn(BaseModel):
    seal_number_out: str = Field(min_length=1, max_length=50)

    @field_validator("seal_number_out")
    @classmethod
    def upper_seal(cls, value: str) -> str:
        return value.strip().upper()


class ServiceOrderIn(BaseModel):
    client_id: UUID
    yard_entry_id: UUID | None = None
    operation_id: UUID | None = None
    charge_type: Literal["YARD_DEMURRAGE", "OVERLIMIT_ACCESS", "RELABELING", "QUARANTINE_HANDLING"]
    amount: Decimal = Field(ge=0, le=Decimal("9999999999.99"))
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("charge_type")
    @classmethod
    def charge(cls, value: str) -> str:
        if value not in CHARGE_TYPES:
            raise ValueError("Tipo de cargo inválido")
        return value


class OpenOperation(BaseModel):
    yard_entry_id: UUID
    seal_number: str | None = Field(default=None, max_length=50)
    device_captured_at: datetime | None = None

    @field_validator("seal_number")
    @classmethod
    def upper_seal(cls, value: str | None) -> str | None:
        return _upper(value)

    @field_validator("device_captured_at")
    @classmethod
    def device_time(cls, value: datetime | None) -> datetime | None:
        return _aware(value)


class ReceiptIn(BaseModel):
    operation_id: UUID
    lpn_barcode: str | None = Field(default=None, max_length=50)
    part_number: str | None = Field(default=None, max_length=80)
    quantity: Decimal = Field(gt=0, le=Decimal("999999999.999"))
    uom: str = Field(min_length=1, max_length=15)
    is_hazmat: bool = False
    is_inbond: bool = False
    has_damage: bool = False
    origin_label_present: bool = True
    missing_packing_list: bool = False
    missing_invoice: bool = False
    evidence: list[EvidenceIn] = Field(default_factory=list, max_length=12)
    device_captured_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("lpn_barcode", "part_number", "uom")
    @classmethod
    def upper_fields(cls, value: str | None) -> str | None:
        return _upper(value)

    @field_validator("device_captured_at")
    @classmethod
    def device_time(cls, value: datetime | None) -> datetime | None:
        return _aware(value)

    @model_validator(mode="after")
    def photos(self):
        if self.has_damage and len(self.evidence) < 2:
            raise ValueError("El daño exige al menos dos fotos")
        if not self.origin_label_present and len(self.evidence) < 1:
            raise ValueError("Sin etiqueta de origen se exige foto del producto")
        return self


class MoveIn(BaseModel):
    lpn_barcode: str = Field(min_length=3, max_length=50)
    location_barcode: str = Field(min_length=3, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("lpn_barcode", "location_barcode")
    @classmethod
    def upper_codes(cls, value: str) -> str:
        return value.strip().upper()


class LpnIn(BaseModel):
    lpn_barcode: str = Field(min_length=3, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("lpn_barcode")
    @classmethod
    def upper_lpn(cls, value: str) -> str:
        return value.strip().upper()


class ReleaseIn(BaseModel):
    lpn_barcode: str = Field(min_length=3, max_length=50)
    notes: str = Field(min_length=5, max_length=2000)

    @field_validator("lpn_barcode")
    @classmethod
    def upper_lpn(cls, value: str) -> str:
        return value.strip().upper()


class ResolveIn(BaseModel):
    resolution_notes: str = Field(min_length=5, max_length=2000)
    evidence_object_key: str | None = Field(default=None, max_length=300)
    release_unit: bool = False


DocType = Literal["PACKING_LIST", "COMMERCIAL_INVOICE", "BOL", "PEDIMENTO_LAYOUT", "PEDIMENTO_RESPONSE"]


def assert_doc_type(value: str) -> str:
    if value not in DOC_TYPES:
        raise ValueError("Tipo de documento inválido")
    return value
