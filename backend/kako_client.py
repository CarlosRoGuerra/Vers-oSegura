import time, hmac, hashlib, json
from typing import Dict, Any, Optional
import httpx

class KakoClient:
    def __init__(self, base_url, app_id, app_key):
        self.base = base_url.rstrip("/")
        self.app_id = app_id
        self.app_key = app_key.encode()

    def _make_signed(self, path: str, body: dict):
        ts = str(int(time.time()))
        # JSON compactado – precisa ser o MESMO que iremos enviar
        body_str = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        elements = [
            f"appId={self.app_id}",
            f"timestamp={ts}",
            f"path={path}",
            f"body={body_str}",
        ]
        elements.sort()
        sign_content = "&".join(elements)
        sign = hmac.new(self.app_key, sign_content.encode(), hashlib.sha256).hexdigest()
        headers = {
            "X-App-Id": self.app_id,
            "X-Timestamp": ts,
            "X-Sign": sign,
            "Content-Type": "application/json",
        }
        return headers, body_str, sign_content

    async def _post(self, path: str, body: dict):
        headers, body_str, _ = self._make_signed(path, body)
        url = self.base + path
        async with httpx.AsyncClient(timeout=10) as client:
            # ENVIE O MESMO body_str QUE FOI ASSINADO (NÃO use json=body!)
            r = await client.post(url, headers=headers, content=body_str.encode("utf-8"))
            r.raise_for_status()
            return r.json()

    # --- APIs ---
    async def userinfo_raw(self, kako_id: str):
        path = "/api/v1/seller/api/userinfo"
        body = {"userId": str(kako_id)}
        return await self._post(path, body)

    async def userinfo(self, kako_id: str):
        j = await self.userinfo_raw(kako_id)
        if j.get("code") != 0:
            raise RuntimeError(f"Kako API error {j.get('code')}: {j.get('msg')}")
        return j["data"]

    # (Opcional) diagnóstico para comparar assinatura/corpo
    async def diag_userinfo(self, kako_id: str):
        path = "/api/v1/seller/api/userinfo"
        body = {"userId": str(kako_id)}
        headers, body_str, sign_content = self._make_signed(path, body)
        url = self.base + path
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(url, headers=headers, content=body_str.encode("utf-8"))
        return {
            "status": r.status_code,
            "resp": r.text,
            "url": url,
            "headers": headers,
            "body_str": body_str,
            "sign_content": sign_content,
        }


    async def transout(self, open_id: str, amount: int, order_id: str) -> Dict[str,Any]:
        return await self._post("/api/v1/seller/api/transout", {"openId": open_id, "amount": int(amount), "orderId": order_id})

    async def transqry(self, order_id: str) -> Dict[str,Any]:
        return await self._post("/api/v1/seller/api/transqry", {"orderId": order_id})
