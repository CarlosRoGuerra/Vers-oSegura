# models.py
from __future__ import annotations

import os
import json
import hashlib
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional
from decimal import Decimal                     # <— novo
from sqlalchemy import (
    create_engine, String, Integer, Float, Boolean, Text, BigInteger,
    DateTime, UniqueConstraint, Index, func, select, ForeignKey, Numeric   # <— Numeric já aqui
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

# ---------------------------------------------------------------------
# Config / Engine
# ---------------------------------------------------------------------
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root:@127.0.0.1:3306/kako?charset=utf8mb4"
)

# pool_pre_ping evita conexões mortas; echo=False para não poluir logs
engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------
# Tabelas
# ---------------------------------------------------------------------
class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(50), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # 2FA
    totp_secret: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    twofa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Rate limiting / lockout
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    actor_type: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[Optional[str]] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(128))
    target: Mapped[Optional[str]] = mapped_column(String(128))
    ip: Mapped[Optional[str]] = mapped_column(String(64))
    before: Mapped[Optional[str]] = mapped_column(Text)
    after: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(32), default="efipay")
    txid: Mapped[Optional[str]] = mapped_column(String(128), index=True)
    e2eid: Mapped[Optional[str]] = mapped_column(String(128), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    source_ip: Mapped[Optional[str]] = mapped_column(String(64))
    body_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    ts_header: Mapped[Optional[int]] = mapped_column(BigInteger)
    sig_header: Mapped[Optional[str]] = mapped_column(String(256))
    token_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    ip_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    hmac_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    skew_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    payload: Mapped[Optional[str]] = mapped_column(Text)
    error: Mapped[Optional[str]] = mapped_column(Text)



class Package(Base):
    __tablename__ = "packages"
    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    coins: Mapped[int] = mapped_column(Integer)
    # de Float -> Numeric(12,2)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))                  # <— alterado
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Order(Base):
    __tablename__ = "orders"
    order_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kako_id: Mapped[str] = mapped_column(String(50), index=True)
    open_id: Mapped[Optional[str]] = mapped_column(String(100))
    package_id: Mapped[str] = mapped_column(String(50), ForeignKey("packages.id"))
    coins: Mapped[int] = mapped_column(Integer)
    # de Float -> Numeric(12,2)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))                  # <— alterado
    txid: Mapped[Optional[str]] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(50), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    credited_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[Optional[str]] = mapped_column(Text)
    reseller_code: Mapped[Optional[str]] = mapped_column(String(50), index=True)

class Reseller(Base):
    __tablename__ = "resellers"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # comissão configurável do revendedor: percent (0–100) com 2 casas
    commission_percent: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), nullable=True)   # <— alterado
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Commission(Base):
    __tablename__ = "commissions"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(64), unique=True)
    reseller_id: Mapped[int] = mapped_column(Integer, ForeignKey("resellers.id"))
    # valores monetários: amount com 2 casas
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))                 # <— alterado
    # percent (0–100) com 2 casas
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))                 # <— alterado
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# índice auxiliar para consultas por status + data
Index("ix_orders_status_created", Order.status, Order.created_at)


# ---------------------------------------------------------------------
# Seed inicial (somente DEV). Em produção use Alembic.
# ---------------------------------------------------------------------
DEFAULT_PACKAGES = [
    {"id": "5k",   "coins":    5000,  "price": 3.05,   "active": True, "sort": 1},
    {"id": "10k",  "coins":   10000,  "price": 6.00,   "active": True, "sort": 2},
    {"id": "50k",  "coins":   50000,  "price": 28.00,  "active": True, "sort": 3},
    {"id": "100k", "coins":  100000,  "price": 54.00,  "active": True, "sort": 4},
    {"id": "300k", "coins":  300000,  "price": 159.00, "active": True, "sort": 5},
    {"id": "500k", "coins":  500000,  "price": 264.00, "active": True, "sort": 6},
    {"id": "1m",   "coins": 1000000,  "price": 525.00, "active": True, "sort": 7},
    {"id": "2m",   "coins": 2000000,  "price": 1050.00, "active": True, "sort": 8},
    {"id": "3m",   "coins": 3000000,  "price": 1575.00, "active": True, "sort": 9},
    {"id": "5m",   "coins": 5000000,  "price": 2625.00, "active": True, "sort": 10},
    {"id": "10m",  "coins":10000000,  "price": 5250.00, "active": True, "sort": 11},
]


