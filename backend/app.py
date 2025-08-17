import os, uuid, io, csv, secrets, hmac, hashlib, json, ipaddress, time, asyncio
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, Depends, Query
from fastapi.responses import JSONResponse, RedirectResponse, FileResponse, StreamingResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import httpx
import pyotp
import logging
from pythonjsonlogger import jsonlogger
from fastapi import status

from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

import models
from kako_client import KakoClient
from payments_efipay import create_pix_charge, get_efi
from auth_utils import hash_password, verify_password, create_token, decode_token

# -----------------------------------------------------------------------------
# Setup básico
# -----------------------------------------------------------------------------
load_dotenv()
app = FastAPI(title="Kako Recharge + EfiPay PIX — Secure")

COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
CSRF_COOKIE_NAME = os.getenv("CSRF_COOKIE_NAME", "csrf_token")
TOTP_ISSUER = os.getenv("TOTP_ISSUER", "FOX SELLER")

logger = logging.getLogger("app")
handler = logging.StreamHandler()
handler.setFormatter(jsonlogger.JsonFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
logger.setLevel(logging.INFO)
logger.addHandler(handler)

ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS or ["http://127.0.0.1:8000"],
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    allow_credentials=True,
)

def cookie_kwargs():
    return dict(httponly=True, samesite="strict", secure=COOKIE_SECURE, path="/")

def issue_csrf(response: Response) -> str:
    token = secrets.token_urlsafe(32)
    # CSRF cookie NÃO é HttpOnly para o front poder ler e enviar no header
    response.set_cookie(CSRF_COOKIE_NAME, token,
                        httponly=False, samesite="strict", secure=COOKIE_SECURE, path="/")
    return token

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

# -----------------------------------------------------------------------------
# Segurança (CSP etc.)
# -----------------------------------------------------------------------------
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        resp = await call_next(request)

        env = os.getenv("ENV", "dev").lower()

        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Permissions-Policy"] = "accelerometer=(), camera=(), geolocation=()"

        if env == "prod":
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "img-src 'self' data: https:; "
                "style-src 'self'; "
                "script-src 'self'; "
                "font-src 'self'; "
                "connect-src 'self';"
            )
        else:
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self' https:; "
                "img-src 'self' data: https:; "
                "style-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://fonts.googleapis.com; "
                "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com; "
                "font-src 'self' https://fonts.gstatic.com data:; "
                "connect-src 'self' https:; "
            )
        return resp

app.add_middleware(SecurityHeadersMiddleware)

@app.exception_handler(RateLimitExceeded)
async def ratelimit_handler(request, exc):
    return PlainTextResponse("Too Many Requests", status_code=429)

def require_csrf(request: Request):
    cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
    header = request.headers.get("X-CSRF-Token", "")
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise HTTPException(status_code=403, detail="CSRF token inválido")

# -----------------------------------------------------------------------------
# Frontend estático
# -----------------------------------------------------------------------------
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/app", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="app")

# -----------------------------------------------------------------------------
# Helpers / Webhook
# -----------------------------------------------------------------------------
def _ip_in_cidrs(ip: str, cidrs: list[str]) -> bool:
    try:
        ipaddr = ipaddress.ip_address(ip)
        for c in cidrs:
            try:
                if ipaddr in ipaddress.ip_network(c, strict=False):
                    return True
            except Exception:
                continue
        return False
    except Exception:
        return False

def _verify_hmac(headers, body_bytes: bytes):
    secret = os.getenv("WEBHOOK_HMAC_SECRET", "")
    ts = headers.get("X-Webhook-Timestamp")
    sig = headers.get("X-Webhook-Signature")
    if not ts or not sig or not secret:
        return None, None, False, False
    try:
        ts_int = int(ts)
    except Exception:
        return None, sig, False, False
    body_hash = hashlib.sha256(body_bytes).hexdigest()
    msg = f"{ts_int}.{body_hash}".encode()
    mac = hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()
    ok = hmac.compare_digest(mac, sig)
    max_skew = int(os.getenv("WEBHOOK_MAX_SKEW_SECONDS", "300"))
    skew_ok = abs(int(time.time()) - ts_int) <= max_skew
    return ts_int, sig, ok, skew_ok

def audit(request: Request, *, actor_type: str, actor_id: str|None, action: str,
          target: str|None=None, before: dict|None=None, after: dict|None=None):
    ip = request.client.host if request and request.client else None
    try:
       models.audit_log(actor_type, actor_id, action, target=target, before=before, after=after, ip=ip)
    except Exception as e:
       logger.warning("audit_fail", extra={"err": str(e), "action": action})

