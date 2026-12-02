"""allow the owner to set cost_total on invoice lines

Revision ID: 0008
Revises: 56fd162ff0fd
"""
from alembic import op

revision = "0008"
down_revision = "56fd162ff0fd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS invoice_lines_no_update")
    op.execute(
        """CREATE TRIGGER invoice_lines_guard_update BEFORE UPDATE ON invoice_lines
        WHEN NOT (OLD.invoice_id = NEW.invoice_id AND OLD.product_id IS NEW.product_id
                  AND OLD.label = NEW.label AND OLD.unit_name = NEW.unit_name
                  AND OLD.unit_qty = NEW.unit_qty AND OLD.factor = NEW.factor
                  AND OLD.base_qty = NEW.base_qty AND OLD.unit_price = NEW.unit_price
                  AND OLD.line_total = NEW.line_total
                  AND OLD.price_overridden = NEW.price_overridden)
        BEGIN SELECT RAISE(ABORT, 'only cost_total can be updated on invoice lines'); END;"""
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS invoice_lines_guard_update")