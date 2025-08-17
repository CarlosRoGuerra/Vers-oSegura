from alembic import op
import sqlalchemy as sa

revision = "0002_money_lockout_audit"
down_revision = "0001_init"
branch_labels = None
depends_on = None

def upgrade():
    # Dinheiro -> Numeric(12,2)
    with op.batch_alter_table("orders") as b:
        b.alter_column("price", type_=sa.Numeric(12, 2))
    with op.batch_alter_table("commissions") as b:
        b.alter_column("amount", type_=sa.Numeric(12, 2))
        b.alter_column("percent", type_=sa.Numeric(5, 2))

    # Lockout em admins e revendedores
    for t in ("admins", "resellers"):
        op.add_column(t, sa.Column("failed_login_attempts", sa.Integer, server_default="0", nullable=False))
        op.add_column(t, sa.Column("locked_until", sa.DateTime, nullable=True))
    op.create_index("ix_admins_locked_until", "admins", ["locked_until"])
    op.create_index("ix_resellers_locked_until", "resellers", ["locked_until"])

    # Audit log
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("actor_type", sa.String(32), nullable=False),     # 'admin' | 'reseller' | 'system'
        sa.Column("actor_id", sa.String(64), nullable=True),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("target", sa.String(128), nullable=True),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("before", sa.Text, nullable=True),
        sa.Column("after", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_created", "audit_logs", ["created_at"])

def downgrade():
    op.drop_index("ix_audit_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_resellers_locked_until", table_name="resellers")
    op.drop_index("ix_admins_locked_until", table_name="admins")
    for t in ("admins", "resellers"):
        op.drop_column(t, "locked_until")
        op.drop_column(t, "failed_login_attempts")
    with op.batch_alter_table("commissions") as b:
        b.alter_column("percent", type_=sa.Float())
        b.alter_column("amount", type_=sa.Float())
    with op.batch_alter_table("orders") as b:
        b.alter_column("price", type_=sa.Float())