# -----------------------------------------------------------------------------
# SDK Kako
# -----------------------------------------------------------------------------
kako = KakoClient(os.getenv("KAKO_BASE_URL","https://api-test.kako.live"),
                  os.getenv("KAKO_APP_ID",""),
                  os.getenv("KAKO_APP_KEY",""))

# -----------------------------------------------------------------------------
# Startup único (admin default, webhook, reconciliador)
# -----------------------------------------------------------------------------
async def reconcile_loop():
    await asyncio.sleep(2)
    while True:
        try:
            rows = models.list_orders_filtered(status="waiting_pix", limit=500)
            if rows:
                efi = get_efi()
                for o in rows:
                    txid = o.get("txid")
                    if not txid:
                        continue
                    inicio = (datetime.utcnow() - timedelta(days=2)).replace(microsecond=0).isoformat() + "Z"
                    fim    = (datetime.utcnow() + timedelta(days=1)).replace(microsecond=0).isoformat() + "Z"
                    try:
                        r = efi.pix_list_received(params={"inicio": inicio, "fim": fim, "txid": txid})
                        for it in r.get("pix", []):
                            await _process_payment_by_txid(txid, it.get("valor"), it.get("endToEndId"))
                    except Exception as e:
                        logger.warning("reconcile_error", extra={"err": str(e), "txid": txid})
        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("reconcile_loop")
        await asyncio.sleep(15)

@app.on_event("startup")
def startup():
    models.init_db()
    if not models.get_admin_by_email("admin@local"):
        models.create_admin("Admin", "admin@local", hash_password("admin123"))
    public = os.getenv("WEBHOOK_PUBLIC_URL")
    if public:
        try:
            efi = get_efi()
            efi.pix_config_webhook(
                params={"chave": os.getenv("EFIPAY_PIX_KEY")},
                body={"webhookUrl": f"{public}/webhook/efipay/pix?token={os.getenv('WEBHOOK_TOKEN','')}"}
            )
            print("Webhook PIX configurado:", f"{public}/webhook/efipay/pix")
        except Exception as e:
            print("WARN: falhou ao configurar webhook:", e)
    asyncio.get_event_loop().create_task(reconcile_loop())

# -----------------------------------------------------------------------------
# Raiz
# -----------------------------------------------------------------------------
@app.get("/")
def root():
    return RedirectResponse(url="/app/")

# -----------------------------------------------------------------------------
# AUTH
# -----------------------------------------------------------------------------
class LoginBody(BaseModel):
    email: str
    password: str
    otp: str | None = None

def current_user(request: Request):
    token = request.cookies.get("session")
    data = decode_token(token) if token else None
    if not data: raise HTTPException(status_code=401, detail="Não autenticado")
    return data

def current_admin(request: Request):
    data = current_user(request)
    if data.get("role") != "admin":
        raise HTTPException(status_code=401, detail="Acesso restrito")
    return data

def admin_2fa_enforced(request: Request):
    data = current_user(request)
    if data.get("role") != "admin":
        raise HTTPException(status_code=401, detail="Acesso restrito")
    me = models.get_admin_by_email(data["email"])
    if not me:
        raise HTTPException(status_code=401, detail="Acesso restrito")
    if not me.get("twofa_enabled"):
        raise HTTPException(status_code=428, detail="2FA required")
    return data

