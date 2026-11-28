from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def num(value: Decimal | int | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, int):
        return str(value)
    return format(value, "f")


def evidence_rows(items: list | None, urls: dict[str, str] | None = None) -> list[dict[str, Any]]:
    rows = []
    for item in items or []:
        row = {
            "object_key": item.get("object_key"),
            "sha256": item.get("sha256"),
            "kind": item.get("kind"),
        }
        if urls and row["object_key"] in urls:
            row["url"] = urls[row["object_key"]]
        rows.append(row)
    return rows


def client_dict(client) -> dict:
    return {
        "id": str(client.id),
        "code": client.code,
        "name": client.name,
        "tax_id": client.tax_id,
        "is_active": client.is_active,
        "created_at": iso(client.created_at),
    }


def yard_rule_dict(rule) -> dict:
    return {
        "id": str(rule.id),
        "client_id": str(rule.client_id),
        "max_trailers_allowed": rule.max_trailers_allowed,
        "warning_threshold_pct": rule.warning_threshold_pct,
        "free_stay_hours": rule.free_stay_hours,
        "daily_demurrage_rate": num(rule.daily_demurrage_rate),
        "auto_block_on_limit": rule.auto_block_on_limit,
        "auto_generate_os": rule.auto_generate_os,
        "updated_at": iso(rule.updated_at),
    }


def yard_entry_dict(entry, urls: dict[str, str] | None = None) -> dict:
    return {
        "id": str(entry.id),
        "client_id": str(entry.client_id),
        "operation_type": entry.operation_type,
        "transport_mode": entry.transport_mode,
        "tractor_plate": entry.tractor_plate,
        "trailer_number": entry.trailer_number,
        "seal_number_in": entry.seal_number_in,
        "seal_number_out": entry.seal_number_out,
        "dock_door": entry.dock_door,
        "status": entry.status,
        "check_in_at": iso(entry.check_in_at),
        "free_stay_expires_at": iso(entry.free_stay_expires_at),
        "check_out_at": iso(entry.check_out_at),
        "device_captured_at": iso(entry.device_captured_at),
        "created_at": iso(entry.created_at),
        "created_by": str(entry.created_by),
        "evidence": evidence_rows(entry.guard_evidence_json, urls),
    }


def service_order_dict(order) -> dict:
    return {
        "id": str(order.id),
        "os_number": order.os_number,
        "client_id": str(order.client_id),
        "yard_entry_id": str(order.yard_entry_id) if order.yard_entry_id else None,
        "operation_id": str(order.operation_id) if order.operation_id else None,
        "charge_type": order.charge_type,
        "amount": num(order.amount),
        "currency": order.currency,
        "status": order.status,
        "generated_by_ai": order.generated_by_ai,
        "notes": order.notes,
        "created_at": iso(order.created_at),
    }


def operation_dict(operation) -> dict:
    return {
        "id": str(operation.id),
        "folio": operation.folio,
        "client_id": str(operation.client_id),
        "yard_entry_id": str(operation.yard_entry_id) if operation.yard_entry_id else None,
        "flow_type": operation.flow_type,
        "status": operation.status,
        "glosa_match_score": num(operation.glosa_match_score),
        "is_ready_for_pedimento": operation.is_ready_for_pedimento,
        "created_at": iso(operation.created_at),
    }


def zone_dict(zone) -> dict:
    return {
        "id": str(zone.id),
        "code": zone.code,
        "name": zone.name,
        "zone_type": zone.zone_type,
        "dedicated_client_id": str(zone.dedicated_client_id) if zone.dedicated_client_id else None,
        "is_active": zone.is_active,
    }


def location_dict(location, zone_code: str | None = None) -> dict:
    return {
        "id": str(location.id),
        "zone_id": str(location.zone_id),
        "zone_code": zone_code,
        "barcode": location.barcode,
        "aisle": location.aisle,
        "rack": location.rack,
        "level": location.level,
        "pick_sequence": location.pick_sequence,
        "max_pallets": location.max_pallets,
        "current_pallets": location.current_pallets,
        "is_blocked": location.is_blocked,
    }


def sku_dict(sku) -> dict:
    return {
        "id": str(sku.id),
        "client_id": str(sku.client_id),
        "part_number": sku.part_number,
        "description_en": sku.description_en,
        "description_es": sku.description_es,
        "default_uom": sku.default_uom,
        "country_of_origin": sku.country_of_origin,
        "is_hazmat": sku.is_hazmat,
        "hazmat_un_code": sku.hazmat_un_code,
        "hts_code_usa": sku.hts_code_usa,
        "tigie_code_mx": sku.tigie_code_mx,
        "compliance_verified": sku.compliance_verified,
    }


def unit_dict(unit, urls: dict[str, str] | None = None) -> dict:
    return {
        "id": str(unit.id),
        "lpn_barcode": unit.lpn_barcode,
        "operation_id": str(unit.operation_id),
        "client_id": str(unit.client_id),
        "sku_id": str(unit.sku_id) if unit.sku_id else None,
        "location_id": str(unit.location_id) if unit.location_id else None,
        "quantity": num(unit.quantity),
        "uom": unit.uom,
        "status": unit.status,
        "is_hazmat": unit.is_hazmat,
        "is_inbond": unit.is_inbond,
        "has_damage": unit.has_damage,
        "origin_label_present": unit.origin_label_present,
        "device_captured_at": iso(unit.device_captured_at),
        "created_at": iso(unit.created_at),
        "evidence": evidence_rows(unit.evidence_photos, urls),
    }


def ledger_dict(row) -> dict:
    return {
        "id": row.id,
        "inventory_unit_id": str(row.inventory_unit_id),
        "event_type": row.event_type,
        "from_location_id": str(row.from_location_id) if row.from_location_id else None,
        "to_location_id": str(row.to_location_id) if row.to_location_id else None,
        "quantity_delta": num(row.quantity_delta),
        "performed_by": str(row.performed_by),
        "notes": row.notes,
        "created_at": iso(row.created_at),
    }


def document_dict(document) -> dict:
    return {
        "id": str(document.id),
        "operation_id": str(document.operation_id),
        "doc_type": document.doc_type,
        "file_sha256": document.file_sha256,
        "original_filename": document.original_filename,
        "content_type": document.content_type,
        "thumbnail_ready": bool(document.thumbnail_key),
        "gemini_model_used": document.gemini_model_used,
        "extraction_status": document.extraction_status,
        "extracted_payload": document.extracted_payload,
        "confidence_score": num(document.confidence_score),
        "created_at": iso(document.created_at),
    }


def incident_dict(incident) -> dict:
    return {
        "id": str(incident.id),
        "operation_id": str(incident.operation_id),
        "inventory_unit_id": str(incident.inventory_unit_id) if incident.inventory_unit_id else None,
        "incident_type": incident.incident_type,
        "severity": incident.severity,
        "status": incident.status,
        "current_escalation_level": incident.current_escalation_level,
        "sla_due_at": iso(incident.sla_due_at),
        "resolved_by": str(incident.resolved_by) if incident.resolved_by else None,
        "resolution_notes": incident.resolution_notes,
        "resolution_evidence_key": incident.resolution_evidence_key,
        "device_captured_at": iso(incident.device_captured_at),
        "created_at": iso(incident.created_at),
        "ai_orchestration_log": incident.ai_orchestration_log or [],
    }


def rule_dict(rule) -> dict:
    return {
        "id": str(rule.id),
        "event_code": rule.event_code,
        "severity": rule.severity,
        "target_role": rule.target_role,
        "sla_minutes": rule.sla_minutes,
        "is_active": rule.is_active,
    }
