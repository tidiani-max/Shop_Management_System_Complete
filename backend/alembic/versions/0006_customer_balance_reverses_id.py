from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("customer_balance_entries", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "reverses_id",
                sa.Integer(),
                sa.ForeignKey(
                    "customer_balance_entries.id",
                    name="fk_customer_balance_entries_reverses_id",
                ),
                nullable=True,
            )
        )

    op.execute(
        """
        CREATE TRIGGER IF NOT EXISTS customer_balance_entries_no_update
        BEFORE UPDATE ON customer_balance_entries
        BEGIN
            SELECT RAISE(ABORT, 'customer_balance_entries is append-only');
        END;
        """
    )
    op.execute(
        """
        CREATE TRIGGER IF NOT EXISTS customer_balance_entries_no_delete
        BEFORE DELETE ON customer_balance_entries
        BEGIN
            SELECT RAISE(ABORT, 'customer_balance_entries is append-only');
        END;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS customer_balance_entries_no_update")
    op.execute("DROP TRIGGER IF EXISTS customer_balance_entries_no_delete")
    with op.batch_alter_table("customer_balance_entries", schema=None) as batch_op:
        batch_op.drop_constraint("fk_customer_balance_entries_reverses_id", type_="foreignkey")
        batch_op.drop_column("reverses_id")