@app.post("/api/auth/login")
@limiter.limit("5/minute")
def auth_login(b: LoginBody, response: Response, request: Request):
    email = b.email.strip().lower()

    locked, until = models.is_locked("admins", email)
    if locked:
        raise HTTPException(status_code=423, detail=f"Conta bloqueada até {until.isoformat()}")

    adm = models.get_admin_by_email(email)
    if not adm or not verify_password(b.password, adm['password_hash']):
        models.record_login_failure("admins", email)
        raise HTTPException(status_code=401, detail="Credenciais inválidas")

    # Sem 2FA ainda -> loga e obriga matrícula
    if not adm.get("twofa_enabled"):
        models.record_login_success("admins", email)
        token = create_token({"sub": str(adm['id']), "email": adm['email'], "name": adm['name'], "role":"admin"})
        response.set_cookie("session", token, **cookie_kwargs())
        csrf = issue_csrf(response)
        audit(request, actor_type="admin", actor_id=str(adm['id']), action="login_success_no2fa")
        return {
            "ok": True,
            "user": {"id": adm['id'], "name": adm['name'], "email": adm['email']},
            "csrf": csrf,
            "twofa_enroll_required": True
        }

    # Já tem 2FA -> exige OTP
    if not b.otp:
        return JSONResponse(status_code=401, content={"ok": False, "otp_required": True})

    secret = adm.get("totp_secret") or ""
    if not pyotp.TOTP(secret).verify(b.otp, valid_window=1):
        models.record_login_failure("admins", email)
        raise HTTPException(status_code=401, detail="OTP inválido")

    models.record_login_success("admins", email)
    token = create_token({"sub": str(adm['id']), "email": adm['email'], "name": adm['name'], "role":"admin"})
    response.set_cookie("session", token, **cookie_kwargs())
    csrf = issue_csrf(response)
    audit(request, actor_type="admin", actor_id=str(adm['id']), action="login_success")
    return {"ok": True, "user": {"id": adm['id'], "name": adm['name'], "email": adm['email']}, "csrf": csrf}

@app.post("/api/auth/logout")
def auth_logout(response: Response, _=Depends(require_csrf)):
    response.delete_cookie("session", path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"ok": True}

@app.get("/api/auth/me")
def auth_me(user=Depends(current_user)):
    me = models.get_admin_by_email(user["email"]) if user.get("role") == "admin" else None
    return {"ok": True, "user": {**user, "twofa_enabled": bool(me.get("twofa_enabled")) if me else None}}

# -----------------------------------------------------------------------------
# Público (loja)
# -----------------------------------------------------------------------------
@app.get("/api/packages")
def get_packages():
    return {"ok": True, "packages": models.list_packages(public_only=True)}

class ValidateRequest(BaseModel):
    kakoId: str

@app.post("/api/validate-kako-id")
async def validate_kako_id(body: ValidateRequest):
    try:
        data = await kako.userinfo(body.kakoId)
        return {"ok": True, "data": data}
    except Exception as e:
        return JSONResponse(status_code=400, content={"ok": False, "error": str(e)})

class CreateOrderRequest(BaseModel):
    kakoId: str
    packageId: str
    resellerCode: str | None = None

@app.post("/api/create-order")
@limiter.limit("30/minute")
async def create_order(body: CreateOrderRequest, request: Request):
    if models.get_setting("sales_active","1") != "1":
        raise HTTPException(status_code=403, detail="Vendas pausadas no momento.")
    pkg = models.get_package(body.packageId)
    if not pkg or int(pkg.get("active",1)) != 1:
        raise HTTPException(status_code=400, detail="Pacote inválido")
    try:
        user = await kako.userinfo(body.kakoId)
        open_id = user.get("openId")
        if not open_id: raise RuntimeError("openId não encontrado para este KakoID")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Falha ao validar KakoID: {e}")

    order_id = str(uuid.uuid4()).replace("-", "")[:24]
    total_str = f"{float(pkg['price']):.2f}"
    desc = f"Recarga {pkg['coins']} moedas - KakoID {body.kakoId} - Pedido {order_id}"
    try:
        qr = create_pix_charge(total_str, desc)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao criar cobrança PIX: {e}")

    models.create_order({
        "order_id": order_id, "kako_id": body.kakoId, "open_id": open_id,
        "package_id": body.packageId, "coins": int(pkg['coins']), "price": float(pkg['price']),
        "txid": qr.get("txid"), "status": "waiting_pix",
        "reseller_code": (body.resellerCode or "").upper() or None
    })
    return {"ok": True, "orderId": order_id, "txid": qr.get("txid"),
            "qrcode": qr.get("qrcode"), "imagemQrcode": qr.get("imagemQrcode"),
            "price": total_str, "coins": pkg['coins']}

@app.get("/api/order/{order_id}")
def get_order_status(order_id: str):
    o = models.get_order(order_id)
    if not o: raise HTTPException(status_code=404, detail="Pedido não encontrado")
    return {"ok": True, "order": o}

