"""Stock receipts: supplier, cost, paid or credit (never deletable).

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa
import app.models

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_receipts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("movement_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("unit_name", sa.String(length=40), nullable=True),
        sa.Column("unit_qty", app.models.DecText(), nullable=False),
        sa.Column("qty_base", app.models.DecText(), nullable=False),
        sa.Column("total_cost", app.models.DecText(), nullable=True),
        sa.Column("paid_amount", app.models.DecText(), nullable=False),
        sa.Column("pay_method", sa.String(length=10), nullable=True),
        sa.Column("debt_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("completed_by", sa.Integer(), nullable=True),
        sa.Column("completed_at", app.models.UTCDateTime(), nullable=True),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["movement_id"], ["stock_movements.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"]),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"]),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["completed_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("movement_id"),
    )
    with op.batch_alter_table("stock_receipts", schema=None) as b:
        b.create_index("ix_stock_receipts_product_id", ["product_id"], unique=False)
        b.create_index("ix_stock_receipts_created_at", ["created_at"], unique=False)
    op.execute("CREATE TRIGGER stock_receipts_no_delete BEFORE DELETE ON stock_receipts BEGIN SELECT RAISE(ABORT, 'stock_receipts cannot be deleted'); END;")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS stock_receipts_no_delete")
    op.drop_table("stock_receipts")