def init_db():
    """Cria o schema em DEV; em PROD use Alembic."""
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        # settings padrão
        if not s.get(Setting, "sales_active"):
            s.add(Setting(key="sales_active", value="1"))
        if not s.get(Setting, "commission_global_percent"):
            s.add(Setting(key="commission_global_percent", value="0.5"))

        # pacotes
        existing = s.execute(select(Package.id)).scalars().all()
        if not existing:
            for p in DEFAULT_PACKAGES:
                s.add(Package(**p))

        # admin default (DEV)
        from auth_utils import hash_password
        admin = s.execute(select(Admin).where(Admin.email == "admin@local")).scalar_one_or_none()
        if not admin:
            s.add(Admin(name="Admin", email="admin@local",
                        password_hash=hash_password("admin123")))
        s.commit()


# ---------------------------------------------------------------------
# Helpers / Settings
# ---------------------------------------------------------------------
def get_setting(key: str, default: str = "") -> str:
    with Session(engine) as s:
        row = s.get(Setting, key)
        return row.value if row else default


def set_setting(key: str, value: str) -> None:
    with Session(engine) as s:
        row = s.get(Setting, key)
        if row:
            row.value = value
        else:
            s.add(Setting(key=key, value=value))
        s.commit()


# ---------------------------------------------------------------------
# Admins
# ---------------------------------------------------------------------
def create_admin(name: str, email: str, password_hash: str, role: str = 'admin'):
    with Session(engine) as s:
        s.add(Admin(name=name, email=email, password_hash=password_hash, role=role))
        s.commit()


def get_admin_by_email(email: str) -> Optional[Dict[str, Any]]:
    with Session(engine) as s:
        a = s.execute(select(Admin).where(Admin.email == email)).scalar_one_or_none()
        return a.__dict__ if a else None


def get_admin_by_id(admin_id: int) -> Optional[Dict[str, Any]]:
    with Session(engine) as s:
        a = s.get(Admin, admin_id)
        return a.__dict__ if a else None


def list_admins() -> List[Dict[str, Any]]:
    with Session(engine) as s:
        rows = s.execute(select(Admin).order_by(Admin.id.asc())).scalars().all()
        return [_safe_admin_dict(r) for r in rows]


def _safe_admin_dict(a: Admin) -> Dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "email": a.email,
        "role": a.role,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "last_login": a.last_login.isoformat() if a.last_login else None,
        "twofa_enabled": a.twofa_enabled,
    }


def update_admin_login_time(admin_id: int):
    with Session(engine) as s:
        a = s.get(Admin, admin_id)
        if a:
            a.last_login = datetime.utcnow()
            s.commit()


def update_admin(admin_id: int, *, name=None, email=None, password_hash=None,
                 role=None, twofa_enabled=None, totp_secret=None):
    with Session(engine) as s:
        a = s.get(Admin, admin_id)
        if not a:
            return
        if name is not None:
            a.name = name
        if email is not None:
            a.email = email
        if password_hash is not None:
            a.password_hash = password_hash
        if role is not None:
            a.role = role
        if twofa_enabled is not None:
            a.twofa_enabled = bool(twofa_enabled)
        if totp_secret is not None:
            a.totp_secret = totp_secret
        s.commit()


def delete_admin(admin_id: int):
    with Session(engine) as s:
        a = s.get(Admin, admin_id)
        if a:
            s.delete(a)
            s.commit()


# ---------------------------------------------------------------------
# Auditoria
# ---------------------------------------------------------------------
def audit_log(actor_type: str, actor_id: str | None, action: str, *,
              target: str | None = None, before: dict | None = None,
              after: dict | None = None, ip: str | None = None):
    with Session(engine) as s:
        s.add(AuditLog(
            actor_type=actor_type,
            actor_id=str(actor_id) if actor_id is not None else None,
            action=action, target=target, ip=ip,
            before=json.dumps(before or {}, ensure_ascii=False),
            after=json.dumps(after or {}, ensure_ascii=False),
        ))
        s.commit()


# ---------------------------------------------------------------------
# Lockout helpers
# ---------------------------------------------------------------------
def _lock_for(attempts: int) -> timedelta:
    # backoff exponencial simples: 5m, 10m, 20m, máx. 60m (a partir de 5 falhas)
    mins = min(5 * (2 ** max(0, attempts - 5)), 60) if attempts >= 5 else 0
    return timedelta(minutes=mins)

# --- helper p/ serializar Decimal no JSON (evita erro "not JSON serializable") ---
def _to_float(x):
    return float(x) if x is not None else None