# -----------------------------------------------------------------------------
# Webhook PIX + helpers de rechecagem
# -----------------------------------------------------------------------------
@app.post("/webhook/efipay/pix")
@limiter.limit("60/minute")
async def efipay_pix_webhook(request: Request):
    raw = await request.body()
    ip = request.client.host if request.client else "?"
    ts_header, sig_header, hmac_ok, skew_ok = _verify_hmac(request.headers, raw)

    token_q = request.query_params.get("token")
    token_ok = (token_q == os.getenv("WEBHOOK_TOKEN"))

    cidrs = [c.strip() for c in os.getenv("WEBHOOK_ALLOWED_CIDRS", "").split(",") if c.strip()]
    ip_ok = True if not cidrs else _ip_in_cidrs(ip, cidrs)

    try:
        payload = json.loads(raw.decode() or "{}")
    except Exception:
        payload = {}
    pix_items = payload.get("pix", []) or []

    base_kwargs = dict(
        source="efipay",
        source_ip=ip,
        body_sha256=hashlib.sha256(raw).hexdigest(),
        ts_header=ts_header, sig_header=sig_header,
        token_ok=bool(token_ok), ip_ok=bool(ip_ok),
        hmac_ok=bool(hmac_ok), skew_ok=bool(skew_ok),
        payload=json.dumps(payload, ensure_ascii=False),
    )
    envelope_id = models.webhook_log_event(**base_kwargs)

    if not token_ok or not ip_ok or (ts_header and not skew_ok) or (sig_header and not hmac_ok):
        models.audit_log("system", None, "pix_webhook_block",
                         target=None, before=None,
                         after={"ip_ok":ip_ok,"token_ok":token_ok,"hmac_ok":hmac_ok,"skew_ok":skew_ok},
                         ip=ip)
        return JSONResponse({"ok": False, "blocked": True}, status_code=401)

    processed = []
    for item in pix_items:
        txid = item.get("txid")
        e2eid = item.get("endToEndId") or item.get("endToEndId".lower())
        valor = item.get("valor")
        item_id = models.webhook_log_event(txid=txid, e2eid=e2eid, **base_kwargs)

        if models.webhook_already_processed(txid, e2eid):
            processed.append({"txid": txid, "status": "duplicate"}); continue

        o = models.get_order_by_txid(txid) if txid else None
        if not o:
            processed.append({"txid": txid, "status": "unknown_txid"}); continue

        try:
            efi = get_efi()
            detail = efi.pix_detail_charge(params={"txid": txid})
            original = float(str(detail["valor"]["original"]).replace(",", "."))
            received = float(str(valor).replace(",", ".")) if valor is not None else original
        except Exception as e:
            models.update_order(o['order_id'], status="pix_detail_error", last_error=str(e))
            processed.append({"txid": txid, "status": "detail_error"}); continue

        if abs(original - float(o['price'])) > 0.01 or abs(received - float(o['price'])) > 0.01:
            models.set_status(o['order_id'], "price_mismatch",
                              f"Recebido {received} / Cobrado {original} vs Pedido {o['price']}")
            processed.append({"txid": txid, "status": "price_mismatch"}); continue

        try:
            resp = await kako.transout(o['open_id'], o['coins'], o['order_id'])
            code = resp.get("code"); status = resp.get("data",{}).get("status")
            if code == 0 and status == 2:
                models.update_order(o['order_id'], status="paid_and_recharged",
                                    last_error=None, paid_at=datetime.utcnow(),
                                    credited_at=datetime.utcnow())
                if o.get("reseller_code"):
                    rs = models.get_reseller_by_code(o["reseller_code"])
                    if rs and int(rs["active"])==1:
                        p = rs["commission_percent"]
                        if p is None:
                            try: p = float(models.get_setting("commission_global_percent","0.5"))
                            except: p = 0.5
                        amount = float(o["price"]) * (float(p)/100.0)
                        try: models.create_commission(o["order_id"], rs["id"], amount, float(p))
                        except Exception: pass
                models.webhook_mark_processed(item_id)
                processed.append({"txid": txid, "status": "credited"})
            else:
                models.update_order(o['order_id'], status="paid_but_transfer_failed", last_error=str(resp))
                processed.append({"txid": txid, "status": "transfer_failed"})
        except Exception as e:
            models.update_order(o['order_id'], status="paid_but_transfer_failed", last_error=str(e))
            processed.append({"txid": txid, "status": "exception"})

    if any(p["status"] in ("credited","transfer_failed","price_mismatch","detail_error") for p in processed):
        models.webhook_mark_processed(envelope_id)

    logger.info("pix_webhook_processed", extra={"items": processed, "ip": ip})
    return {"ok": True, "processed": processed}

