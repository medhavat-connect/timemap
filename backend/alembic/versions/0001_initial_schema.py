"""Initial Timemap schema across MySQL 8.0+ and PostgreSQL 15+.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-08 00:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID_CHAR36 = sa.Uuid(as_uuid=True, native_uuid=False)
UTC_DATETIME = sa.DateTime(timezone=False)


def upgrade() -> None:
    # 1. system_license
    op.create_table(
        "system_license",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("license_key", sa.Text(), nullable=False),
        sa.Column("client_name", sa.String(length=150), nullable=False),
        sa.Column("max_users", sa.Integer(), nullable=False),
        sa.Column("bound_host", sa.String(length=255), nullable=True),
        sa.Column("expires_at", UTC_DATETIME, nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("activated_at", UTC_DATETIME, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_system_license"),
    )

    # 2. system_settings
    op.create_table(
        "system_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.String(length=150), nullable=False),
        sa.Column(
            "cycle_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'FORTNIGHT'"),
        ),
        sa.Column(
            "daily_max_hours",
            sa.Numeric(precision=4, scale=2),
            nullable=False,
            server_default=sa.text("8.00"),
        ),
        sa.Column(
            "weekly_target_hours",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default=sa.text("40.00"),
        ),
        sa.Column(
            "overtime_allowed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "max_daily_hard_cap",
            sa.Numeric(precision=4, scale=2),
            nullable=False,
            server_default=sa.text("16.00"),
        ),
        sa.Column(
            "submission_deadline_day",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'FRIDAY'"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_system_settings"),
    )

    # 3. roles
    op.create_table(
        "roles",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column(
            "is_system_role",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )

    # 4. users
    op.create_table(
        "users",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("employee_code", sa.String(length=30), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=180), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role_id", UUID_CHAR36, nullable=False),
        sa.Column("manager_id", UUID_CHAR36, nullable=True),
        sa.Column(
            "is_super_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.Column("updated_at", UTC_DATETIME, nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_users_role_id_roles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"],
            ["users.id"],
            name="fk_users_manager_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("employee_code", name="uq_users_employee_code"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role_is_active", "users", ["role_id", "is_active"])
    op.create_index("ix_users_manager_id", "users", ["manager_id"])

    # 5. projects
    op.create_table(
        "projects",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("client_name", sa.String(length=120), nullable=True),
        sa.Column(
            "is_billable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
        sa.UniqueConstraint("code", name="uq_projects_code"),
    )
    op.create_index("ix_projects_status_billable", "projects", ["status", "is_billable"])

    # 6. project_assignments
    op.create_table(
        "project_assignments",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("user_id", UUID_CHAR36, nullable=False),
        sa.Column("project_id", UUID_CHAR36, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_project_assignments_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_project_assignments_project_id_projects",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_project_assignments"),
        sa.UniqueConstraint(
            "user_id", "project_id", name="uq_project_assignments_user_project"
        ),
    )
    op.create_index(
        "ix_project_assignments_project_id", "project_assignments", ["project_id"]
    )

    # 7. timesheets
    op.create_table(
        "timesheets",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("user_id", UUID_CHAR36, nullable=False),
        sa.Column("period_code", sa.String(length=20), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("week_end_date", sa.Date(), nullable=False),
        sa.Column(
            "total_hours",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "status",
            sa.String(length=25),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("adjustment_comment", sa.Text(), nullable=True),
        sa.Column("submitted_at", UTC_DATETIME, nullable=True),
        sa.Column("approved_by", UUID_CHAR36, nullable=True),
        sa.Column("approved_at", UTC_DATETIME, nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_timesheets_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name="fk_timesheets_approved_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_timesheets"),
        sa.UniqueConstraint(
            "user_id", "week_start_date", name="uq_timesheets_user_week_start"
        ),
    )
    op.create_index(
        "ix_timesheets_status_week_start",
        "timesheets",
        ["status", "week_start_date"],
    )

    # 8. timesheet_entries
    op.create_table(
        "timesheet_entries",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("timesheet_id", UUID_CHAR36, nullable=False),
        sa.Column("project_id", UUID_CHAR36, nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("hours", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("task_note", sa.String(length=255), nullable=True),
        sa.CheckConstraint(
            "hours >= 0 AND hours <= 24",
            name="ck_timesheet_entries_hours_between_0_and_24",
        ),
        sa.ForeignKeyConstraint(
            ["timesheet_id"],
            ["timesheets.id"],
            name="fk_timesheet_entries_timesheet_id_timesheets",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_timesheet_entries_project_id_projects",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_timesheet_entries"),
        sa.UniqueConstraint(
            "timesheet_id",
            "project_id",
            "work_date",
            name="uq_timesheet_entries_sheet_project_date",
        ),
    )
    op.create_index(
        "ix_timesheet_entries_project_work_date",
        "timesheet_entries",
        ["project_id", "work_date"],
    )

    # 9. leave_balances
    op.create_table(
        "leave_balances",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("user_id", UUID_CHAR36, nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column(
            "annual_days",
            sa.Numeric(precision=4, scale=1),
            nullable=False,
            server_default=sa.text("0.0"),
        ),
        sa.Column(
            "casual_days",
            sa.Numeric(precision=4, scale=1),
            nullable=False,
            server_default=sa.text("0.0"),
        ),
        sa.Column(
            "sick_days",
            sa.Numeric(precision=4, scale=1),
            nullable=False,
            server_default=sa.text("0.0"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_leave_balances_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_leave_balances"),
        sa.UniqueConstraint("user_id", "year", name="uq_leave_balances_user_year"),
    )

    # 10. leave_requests
    op.create_table(
        "leave_requests",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("user_id", UUID_CHAR36, nullable=False),
        sa.Column("leave_type", sa.String(length=20), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("total_days", sa.Numeric(precision=4, scale=1), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column("reviewed_by", UUID_CHAR36, nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_leave_requests_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name="fk_leave_requests_reviewed_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_leave_requests"),
    )
    op.create_index(
        "ix_leave_requests_user_status_dates",
        "leave_requests",
        ["user_id", "status", "start_date", "end_date"],
    )

    # 11. holidays
    op.create_table(
        "holidays",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "is_optional",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_holidays"),
        sa.UniqueConstraint("holiday_date", name="uq_holidays_holiday_date"),
    )

    # 12. api_keys
    op.create_table(
        "api_keys",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("key_prefix", sa.String(length=12), nullable=False),
        sa.Column("key_hash", sa.String(length=255), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("last_used_at", UTC_DATETIME, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_api_keys"),
    )
    op.create_index("ix_api_keys_prefix_active", "api_keys", ["key_prefix", "is_active"])

    # 13. webhook_subscriptions
    op.create_table(
        "webhook_subscriptions",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("target_url", sa.String(length=500), nullable=False),
        sa.Column("secret_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_webhook_subscriptions"),
    )
    op.create_index(
        "ix_webhook_subscriptions_event_active",
        "webhook_subscriptions",
        ["event_type", "is_active"],
    )

    # 14. audit_logs
    op.create_table(
        "audit_logs",
        sa.Column("id", UUID_CHAR36, nullable=False),
        sa.Column("actor_id", UUID_CHAR36, nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", UUID_CHAR36, nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("payload_diff", sa.JSON(), nullable=False),
        sa.Column("created_at", UTC_DATETIME, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])
    op.create_index(
        "ix_audit_logs_actor_created", "audit_logs", ["actor_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_audit_logs_actor_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index(
        "ix_webhook_subscriptions_event_active", table_name="webhook_subscriptions"
    )
    op.drop_table("webhook_subscriptions")

    op.drop_index("ix_api_keys_prefix_active", table_name="api_keys")
    op.drop_table("api_keys")

    op.drop_table("holidays")

    op.drop_index("ix_leave_requests_user_status_dates", table_name="leave_requests")
    op.drop_table("leave_requests")

    op.drop_table("leave_balances")

    op.drop_index(
        "ix_timesheet_entries_project_work_date", table_name="timesheet_entries"
    )
    op.drop_table("timesheet_entries")

    op.drop_index("ix_timesheets_status_week_start", table_name="timesheets")
    op.drop_table("timesheets")

    op.drop_index(
        "ix_project_assignments_project_id", table_name="project_assignments"
    )
    op.drop_table("project_assignments")

    op.drop_index("ix_projects_status_billable", table_name="projects")
    op.drop_table("projects")

    op.drop_index("ix_users_manager_id", table_name="users")
    op.drop_index("ix_users_role_is_active", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")

    op.drop_table("roles")
    op.drop_table("system_settings")
    op.drop_table("system_license")
