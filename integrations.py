import base64
import hashlib
import hmac
import json
import smtplib
import urllib.parse
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, List, Optional, Tuple


def get_settings_dict(conn) -> Dict[str, str]:
    rows = conn.execute("SELECT key, value FROM site_settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


# ---------------- PayTR Virtual POS ---------------- #


def create_paytr_token(
    settings: Dict[str, str],
    merchant_oid: str,
    email: str,
    amount_tl: float,
    user_ip: str,
    user_name: str,
    base_url: str,
) -> Dict[str, str]:
    merchant_id = settings.get("paytr_merchant_id", "").strip()
    merchant_key = settings.get("paytr_merchant_key", "").strip()
    merchant_salt = settings.get("paytr_merchant_salt", "").strip()
    test_mode = settings.get("paytr_test_mode", "1").strip() or "1"

    if not (merchant_id and merchant_key and merchant_salt):
        return {
            "mode": "demo",
            "message": "PayTR API anahtarları girilmediği için test/demo modu aktif.",
        }

    payment_amount = str(int(round(amount_tl * 100)))  # Kurus
    user_basket = base64.b64encode(
        json.dumps([[f"NexaPin Bakiye ({amount_tl:.2f} TL)", f"{amount_tl:.2f}", 1]]).encode("utf-8")
    ).decode("ascii")
    no_installment = "0"
    max_installment = "0"
    currency = "TL"

    hash_str = (
        f"{merchant_id}{user_ip}{merchant_oid}{email}{payment_amount}"
        f"{user_basket}{no_installment}{max_installment}{currency}{test_mode}"
    )
    paytr_token = base64.b64encode(
        hmac.new(
            merchant_key.encode("utf-8"),
            (hash_str + merchant_salt).encode("utf-8"),
            hashlib.sha256,
        ).digest()
    ).decode("ascii")

    params = urllib.parse.urlencode(
        {
            "merchant_id": merchant_id,
            "user_ip": user_ip,
            "merchant_oid": merchant_oid,
            "email": email,
            "payment_amount": payment_amount,
            "paytr_token": paytr_token,
            "user_basket": user_basket,
            "debug_on": "1" if test_mode == "1" else "0",
            "no_installment": no_installment,
            "max_installment": max_installment,
            "user_name": user_name,
            "user_address": "Türkiye",
            "user_phone": "05000000000",
            "merchant_ok_url": f"{base_url}/cuzdan?payment=ok",
            "merchant_fail_url": f"{base_url}/cuzdan?payment=fail",
            "timeout_limit": "30",
            "currency": currency,
            "test_mode": test_mode,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://www.paytr.com/odeme/api/get-token", data=params, method="POST"
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if res.get("status") != "success":
        raise RuntimeError(res.get("reason", "PayTR token alınamadı."))
    return {
        "mode": "live",
        "token": res["token"],
        "iframe_url": f"https://www.paytr.com/odeme/guvenli/{res['token']}",
    }


def verify_paytr_callback(
    settings: Dict[str, str], merchant_oid: str, status: str, total_amount: str, received_hash: str
) -> bool:
    merchant_key = settings.get("paytr_merchant_key", "").strip()
    merchant_salt = settings.get("paytr_merchant_salt", "").strip()
    if not (merchant_key and merchant_salt):
        return False
    expected = base64.b64encode(
        hmac.new(
            merchant_key.encode("utf-8"),
            (merchant_oid + merchant_salt + status + total_amount).encode("utf-8"),
            hashlib.sha256,
        ).digest()
    ).decode("ascii")
    return hmac.compare_digest(expected, received_hash)


# ---------------- Shopier Virtual POS ---------------- #


def build_shopier_form_html(
    settings: Dict[str, str],
    order_id: str,
    amount_tl: float,
    buyer_name: str,
    buyer_email: str,
    callback_url: str,
) -> str:
    import html as html_lib
    import secrets

    api_key = settings.get("shopier_api_key", "").strip()
    api_secret = settings.get("shopier_api_secret", "").strip()
    if not (api_key and api_secret):
        raise RuntimeError("Shopier API Key ve API Secret tanımlı değil.")

    amount_str = f"{amount_tl:.2f}"
    currency = "0"  # 0 = TRY
    random_nr = str(secrets.randbelow(899999) + 100000)
    data_str = f"{random_nr}{order_id}{amount_str}{currency}"
    signature = base64.b64encode(
        hmac.new(
            api_secret.encode("utf-8"), data_str.encode("utf-8"), hashlib.sha256
        ).digest()
    ).decode("ascii")

    fields = {
        "API_key": api_key,
        "website": "1",
        "platform_order_id": order_id,
        "total_order_value": amount_str,
        "currency": currency,
        "product_name": f"NexaPin Bakiye ({amount_str} TL)",
        "buyer_name": buyer_name,
        "buyer_surname": "Müşteri",
        "buyer_email": buyer_email,
        "buyer_phone": "05000000000",
        "billing_address": "Türkiye",
        "billing_city": "İstanbul",
        "billing_country": "Türkiye",
        "billing_postcode": "34000",
        "shipping_address": "Türkiye",
        "shipping_city": "İstanbul",
        "shipping_country": "Türkiye",
        "shipping_postcode": "34000",
        "callback_url": callback_url,
        "random_nr": random_nr,
        "signature": signature,
    }
    inputs = "\n".join(
        f'<input type="hidden" name="{html_lib.escape(k)}" value="{html_lib.escape(str(v))}" />'
        for k, v in fields.items()
    )
    return f"""
    <html><body style="background:#070b14;color:#fff;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;" onload="document.getElementById('shopier_form').submit();">
      <div>Shopier güvenli ödeme sayfasına yönlendiriliyorsunuz...</div>
      <form id="shopier_form" action="https://www.shopier.com/ShowProduct/api_pay4.php" method="POST">
        {inputs}
      </form>
    </body></html>
    """


def verify_shopier_callback(
    settings: Dict[str, str],
    random_nr: str,
    platform_order_id: str,
    total_order_value: str,
    currency: str,
    received_signature: str,
) -> bool:
    api_secret = settings.get("shopier_api_secret", "").strip()
    if not api_secret:
        return False
    data_str = f"{random_nr}{platform_order_id}{total_order_value}{currency}"
    expected = base64.b64encode(
        hmac.new(
            api_secret.encode("utf-8"), data_str.encode("utf-8"), hashlib.sha256
        ).digest()
    ).decode("ascii")
    return hmac.compare_digest(expected, received_signature)


# ---------------- SMTP Email Delivery ---------------- #


def send_order_email(
    settings: Dict[str, str],
    to_email: str,
    order_code: str,
    delivered_items: List[dict],
    total_amount: float,
) -> Tuple[bool, str]:
    host = settings.get("smtp_host", "").strip()
    port = int(settings.get("smtp_port", "587") or 587)
    user = settings.get("smtp_user", "").strip()
    password = settings.get("smtp_pass", "").strip()
    site_name = settings.get("site_name", "NexaPin")

    if not (host and user and password):
        return False, "SMTP ayarları yapılandırılmamış."

    items_html = "".join(
        f"<li><strong>{it['product_title']} (x{it['quantity']})</strong><br><code>{'<br>'.join(it['keys'])}</code></li>"
        for it in delivered_items
    )
    html = f"""
    <html><body style="font-family:Arial,sans-serif;background:#0b1120;color:#f8fafc;padding:24px;">
      <div style="max-width:600px;margin:auto;background:#111827;border-radius:12px;padding:24px;border:1px solid #1f2937;">
        <h2 style="color:#a78bfa;">{site_name} — Siparişiniz Teslim Edildi!</h2>
        <p>Sipariş Kodunuz: <strong>{order_code}</strong> • Toplam: <strong>{total_amount:.2f} ₺</strong></p>
        <ul>{items_html}</ul>
        <p style="font-size:12px;color:#94a3b8;">Bizi tercih ettiğiniz için teşekkür ederiz.</p>
      </div>
    </body></html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"{site_name} — Sipariş Teslimatı (#{order_code})"
    msg["From"] = user
    msg["To"] = to_email
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP(host, port, timeout=10) as server:
        server.starttls()
        server.login(user, password)
        server.sendmail(user, [to_email], msg.as_string())
    return True, "E-posta gönderildi."


# ---------------- External Supplier API ---------------- #


def _get_reloadly_token(api_url: str, raw_key: str) -> str:
    """Supports either a direct Bearer token or 'client_id:client_secret'."""
    if ":" not in raw_key or raw_key.startswith("eyJ"):
        return raw_key
    client_id, client_secret = raw_key.split(":", 1)
    payload = json.dumps(
        {
            "client_id": client_id.strip(),
            "client_secret": client_secret.strip(),
            "grant_type": "client_credentials",
            "audience": api_url.rstrip("/"),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://auth.reloadly.com/oauth/token",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    token = res.get("access_token")
    if not token:
        raise RuntimeError("Reloadly OAuth2 token alınamadı.")
    return token


def test_supplier_connection(settings: Dict[str, str]) -> str:
    provider = settings.get("supplier_provider", "reloadly_sandbox")
    api_url = settings.get("supplier_api_url", "").strip().rstrip("/")
    api_key = settings.get("supplier_api_key", "").strip()
    if not (api_url and api_key):
        raise RuntimeError("Lütfen önce Tedarikçi API URL ve API Key / Token alanlarını doldurup kaydedin.")

    if provider == "foxreload" or "foxreload.com" in api_url:
        req = urllib.request.Request(
            f"{api_url}/api/access/me",
            headers={"X-API-Key": api_key, "Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            me = json.loads(resp.read().decode("utf-8"))
        bal_req = urllib.request.Request(
            f"{api_url}/api/access/me/balances/",
            headers={"X-API-Key": api_key, "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(bal_req, timeout=10) as bresp:
                bals = json.loads(bresp.read().decode("utf-8"))
                bal_str = f" • Bakiye: {bals}"
        except Exception:
            bal_str = ""
        return f"FoxReload bağlantısı başarılı! Hesap: {me.get('email', 'OK')}{bal_str}"

    if provider.startswith("reloadly") or "reloadly.com" in api_url:
        token = _get_reloadly_token(api_url, api_key)
        req = urllib.request.Request(
            f"{api_url}/products?size=3&page=1",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/com.reloadly.giftcards-v1+json",
            },
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        total = data.get("totalElements", len(data.get("content", [])))
        return f"Reloadly bağlantısı başarılı! Katalogda {total} ürün bulundu."

    req = urllib.request.Request(
        api_url,
        headers={"Authorization": f"Bearer {api_key}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return f"Bağlantı başarılı (HTTP {resp.status})."


def fetch_supplier_keys(
    settings: Dict[str, str],
    product_slug: str,
    quantity: int,
    supplier_product_id: str = "",
) -> List[str]:
    provider = settings.get("supplier_provider", "reloadly_sandbox")
    api_url = settings.get("supplier_api_url", "").strip().rstrip("/")
    api_key = settings.get("supplier_api_key", "").strip()
    if not (api_url and api_key):
        raise RuntimeError(
            "Tedarikçi API ayarları (URL / API Key) tanımlı değil. Admin -> Entegrasyonlar kısmından ekleyin."
        )

    if provider == "foxreload" or "foxreload.com" in api_url:
        if not supplier_product_id:
            raise RuntimeError(
                "Bu ürün için FoxReload Ürün ID (supplier_product_id) tanımlı değil."
            )
        import secrets
        import time

        headers = {
            "X-API-Key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Currency": "usd",
        }
        order_payload = json.dumps(
            {
                "items": [{"productId": supplier_product_id, "quantity": quantity}],
                "idempotencyKey": f"nx-{secrets.token_hex(6)}",
                "isMock": False,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{api_url}/api/orders/", data=order_payload, headers=headers, method="POST"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            order_data = json.loads(resp.read().decode("utf-8"))
        oid = order_data.get("id")
        if not oid:
            raise RuntimeError("FoxReload siparişi oluşturulamadı.")

        pay_req = urllib.request.Request(
            f"{api_url}/api/orders/{oid}/pay", data=b"{}", headers=headers, method="POST"
        )
        with urllib.request.urlopen(pay_req, timeout=15) as presp:
            presp.read()

        for _ in range(5):
            get_req = urllib.request.Request(
                f"{api_url}/api/orders/{oid}", headers=headers, method="GET"
            )
            with urllib.request.urlopen(get_req, timeout=10) as gresp:
                odet = json.loads(gresp.read().decode("utf-8"))
            keys = []
            for it in odet.get("items", []):
                for code in it.get("codes", []) or it.get("pins", []) or it.get("credentials", []):
                    if isinstance(code, dict):
                        keys.append(code.get("code") or code.get("pin") or json.dumps(code))
                    else:
                        keys.append(str(code))
            if len(keys) >= quantity:
                return keys[:quantity]
            time.sleep(1.2)
        raise RuntimeError(
            f"FoxReload siparişi (#{oid}) oluşturuldu ancak kodlar henüz hazır değil."
        )

    if provider.startswith("reloadly") or "reloadly.com" in api_url:
        token = _get_reloadly_token(api_url, api_key)
        raise RuntimeError(
            "Reloadly token doğrulandı; canlı sipariş için ürün slug'ını Reloadly productId ile eşleştirin."
        )

    payload = json.dumps({"product_slug": product_slug, "quantity": quantity}).encode("utf-8")
    req = urllib.request.Request(
        f"{api_url}/orders/create",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    keys = data.get("keys")
    if not isinstance(keys, list) or len(keys) < quantity:
        raise RuntimeError("Tedarikçi API beklenen sayıda kod döndürmedi.")
    return [str(k) for k in keys[:quantity]]


# ---------------- AI Product Generator ---------------- #


def _smart_local_product_ai(
    prompt_text: str, categories: List[dict], max_profit_pct: float
) -> dict:
    import re

    text = prompt_text.strip()
    lower = text.lower()

    # Extract cost or price number if present
    nums = re.findall(r"(\d+(?:[.,]\d+)?)", text)
    cost_price = 100.0
    if nums:
        # Prefer the last number (often 'alış 190 TL' or '250 TL')
        last_val = float(nums[-1].replace(",", "."))
        if last_val >= 5:
            cost_price = last_val

    sale_price = round(cost_price * (1.0 + max_profit_pct / 100.0), 2)
    old_price = round(sale_price * 1.35, 2)

    # Pick category & image based on keywords
    cat_id = categories[0]["id"] if categories else 1
    img_url = "/static/images/valorant.jpg"
    badge = "ANINDA TESLİMAT"
    guide = "Ödeme sonrası stoktan otomatik teslim edilir. İlgili platformun kod/hesap aktivasyon ekranından saniyeler içinde kullanabilirsiniz."

    if any(k in lower for k in ("gpt", "claude", "gemini", "ai", "yapay", "midjourney", "canva", "adobe")):
        for c in categories:
            if "yapay" in c["slug"] or "saas" in c["slug"]:
                cat_id = c["id"]
                break
        img_url = "/static/images/chatgpt.jpg"
        badge = "YAPAY ZEKA"
        guide = "Kişiye özel veya davet bağlantısı şeklinde anında teslim edilir. Tüm pro özellikler aktif olarak kullanıma hazırdır."
    elif any(k in lower for k in ("netflix", "spotify", "youtube", "disney", "exxen", "blutv", "abonelik")):
        for c in categories:
            if "abonelik" in c["slug"]:
                cat_id = c["id"]
                break
        img_url = "/static/images/spotify.jpg"
        badge = "FIRSAT"
        guide = "Kesintisiz ve reklamsız premium abonelik erişimi sağlar. Sipariş sonrası bilgileriniz Siparişlerim ekranında görünür."
    elif any(k in lower for k in ("windows", "office", "lisans", "key", "kaspersky", "eset", "autocad")):
        for c in categories:
            if "yazilim" in c["slug"] or "lisans" in c["slug"]:
                cat_id = c["id"]
                break
        img_url = "/static/images/windows11.jpg"
        badge = "ORİJİNAL KEY"
        guide = "Orijinal dijital ürün anahtarıdır. Ayarlar -> Etkinleştirme bölümünden çevrimiçi olarak anında aktif edebilirsiniz."
    elif any(k in lower for k in ("valorant", "vp", "pubg", "uc", "steam", "lol", "rp", "roblox", "robux", "fifa")):
        for c in categories:
            if "oyun" in c["slug"] or "epin" in c["slug"]:
                cat_id = c["id"]
                break
        img_url = "/static/images/valorant.jpg"
        badge = "ÇOK SATAN"
        guide = "7/24 otomatik stoktan anında teslim edilen orijinal EPIN kodudur. Oyun içi mağazadaki kod kullanma alanına yapıştırarak hemen aktif edebilirsiniz."

    # Clean title
    clean_title = re.sub(r"(alış|maliyet|fiyat|tl|₺)\s*\d+(?:[.,]\d+)?", "", text, flags=re.IGNORECASE).strip()
    clean_title = re.sub(r"\s{2,}", " ", clean_title).strip(" -,:.")
    if len(clean_title) < 3:
        clean_title = text[:60]
    title = clean_title[:1].upper() + clean_title[1:]

    description = (
        f"{title} — 7/24 otomatik teslimat güvencesiyle sunulmaktadır. "
        f"{guide} Herhangi bir sorunuzda Destek Merkezimizden anında yardım alabilirsiniz."
    )

    return {
        "category_id": cat_id,
        "title": title,
        "description": description,
        "cost_price": round(cost_price, 2),
        "price": sale_price,
        "old_price": old_price,
        "badge": badge,
        "image_url": img_url,
        "delivery_type": "auto",
        "source": "smart_local",
    }


def generate_product_with_ai(
    prompt_text: str,
    categories: List[dict],
    max_profit_pct: float,
    gemini_api_key: str = "",
) -> dict:
    key = gemini_api_key.strip()
    if not key:
        return _smart_local_product_ai(prompt_text, categories, max_profit_pct)

    cat_list = ", ".join(f"{c['id']}:{c['name']}" for c in categories)
    sys_prompt = (
        f"Sen bir dijital EPIN ve yazılım mağazası ürün editörüsün. "
        f"Kullanıcının kısa isteğine göre JSON formatında ürün oluştur. "
        f"Kategoriler: [{cat_list}]. "
        f"Kâr marjı en fazla %{max_profit_pct:.0f} olmalı (price <= cost_price * {1 + max_profit_pct/100:.2f}). "
        f"JSON alanları: category_id (int), title (str), description (str, Türkçe detaylı), "
        f"cost_price (float), price (float), old_price (float), badge (str)."
    )
    payload = json.dumps(
        {
            "contents": [{"parts": [{"text": f"{sys_prompt}\nİstek: {prompt_text}"}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
    ).encode("utf-8")

    try:
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        raw_txt = res["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_txt)
        local_fallback = _smart_local_product_ai(prompt_text, categories, max_profit_pct)
        cost = float(parsed.get("cost_price", local_fallback["cost_price"]))
        cap = round(cost * (1.0 + max_profit_pct / 100.0), 2)
        price = min(float(parsed.get("price", cap)), cap) if cost > 0 else float(parsed.get("price", cap))
        return {
            "category_id": int(parsed.get("category_id", local_fallback["category_id"])),
            "title": str(parsed.get("title", local_fallback["title"])),
            "description": str(parsed.get("description", local_fallback["description"])),
            "cost_price": round(cost, 2),
            "price": round(price, 2),
            "old_price": round(float(parsed.get("old_price", price * 1.3)), 2),
            "badge": str(parsed.get("badge", "ANINDA TESLİMAT")),
            "image_url": local_fallback["image_url"],
            "delivery_type": "auto",
            "source": "gemini",
        }
    except Exception:
        return _smart_local_product_ai(prompt_text, categories, max_profit_pct)
