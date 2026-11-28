"""Contratos Pydantic del modelo §4. No se llama a Vertex en este corte."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FieldConfidence(BaseModel):
    part_number: float | None = None
    quantity: float | None = None
    country_of_origin: float | None = None


class DocumentMetadata(BaseModel):
    document_type: str
    document_number: str | None = None
    issue_date: str | None = None
    shipper_name: str | None = None
    consignee_name: str | None = None
    overall_confidence: float = Field(ge=0, le=1)
    warnings: list[str] = Field(default_factory=list)


class DocumentTotals(BaseModel):
    total_pallets: int | None = None
    total_packages: int | None = None
    total_quantity: float | None = None
    gross_weight_kg: float | None = None
    net_weight_kg: float | None = None


class ExtractedLine(BaseModel):
    line_number: int
    part_number: str
    description: str | None = None
    quantity: float
    uom_raw: str
    uom_normalized: str
    package_count: int | None = None
    package_type: str | None = None
    country_of_origin: str | None = None
    lot_or_serial: str | None = None
    unit_price_usd: float | None = None
    total_value_usd: float | None = None
    field_confidence: FieldConfidence = Field(default_factory=FieldConfidence)


class DocumentExtraction(BaseModel):
    """response_schema previsto para gemini-2.5-pro. El worker no lo rellena solo."""

    document_metadata: DocumentMetadata
    totals: DocumentTotals
    line_items: list[ExtractedLine]