# Helpers de rechecagem/polling
async def _process_payment_by_txid(txid: str, valor: str|None, e2eid: str|None):
    o = models.get_order_by_txid(txid)
    if not o:
        return {"txid": txid, "status": "unknown_txid"}
    try:
        efi = get_efi()
        detail = efi.pix_detail_charge(params={"txid": txid})
        original = float(str(detail["valor"]["original"]).replace(",", "."))
        received = float(str(valor or original).replace(",", "."))
    except Exception as e:
        models.update_order(o['order_id'], status="pix_detail_error", last_error=str(e))
        return {"txid": txid, "status": "detail_error"}
    if abs(original - float(o["price"])) > 0.01 or abs(received - float(o["price"])) > 0.01:
        models.set_status(o["order_id"], "price_mismatch",
                          f"Recebido {received} / Cobrado {original} vs Pedido {o['price']}")
        return {"txid": txid, "status": "price_mismatch"}
    try:
        resp = await kako.transout(o["open_id"], o["coins"], o["order_id"])
        code = resp.get("code"); kstatus = resp.get("data", {}).get("status")
        if code == 0 and kstatus == 2:
            models.update_order(o["order_id"], status="paid_and_recharged",
                                last_error=None, paid_at=datetime.utcnow(),
                                credited_at=datetime.utcnow())
            return {"txid": txid, "status": "credited"}
        else:
            models.update_order(o["order_id"], status="paid_but_transfer_failed",
                                last_error=str(resp))
            return {"txid": txid, "status": "transfer_failed"}
    except Exception as e:
        models.update_order(o["order_id"], status="paid_but_transfer_failed", last_error=str(e))
        return {"txid": txid, "status": "exception"}

class RecheckBody(BaseModel):
    orderId: str

@app.post("/api/order/recheck")
@limiter.limit("20/minute")
async def order_recheck(b: RecheckBody, request: Request):
    o = models.get_order(b.orderId)
    if not o:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    if o["status"] == "paid_and_recharged":
        return {"ok": True, "order": o, "already": True}
    txid = o.get("txid")
    if not txid:
        raise HTTPException(400, "Pedido não possui txid")
    try:
        efi = get_efi()
        inicio = (datetime.utcnow() - timedelta(days=1)).replace(microsecond=0).isoformat() + "Z"
        fim    = (datetime.utcnow() + timedelta(days=1)).replace(microsecond=0).isoformat() + "Z"
        r = efi.pix_list_received(params={"inicio": inicio, "fim": fim, "txid": txid})
        items = r.get("pix", [])
    except Exception as e:
        return JSONResponse(status_code=502, content={"ok": False, "error": str(e)})

    results = []
    for it in items:
        results.append(await _process_payment_by_txid(txid, it.get("valor"), it.get("endToEndId")))
    return {"ok": True, "order": models.get_order(b.orderId), "results": results}

# -----------------------------------------------------------------------------
# Páginas Admin
# -----------------------------------------------------------------------------
@app.get("/admin/login")
def admin_login_page():
    return FileResponse(FRONTEND_DIR / "admin_login.html")

@app.get("/admin")
def admin_page(request: Request, user=Depends(current_admin)):
    me = models.get_admin_by_email(user["email"])
    if not me or not me.get("twofa_enabled"):
        # redireciona para a página de matrícula 2FA
        return RedirectResponse(url="/admin/2fa-enroll", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    return FileResponse(FRONTEND_DIR / "admin.html")

@app.get("/admin/2fa-enroll")
def twofa_enroll_page(user=Depends(current_admin)):  # <- pode acessar sem 2FA (apenas logado)
    return FileResponse(FRONTEND_DIR / "admin_2fa_enroll.html")

# 2FA API
class TwoFAEnableBody(BaseModel):
    otp: str
    secret: str


@app.get("/api/admin/2fa/setup")
def twofa_setup(user=Depends(current_admin)):  # <-- trocado de admin_2fa_enforced para current_admin
    secret = pyotp.random_base32()
    otp_uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=TOTP_ISSUER)
    return {"ok": True, "secret": secret, "otpauth_uri": otp_uri}

@app.post("/api/admin/2fa/enable")
def twofa_enable(body: TwoFAEnableBody, user=Depends(current_admin)):  # <-- idem
    totp = pyotp.TOTP(body.secret)
    if not totp.verify(body.otp, valid_window=1):
        raise HTTPException(400, "OTP inválido")
    models.update_admin(int(user["sub"]), twofa_enabled=True, totp_secret=body.secret)
    return {"ok": True}