def record_login_failure(table: str, email: str):
    with Session(engine) as s:
        if table == "admins":
            row = s.execute(select(Admin).where(Admin.email == email)).scalar_one_or_none()
        else:
            row = s.execute(select(Reseller).where(Reseller.email == email)).scalar_one_or_none()
        if not row:
            return
        row.failed_login_attempts = (row.failed_login_attempts or 0) + 1
        backoff = _lock_for(row.failed_login_attempts)
        row.locked_until = (datetime.utcnow() + backoff) if backoff.total_seconds() else None
        s.commit()


def record_login_success(table: str, email: str):
    with Session(engine) as s:
        if table == "admins":
            row = s.execute(select(Admin).where(Admin.email == email)).scalar_one_or_none()
        else:
            row = s.execute(select(Reseller).where(Reseller.email == email)).scalar_one_or_none()
        if not row:
            return
        row.failed_login_attempts = 0
        row.locked_until = None
        if table == "admins":
            row.last_login = datetime.utcnow()
        s.commit()


def is_locked(table: str, email: str) -> tuple[bool, Optional[datetime]]:
    with Session(engine) as s:
        if table == "admins":
            row = s.execute(select(Admin).where(Admin.email == email)).scalar_one_or_none()
        else:
            row = s.execute(select(Reseller).where(Reseller.email == email)).scalar_one_or_none()
        if not row:
            return False, None
        if row.locked_until and datetime.utcnow() < row.locked_until:
            return True, row.locked_until
        return False, None


# ---------------------------------------------------------------------
# Resellers
# ---------------------------------------------------------------------
def create_reseller(name: str, email: str, password_hash: str, code: str,
                    commission_percent: float | None, active: int = 1):
    with Session(engine) as s:
        s.add(Reseller(
            name=name,
            email=email,
            password_hash=password_hash,
            code=code.upper(),
            commission_percent=commission_percent,
            active=bool(active),
        ))
        s.commit()


def list_resellers():
    with Session(engine) as s:
        rows = s.execute(select(Reseller).order_by(Reseller.id.desc())).scalars().all()
        return [res_to_dict(r) for r in rows]


