from alembic import op
import sqlalchemy as sa

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("admins",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(200), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(50), nullable=False, server_default="admin"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("last_login", sa.DateTime, nullable=True),
        sa.Column("totp_secret", sa.String(64), nullable=True),
        sa.Column("twofa_enabled", sa.Boolean, server_default=sa.text("false"), nullable=False),
    )
    op.create_index("ix_admins_email", "admins", ["email"], unique=True)

    op.create_table("packages",
        sa.Column("id", sa.String(50), primary_key=True),
        sa.Column("coins", sa.Integer, nullable=False),
        sa.Column("price", sa.Float, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("sort", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table("settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.Text, nullable=False),
    )

    op.create_table("orders",
        sa.Column("order_id", sa.String(64), primary_key=True),
        sa.Column("kako_id", sa.String(50), nullable=False),
        sa.Column("open_id", sa.String(100)),
        sa.Column("package_id", sa.String(50), sa.ForeignKey("packages.id")),
        sa.Column("coins", sa.Integer, nullable=False),
        sa.Column("price", sa.Float, nullable=False),
        sa.Column("txid", sa.String(128), unique=True),
        sa.Column("status", sa.String(50), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), index=True),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime),
        sa.Column("credited_at", sa.DateTime),
        sa.Column("attempts", sa.Integer, server_default="0"),
        sa.Column("last_error", sa.Text),
        sa.Column("reseller_code", sa.String(50)),
    )
    op.create_index("ix_orders_status_created", "orders", ["status", "created_at"])

    op.create_table("resellers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(200), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("code", sa.String(50), nullable=False, unique=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("commission_percent", sa.Float),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_resellers_email", "resellers", ["email"], unique=True)
    op.create_index("ix_resellers_code", "resellers", ["code"], unique=True)

    op.create_table("commissions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("order_id", sa.String(64), unique=True, nullable=False),
        sa.Column("reseller_id", sa.Integer, sa.ForeignKey("resellers.id"), nullable=False),
        sa.Column("amount", sa.Float, nullable=False),
        sa.Column("percent", sa.Float, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

def downgrade():
    op.drop_table("commissions")
    op.drop_index("ix_resellers_code", table_name="resellers")
    op.drop_index("ix_resellers_email", table_name="resellers")
    op.drop_table("resellers")
    op.drop_index("ix_orders_status_created", table_name="orders")
    op.drop_table("orders")
    op.drop_table("settings")
    op.drop_table("packages")
    op.drop_index("ix_admins_email", table_name="admins")
    op.drop_table("admins")
