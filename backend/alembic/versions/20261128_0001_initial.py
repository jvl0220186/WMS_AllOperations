"""Esquema inicial: 12 tablas del modelo, identidad, idempotencia y kardex append-only.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-28
"""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


UPGRADE_SQL = """
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE clients (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(150) NOT NULL,
    tax_id VARCHAR(50),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(30) NOT NULL CHECK (role IN ('OPERATOR', 'TEAM_LEADER', 'SUPERVISOR', 'MANAGER', 'DIRECTOR', 'CLIENT')),
    client_id UUID REFERENCES clients(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_users_client_role CHECK (
        (role = 'CLIENT' AND client_id IS NOT NULL)
        OR (role <> 'CLIENT' AND client_id IS NULL)
    )
);

CREATE TABLE user_permissions (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    permission VARCHAR(40) NOT NULL CHECK (permission IN ('GUARD', 'RECEIPT', 'WAREHOUSE', 'GLOSA', 'COMPLIANCE', 'ADMIN')),
    PRIMARY KEY (user_id, permission)
);

CREATE TABLE yard_rules (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_id UUID UNIQUE NOT NULL REFERENCES clients(id),
    max_trailers_allowed INT NOT NULL DEFAULT 5,
    warning_threshold_pct INT NOT NULL DEFAULT 80,
    free_stay_hours INT NOT NULL DEFAULT 24,
    daily_demurrage_rate NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    auto_block_on_limit BOOLEAN NOT NULL DEFAULT TRUE,
    auto_generate_os BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_yard_rules_threshold CHECK (warning_threshold_pct BETWEEN 1 AND 100),
    CONSTRAINT ck_yard_rules_capacity CHECK (max_trailers_allowed >= 0),
    CONSTRAINT ck_yard_rules_hours CHECK (free_stay_hours >= 0),
    CONSTRAINT ck_yard_rules_rate CHECK (daily_demurrage_rate >= 0)
);

CREATE TABLE yard_entries (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_id UUID NOT NULL REFERENCES clients(id),
    operation_type VARCHAR(20) NOT NULL CHECK (operation_type IN ('IMPORT', 'EXPORT', 'DISTRIBUTION_USA')),
    transport_mode VARCHAR(15) NOT NULL CHECK (transport_mode IN ('FTL', 'LTL', 'PARCEL')),
    tractor_plate VARCHAR(30),
    trailer_number VARCHAR(50) NOT NULL,
    seal_number_in VARCHAR(50),
    seal_number_out VARCHAR(50),
    dock_door VARCHAR(20),
    status VARCHAR(30) NOT NULL DEFAULT 'IN_YARD' CHECK (status IN ('IN_YARD', 'AT_DOCK', 'LOADED', 'EXITED', 'BLOCKED_OVERLIMIT')),
    check_in_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    free_stay_expires_at TIMESTAMPTZ NOT NULL,
    check_out_at TIMESTAMPTZ,
    guard_evidence_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_by UUID NOT NULL REFERENCES users(id),
    device_captured_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_yard_entries_client_status ON yard_entries (client_id, status);
CREATE UNIQUE INDEX uq_yard_entries_active_trailer
    ON yard_entries (trailer_number)
    WHERE status IN ('IN_YARD', 'AT_DOCK', 'LOADED', 'BLOCKED_OVERLIMIT');

CREATE TABLE warehouse_zones (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    zone_type VARCHAR(30) NOT NULL CHECK (zone_type IN ('GENERAL', 'HAZMAT', 'INBOND', 'QUARANTINE', 'DAMAGED', 'CLIENT_DEDICATED')),
    dedicated_client_id UUID REFERENCES clients(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_zones_dedicated CHECK (
        (zone_type = 'CLIENT_DEDICATED' AND dedicated_client_id IS NOT NULL)
        OR (zone_type <> 'CLIENT_DEDICATED' AND dedicated_client_id IS NULL)
    )
);

CREATE TABLE locations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    zone_id UUID NOT NULL REFERENCES warehouse_zones(id),
    barcode VARCHAR(50) UNIQUE NOT NULL,
    aisle VARCHAR(10) NOT NULL,
    rack VARCHAR(10) NOT NULL,
    level VARCHAR(10) NOT NULL,
    pick_sequence INT NOT NULL,
    max_pallets INT NOT NULL DEFAULT 1,
    current_pallets INT NOT NULL DEFAULT 0,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT ck_locations_pallets CHECK (current_pallets >= 0 AND max_pallets >= 1)
);

CREATE TABLE sku_master (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_id UUID NOT NULL REFERENCES clients(id),
    part_number VARCHAR(80) NOT NULL,
    description_en TEXT NOT NULL,
    description_es TEXT,
    default_uom VARCHAR(15) NOT NULL,
    country_of_origin VARCHAR(3),
    is_hazmat BOOLEAN NOT NULL DEFAULT FALSE,
    hazmat_un_code VARCHAR(20),
    hts_code_usa VARCHAR(20),
    tigie_code_mx VARCHAR(20),
    compliance_verified BOOLEAN NOT NULL DEFAULT FALSE,
    reference_images JSONB NOT NULL DEFAULT '[]'::jsonb,
    UNIQUE (client_id, part_number)
);

CREATE TABLE operations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    folio VARCHAR(30) UNIQUE NOT NULL,
    client_id UUID NOT NULL REFERENCES clients(id),
    yard_entry_id UUID REFERENCES yard_entries(id),
    flow_type VARCHAR(25) NOT NULL CHECK (flow_type IN ('IMPO_MX_USA', 'EXPO_MX_USA_DIST', 'USA_DOMESTIC')),
    status VARCHAR(35) NOT NULL DEFAULT 'RECEIVING' CHECK (status IN (
        'RECEIVING', 'PENDING_DOCS', 'IN_GLOSA', 'QUARANTINE_STOPPER',
        'PENDING_CLASSIFICATION', 'READY_FOR_CUSTOMS', 'READY_FOR_LOAD', 'COMPLETED'
    )),
    glosa_match_score NUMERIC(5, 2),
    is_ready_for_pedimento BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_operations_glosa CHECK (glosa_match_score IS NULL OR (glosa_match_score >= 0 AND glosa_match_score <= 100))
);

CREATE INDEX ix_operations_client_status ON operations (client_id, status);
CREATE INDEX ix_operations_yard_entry ON operations (yard_entry_id);

CREATE TABLE service_orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    os_number VARCHAR(30) UNIQUE NOT NULL,
    client_id UUID NOT NULL REFERENCES clients(id),
    yard_entry_id UUID REFERENCES yard_entries(id),
    operation_id UUID REFERENCES operations(id),
    charge_type VARCHAR(40) NOT NULL CHECK (charge_type IN ('YARD_DEMURRAGE', 'OVERLIMIT_ACCESS', 'RELABELING', 'QUARANTINE_HANDLING')),
    amount NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'USD',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING_APPROVAL' CHECK (status IN ('PENDING_APPROVAL', 'APPROVED', 'BILLED')),
    generated_by_ai BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_service_orders_amount CHECK (amount >= 0)
);

CREATE INDEX ix_service_orders_client_status ON service_orders (client_id, status);
CREATE UNIQUE INDEX uq_service_orders_entry_overlimit
    ON service_orders (yard_entry_id)
    WHERE yard_entry_id IS NOT NULL AND charge_type = 'OVERLIMIT_ACCESS';
CREATE UNIQUE INDEX uq_service_orders_entry_demurrage
    ON service_orders (yard_entry_id)
    WHERE yard_entry_id IS NOT NULL AND charge_type = 'YARD_DEMURRAGE';

CREATE TABLE inventory_units (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    lpn_barcode VARCHAR(50) UNIQUE NOT NULL,
    operation_id UUID NOT NULL REFERENCES operations(id),
    client_id UUID NOT NULL REFERENCES clients(id),
    sku_id UUID REFERENCES sku_master(id),
    location_id UUID REFERENCES locations(id),
    quantity NUMERIC(12, 3) NOT NULL,
    uom VARCHAR(15) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'RECEIVED' CHECK (status IN (
        'RECEIVED', 'PUTAWAY_DONE', 'QUARANTINE_DOC', 'QUARANTINE_PHYS', 'DAMAGED',
        'BLOQUEADO_GLOSA', 'READY_TO_SHIP', 'ALLOCATED', 'SHIPPED'
    )),
    is_hazmat BOOLEAN NOT NULL DEFAULT FALSE,
    is_inbond BOOLEAN NOT NULL DEFAULT FALSE,
    has_damage BOOLEAN NOT NULL DEFAULT FALSE,
    origin_label_present BOOLEAN NOT NULL DEFAULT TRUE,
    evidence_photos JSONB NOT NULL DEFAULT '[]'::jsonb,
    device_captured_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_inventory_units_qty CHECK (quantity > 0)
);

CREATE INDEX ix_inventory_units_client_status ON inventory_units (client_id, status);
CREATE INDEX ix_inventory_units_operation ON inventory_units (operation_id);
CREATE INDEX ix_inventory_units_location ON inventory_units (location_id);

CREATE TABLE inventory_ledger (
    id BIGSERIAL PRIMARY KEY,
    inventory_unit_id UUID NOT NULL REFERENCES inventory_units(id),
    event_type VARCHAR(30) NOT NULL CHECK (event_type IN (
        'RECEIPT', 'PUTAWAY', 'RELOCATE', 'QUARANTINE_LOCK', 'RELEASE', 'PICK', 'SHIP'
    )),
    from_location_id UUID REFERENCES locations(id),
    to_location_id UUID REFERENCES locations(id),
    quantity_delta NUMERIC(12, 3) NOT NULL,
    performed_by UUID NOT NULL REFERENCES users(id),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_inventory_ledger_created_id ON inventory_ledger (created_at DESC, id DESC);
CREATE INDEX ix_inventory_ledger_unit ON inventory_ledger (inventory_unit_id, created_at DESC, id DESC);

CREATE OR REPLACE FUNCTION prevent_inventory_ledger_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'inventory_ledger is append-only';
END;
$$;

CREATE TRIGGER inventory_ledger_no_mutation
    BEFORE UPDATE OR DELETE ON inventory_ledger
    FOR EACH ROW
    EXECUTE FUNCTION prevent_inventory_ledger_mutation();

COMMENT ON TABLE inventory_ledger IS 'Kardex append-only. El trigger rechaza UPDATE y DELETE.';

CREATE TABLE operation_documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    operation_id UUID NOT NULL REFERENCES operations(id),
    doc_type VARCHAR(25) NOT NULL CHECK (doc_type IN (
        'PACKING_LIST', 'COMMERCIAL_INVOICE', 'BOL', 'PEDIMENTO_LAYOUT', 'PEDIMENTO_RESPONSE'
    )),
    file_url TEXT NOT NULL,
    file_sha256 CHAR(64) NOT NULL,
    original_filename VARCHAR(255),
    content_type VARCHAR(100),
    thumbnail_key TEXT,
    gemini_model_used VARCHAR(50),
    extraction_status VARCHAR(20) NOT NULL DEFAULT 'PENDING' CHECK (extraction_status IN ('PENDING', 'PROCESSING', 'EXTRACTED', 'FAILED')),
    extracted_payload JSONB,
    confidence_score NUMERIC(5, 2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_documents_confidence CHECK (
        confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 100)
    )
);

CREATE INDEX ix_operation_documents_sha ON operation_documents (file_sha256);
CREATE INDEX ix_operation_documents_operation ON operation_documents (operation_id);

COMMENT ON COLUMN operation_documents.file_url IS 'Llave del objeto en MinIO. La URL firmada se emite al leer y no se guarda.';

CREATE TABLE quarantine_incidents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    operation_id UUID NOT NULL REFERENCES operations(id),
    inventory_unit_id UUID REFERENCES inventory_units(id),
    incident_type VARCHAR(40) NOT NULL,
    severity VARCHAR(15) NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'STOPPER')),
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ESCALATED', 'RESOLVED')),
    ai_orchestration_log JSONB NOT NULL DEFAULT '[]'::jsonb,
    current_escalation_level INT NOT NULL DEFAULT 1 CHECK (current_escalation_level BETWEEN 1 AND 4),
    sla_due_at TIMESTAMPTZ NOT NULL,
    resolved_by UUID REFERENCES users(id),
    resolution_notes TEXT,
    resolution_evidence_key TEXT,
    device_captured_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_quarantine_incidents_operation ON quarantine_incidents (operation_id);
CREATE INDEX ix_quarantine_incidents_due ON quarantine_incidents (status, sla_due_at);

CREATE TABLE notification_rules (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_code VARCHAR(40) NOT NULL,
    severity VARCHAR(15) NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'STOPPER')),
    target_role VARCHAR(30) NOT NULL CHECK (target_role IN ('OPERATOR', 'TEAM_LEADER', 'SUPERVISOR', 'MANAGER', 'DIRECTOR', 'CLIENT')),
    sla_minutes INT NOT NULL CHECK (sla_minutes > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (event_code, target_role)
);

CREATE TABLE idempotency_keys (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    idempotency_key UUID NOT NULL,
    user_id UUID NOT NULL REFERENCES users(id),
    request_hash CHAR(64) NOT NULL,
    state VARCHAR(12) NOT NULL CHECK (state IN ('PENDING', 'COMPLETED')),
    response_status INT NOT NULL DEFAULT 0,
    response_body JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, idempotency_key)
);
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS idempotency_keys;
DROP TABLE IF EXISTS notification_rules;
DROP TABLE IF EXISTS quarantine_incidents;
DROP TABLE IF EXISTS operation_documents;
DROP TRIGGER IF EXISTS inventory_ledger_no_mutation ON inventory_ledger;
DROP FUNCTION IF EXISTS prevent_inventory_ledger_mutation();
DROP TABLE IF EXISTS inventory_ledger;
DROP TABLE IF EXISTS inventory_units;
DROP TABLE IF EXISTS service_orders;
DROP TABLE IF EXISTS operations;
DROP TABLE IF EXISTS sku_master;
DROP TABLE IF EXISTS locations;
DROP TABLE IF EXISTS warehouse_zones;
DROP TABLE IF EXISTS yard_entries;
DROP TABLE IF EXISTS yard_rules;
DROP TABLE IF EXISTS user_permissions;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS clients;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