@app.post("/api/admin/2fa/disable")
def twofa_disable(user=Depends(current_admin)):  # <-- idem
    models.update_admin(int(user["sub"]), twofa_enabled=False, totp_secret=None)
    return {"ok": True}

# -----------------------------------------------------------------------------
# Admin API (protegidas por 2FA)
# -----------------------------------------------------------------------------
@app.get("/api/admin/profile")
def admin_profile(user=Depends(admin_2fa_enforced)):
    me = models.get_admin_by_email(user["email"])
    if not me: raise HTTPException(404, "Usuário não encontrado")
    safe = {k: me[k] for k in ("id","name","email","role","created_at","last_login")}
    return {"ok": True, "me": safe}

@app.get("/api/admin/summary")
def admin_summary(user=Depends(admin_2fa_enforced)):
    return {"ok": True, "stats": models.stats_summary(), "orders": models.list_orders(10)}

@app.get("/api/admin/packages")
def admin_packages(user=Depends(admin_2fa_enforced)):
    return {"ok": True, "packages": models.list_packages(public_only=False)}

class UpdatePackagesBody(BaseModel):
    packages: list

@app.put("/api/admin/packages")
def admin_update_packages(data: UpdatePackagesBody, user=Depends(admin_2fa_enforced), request: Request = ..., _=Depends(require_csrf)):
    before = {"packages": models.list_packages(public_only=False)}
    models.bulk_update_packages(data.packages)  # corrigido
    after = {"packages": models.list_packages(public_only=False)}
    audit(request, actor_type="admin", actor_id=user["sub"], action="packages_update", before=before, after=after)
    return {"ok": True}

class CreatePackageBody(BaseModel):
    id: str; coins: int; price: float; sort: int | None = 1; active: int | None = 1

