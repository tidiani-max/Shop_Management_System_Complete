from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "supplier_debts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("receipt_id", sa.Integer(), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name="fk_supplier_debts_supplier_id"),
        sa.ForeignKeyConstraint(["receipt_id"], ["stock_receipts.id"], name="fk_supplier_debts_receipt_id"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_supplier_debts_supplier_id", "supplier_debts", ["supplier_id"])

    op.create_table(
        "supplier_payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("supplier_debt_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("method", sa.String(length=30), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["supplier_debt_id"], ["supplier_debts.id"], name="fk_supplier_payments_supplier_debt_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_supplier_payments_user_id"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_supplier_payments_supplier_debt_id", "supplier_payments", ["supplier_debt_id"])


def downgrade() -> None:
    op.drop_index("ix_supplier_payments_supplier_debt_id", table_name="supplier_payments")
    op.drop_table("supplier_payments")
    op.drop_index("ix_supplier_debts_supplier_id", table_name="supplier_debts")
    op.drop_table("supplier_debts")
