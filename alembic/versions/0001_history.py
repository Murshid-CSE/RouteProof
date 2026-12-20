"""Initial history tables."""

import sqlalchemy as sa

from alembic import op

revision = "0001_history"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
    )
    op.create_table(
        "snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False
        ),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("topology", sa.JSON(), nullable=False),
        sa.UniqueConstraint("project_id", "id"),
        sa.ForeignKeyConstraint(
            ["project_id", "parent_id"], ["snapshots.project_id", "snapshots.id"]
        ),
    )
    op.create_table(
        "simulations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "snapshot_id", sa.Integer(), sa.ForeignKey("snapshots.id"), nullable=False
        ),
        sa.Column("failure", sa.JSON(), nullable=False),
        sa.Column("topology", sa.JSON(), nullable=False),
    )
    op.create_index("ix_simulations_snapshot_id", "simulations", ["snapshot_id"])
    op.create_table(
        "reports",
        sa.Column(
            "simulation_id",
            sa.Integer(),
            sa.ForeignKey("simulations.id"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column("result", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_table("simulations")
    op.drop_table("snapshots")
    op.drop_table("projects")