@app.post("/api/admin/packages")
def admin_create_package(data: CreatePackageBody, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    if not data.id.strip(): raise HTTPException(400, "ID obrigatório")
    if data.coins <= 0 or data.price < 0: raise HTTPException(400, "Valores inválidos")
    if models.get_package(data.id): raise HTTPException(409, "Pacote já existe")
    models.create_package(data.id.strip(), data.coins, data.price, data.sort or 1, data.active or 0)
    return {"ok": True}

@app.delete("/api/admin/packages/{pid}")
def admin_delete_package(pid: str, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    if not models.get_package(pid): raise HTTPException(404, "Pacote não encontrado")
    models.delete_package(pid); return {"ok": True}

@app.post("/api/admin/toggle-sales")
def admin_toggle_sales(user=Depends(admin_2fa_enforced), request: Request = ..., _=Depends(require_csrf)):
    old = models.get_setting("sales_active","1")
    newv = "0" if old=="1" else "1"
    models.set_setting("sales_active", newv)
    audit(request, actor_type="admin", actor_id=user["sub"], action="toggle_sales", before={"sales_active":old}, after={"sales_active":newv})
    return {"ok": True, "sales_active": newv=="1"}

@app.get("/api/admin/usdbrl")
async def admin_usdbrl(user=Depends(admin_2fa_enforced)):
    urls = [
        "https://api.exchangerate.host/latest?base=USD&symbols=BRL",
        "https://economia.awesomeapi.com.br/last/USD-BRL",
    ]
    last_err = None
    for u in urls:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.get(u); r.raise_for_status(); j = r.json()
                if "rates" in j: return {"ok": True, "rate": float(j["rates"]["BRL"])}
                if "USDBRL" in j: return {"ok": True, "rate": float(j["USDBRL"]["bid"])}
        except Exception as e:
            last_err = str(e); continue
    return JSONResponse(status_code=502, content={"ok": False, "error": last_err or "rate error"})

@app.get("/api/admin/admins")
def admin_list_admins(user=Depends(admin_2fa_enforced)):
    return {"ok": True, "admins": models.list_admins()}

class AdminCreate(BaseModel):
    name: str; email: str; password: str; role: str = "admin"

@app.post("/api/admin/admins")
def admin_create_admin(data: AdminCreate, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    if models.get_admin_by_email(data.email.strip().lower()):
        raise HTTPException(409, "E-mail já utilizado")
    models.create_admin(data.name.strip(), data.email.strip().lower(), hash_password(data.password), data.role)
    return {"ok": True}

class AdminUpdate(BaseModel):
    name: str | None = None; email: str | None = None; password: str | None = None; role: str | None = None

@app.put("/api/admin/admins/{admin_id}")
def admin_update_admin(admin_id: int, data: AdminUpdate, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    target = models.get_admin_by_id(admin_id)
    if not target: raise HTTPException(404, "Admin não encontrado")
    ph = hash_password(data.password) if data.password else None
    models.update_admin(admin_id,
        name=(data.name.strip() if data.name else None),
        email=(data.email.strip().lower() if data.email else None),
        password_hash=ph, role=data.role)
    return {"ok": True}

@app.delete("/api/admin/admins/{admin_id}")
def admin_delete_admin(admin_id: int, user=Depends(admin_2fa_enforced)):
    if not models.get_admin_by_id(admin_id): raise HTTPException(404, "Admin não encontrado")
    models.delete_admin(admin_id); return {"ok": True}

# Comissão global e Revendedores
class CommissionBody(BaseModel):
    percent: float

@app.get("/api/admin/commission")
def admin_commission_get(user=Depends(admin_2fa_enforced)):
    return {"ok": True, "percent": float(models.get_setting("commission_global_percent","0.5"))}

@app.put("/api/admin/commission")
def admin_commission_set(body: CommissionBody, user=Depends(admin_2fa_enforced)):
    if body.percent < 0 or body.percent > 100: raise HTTPException(400, "percent inválido")
    models.set_setting("commission_global_percent", str(body.percent)); return {"ok": True}

class ResellerCreate(BaseModel):
    name: str; email: str; password: str; code: str; active: int = 1; commission_percent: float | None = None

class ResellerUpdate(BaseModel):
    name: str | None = None; email: str | None = None; password: str | None = None
    code: str | None = None; active: int | None = None; commission_percent: float | None = None

@app.get("/api/admin/resellers")
def admin_resellers_list(user=Depends(admin_2fa_enforced)):
    return {"ok": True, "resellers": models.list_resellers(),
            "global_percent": float(models.get_setting("commission_global_percent","0.5"))}

@app.post("/api/admin/resellers")
def admin_resellers_create(b: ResellerCreate, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    if models.get_reseller_by_email(b.email.strip().lower()): raise HTTPException(409, "Email já cadastrado")
    models.create_reseller(b.name.strip(), b.email.strip().lower(), hash_password(b.password),
                           b.code.strip().upper(), b.commission_percent, int(b.active))
    return {"ok": True}

@app.put("/api/admin/resellers/{rid}")
def admin_resellers_update(rid: int, b: ResellerUpdate, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    fields={}
    if b.name is not None: fields["name"]=b.name.strip()
    if b.email is not None: fields["email"]=b.email.strip().lower()
    if b.code is not None: fields["code"]=b.code.strip().upper()
    if b.active is not None: fields["active"]=int(b.active)
    if b.commission_percent is not None: fields["commission_percent"]=b.commission_percent
    if b.password: fields["password_hash"]=hash_password(b.password)
    models.update_reseller(rid, **fields)
    return {"ok": True}

@app.delete("/api/admin/resellers/{rid}")
def admin_resellers_delete(rid: int, user=Depends(admin_2fa_enforced), _=Depends(require_csrf)):
    if not models.get_reseller_by_id(rid): raise HTTPException(404, "Revendedor não encontrado")
    models.delete_reseller(rid); return {"ok": True}

# Pedidos: filtro & export
@app.get("/api/admin/orders")
def admin_orders(status: str = Query("all"), date_from: str | None = None, date_to: str | None = None, user=Depends(admin_2fa_enforced)):
    rows = models.list_orders_filtered(status=status, date_from=date_from, date_to=date_to, limit=5000)
    return {"ok": True, "orders": rows}

@app.get("/api/admin/orders/export")
def admin_orders_export(status: str = Query("all"), date_from: str | None = None, date_to: str | None = None, user=Depends(admin_2fa_enforced)):
    rows = models.list_orders_filtered(status=status, date_from=date_from, date_to=date_to, limit=50000)
    buf = io.StringIO(newline=""); w = csv.writer(buf)
    w.writerow(["order_id","kako_id","open_id","package_id","coins","price","status","created_at","updated_at","txid","reseller_code","last_error"])
    for o in rows:
        w.writerow([o.get("order_id"),o.get("kako_id"),o.get("open_id"),o.get("package_id"),o.get("coins"),o.get("price"),
                    o.get("status"),o.get("created_at"),o.get("updated_at"),o.get("txid"),o.get("reseller_code") or "", (o.get("last_error") or "")[:200]])
    buf.seek(0)
    filename = f"orders_{status}_{(date_from or 'all')}_{(date_to or 'all')}.csv".replace(":","-")
    return StreamingResponse(
    iter([buf.read()]),
    media_type="text/csv",
    headers={"Content-Disposition": f'attachment; filename="{filename}"'}
)

# -----------------------------------------------------------------------------
# Revendedor (páginas & API)
# -----------------------------------------------------------------------------
@app.get("/reseller/login")
def reseller_login_page():
    return FileResponse(FRONTEND_DIR / "reseller_login.html")

def current_reseller(request: Request):
    token = request.cookies.get("res_session")
    data = decode_token(token) if token else None
    if not data: raise HTTPException(401, "Não autenticado")
    r = models.get_reseller_by_email(data.get("email",""))
    if not r: raise HTTPException(401, "Não autenticado")
    return r

@app.get("/reseller")
def reseller_page(res=Depends(current_reseller)):
    return FileResponse(FRONTEND_DIR / "reseller.html")

class ResellerLogin(BaseModel):
    email: str; password: str

@app.post("/api/reseller/login")
@limiter.limit("5/minute")
def reseller_login(b: ResellerLogin, response: Response, request: Request):
    email = b.email.strip().lower()
    locked, until = models.is_locked("resellers", email)
    if locked:
        raise HTTPException(status_code=423, detail=f"Conta bloqueada até {until.isoformat()}")
    r = models.get_reseller_auth_by_email(email)
    if not r or int(r.get("active",1)) != 1 or not verify_password(b.password, r["password_hash"]):
        models.record_login_failure("resellers", email)
        raise HTTPException(401, "Credenciais inválidas")
    models.record_login_success("resellers", email)
    tok = create_token({"email": r["email"], "role": "reseller"})
    response.set_cookie("res_session", tok, **cookie_kwargs())
    audit(request, actor_type="reseller", actor_id=str(r["id"]), action="login_success")
    return {"ok": True, "reseller": {"id": r["id"], "name": r["name"], "code": r["code"]}}

@app.post("/api/reseller/logout")
def reseller_logout(response: Response):
    response.delete_cookie("res_session", path="/"); return {"ok": True}

@app.get("/api/reseller/summary")
def reseller_summary_api(res=Depends(current_reseller)):
    s = models.reseller_summary(res["id"], res["code"])
    link = f"{os.getenv('WEBHOOK_PUBLIC_URL','').rstrip('/') or ''}/?ref={res['code']}"
    origin = link or ""
    return {"ok": True, "reseller": {"name": res["name"], "code": res["code"]}, "summary": s, "link": origin or ""}

@app.get("/api/reseller/commissions")
def reseller_commissions(date_from: str|None=None, date_to: str|None=None, res=Depends(current_reseller)):
    rows = models.list_commissions(res["id"], date_from=date_from, date_to=date_to)
    return {"ok": True, "items": rows}

# -----------------------------------------------------------------------------
# DSR / Privacy
# -----------------------------------------------------------------------------
class DsrExportBody(BaseModel):
    kakoId: str

class DsrDeleteBody(BaseModel):
    kakoId: str
    reason: str | None = None

@app.post("/api/dsr/export")
def dsr_export(b: DsrExportBody, user=Depends(admin_2fa_enforced)):
    rows = models.export_user_by_kako_id(b.kakoId)
    audit(None, actor_type="admin", actor_id=user["sub"], action="dsr_export", target=b.kakoId)
    return {"ok": True, "items": rows}

@app.post("/api/dsr/delete")
def dsr_delete(b: DsrDeleteBody, user=Depends(admin_2fa_enforced)):
    res = models.anonymize_user_by_kako_id(b.kakoId)
    audit(None, actor_type="admin", actor_id=user["sub"], action="dsr_anonymize", target=b.kakoId, after=res)
    return {"ok": True, "result": res}

@app.get("/privacy")
def privacy():
    return JSONResponse({
        "name":"FOX SELLER",
        "purpose":"Venda de moedas Kako por meio de PIX.",
        "data_collected":["KakoID","OpenID (Kako)","E-mails de admins/revendedores","Logs de auditoria"],
        "processing_basis":"Execução de contrato; legítimo interesse; cumprimento de obrigação legal.",
        "retention":"Pedidos e transações: 5 anos (exigências fiscais). Demais dados: minimização e anonimização sob solicitação.",
        "dsr_endpoints":{ "export":"/api/dsr/export", "delete":"/api/dsr/delete" }
    })