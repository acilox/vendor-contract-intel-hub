"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01 00:00:00

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---------------- tenants / users ----------------
    op.create_table(
        "tenants",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("slug", name="uq_tenants_slug"),
    )
    op.create_index("ix_tenants_slug", "tenants", ["slug"])

    user_role = pg.ENUM("owner", "admin", "reviewer", "viewer", name="user_role", create_type=True)
    user_role.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "users",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False, server_default="reviewer"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),
    )
    op.create_index("ix_users_tenant_id", "users", ["tenant_id"])
    op.create_index("ix_users_email", "users", ["email"])

    # ---------------- vendor profiles ----------------
    vendor_status = pg.ENUM(
        "prospect", "onboarding", "active", "on_hold", "suspended", "offboarded",
        name="vendor_status", create_type=True,
    )
    vendor_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "vendor_profiles",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("legal_name", sa.String(255), nullable=False),
        sa.Column("aliases", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("tin", sa.String(32), nullable=True),
        sa.Column("country", sa.String(2), nullable=True),
        sa.Column("status", vendor_status, nullable=False, server_default="prospect"),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("risk_band", sa.String(10), nullable=True),
        sa.Column("owner_email", sa.String(320), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "tin", name="uq_vendor_profiles_tenant_tin"),
    )
    op.create_index("ix_vendor_profiles_tenant_id", "vendor_profiles", ["tenant_id"])
    op.create_index("ix_vendor_profiles_legal_name", "vendor_profiles", ["legal_name"])
    op.create_index("ix_vendor_profiles_tin", "vendor_profiles", ["tin"])
    op.create_index("ix_vendor_profiles_status", "vendor_profiles", ["status"])

    # ---------------- documents / versions / classifications ----------------
    doc_status = pg.ENUM(
        "received", "parsed", "classified", "extracted", "validated", "decided",
        "auto_approved", "needs_review", "quarantined", "held", "rejected", "finalized",
        name="document_status", create_type=True,
    )
    doc_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "documents",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vendor_id", pg.UUID(as_uuid=True), sa.ForeignKey("vendor_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("source_channel", sa.String(40), nullable=False, server_default="upload"),
        sa.Column("status", doc_status, nullable=False, server_default="received"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "content_sha256", name="uq_documents_tenant_sha"),
    )
    op.create_index("ix_documents_tenant_id", "documents", ["tenant_id"])
    op.create_index("ix_documents_vendor_id", "documents", ["vendor_id"])
    op.create_index("ix_documents_content_sha256", "documents", ["content_sha256"])
    op.create_index("ix_documents_status", "documents", ["status"])

    op.create_table(
        "document_versions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", pg.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("parser_version", sa.String(40), nullable=False, server_default="v1"),
        sa.Column("classifier_version", sa.String(40), nullable=False, server_default="v1"),
        sa.Column("extractor_version", sa.String(40), nullable=False, server_default="v1"),
        sa.Column("schema_version_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("policy_version_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("model_provider", sa.String(40), nullable=True),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("page_texts", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("document_id", "version_number", name="uq_doc_versions_doc_ver"),
    )
    op.create_index("ix_document_versions_document_id", "document_versions", ["document_id"])

    op.create_table(
        "document_classifications",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_version_id", pg.UUID(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doc_type", sa.String(64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("alternatives", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("classifier", sa.String(64), nullable=False, server_default="heuristic"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_document_classifications_document_version_id", "document_classifications", ["document_version_id"])
    op.create_index("ix_document_classifications_doc_type", "document_classifications", ["doc_type"])

    # ---------------- extractions + evidence ----------------
    extraction_status = pg.ENUM("pending", "running", "succeeded", "failed", name="extraction_status", create_type=True)
    extraction_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "extractions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_version_id", pg.UUID(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("schema_name", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False, server_default="mock"),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("prompt_version", sa.String(40), nullable=True),
        sa.Column("status", extraction_status, nullable=False, server_default="pending"),
        sa.Column("fields", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("field_confidence", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("completeness", sa.Float(), nullable=False, server_default="0"),
        sa.Column("average_field_confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_extractions_document_version_id", "extractions", ["document_version_id"])
    op.create_index("ix_extractions_schema_name", "extractions", ["schema_name"])
    op.create_index("ix_extractions_status", "extractions", ["status"])

    op.create_table(
        "evidence_spans",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("extraction_id", pg.UUID(as_uuid=True), sa.ForeignKey("extractions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_path", sa.String(255), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("bbox", pg.JSONB(), nullable=True),
        sa.Column("text_snippet", sa.Text(), nullable=True),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_evidence_spans_extraction_id", "evidence_spans", ["extraction_id"])
    op.create_index("ix_evidence_spans_field_path", "evidence_spans", ["field_path"])

    # ---------------- validation / risk ----------------
    validation_severity = pg.ENUM("info", "warn", "error", name="validation_severity", create_type=True)
    validation_severity.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "validation_results",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("extraction_id", pg.UUID(as_uuid=True), sa.ForeignKey("extractions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_id", sa.String(120), nullable=False),
        sa.Column("field_path", sa.String(255), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("severity", validation_severity, nullable=False, server_default="error"),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("details", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_validation_results_extraction_id", "validation_results", ["extraction_id"])
    op.create_index("ix_validation_results_passed", "validation_results", ["passed"])

    op.create_table(
        "risk_scores",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_version_id", pg.UUID(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("band", sa.String(10), nullable=False, server_default="low"),
        sa.Column("factors", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_risk_scores_document_version_id", "risk_scores", ["document_version_id"])
    op.create_index("ix_risk_scores_band", "risk_scores", ["band"])

    # ---------------- decisions / reviews ----------------
    decision_action = pg.ENUM(
        "auto_approve", "needs_review", "quarantine", "hold", "reject",
        name="decision_action", create_type=True,
    )
    decision_action.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "decisions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_version_id", pg.UUID(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", decision_action, nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("risk_band", sa.String(10), nullable=False, server_default="low"),
        sa.Column("matched_policy_id", sa.String(120), nullable=True),
        sa.Column("policy_version_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("model_provider", sa.String(40), nullable=True),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("metadata", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_decisions_tenant_id", "decisions", ["tenant_id"])
    op.create_index("ix_decisions_document_version_id", "decisions", ["document_version_id"])
    op.create_index("ix_decisions_action", "decisions", ["action"])
    op.create_index("ix_decisions_matched_policy_id", "decisions", ["matched_policy_id"])

    review_task_status = pg.ENUM(
        "open", "in_progress", "approved", "rejected", "sent_back",
        name="review_task_status", create_type=True,
    )
    review_task_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "review_tasks",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision_id", pg.UUID(as_uuid=True), sa.ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_version_id", pg.UUID(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", review_task_status, nullable=False, server_default="open"),
        sa.Column("assigned_to", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_review_tasks_tenant_id", "review_tasks", ["tenant_id"])
    op.create_index("ix_review_tasks_decision_id", "review_tasks", ["decision_id"])
    op.create_index("ix_review_tasks_document_version_id", "review_tasks", ["document_version_id"])
    op.create_index("ix_review_tasks_status", "review_tasks", ["status"])
    op.create_index("ix_review_tasks_priority", "review_tasks", ["priority"])

    review_action_type = pg.ENUM(
        "assign", "edit_field", "approve", "reject", "send_back", "comment",
        name="review_action_type", create_type=True,
    )
    review_action_type.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "review_actions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("task_id", pg.UUID(as_uuid=True), sa.ForeignKey("review_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_email", sa.String(320), nullable=True),
        sa.Column("action_type", review_action_type, nullable=False),
        sa.Column("field_path", sa.String(255), nullable=True),
        sa.Column("before_value", pg.JSONB(), nullable=True),
        sa.Column("after_value", pg.JSONB(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_review_actions_task_id", "review_actions", ["task_id"])
    op.create_index("ix_review_actions_action_type", "review_actions", ["action_type"])

    # ---------------- policy + doctype registries ----------------
    op.create_table(
        "policy_definitions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "name", name="uq_policies_tenant_name"),
    )
    op.create_index("ix_policy_definitions_tenant_id", "policy_definitions", ["tenant_id"])

    op.create_table(
        "policy_versions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("definition_id", pg.UUID(as_uuid=True), sa.ForeignKey("policy_definitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("yaml_source", sa.Text(), nullable=False),
        sa.Column("parsed_rules", pg.JSONB(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("definition_id", "version_number", name="uq_policy_versions_def_ver"),
    )
    op.create_index("ix_policy_versions_definition_id", "policy_versions", ["definition_id"])

    op.create_table(
        "doctype_schemas",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doc_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "doc_type", name="uq_doctype_schemas_tenant_type"),
    )
    op.create_index("ix_doctype_schemas_tenant_id", "doctype_schemas", ["tenant_id"])

    op.create_table(
        "doctype_schema_versions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("definition_id", pg.UUID(as_uuid=True), sa.ForeignKey("doctype_schemas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("yaml_source", sa.Text(), nullable=False),
        sa.Column("field_descriptors", pg.JSONB(), nullable=False),
        sa.Column("validation_rules", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("definition_id", "version_number", name="uq_doctype_schema_versions_def_ver"),
    )
    op.create_index("ix_doctype_schema_versions_definition_id", "doctype_schema_versions", ["definition_id"])

    # ---------------- audit + connector accounts ----------------
    op.create_table(
        "audit_logs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_type", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.String(120), nullable=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("target_type", sa.String(64), nullable=True),
        sa.Column("target_id", sa.String(120), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("before_state", pg.JSONB(), nullable=True),
        sa.Column("after_state", pg.JSONB(), nullable=True),
        sa.Column("metadata", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_tenant_id", "audit_logs", ["tenant_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    op.create_table(
        "connector_accounts",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", pg.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("public_metadata", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "provider", "name", name="uq_connector_accounts_tenant_provider_name"),
    )
    op.create_index("ix_connector_accounts_tenant_id", "connector_accounts", ["tenant_id"])
    op.create_index("ix_connector_accounts_provider", "connector_accounts", ["provider"])


def downgrade() -> None:
    op.drop_table("connector_accounts")
    op.drop_table("audit_logs")
    op.drop_table("doctype_schema_versions")
    op.drop_table("doctype_schemas")
    op.drop_table("policy_versions")
    op.drop_table("policy_definitions")
    op.drop_table("review_actions")
    op.drop_table("review_tasks")
    op.drop_table("decisions")
    op.drop_table("risk_scores")
    op.drop_table("validation_results")
    op.drop_table("evidence_spans")
    op.drop_table("extractions")
    op.drop_table("document_classifications")
    op.drop_table("document_versions")
    op.drop_table("documents")
    op.drop_table("vendor_profiles")
    op.drop_table("users")
    op.drop_table("tenants")
    for type_name in (
        "review_action_type",
        "review_task_status",
        "decision_action",
        "validation_severity",
        "extraction_status",
        "document_status",
        "vendor_status",
        "user_role",
    ):
        op.execute(f"DROP TYPE IF EXISTS {type_name}")
