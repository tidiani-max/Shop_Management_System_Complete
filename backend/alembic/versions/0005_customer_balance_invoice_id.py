from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("customer_balance_entries", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "invoice_id",
                sa.Integer(),
                sa.ForeignKey("invoices.id", name="fk_customer_balance_entries_invoice_id"),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("customer_balance_entries", schema=None) as batch_op:
        batch_op.drop_constraint("fk_customer_balance_entries_invoice_id", type_="foreignkey")
        batch_op.drop_column("invoice_id")
