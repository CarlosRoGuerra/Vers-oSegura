from efipay import EfiPay
from typing import Dict, Any
import os

def get_efi() -> EfiPay:
    credentials = {
        "client_id": os.getenv("EFIPAY_CLIENT_ID"),
        "client_secret": os.getenv("EFIPAY_CLIENT_SECRET"),
        "sandbox": os.getenv("EFIPAY_SANDBOX","true").lower() == "true",
        "certificate": os.getenv("EFIPAY_CERT_PATH"),
    }
    return EfiPay(credentials)

def create_pix_charge(total_str: str, description: str) -> Dict[str, Any]:
    efi = get_efi()
    body = {
        "calendario": { "expiracao": 3600 },
        "valor": { "original": total_str },
        "chave": os.getenv("EFIPAY_PIX_KEY"),
        "solicitacaoPagador": description[:140]
    }
    charge = efi.pix_create_immediate_charge(body=body)
    txid = charge.get("txid")
    loc_id = charge.get("loc",{}).get("id")
    if not loc_id:
        raise RuntimeError(f"Resposta sem loc.id: {charge}")
    qrcode = efi.pix_generate_qrcode(params={"id": loc_id})
    return {
        "txid": txid,
        "loc_id": loc_id,
        "qrcode": qrcode.get("qrcode"),
        "imagemQrcode": qrcode.get("imagemQrcode")
    }