def res_to_dict(r: Reseller) -> Dict[str, Any]:
    return {
        "id": r.id, "name": r.name, "email": r.email, "code": r.code,
        "active": int(bool(r.active)),
        "commission_percent": float(r.commission_percent) if r.commission_percent is not None else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def get_reseller_by_email(email: str):
    with Session(engine) as s:
        r = s.execute(select(Reseller).where(Reseller.email == email)).scalar_one_or_none()
        return res_to_dict(r) if r else None


def get_reseller_auth_by_email(email: str):
    """Campos necessários para autenticação (inclui password_hash)."""
    with Session(engine) as s:
        r = s.execute(select(Reseller).where(Reseller.email == email)).scalar_one_or_none()
        if not r:
            return None
        return {
            "id": r.id,
            "name": r.name,
            "email": r.email,
            "code": r.code,
            "password_hash": r.password_hash,
            "active": int(bool(r.active)),
        }


def get_reseller_by_code(code: str):
    with Session(engine) as s:
        r = s.execute(select(Reseller).where(Reseller.code == code.upper())).scalar_one_or_none()
        return res_to_dict(r) if r else None


def get_reseller_by_id(rid: int):
    with Session(engine) as s:
        r = s.get(Reseller, rid)
        return res_to_dict(r) if r else None


def update_reseller(rid: int, **fields):
    with Session(engine) as s:
        r = s.get(Reseller, rid)
        if not r:
            return
        for k, v in fields.items():
            if k == "password_hash":
                setattr(r, "password_hash", v)
            elif hasattr(r, k):
                setattr(r, k, v)
        s.commit()


def delete_reseller(rid: int):
    with Session(engine) as s:
        r = s.get(Reseller, rid)
        if r:
            s.delete(r)
            s.commit()


# ---------------------------------------------------------------------
# Commissions
# ---------------------------------------------------------------------


def list_commissions(reseller_id: int, date_from: str | None = None, date_to: str | None = None):
    with Session(engine) as s:
        q = select(Commission).where(Commission.reseller_id == reseller_id)
        if date_from:
            q = q.where(func.date(Commission.created_at) >= date_from)
        if date_to:
            q = q.where(func.date(Commission.created_at) <= date_to)
        q = q.order_by(Commission.created_at.desc())
        rows = s.execute(q).scalars().all()
        return [{
            "order_id": c.order_id,
            "reseller_id": c.reseller_id,
            "amount": float(c.amount) if c.amount is not None else 0.0,
            "percent": float(c.percent) if c.percent is not None else 0.0,
            "created_at": c.created_at.isoformat() if c.created_at else None
        } for c in rows]


def reseller_summary(reseller_id: int, code: str):
    with Session(engine) as s:
        today = date.today()
        first_this = date(today.year, today.month, 1)
        first_prev = date(today.year - 1, 12, 1) if today.month == 1 else date(today.year, today.month - 1, 1)
        last_prev = first_this - timedelta(days=1)

        last_month = s.scalar(
            select(func.coalesce(func.sum(Commission.amount), 0.0))
            .where(
                Commission.reseller_id == reseller_id,
                func.date(Commission.created_at).between(first_prev, last_prev)
            )
        ) or 0.0

        total_orders = s.scalar(
            select(func.count()).select_from(Order)
            .where(Order.reseller_code == code, Order.status == "paid_and_recharged")
        ) or 0

        return {"last_month": float(last_month), "total_orders": int(total_orders)}


# ---------------------------------------------------------------------
# Packages (CRUD)
# ---------------------------------------------------------------------
def list_packages(public_only: bool = False) -> List[Dict[str, Any]]:
    with Session(engine) as s:
        q = select(Package).order_by(Package.sort.asc(), Package.coins.asc())
        if public_only:
            q = q.where(Package.active.is_(True))
        rows = s.execute(q).scalars().all()
        return [pkg_to_dict(r) for r in rows]


# --- Serializadores (garantir float no JSON) ---

def pkg_to_dict(p: Package) -> Dict[str,Any]:
    return {
        "id": p.id,
        "coins": p.coins,
        "price": _to_float(p.price),                # <— agora float seguro
        "active": int(bool(p.active)),
        "sort": p.sort,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None
    }

def order_to_dict(o: Order) -> Dict[str,Any]:
    dt = lambda x: x.isoformat() if x else None
    return {
        "order_id": o.order_id, "kako_id": o.kako_id, "open_id": o.open_id, "package_id": o.package_id,
        "coins": o.coins, "price": _to_float(o.price),                      # <— agora float seguro
        "txid": o.txid, "status": o.status,
        "created_at": dt(o.created_at), "updated_at": dt(o.updated_at),
        "paid_at": dt(o.paid_at), "credited_at": dt(o.credited_at),
        "attempts": o.attempts, "last_error": o.last_error, "reseller_code": o.reseller_code
    }

def res_to_dict(r: Reseller) -> Dict[str,Any]:
    return {
        "id": r.id, "name": r.name, "email": r.email, "code": r.code, "active": int(bool(r.active)),
        "commission_percent": _to_float(r.commission_percent),               # <— float ou None
        "created_at": r.created_at.isoformat() if r.created_at else None
    }


def get_package(package_id: str) -> Optional[Dict[str, Any]]:
    with Session(engine) as s:
        p = s.get(Package, package_id)
        return pkg_to_dict(p) if p else None


# --- Escrita p/ DB usando Decimal para precisão ---

def bulk_update_packages(items: List[Dict[str,Any]]):
    from decimal import Decimal, InvalidOperation
    with Session(engine) as s:
        now = datetime.utcnow()
        for x in items:
            p = s.get(Package, x["id"])
            if not p: 
                continue
            # converte preço para Decimal(12,2)
            try:
                p.price = Decimal(str(x["price"]))
            except Exception:
                p.price = Decimal("0.00")
            p.active = bool(int(x.get("active",1)))
            p.sort = int(x.get("sort",1))
            p.updated_at = now
        s.commit()

def create_package(id: str, coins: int, price: float, sort: int = 1, active: int = 1):
    from decimal import Decimal
    with Session(engine) as s:
        s.add(Package(
            id=id, coins=coins,
            price=Decimal(str(price)),                    # <— Decimal
            sort=sort, active=bool(active)
        ))
        s.commit()

def create_commission(order_id: str, reseller_id: int, amount: float, percent: float):
    from decimal import Decimal
    with Session(engine) as s:
        s.add(Commission(
            order_id=order_id, reseller_id=reseller_id,
            amount=Decimal(str(amount)),                 # <— Decimal(12,2)
            percent=Decimal(str(percent))               # <— Numeric(5,2)
        ))
        s.commit()


def delete_package(id: str):
    with Session(engine) as s:
        p = s.get(Package, id)
        if p:
            s.delete(p)
            s.commit()


# ---------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------
def create_order(data: Dict[str, Any]):
    with Session(engine) as s:
        o = Order(
            order_id=data["order_id"],
            kako_id=data["kako_id"],
            open_id=data.get("open_id"),
            package_id=data["package_id"],
            coins=data["coins"],
            price=float(data["price"]),
            txid=data.get("txid"),
            status=data.get("status", "pending"),
            reseller_code=data.get("reseller_code"),
        )
        s.add(o)
        s.commit()


def update_order(order_id: str, **fields):
    if not fields:
        return
    with Session(engine) as s:
        o = s.get(Order, order_id)
        if not o:
            return
        for k, v in fields.items():
            setattr(o, k, v)
        o.updated_at = datetime.utcnow()
        s.commit()


def set_status(order_id: str, status: str, last_error: Optional[str] = None):
    update_order(order_id, status=status, last_error=last_error)


def get_order(order_id: str) -> Optional[Dict[str, Any]]:
    with Session(engine) as s:
        o = s.get(Order, order_id)
        return order_to_dict(o) if o else None


def get_order_by_txid(txid: str) -> Optional[Dict[str, Any]]:
    with Session(engine) as s:
        o = s.execute(select(Order).where(Order.txid == txid)).scalar_one_or_none()
        return order_to_dict(o) if o else None


def list_orders(limit: int = 100) -> List[Dict[str, Any]]:
    with Session(engine) as s:
        rows = s.execute(select(Order).order_by(Order.created_at.desc()).limit(limit)).scalars().all()
        return [order_to_dict(r) for r in rows]


def list_orders_filtered(status: Optional[str] = None, date_from: Optional[str] = None,
                         date_to: Optional[str] = None, limit: int = 1000):
    with Session(engine) as s:
        q = select(Order)
        if status and status.lower() != "all":
            q = q.where(Order.status == status)
        if date_from:
            q = q.where(func.date(Order.created_at) >= date_from)
        if date_to:
            q = q.where(func.date(Order.created_at) <= date_to)
        q = q.order_by(Order.created_at.desc()).limit(limit)
        rows = s.execute(q).scalars().all()
        return [order_to_dict(r) for r in rows]


def order_to_dict(o: Order) -> Dict[str, Any]:
    dt = lambda x: x.isoformat() if x else None
    return {
        "order_id": o.order_id,
        "kako_id": o.kako_id,
        "open_id": o.open_id,
        "package_id": o.package_id,
        "coins": o.coins,
        "price": float(o.price) if o.price is not None else 0.0,
        "txid": o.txid,
        "status": o.status,
        "created_at": dt(o.created_at),
        "updated_at": dt(o.updated_at),
        "paid_at": dt(o.paid_at),
        "credited_at": dt(o.credited_at),
        "attempts": o.attempts,
        "last_error": o.last_error,
        "reseller_code": o.reseller_code,
    }


# ---------------------------------------------------------------------
# Estatísticas
# ---------------------------------------------------------------------
def stats_summary():
    with Session(engine) as s:
        total_orders = s.scalar(select(func.count()).select_from(Order)) or 0

        paid_orders, revenue, coins = s.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Order.price), 0.0),
                func.coalesce(func.sum(Order.coins), 0),
            ).where(Order.status == "paid_and_recharged")
        ).first() or (0, 0.0, 0)

        # últimos 30 dias
        last30 = s.execute(
            select(
                func.date(Order.updated_at).label("day"),
                func.coalesce(func.sum(Order.price), 0.0).label("revenue"),
                func.count().label("orders"),
            )
            .where(
                Order.status == "paid_and_recharged",
                Order.updated_at >= datetime.utcnow() - timedelta(days=30),
            )
            .group_by(func.date(Order.updated_at))
            .order_by(func.date(Order.updated_at))
        ).all()

        # hoje
        today_row = s.execute(
            select(func.count(), func.coalesce(func.sum(Order.price), 0.0))
            .where(
                Order.status == "paid_and_recharged",
                func.date(Order.updated_at) == func.current_date(),
            )
        ).first() or (0, 0.0)

        # mês corrente
        month_row = s.execute(
            select(func.count(), func.coalesce(func.sum(Order.price), 0.0))
            .where(
                Order.status == "paid_and_recharged",
                func.extract("year", Order.updated_at) == func.extract("year", func.now()),
                func.extract("month", Order.updated_at) == func.extract("month", func.now()),
            )
        ).first() or (0, 0.0)

        return {
            "total_orders": int(total_orders),
            "paid_orders": int(paid_orders or 0),
            "revenue_paid": float(revenue or 0.0),
            "coins_paid": int(coins or 0),
            "last30d": [{"day": str(d), "revenue": float(r), "orders": int(c)} for d, r, c in last30],
            "today": {"orders": int(today_row[0]), "revenue": float(today_row[1])},
            "month": {"orders": int(month_row[0]), "revenue": float(month_row[1])},
            "sales_active": get_setting("sales_active", "1") == "1",
        }
