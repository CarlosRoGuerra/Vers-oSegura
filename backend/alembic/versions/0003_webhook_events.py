from alembic import op
import sqlalchemy as sa

revision = "0003_webhook_events"
down_revision = "0002_money_lockout_audit"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source", sa.String(32), nullable=False, server_default="efipay"),
        sa.Column("txid", sa.String(128), nullable=True, index=True),
        sa.Column("e2eid", sa.String(128), nullable=True, index=True),
        sa.Column("received_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.Column("source_ip", sa.String(64), nullable=True),
        sa.Column("body_sha256", sa.String(64), nullable=True),
        sa.Column("ts_header", sa.BigInteger, nullable=True),
        sa.Column("sig_header", sa.String(256), nullable=True),
        sa.Column("token_ok", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("ip_ok", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("hmac_ok", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("skew_ok", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("processed", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("payload", sa.Text, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
    )
    op.create_index("ix_webhook_events_txid", "webhook_events", ["txid"])
    op.create_index("ix_webhook_events_e2eid", "webhook_events", ["e2eid"])

def downgrade():
    op.drop_index("ix_webhook_events_e2eid", table_name="webhook_events")
    op.drop_index("ix_webhook_events_txid", table_name="webhook_events")
    op.drop_table("webhook_events")
