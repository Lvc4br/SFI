"""Enforce complete, purchase-scoped card reversal allocations in PostgreSQL.

Revision ID: 0042_card_purchase_reversal_integrity
Revises: 0041_card_purchase_reversals
"""
from alembic import op

revision = "0042_card_purchase_reversal_integrity"
down_revision = "0041_card_purchase_reversals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION sfi_validate_card_purchase_reversal_allocation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $function$
        DECLARE
            reversal_purchase_id uuid;
            installment_purchase_id uuid;
            installment_amount numeric(18, 2);
        BEGIN
            SELECT purchase_id
              INTO reversal_purchase_id
              FROM credit_card_purchase_reversals
             WHERE id = NEW.reversal_id
               AND user_id = NEW.user_id;

            SELECT purchase_id, amount
              INTO installment_purchase_id, installment_amount
              FROM credit_card_installments
             WHERE id = NEW.installment_id
               AND user_id = NEW.user_id
               AND invoice_id = NEW.invoice_id;

            IF reversal_purchase_id IS NULL
               OR installment_purchase_id IS NULL
               OR installment_purchase_id <> reversal_purchase_id THEN
                RAISE EXCEPTION 'Reversal allocation must reference an installment of the reversed purchase'
                    USING ERRCODE = '23514';
            END IF;

            IF NEW.amount <> installment_amount THEN
                RAISE EXCEPTION 'A full purchase reversal must allocate the complete installment amount'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END;
        $function$
    """)
    op.execute("""
        CREATE TRIGGER trg_cc_purchase_reversal_allocation_valid
        BEFORE INSERT ON credit_card_purchase_reversal_allocations
        FOR EACH ROW EXECUTE FUNCTION sfi_validate_card_purchase_reversal_allocation()
    """)
    op.execute("""
        CREATE FUNCTION sfi_validate_card_purchase_reversal_complete()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $function$
        DECLARE
            reversal_purchase_id uuid;
            reversal_amount numeric(18, 2);
            allocated_amount numeric(18, 2);
            installment_amount numeric(18, 2);
        BEGIN
            SELECT purchase_id, amount
              INTO reversal_purchase_id, reversal_amount
              FROM credit_card_purchase_reversals
             WHERE id = NEW.id
               AND user_id = NEW.user_id;

            SELECT COALESCE(SUM(amount), 0)
              INTO allocated_amount
              FROM credit_card_purchase_reversal_allocations
             WHERE reversal_id = NEW.id
               AND user_id = NEW.user_id;

            SELECT COALESCE(SUM(amount), 0)
              INTO installment_amount
              FROM credit_card_installments
             WHERE purchase_id = reversal_purchase_id
               AND user_id = NEW.user_id;

            IF allocated_amount <> reversal_amount
               OR installment_amount <> reversal_amount THEN
                RAISE EXCEPTION 'Card purchase reversal allocations must cover every original installment exactly'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NULL;
        END;
        $function$
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER trg_cc_purchase_reversal_complete
        AFTER INSERT ON credit_card_purchase_reversals
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION sfi_validate_card_purchase_reversal_complete()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_cc_purchase_reversal_complete ON credit_card_purchase_reversals")
    op.execute("DROP FUNCTION IF EXISTS sfi_validate_card_purchase_reversal_complete()")
    op.execute("DROP TRIGGER IF EXISTS trg_cc_purchase_reversal_allocation_valid ON credit_card_purchase_reversal_allocations")
    op.execute("DROP FUNCTION IF EXISTS sfi_validate_card_purchase_reversal_allocation()")
