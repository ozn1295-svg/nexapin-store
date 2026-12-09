import json
import os
import re
import secrets
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from auth import (
    ADMIN_ROLES,
    create_token,
    get_current_user,
    hash_password,
    require_admin,
    require_super_admin,
    verify_password,
)
from database import get_db, init_db, utc_now
from integrations import (
    build_shopier_form_html,
    create_paytr_token,
    fetch_supplier_keys,
    generate_product_with_ai,
    get_settings_dict,
    send_order_email,
    test_supplier_connection,
    verify_paytr_callback,
    verify_shopier_callback,
)
from seed import seed_blog_posts, seed_demo_data, seed_finance_defaults

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

app = FastAPI(title="NexaPin Digital Store API", version="1.0.0")


@app.on_event("startup")
async def on_startup() -> None:
    import asyncio

    init_db()
    seed_demo_data()
    seed_blog_posts()
    seed_finance_defaults()
    asyncio.create_task(_foxreload_auto_sync_loop())


async def _foxreload_auto_sync_loop() -> None:
    import asyncio

    while True:
        await asyncio.sleep(1800)  # Every 30 minutes
        try:
            _run_foxreload_sync_internal()
        except Exception:
            pass


def _run_foxreload_sync_internal() -> int:
    import urllib.parse
    import urllib.request

    conn = get_db()
    s = get_settings_dict(conn)
    api_url = s.get("supplier_api_url", "").strip().rstrip("/") or "https://public-api.foxreload.com"
    api_key = s.get("supplier_api_key", "").strip()
    if not api_key or "foxreload" not in (s.get("supplier_provider", "") + api_url):
        conn.close()
        return 0

    usd_try = 36.0
    max_pct = min(float(s.get("max_profit_pct", "25") or 25), 30.0)
    mapping = {
        "steam-20-usd": "Steam Wallet 20",
        "chatgpt-plus-1-ay": "ChatGPT Plus",
        "spotify-premium-3-ay": "Spotify Gift Card",
        "windows-11-pro-key": "Windows 11",
        "valorant-1450-vp": "Valorant",
    }
    updated = 0
    for slug, q in mapping.items():
        try:
            url = f"{api_url}/api/products/search?query={urllib.parse.quote(q)}&withStockOnly=true&limit=1"
            req = urllib.request.Request(
                url,
                headers={"X-API-Key": api_key, "X-Currency": "usd", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                items = json.loads(r.read().decode("utf-8"))
            if items:
                it = items[0]
                usd_price = float(it.get("price") or 0)
                if usd_price > 0:
                    cost_tl = round(usd_price * usd_try, 2)
                    sale_tl = round(cost_tl * (1.0 + max_pct / 100.0), 2)
                    old_tl = round(sale_tl * 1.25, 2)
                    conn.execute(
                        "UPDATE products SET cost_price = ?, price = ?, old_price = ?, supplier_product_id = ? WHERE slug = ?",
                        (cost_tl, sale_tl, old_tl, it.get("id", ""), slug),
                    )
                    updated += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return updated


def slugify(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = text.translate(tr_map).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    return cleaned or secrets.token_hex(4)


def get_client_ip(request: Request) -> str:
    cf_ip = request.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def log_activity(
    actor_username: str,
    action: str,
    detail: str,
    ip_address: str = "127.0.0.1",
    user_agent: str = "",
) -> None:
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO activity_logs (actor_username, action, detail, ip_address, user_agent, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (actor_username, action, detail, ip_address, user_agent[:180], utc_now()),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


# ---------------- Pydantic Models ---------------- #


class RegisterIn(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)


class LoginIn(BaseModel):
    login: str
    password: str


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(..., ge=1, le=50)


class CheckoutIn(BaseModel):
    items: List[CartItemIn]
    coupon_code: Optional[str] = None


class CouponValidateIn(BaseModel):
    code: str


class DepositIn(BaseModel):
    amount: float = Field(..., ge=10.0, le=50000.0)
    payment_method: str
    note: Optional[str] = ""


class SavedCardIn(BaseModel):
    card_alias: Optional[str] = ""
    card_holder: str = Field(..., min_length=2, max_length=80)
    card_number: str = Field(..., min_length=12, max_length=24)
    exp_date: str = Field(..., min_length=4, max_length=7)


class TicketCreateIn(BaseModel):
    subject: str = Field(..., min_length=4, max_length=150)
    priority: str = Field("normal")
    message: str = Field(..., min_length=5, max_length=2000)


class TicketReplyIn(BaseModel):
    message: str = Field(..., min_length=2, max_length=2000)


class ProductIn(BaseModel):
    category_id: int
    title: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=5)
    price: float = Field(..., gt=0)
    old_price: Optional[float] = None
    cost_price: float = Field(0.0, ge=0)
    badge: Optional[str] = None
    image_url: Optional[str] = ""
    delivery_type: str = "auto"
    is_active: int = 1


class BulkKeysIn(BaseModel):
    keys_text: str


class CategoryIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    icon: str = "gamepad-2"
    sort_order: int = 0


class CouponIn(BaseModel):
    code: str = Field(..., min_length=3, max_length=30)
    discount_percent: int = Field(..., ge=1, le=90)
    max_uses: int = Field(100, ge=1)


class BalanceAdjustIn(BaseModel):
    amount: float
    note: str = "Yönetici bakiye düzenlemesi"


class SettingsUpdateIn(BaseModel):
    settings: dict


class BlogPostIn(BaseModel):
    title: str = Field(..., min_length=4, max_length=160)
    summary: str = Field(..., min_length=10, max_length=350)
    content: str = Field(..., min_length=15)
    cover_image: Optional[str] = ""
    category: str = "Rehber"
    is_published: int = 1


class ExpenseIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    category: str = "Genel"
    amount: float = Field(..., gt=0)
    note: Optional[str] = ""


# ---------------- Public Storefront ---------------- #


ACTIVE_VISITORS: dict = {}


@app.get("/api/store/config")
def get_store_config(request: Request):
    import time as _t

    ip = get_client_ip(request)
    now_ts = _t.time()
    ACTIVE_VISITORS[ip] = now_ts
    # Prune visitors inactive > 10 minutes
    for k in [k for k, v in ACTIVE_VISITORS.items() if now_ts - v > 600]:
        ACTIVE_VISITORS.pop(k, None)

    conn = get_db()
    rows = conn.execute("SELECT key, value FROM site_settings").fetchall()
    public_keys = {
        "site_name",
        "site_tagline",
        "announcement",
        "currency",
        "support_email",
        "site_favicon",
        "iban_info",
        "paytr_enabled",
    }
    settings = {r["key"]: r["value"] for r in rows if r["key"] in public_keys}
    categories = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, slug, icon, sort_order FROM categories ORDER BY sort_order ASC, id ASC"
        ).fetchall()
    ]
    total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    total_products = conn.execute(
        "SELECT COUNT(*) FROM products WHERE is_active = 1"
    ).fetchone()[0]
    total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    conn.close()
    return {
        "settings": settings,
        "categories": categories,
        "stats": {
            "total_orders": total_orders,
            "total_products": total_products,
            "total_users": total_users,
            "live_visitors": len(ACTIVE_VISITORS),
            "instant_rate": "%99.8",
        },
    }


@app.get("/api/products")
def list_products(
    category: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
):
    conn = get_db()
    sql = """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug,
        CASE
            WHEN p.delivery_type = 'auto' THEN (
                SELECT COUNT(*) FROM product_keys k WHERE k.product_id = p.id AND k.is_sold = 0
            )
            ELSE 999
        END AS stock_count
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.is_active = 1
    """
    params: list = []
    if category and category != "all":
        sql += " AND c.slug = ?"
        params.append(category)
    if q:
        sql += " AND (LOWER(p.title) LIKE ? OR LOWER(p.description) LIKE ?)"
        term = f"%{q.strip().lower()}%"
        params.extend([term, term])

    sql += " ORDER BY p.sales_count DESC, p.id DESC"
    products = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return {"products": products}


@app.get("/api/products/{slug}")
def get_product_detail(slug: str):
    conn = get_db()
    prod = conn.execute(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug,
        CASE
            WHEN p.delivery_type = 'auto' THEN (
                SELECT COUNT(*) FROM product_keys k WHERE k.product_id = p.id AND k.is_sold = 0
            )
            ELSE 999
        END AS stock_count
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.slug = ? AND p.is_active = 1
        """,
        (slug,),
    ).fetchone()
    if not prod:
        conn.close()
        raise HTTPException(status_code=404, detail="Ürün bulunamadı.")
    related = [
        dict(r)
        for r in conn.execute(
            """
            SELECT p.*, c.name AS category_name,
            CASE
                WHEN p.delivery_type = 'auto' THEN (
                    SELECT COUNT(*) FROM product_keys k WHERE k.product_id = p.id AND k.is_sold = 0
                )
                ELSE 999
            END AS stock_count
            FROM products p
            JOIN categories c ON c.id = p.category_id
            WHERE p.category_id = ? AND p.id != ? AND p.is_active = 1
            ORDER BY p.sales_count DESC LIMIT 3
            """,
            (prod["category_id"], prod["id"]),
        ).fetchall()
    ]
    conn.close()
    return {"product": dict(prod), "related": related}


@app.post("/api/coupons/validate")
def validate_coupon(data: CouponValidateIn):
    code = data.code.strip().upper()
    conn = get_db()
    coupon = conn.execute(
        "SELECT * FROM coupons WHERE UPPER(code) = ? AND is_active = 1", (code,)
    ).fetchone()
    conn.close()
    if not coupon or coupon["used_count"] >= coupon["max_uses"]:
        raise HTTPException(
            status_code=404, detail="Geçersiz veya kullanım limiti dolmuş kupon."
        )
    return {
        "code": coupon["code"],
        "discount_percent": coupon["discount_percent"],
    }


# ---------------- Authentication ---------------- #


@app.post("/api/auth/register")
def register(data: RegisterIn, request: Request):
    username = data.username.strip()
    email = data.email.strip().lower()
    conn = get_db()
    exists = conn.execute(
        "SELECT id FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = ?",
        (username, email),
    ).fetchone()
    if exists:
        conn.close()
        raise HTTPException(
            status_code=400, detail="Bu kullanıcı adı veya e-posta zaten kayıtlı."
        )

    now = utc_now()
    ip = get_client_ip(request)
    ua = request.headers.get("user-agent", "")[:180]
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO users (username, email, password_hash, role, balance, total_spent, last_ip, last_user_agent, last_login_at, created_at)
        VALUES (?, ?, ?, 'user', 0.0, 0.0, ?, ?, ?, ?)
        """,
        (username, email, hash_password(data.password), ip, ua, now, now),
    )
    uid = cur.lastrowid
    conn.commit()
    user = dict(
        conn.execute(
            "SELECT id, username, email, role, vip_tier, vip_discount, balance, total_spent, last_ip, last_login_at, created_at FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
    )
    conn.close()
    log_activity(username, "YENİ KAYIT", f"Yeni üye kaydı ({email})", ip, ua)
    return {"token": create_token(uid, "user"), "user": user}


@app.post("/api/auth/login")
def login(data: LoginIn, request: Request):
    ident = data.login.strip()
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
        (ident, ident),
    ).fetchone()
    ip = get_client_ip(request)
    ua = request.headers.get("user-agent", "")[:180]
    if not user or not verify_password(data.password, user["password_hash"]):
        conn.close()
        log_activity(ident, "HATALI GİRİŞ", "Geçersiz kullanıcı adı veya şifre denemesi", ip, ua)
        raise HTTPException(status_code=401, detail="Kullanıcı adı veya şifre hatalı.")
    if user["is_banned"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Hesabınız askıya alınmıştır.")

    now = utc_now()
    conn.execute(
        "UPDATE users SET last_ip = ?, last_user_agent = ?, last_login_at = ? WHERE id = ?",
        (ip, ua, now, user["id"]),
    )
    conn.commit()
    conn.close()

    action_name = "YÖNETİCİ GİRİŞİ" if user["role"] in ADMIN_ROLES else "GİRİŞ"
    log_activity(user["username"], action_name, f"Başarılı oturum açma (Rol: {user['role']})", ip, ua)

    safe_user = {
        k: user[k]
        for k in (
            "id",
            "username",
            "email",
            "role",
            "panel_title",
            "vip_tier",
            "vip_discount",
            "balance",
            "total_spent",
            "created_at",
        )
    }
    return {"token": create_token(user["id"], user["role"]), "user": safe_user}


@app.get("/api/auth/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"user": user}


# ---------------- Google OAuth 2.0 Login & Register ---------------- #


@app.get("/api/auth/google/login")
def google_oauth_login(request: Request):
    conn = get_db()
    settings = get_settings_dict(conn)
    conn.close()
    client_id = settings.get("google_client_id", "").strip()
    client_secret = settings.get("google_client_secret", "").strip()
    if not (client_id and client_secret):
        return RedirectResponse(url="/?google_error=not_configured", status_code=302)

    import urllib.parse

    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/api/auth/google/callback"
    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
            "prompt": "select_account",
        }
    )
    return RedirectResponse(
        url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}", status_code=302
    )


@app.get("/api/auth/google/callback")
def google_oauth_callback(request: Request, code: Optional[str] = None, error: Optional[str] = None):
    if error or not code:
        return RedirectResponse(url="/?google_error=cancelled", status_code=302)

    conn = get_db()
    settings = get_settings_dict(conn)
    client_id = settings.get("google_client_id", "").strip()
    client_secret = settings.get("google_client_secret", "").strip()
    if not (client_id and client_secret):
        conn.close()
        return RedirectResponse(url="/?google_error=not_configured", status_code=302)

    import urllib.parse
    import urllib.request

    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/api/auth/google/callback"

    try:
        token_data = urllib.parse.urlencode(
            {
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/token", data=token_data, method="POST"
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            tok_json = json.loads(resp.read().decode("utf-8"))
        access_token = tok_json["access_token"]

        u_req = urllib.request.Request(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        with urllib.request.urlopen(u_req, timeout=10) as resp:
            g_user = json.loads(resp.read().decode("utf-8"))

        email = g_user["email"].strip().lower()
        name = (g_user.get("name") or email.split("@")[0]).strip()
        ip = get_client_ip(request)
        ua = request.headers.get("user-agent", "")[:180]
        now = utc_now()

        existing = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?", (email,)
        ).fetchone()
        if existing:
            if existing["is_banned"]:
                conn.close()
                return RedirectResponse(url="/?google_error=banned", status_code=302)
            uid = existing["id"]
            role = existing["role"]
            conn.execute(
                "UPDATE users SET last_ip = ?, last_user_agent = ?, last_login_at = ? WHERE id = ?",
                (ip, ua, now, uid),
            )
            conn.commit()
            log_activity(existing["username"], "GİRİŞ", f"Google ile giriş ({email})", ip, ua)
        else:
            base_uname = re.sub(r"[^a-zA-Z0-9_]", "", name.replace(" ", "_"))[:18] or "user"
            uname = base_uname
            if conn.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (uname,)).fetchone():
                uname = f"{base_uname}_{secrets.token_hex(2)}"
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO users (username, email, password_hash, role, balance, total_spent, last_ip, last_user_agent, last_login_at, created_at)
                VALUES (?, ?, ?, 'user', 0.0, 0.0, ?, ?, ?, ?)
                """,
                (uname, email, hash_password(secrets.token_hex(16)), ip, ua, now, now),
            )
            uid = cur.lastrowid
            role = "user"
            conn.commit()
            log_activity(uname, "YENİ KAYIT", f"Google ile yeni kayıt ({email})", ip, ua)

        conn.close()
        app_token = create_token(uid, role)
        html = f"""
        <html><body style="background:#070b14;color:#fff;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;">
          <div>Google ile giriş yapılıyor...</div>
          <script>
            localStorage.setItem('nexapin_token', {json.dumps(app_token)});
            window.location.href = '/';
          </script>
        </body></html>
        """
        return HTMLResponse(content=html)
    except Exception:
        conn.close()
        return RedirectResponse(url="/?google_error=failed", status_code=302)


# ---------------- Customer Orders & Auto-Delivery ---------------- #


@app.post("/api/orders/checkout")
def checkout(data: CheckoutIn, user: dict = Depends(get_current_user)):
    if not data.items:
        raise HTTPException(status_code=400, detail="Sepetiniz boş.")

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("BEGIN IMMEDIATE")

        # Refresh user balance & VIP discount inside transaction
        fresh_user = cur.execute(
            "SELECT id, balance, total_spent, vip_discount FROM users WHERE id = ?", (user["id"],)
        ).fetchone()

        subtotal = 0.0
        resolved_items = []

        for item in data.items:
            prod = cur.execute(
                "SELECT * FROM products WHERE id = ? AND is_active = 1",
                (item.product_id,),
            ).fetchone()
            if not prod:
                raise HTTPException(
                    status_code=404, detail=f"Ürün bulunamadı (ID: {item.product_id})."
                )

            keys_to_deliver: List[str] = []
            key_ids_to_mark: List[int] = []

            if prod["delivery_type"] == "auto":
                avail_keys = cur.execute(
                    "SELECT id, key_value FROM product_keys WHERE product_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT ?",
                    (prod["id"], item.quantity),
                ).fetchall()
                if len(avail_keys) < item.quantity:
                    raise HTTPException(
                        status_code=400,
                        detail=f"'{prod['title']}' için yeterli stok yok (Mevcut: {len(avail_keys)}).",
                    )
                keys_to_deliver = [k["key_value"] for k in avail_keys]
                key_ids_to_mark = [k["id"] for k in avail_keys]
            elif prod["delivery_type"] == "supplier":
                settings = get_settings_dict(conn)
                keys_to_deliver = fetch_supplier_keys(
                    settings, prod["slug"], item.quantity, prod["supplier_product_id"] or ""
                )
            else:
                keys_to_deliver = [
                    "Manuel Teslimat: Siparişiniz ekibimiz tarafından hazırlanıyor."
                ] * item.quantity

            line_total = round(prod["price"] * item.quantity, 2)
            subtotal = round(subtotal + line_total, 2)
            resolved_items.append(
                {
                    "product": prod,
                    "quantity": item.quantity,
                    "keys_to_deliver": keys_to_deliver,
                    "key_ids_to_mark": key_ids_to_mark,
                }
            )

        discount_amount = 0.0
        applied_coupon = None
        if data.coupon_code and data.coupon_code.strip():
            code = data.coupon_code.strip().upper()
            coupon = cur.execute(
                "SELECT * FROM coupons WHERE UPPER(code) = ? AND is_active = 1",
                (code,),
            ).fetchone()
            if not coupon or coupon["used_count"] >= coupon["max_uses"]:
                raise HTTPException(
                    status_code=400, detail="Kupon kodu geçersiz veya limiti dolmuş."
                )
            discount_amount = round(subtotal * (coupon["discount_percent"] / 100.0), 2)
            applied_coupon = coupon["code"]
            cur.execute(
                "UPDATE coupons SET used_count = used_count + 1 WHERE id = ?",
                (coupon["id"],),
            )

        vip_pct = fresh_user["vip_discount"] or 0
        if vip_pct > 0:
            after_coupon = max(0.0, subtotal - discount_amount)
            discount_amount = round(discount_amount + after_coupon * (vip_pct / 100.0), 2)

        final_total = round(max(0.0, subtotal - discount_amount), 2)
        if fresh_user["balance"] < final_total:
            raise HTTPException(
                status_code=400,
                detail=f"Yetersiz bakiye! Gereken: {final_total:.2f} ₺, Mevcut: {fresh_user['balance']:.2f} ₺",
            )

        now = utc_now()
        order_code = f"NX-2026-{secrets.randbelow(9000) + 1000}"

        cur.execute(
            """
            INSERT INTO orders (order_code, user_id, total_amount, discount_amount, coupon_code, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'completed', ?)
            """,
            (order_code, user["id"], final_total, discount_amount, applied_coupon, now),
        )
        order_id = cur.lastrowid

        delivered_summary = []
        for entry in resolved_items:
            prod = entry["product"]
            cur.execute(
                """
                INSERT INTO order_items (order_id, product_id, product_title, quantity, unit_price, unit_cost, delivered_keys)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    prod["id"],
                    prod["title"],
                    entry["quantity"],
                    prod["price"],
                    prod["cost_price"],
                    json.dumps(entry["keys_to_deliver"]),
                ),
            )
            if entry["key_ids_to_mark"]:
                placeholders = ",".join("?" for _ in entry["key_ids_to_mark"])
                cur.execute(
                    f"UPDATE product_keys SET is_sold = 1, order_id = ? WHERE id IN ({placeholders})",
                    [order_id] + entry["key_ids_to_mark"],
                )
            cur.execute(
                "UPDATE products SET sales_count = sales_count + ? WHERE id = ?",
                (entry["quantity"], prod["id"]),
            )
            delivered_summary.append(
                {
                    "product_title": prod["title"],
                    "quantity": entry["quantity"],
                    "keys": entry["keys_to_deliver"],
                }
            )

        cur.execute(
            "UPDATE users SET balance = ROUND(balance - ?, 2), total_spent = ROUND(total_spent + ?, 2) WHERE id = ?",
            (final_total, final_total, user["id"]),
        )
        cur.execute(
            """
            INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
            VALUES (?, ?, 'purchase', 'Site Bakiyesi', 'approved', ?, ?)
            """,
            (user["id"], -final_total, f"Sipariş #{order_code}", now),
        )

        # Automatic outflow (POS & operational commission per order)
        settings = get_settings_dict(conn)
        pos_fee_pct = float(settings.get("auto_pos_fee_pct", "2.5") or 0)
        if pos_fee_pct > 0 and final_total > 0:
            auto_fee = round(final_total * (pos_fee_pct / 100.0), 2)
            if auto_fee > 0:
                cur.execute(
                    """
                    INSERT INTO expenses (title, category, amount, note, created_at)
                    VALUES (?, 'Otomatik İşlem Gideri', ?, ?, ?)
                    """,
                    (
                        f"Otomatik POS/İşlem Komisyonu (#{order_code})",
                        auto_fee,
                        f"%{pos_fee_pct} otomatik kesinti",
                        now,
                    ),
                )

        conn.commit()
        new_balance = round(fresh_user["balance"] - final_total, 2)
        log_activity(user["username"], "SİPARİŞ", f"#{order_code} ({final_total:.2f} ₺)")

        email_sent = False
        try:
            settings = get_settings_dict(conn)
            email_sent, _ = send_order_email(
                settings, user["email"], order_code, delivered_summary, final_total
            )
        except Exception:
            email_sent = False

        return {
            "order_code": order_code,
            "total_amount": final_total,
            "discount_amount": discount_amount,
            "new_balance": new_balance,
            "delivered_items": delivered_summary,
            "email_sent": email_sent,
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Sipariş hatası: {exc}")
    finally:
        conn.close()


@app.get("/api/orders/my")
def my_orders(user: dict = Depends(get_current_user)):
    conn = get_db()
    orders = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC", (user["id"],)
        ).fetchall()
    ]
    for o in orders:
        items = [
            dict(i)
            for i in conn.execute(
                "SELECT * FROM order_items WHERE order_id = ?", (o["id"],)
            ).fetchall()
        ]
        for i in items:
            i["delivered_keys"] = json.loads(i["delivered_keys"])
        o["items"] = items
    conn.close()
    return {"orders": orders}


# ---------------- Customer Wallet ---------------- #


@app.get("/api/wallet/transactions")
def my_transactions(user: dict = Depends(get_current_user)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM wallet_transactions WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    ]
    conn.close()
    return {"transactions": rows}


@app.get("/api/wallet/cards")
def my_saved_cards(user: dict = Depends(get_current_user)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM saved_cards WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    ]
    conn.close()
    return {"cards": rows}


@app.post("/api/wallet/cards")
def save_card(data: SavedCardIn, user: dict = Depends(get_current_user)):
    digits = re.sub(r"\D", "", data.card_number)
    if len(digits) < 12 or len(digits) > 19:
        raise HTTPException(status_code=400, detail="Geçersiz kart numarası.")
    last4 = digits[-4:]
    brand = "Kart"
    if digits.startswith("4"):
        brand = "Visa"
    elif digits.startswith(("5", "2")):
        brand = "Mastercard"
    elif digits.startswith("9"):
        brand = "Troy"
    alias = (data.card_alias or "").strip() or f"{brand} •••• {last4}"

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO saved_cards (user_id, card_alias, card_brand, card_holder, last4, exp_date, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user["id"],
            alias,
            brand,
            data.card_holder.strip().upper(),
            last4,
            data.exp_date.strip(),
            utc_now(),
        ),
    )
    cid = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": cid, "message": f"Kartınız ({alias}) güvenle kaydedildi."}


@app.delete("/api/wallet/cards/{card_id}")
def delete_saved_card(card_id: int, user: dict = Depends(get_current_user)):
    conn = get_db()
    conn.execute(
        "DELETE FROM saved_cards WHERE id = ? AND user_id = ?", (card_id, user["id"])
    )
    conn.commit()
    conn.close()
    return {"message": "Kayıtlı kart silindi."}


@app.post("/api/wallet/deposit")
def create_deposit(data: DepositIn, user: dict = Depends(get_current_user)):
    conn = get_db()
    now = utc_now()
    # Online card demo approves instantly; Havale/EFT waits for admin approval
    is_instant = "Kart" in data.payment_method or "Online" in data.payment_method
    tx_status = "approved" if is_instant else "pending"

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
        VALUES (?, ?, 'deposit', ?, ?, ?, ?)
        """,
        (
            user["id"],
            round(data.amount, 2),
            data.payment_method,
            tx_status,
            data.note or "Bakiye yükleme",
            now,
        ),
    )
    if is_instant:
        cur.execute(
            "UPDATE users SET balance = ROUND(balance + ?, 2) WHERE id = ?",
            (round(data.amount, 2), user["id"]),
        )
    conn.commit()
    new_bal = conn.execute(
        "SELECT balance FROM users WHERE id = ?", (user["id"],)
    ).fetchone()[0]
    conn.close()
    return {
        "status": tx_status,
        "new_balance": new_bal,
        "message": (
            "Bakiye anında hesabınıza tanımlandı!"
            if is_instant
            else "Ödeme bildiriminiz alındı. Yönetici onayından sonra bakiyenize yansıyacaktır."
        ),
    }


# ---------------- PayTR Virtual POS Endpoints ---------------- #


class PaytrInitIn(BaseModel):
    amount: float = Field(..., ge=10.0, le=50000.0)


@app.post("/api/payments/paytr/init")
def paytr_init(
    data: PaytrInitIn, request: Request, user: dict = Depends(get_current_user)
):
    conn = get_db()
    settings = get_settings_dict(conn)
    merchant_oid = f"PAYTR{user['id']}T{secrets.token_hex(4).upper()}"
    user_ip = request.client.host if request.client else "127.0.0.1"
    base_url = str(request.base_url).rstrip("/")

    res = create_paytr_token(
        settings=settings,
        merchant_oid=merchant_oid,
        email=user["email"],
        amount_tl=data.amount,
        user_ip=user_ip,
        user_name=user["username"],
        base_url=base_url,
    )
    if res.get("mode") == "live":
        conn.execute(
            """
            INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
            VALUES (?, ?, 'deposit', 'PayTR Sanal POS', 'pending', ?, ?)
            """,
            (user["id"], round(data.amount, 2), merchant_oid, utc_now()),
        )
        conn.commit()
    conn.close()
    return res


@app.post("/api/payments/paytr/callback", response_class=PlainTextResponse)
def paytr_callback(
    merchant_oid: str = Form(...),
    status: str = Form(...),
    total_amount: str = Form(...),
    hash: str = Form(...),
):
    conn = get_db()
    settings = get_settings_dict(conn)
    if not verify_paytr_callback(settings, merchant_oid, status, total_amount, hash):
        conn.close()
        raise HTTPException(status_code=400, detail="PAYTR notification failed: bad hash")

    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE")
    tx = cur.execute(
        "SELECT * FROM wallet_transactions WHERE note = ? AND tx_type = 'deposit'",
        (merchant_oid,),
    ).fetchone()
    if tx and tx["status"] == "pending":
        if status == "success":
            cur.execute(
                "UPDATE wallet_transactions SET status = 'approved' WHERE id = ?",
                (tx["id"],),
            )
            cur.execute(
                "UPDATE users SET balance = ROUND(balance + ?, 2) WHERE id = ?",
                (tx["amount"], tx["user_id"]),
            )
        else:
            cur.execute(
                "UPDATE wallet_transactions SET status = 'rejected' WHERE id = ?",
                (tx["id"],),
            )
    conn.commit()
    conn.close()
    return "OK"


# ---------------- Shopier Virtual POS Endpoints ---------------- #


@app.post("/api/payments/shopier/init")
def shopier_init(
    data: PaytrInitIn, request: Request, user: dict = Depends(get_current_user)
):
    conn = get_db()
    settings = get_settings_dict(conn)
    if not (
        settings.get("shopier_api_key", "").strip()
        and settings.get("shopier_api_secret", "").strip()
    ):
        conn.close()
        return {
            "mode": "demo",
            "message": "Shopier API Key ve Secret girilmediği için test/demo modu aktif.",
        }

    order_id = f"SHP{user['id']}T{secrets.token_hex(4).upper()}"
    conn.execute(
        """
        INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
        VALUES (?, ?, 'deposit', 'Shopier', 'pending', ?, ?)
        """,
        (user["id"], round(data.amount, 2), order_id, utc_now()),
    )
    conn.commit()
    conn.close()
    return {"mode": "live", "pay_url": f"/api/payments/shopier/pay/{order_id}"}


@app.get("/api/payments/shopier/pay/{order_id}", response_class=HTMLResponse)
def shopier_pay_redirect(order_id: str, request: Request):
    conn = get_db()
    tx = conn.execute(
        "SELECT w.*, u.username, u.email FROM wallet_transactions w JOIN users u ON u.id = w.user_id WHERE w.note = ? AND w.status = 'pending'",
        (order_id,),
    ).fetchone()
    if not tx:
        conn.close()
        raise HTTPException(status_code=404, detail="Ödeme kaydı bulunamadı.")
    settings = get_settings_dict(conn)
    conn.close()
    base_url = str(request.base_url).rstrip("/")
    html = build_shopier_form_html(
        settings=settings,
        order_id=order_id,
        amount_tl=tx["amount"],
        buyer_name=tx["username"],
        buyer_email=tx["email"],
        callback_url=f"{base_url}/api/payments/shopier/callback",
    )
    return HTMLResponse(content=html)


@app.post("/api/payments/shopier/callback")
def shopier_callback(
    status: str = Form(...),
    platform_order_id: str = Form(...),
    random_nr: str = Form(...),
    total_order_value: str = Form(...),
    currency: str = Form("0"),
    signature: str = Form(...),
):
    conn = get_db()
    settings = get_settings_dict(conn)
    if not verify_shopier_callback(
        settings, random_nr, platform_order_id, total_order_value, currency, signature
    ):
        conn.close()
        raise HTTPException(status_code=403, detail="Shopier imza doğrulaması başarısız.")

    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE")
    tx = cur.execute(
        "SELECT * FROM wallet_transactions WHERE note = ? AND tx_type = 'deposit'",
        (platform_order_id,),
    ).fetchone()
    if tx and tx["status"] == "pending":
        if status.lower() == "success":
            cur.execute(
                "UPDATE wallet_transactions SET status = 'approved' WHERE id = ?",
                (tx["id"],),
            )
            cur.execute(
                "UPDATE users SET balance = ROUND(balance + ?, 2) WHERE id = ?",
                (tx["amount"], tx["user_id"]),
            )
        else:
            cur.execute(
                "UPDATE wallet_transactions SET status = 'rejected' WHERE id = ?",
                (tx["id"],),
            )
    conn.commit()
    conn.close()
    return RedirectResponse(
        url="/cuzdan?payment=" + ("ok" if status.lower() == "success" else "fail"),
        status_code=302,
    )


# ---------------- Customer Support Tickets ---------------- #


@app.get("/api/tickets/my")
def my_tickets(user: dict = Depends(get_current_user)):
    conn = get_db()
    tickets = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM tickets WHERE user_id = ? ORDER BY id DESC", (user["id"],)
        ).fetchall()
    ]
    for t in tickets:
        t["messages"] = [
            dict(m)
            for m in conn.execute(
                "SELECT * FROM ticket_messages WHERE ticket_id = ? ORDER BY id ASC",
                (t["id"],),
            ).fetchall()
        ]
    conn.close()
    return {"tickets": tickets}


@app.post("/api/tickets")
def create_ticket(data: TicketCreateIn, user: dict = Depends(get_current_user)):
    conn = get_db()
    now = utc_now()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO tickets (user_id, subject, status, priority, created_at, updated_at)
        VALUES (?, ?, 'open', ?, ?, ?)
        """,
        (user["id"], data.subject.strip(), data.priority, now, now),
    )
    tid = cur.lastrowid
    cur.execute(
        """
        INSERT INTO ticket_messages (ticket_id, sender_id, sender_role, message, created_at)
        VALUES (?, ?, 'user', ?, ?)
        """,
        (tid, user["id"], data.message.strip(), now),
    )
    conn.commit()
    conn.close()
    return {"id": tid, "message": "Destek talebiniz oluşturuldu."}


@app.post("/api/tickets/{ticket_id}/messages")
def reply_my_ticket(
    ticket_id: int, data: TicketReplyIn, user: dict = Depends(get_current_user)
):
    conn = get_db()
    ticket = conn.execute(
        "SELECT * FROM tickets WHERE id = ? AND user_id = ?", (ticket_id, user["id"])
    ).fetchone()
    if not ticket:
        conn.close()
        raise HTTPException(status_code=404, detail="Destek talebi bulunamadı.")
    now = utc_now()
    conn.execute(
        """
        INSERT INTO ticket_messages (ticket_id, sender_id, sender_role, message, created_at)
        VALUES (?, ?, 'user', ?, ?)
        """,
        (ticket_id, user["id"], data.message.strip(), now),
    )
    conn.execute(
        "UPDATE tickets SET status = 'open', updated_at = ? WHERE id = ?",
        (now, ticket_id),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


# ---------------- Admin Panel APIs ---------------- #


@app.get("/api/admin/dashboard")
def admin_dashboard(admin: dict = Depends(require_admin)):
    conn = get_db()
    total_revenue = conn.execute(
        "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE status = 'completed'"
    ).fetchone()[0]
    total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    pending_deposits = conn.execute(
        "SELECT COUNT(*) FROM wallet_transactions WHERE tx_type = 'deposit' AND status = 'pending'"
    ).fetchone()[0]
    open_tickets = conn.execute(
        "SELECT COUNT(*) FROM tickets WHERE status != 'closed'"
    ).fetchone()[0]
    avail_keys = conn.execute(
        "SELECT COUNT(*) FROM product_keys WHERE is_sold = 0"
    ).fetchone()[0]

    top_products = [
        dict(r)
        for r in conn.execute(
            "SELECT id, title, price, sales_count FROM products ORDER BY sales_count DESC LIMIT 5"
        ).fetchall()
    ]
    low_stock = [
        dict(r)
        for r in conn.execute(
            """
            SELECT * FROM (
                SELECT p.id, p.title,
                (SELECT COUNT(*) FROM product_keys k WHERE k.product_id = p.id AND k.is_sold = 0) AS stock_count
                FROM products p
                WHERE p.delivery_type = 'auto' AND p.is_active = 1
            )
            WHERE stock_count < 5
            ORDER BY stock_count ASC
            """
        ).fetchall()
    ]
    recent_orders = [
        dict(r)
        for r in conn.execute(
            """
            SELECT o.*, u.username
            FROM orders o
            JOIN users u ON u.id = o.user_id
            ORDER BY o.id DESC LIMIT 6
            """
        ).fetchall()
    ]
    recent_users = [
        dict(r)
        for r in conn.execute(
            "SELECT id, username, email, role, balance, created_at FROM users ORDER BY id DESC LIMIT 6"
        ).fetchall()
    ]
    conn.close()
    return {
        "kpis": {
            "total_revenue": round(total_revenue, 2),
            "total_orders": total_orders,
            "total_users": total_users,
            "pending_deposits": pending_deposits,
            "open_tickets": open_tickets,
            "avail_keys": avail_keys,
        },
        "top_products": top_products,
        "low_stock": low_stock,
        "recent_orders": recent_orders,
        "recent_users": recent_users,
    }


@app.get("/api/admin/products")
def admin_list_products(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT p.*, c.name AS category_name,
            (SELECT COUNT(*) FROM product_keys k WHERE k.product_id = p.id AND k.is_sold = 0) AS stock_count
            FROM products p
            JOIN categories c ON c.id = p.category_id
            ORDER BY p.id DESC
            """
        ).fetchall()
    ]
    conn.close()
    return {"products": rows}


@app.post("/api/admin/products")
def admin_create_product(data: ProductIn, admin: dict = Depends(require_admin)):
    conn = get_db()
    settings = get_settings_dict(conn)
    max_pct = float(settings.get("max_profit_pct", "30") or 30)
    final_price = data.price
    if data.cost_price > 0:
        cap = round(data.cost_price * (1 + max_pct / 100.0), 2)
        if final_price > cap:
            final_price = cap

    slug = f"{slugify(data.title)}-{secrets.token_hex(2)}"
    now = utc_now()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO products (category_id, title, slug, description, price, old_price, cost_price, badge, image_url, delivery_type, is_active, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.category_id,
            data.title.strip(),
            slug,
            data.description.strip(),
            final_price,
            data.old_price,
            data.cost_price,
            data.badge,
            data.image_url or "/static/images/valorant.jpg",
            data.delivery_type,
            data.is_active,
            now,
        ),
    )
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": pid, "price": final_price, "message": "Ürün oluşturuldu."}


@app.put("/api/admin/products/{product_id}")
def admin_update_product(
    product_id: int, data: ProductIn, admin: dict = Depends(require_admin)
):
    conn = get_db()
    settings = get_settings_dict(conn)
    max_pct = float(settings.get("max_profit_pct", "30") or 30)
    final_price = data.price
    if data.cost_price > 0:
        cap = round(data.cost_price * (1 + max_pct / 100.0), 2)
        if final_price > cap:
            final_price = cap

    conn.execute(
        """
        UPDATE products
        SET category_id = ?, title = ?, description = ?, price = ?, old_price = ?, cost_price = ?,
            badge = ?, image_url = ?, delivery_type = ?, is_active = ?
        WHERE id = ?
        """,
        (
            data.category_id,
            data.title.strip(),
            data.description.strip(),
            final_price,
            data.old_price,
            data.cost_price,
            data.badge,
            data.image_url,
            data.delivery_type,
            data.is_active,
            product_id,
        ),
    )
    conn.commit()
    conn.close()
    return {"message": "Ürün güncellendi."}


@app.delete("/api/admin/products/{product_id}")
def admin_delete_product(product_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()
    return {"message": "Ürün silindi."}


@app.post("/api/admin/products/reset-stock")
def admin_reset_all_stock(admin: dict = Depends(require_admin)):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM product_keys WHERE is_sold = 0")
    deleted = cur.rowcount
    conn.commit()
    conn.close()
    log_activity(admin["username"], "YÖNETİM", f"Tüm satılmamış stoklar sıfırlandı ({deleted} adet)")
    return {"deleted": deleted, "message": f"Tüm stoklar sıfırlandı ({deleted} adet demo/eski kod silindi)."}


@app.get("/api/admin/products/{product_id}/keys")
def admin_get_keys(product_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    keys = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM product_keys WHERE product_id = ? ORDER BY is_sold ASC, id DESC LIMIT 100",
            (product_id,),
        ).fetchall()
    ]
    conn.close()
    return {"keys": keys}


@app.post("/api/admin/products/{product_id}/keys")
def admin_add_keys(
    product_id: int, data: BulkKeysIn, admin: dict = Depends(require_admin)
):
    lines = [ln.strip() for ln in data.keys_text.splitlines() if ln.strip()]
    if not lines:
        raise HTTPException(status_code=400, detail="En az 1 geçerli kod/hesap girin.")
    conn = get_db()
    now = utc_now()
    cur = conn.cursor()
    cur.executemany(
        "INSERT INTO product_keys (product_id, key_value, is_sold, created_at) VALUES (?, ?, 0, ?)",
        [(product_id, ln, now) for ln in lines],
    )
    conn.commit()
    conn.close()
    return {"added": len(lines), "message": f"{len(lines)} adet stok eklendi."}


@app.get("/api/admin/categories")
def admin_list_categories(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM categories ORDER BY sort_order ASC, id ASC"
        ).fetchall()
    ]
    conn.close()
    return {"categories": rows}


@app.post("/api/admin/categories")
def admin_create_category(data: CategoryIn, admin: dict = Depends(require_admin)):
    conn = get_db()
    slug = f"{slugify(data.name)}-{secrets.token_hex(1)}"
    conn.execute(
        "INSERT INTO categories (name, slug, icon, sort_order) VALUES (?, ?, ?, ?)",
        (data.name.strip(), slug, data.icon, data.sort_order),
    )
    conn.commit()
    conn.close()
    return {"message": "Kategori eklendi."}


@app.delete("/api/admin/categories/{cat_id}")
def admin_delete_category(cat_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
    conn.commit()
    conn.close()
    return {"message": "Kategori silindi."}


@app.get("/api/admin/orders")
def admin_list_orders(admin: dict = Depends(require_admin)):
    conn = get_db()
    orders = [
        dict(r)
        for r in conn.execute(
            """
            SELECT o.*, u.username, u.email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            ORDER BY o.id DESC LIMIT 100
            """
        ).fetchall()
    ]
    for o in orders:
        items = [
            dict(i)
            for i in conn.execute(
                "SELECT * FROM order_items WHERE order_id = ?", (o["id"],)
            ).fetchall()
        ]
        for i in items:
            i["delivered_keys"] = json.loads(i["delivered_keys"])
        o["items"] = items
    conn.close()
    return {"orders": orders}


@app.get("/api/admin/deposits")
def admin_list_deposits(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT w.*, u.username, u.email
            FROM wallet_transactions w
            JOIN users u ON u.id = w.user_id
            WHERE w.tx_type = 'deposit'
            ORDER BY CASE WHEN w.status = 'pending' THEN 0 ELSE 1 END, w.id DESC
            LIMIT 100
            """
        ).fetchall()
    ]
    conn.close()
    return {"deposits": rows}


@app.post("/api/admin/deposits/{tx_id}/approve")
def admin_approve_deposit(tx_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE")
    tx = cur.execute(
        "SELECT * FROM wallet_transactions WHERE id = ? AND tx_type = 'deposit'",
        (tx_id,),
    ).fetchone()
    if not tx or tx["status"] != "pending":
        conn.rollback()
        conn.close()
        raise HTTPException(
            status_code=400, detail="Talep bulunamadı veya zaten işlenmiş."
        )
    cur.execute("UPDATE wallet_transactions SET status = 'approved' WHERE id = ?", (tx_id,))
    cur.execute(
        "UPDATE users SET balance = ROUND(balance + ?, 2) WHERE id = ?",
        (tx["amount"], tx["user_id"]),
    )
    conn.commit()
    conn.close()
    return {"message": "Ödeme onaylandı ve bakiye eklendi."}


@app.post("/api/admin/deposits/{tx_id}/reject")
def admin_reject_deposit(tx_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "UPDATE wallet_transactions SET status = 'rejected' WHERE id = ? AND status = 'pending'",
        (tx_id,),
    )
    conn.commit()
    conn.close()
    return {"message": "Ödeme talebi reddedildi."}


@app.get("/api/admin/users")
def admin_list_users(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT u.id, u.username, u.email, u.role, u.vip_tier, u.vip_discount,
                   u.balance, u.total_spent, u.is_banned, u.last_ip, u.last_user_agent, u.last_login_at, u.created_at,
                   (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.id) AS orders_count
            FROM users u
            ORDER BY u.id DESC
            """
        ).fetchall()
    ]
    conn.close()
    return {"users": rows}


class VipUpdateIn(BaseModel):
    vip_tier: str


@app.post("/api/admin/users/{user_id}/vip")
def admin_set_vip(
    user_id: int, data: VipUpdateIn, admin: dict = Depends(require_admin)
):
    tiers = {
        "Standart": 0,
        "VIP Silver": 5,
        "VIP Gold": 10,
        "VIP Elmas": 15,
    }
    if data.vip_tier not in tiers:
        raise HTTPException(status_code=400, detail="Geçersiz VIP seviyesi.")
    disc = tiers[data.vip_tier]
    conn = get_db()
    conn.execute(
        "UPDATE users SET vip_tier = ?, vip_discount = ? WHERE id = ?",
        (data.vip_tier, disc, user_id),
    )
    conn.commit()
    conn.close()
    log_activity(admin["username"], "VIP GÜNCELLEME", f"Kullanıcı #{user_id} -> {data.vip_tier} (%{disc})")
    return {"message": f"VIP seviyesi {data.vip_tier} (%{disc} indirim) olarak güncellendi."}


@app.get("/api/admin/users/{user_id}/details")
def admin_user_details(user_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    user = conn.execute(
        "SELECT id, username, email, role, vip_tier, vip_discount, balance, total_spent, is_banned, last_ip, last_user_agent, last_login_at, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    orders = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 30", (user_id,)
        ).fetchall()
    ]
    transactions = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM wallet_transactions WHERE user_id = ? ORDER BY id DESC LIMIT 30",
            (user_id,),
        ).fetchall()
    ]
    logs = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM activity_logs WHERE actor_username = ? ORDER BY id DESC LIMIT 30",
            (user["username"],),
        ).fetchall()
    ]
    conn.close()
    return {
        "user": dict(user),
        "orders": orders,
        "transactions": transactions,
        "logs": logs,
    }


@app.post("/api/admin/users/{user_id}/balance")
def admin_adjust_balance(
    user_id: int, data: BalanceAdjustIn, admin: dict = Depends(require_admin)
):
    conn = get_db()
    now = utc_now()
    conn.execute(
        "UPDATE users SET balance = ROUND(MAX(0, balance + ?), 2) WHERE id = ?",
        (data.amount, user_id),
    )
    conn.execute(
        """
        INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
        VALUES (?, ?, 'admin_adjust', 'Yönetici İşlemi', 'approved', ?, ?)
        """,
        (user_id, data.amount, data.note, now),
    )
    conn.commit()
    conn.close()
    return {"message": "Kullanıcı bakiyesi güncellendi."}


@app.post("/api/admin/users/{user_id}/toggle-ban")
def admin_toggle_ban(user_id: int, admin: dict = Depends(require_admin)):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Kendi hesabınızı yasaklayamazsınız.")
    conn = get_db()
    conn.execute(
        "UPDATE users SET is_banned = CASE WHEN is_banned = 1 THEN 0 ELSE 1 END WHERE id = ?",
        (user_id,),
    )
    conn.commit()
    conn.close()
    log_activity(admin["username"], "YÖNETİM", f"Kullanıcı #{user_id} yasak durumu değiştirildi")
    return {"message": "Kullanıcı durumu güncellendi."}


class RoleUpdateIn(BaseModel):
    role: str


@app.post("/api/admin/users/{user_id}/role")
def admin_change_role(
    user_id: int, data: RoleUpdateIn, admin: dict = Depends(require_super_admin)
):
    allowed = {"user", "support", "editor", "super_admin", "admin"}
    if data.role not in allowed:
        raise HTTPException(status_code=400, detail="Geçersiz rol türü.")
    if user_id == admin["id"] and data.role == "user":
        raise HTTPException(status_code=400, detail="Kendi yönetici yetkinizi düşüremezsiniz.")
    conn = get_db()
    conn.execute("UPDATE users SET role = ? WHERE id = ?", (data.role, user_id))
    conn.commit()
    conn.close()
    log_activity(admin["username"], "YETKİ DEĞİŞİMİ", f"Kullanıcı #{user_id} yeni rolü: {data.role}")
    return {"message": "Kullanıcı rolü güncellendi."}


@app.get("/api/admin/logs")
def admin_get_logs(
    action: Optional[str] = Query(None), admin: dict = Depends(require_admin)
):
    conn = get_db()
    sql = "SELECT * FROM activity_logs"
    params: list = []
    if action and action != "all":
        sql += " WHERE action = ?"
        params.append(action)
    sql += " ORDER BY id DESC LIMIT 150"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return {"logs": rows}


class StaffPanelIn(BaseModel):
    panel_title: str = Field(..., min_length=2, max_length=80)
    username: str = Field(..., min_length=3, max_length=32)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)
    role: str = "editor"


@app.get("/api/admin/panels")
def admin_list_panels(admin: dict = Depends(require_super_admin)):
    conn = get_db()
    staff = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, username, email, role, panel_title, is_banned, last_ip, last_login_at, created_at
            FROM users
            WHERE role IN ('admin', 'super_admin', 'editor', 'support')
            ORDER BY id ASC
            """
        ).fetchall()
    ]
    panel_logs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT * FROM activity_logs
            WHERE action IN ('YÖNETİCİ GİRİŞİ', 'YETKİLİ OLUŞTURMA', 'YETKİ DEĞİŞİMİ', 'YÖNETİM', 'VIP GÜNCELLEME', 'PANEL SİLİNDİ')
            ORDER BY id DESC LIMIT 80
            """
        ).fetchall()
    ]
    conn.close()
    return {"panels": staff, "panel_logs": panel_logs}


@app.post("/api/admin/panels")
def admin_create_panel(
    data: StaffPanelIn, request: Request, admin: dict = Depends(require_super_admin)
):
    if data.role not in {"super_admin", "editor", "support"}:
        raise HTTPException(status_code=400, detail="Geçersiz yetkili rolü.")
    username = data.username.strip()
    email = data.email.strip().lower()
    conn = get_db()
    exists = conn.execute(
        "SELECT id FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = ?",
        (username, email),
    ).fetchone()
    if exists:
        conn.close()
        raise HTTPException(status_code=400, detail="Bu kullanıcı adı veya e-posta zaten kayıtlı.")

    now = utc_now()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO users (username, email, password_hash, role, panel_title, balance, total_spent, created_at)
        VALUES (?, ?, ?, ?, ?, 0.0, 0.0, ?)
        """,
        (username, email, hash_password(data.password), data.role, data.panel_title.strip(), now),
    )
    uid = cur.lastrowid
    conn.commit()
    conn.close()
    log_activity(
        admin["username"],
        "YETKİLİ OLUŞTURMA",
        f"Yeni panel: '{data.panel_title.strip()}' ({username} - {data.role})",
        get_client_ip(request),
    )
    return {"id": uid, "message": f"'{data.panel_title.strip()}' paneli oluşturuldu!"}


@app.delete("/api/admin/panels/{user_id}")
def admin_delete_panel(
    user_id: int, request: Request, admin: dict = Depends(require_super_admin)
):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Kendi ana yönetici panelinizi silemezsiniz.")
    conn = get_db()
    target = conn.execute("SELECT username, panel_title FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    if target:
        log_activity(
            admin["username"],
            "PANEL SİLİNDİ",
            f"Panel kaldırıldı: {target['panel_title'] or target['username']}",
            get_client_ip(request),
        )
    return {"message": "Yetkili paneli kaldırıldı."}


@app.get("/api/admin/coupons")
def admin_list_coupons(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = [
        dict(r) for r in conn.execute("SELECT * FROM coupons ORDER BY id DESC").fetchall()
    ]
    conn.close()
    return {"coupons": rows}


@app.post("/api/admin/coupons")
def admin_create_coupon(data: CouponIn, admin: dict = Depends(require_admin)):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO coupons (code, discount_percent, max_uses) VALUES (?, ?, ?)",
            (data.code.strip().upper(), data.discount_percent, data.max_uses),
        )
        conn.commit()
    except Exception:
        conn.close()
        raise HTTPException(status_code=400, detail="Bu kupon kodu zaten mevcut.")
    conn.close()
    return {"message": "Kupon oluşturuldu."}


@app.delete("/api/admin/coupons/{coupon_id}")
def admin_delete_coupon(coupon_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute("DELETE FROM coupons WHERE id = ?", (coupon_id,))
    conn.commit()
    conn.close()
    return {"message": "Kupon silindi."}


@app.get("/api/admin/tickets")
def admin_list_tickets(admin: dict = Depends(require_admin)):
    conn = get_db()
    tickets = [
        dict(r)
        for r in conn.execute(
            """
            SELECT t.*, u.username
            FROM tickets t
            JOIN users u ON u.id = t.user_id
            ORDER BY CASE WHEN t.status = 'open' THEN 0 ELSE 1 END, t.id DESC
            """
        ).fetchall()
    ]
    for t in tickets:
        t["messages"] = [
            dict(m)
            for m in conn.execute(
                "SELECT * FROM ticket_messages WHERE ticket_id = ? ORDER BY id ASC",
                (t["id"],),
            ).fetchall()
        ]
    conn.close()
    return {"tickets": tickets}


@app.post("/api/admin/tickets/{ticket_id}/reply")
def admin_reply_ticket(
    ticket_id: int, data: TicketReplyIn, admin: dict = Depends(require_admin)
):
    conn = get_db()
    now = utc_now()
    conn.execute(
        """
        INSERT INTO ticket_messages (ticket_id, sender_id, sender_role, message, created_at)
        VALUES (?, ?, 'admin', ?, ?)
        """,
        (ticket_id, admin["id"], data.message.strip(), now),
    )
    conn.execute(
        "UPDATE tickets SET status = 'answered', updated_at = ? WHERE id = ?",
        (now, ticket_id),
    )
    conn.commit()
    conn.close()
    return {"message": "Yanıt gönderildi."}


@app.post("/api/admin/tickets/{ticket_id}/close")
def admin_close_ticket(ticket_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "UPDATE tickets SET status = 'closed', updated_at = ? WHERE id = ?",
        (utc_now(), ticket_id),
    )
    conn.commit()
    conn.close()
    return {"message": "Talep kapatıldı."}


@app.put("/api/admin/settings")
def admin_update_settings(data: SettingsUpdateIn, admin: dict = Depends(require_admin)):
    conn = get_db()
    for k, v in data.settings.items():
        conn.execute(
            "INSERT OR REPLACE INTO site_settings (key, value) VALUES (?, ?)",
            (str(k), str(v)),
        )
    conn.commit()
    conn.close()
    return {"message": "Site ayarları kaydedildi."}


@app.get("/api/admin/integrations")
def admin_get_integrations(admin: dict = Depends(require_admin)):
    conn = get_db()
    s = get_settings_dict(conn)
    conn.close()
    keys = [
        "paytr_merchant_id",
        "paytr_merchant_key",
        "paytr_merchant_salt",
        "paytr_test_mode",
        "smtp_host",
        "smtp_port",
        "smtp_user",
        "smtp_pass",
        "supplier_provider",
        "supplier_api_url",
        "supplier_api_key",
        "gemini_api_key",
        "google_client_id",
        "google_client_secret",
        "shopier_api_key",
        "shopier_api_secret",
    ]
    return {"integrations": {k: s.get(k, "") for k in keys}}


class AiProductIn(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=300)
    auto_create: bool = False


@app.post("/api/admin/ai/generate-product")
def admin_ai_generate_product(
    data: AiProductIn, admin: dict = Depends(require_admin)
):
    conn = get_db()
    settings = get_settings_dict(conn)
    categories = [
        dict(r)
        for r in conn.execute("SELECT id, name, slug FROM categories ORDER BY id ASC").fetchall()
    ]
    max_pct = float(settings.get("max_profit_pct", "30") or 30)
    gen = generate_product_with_ai(
        data.prompt,
        categories,
        max_pct,
        settings.get("gemini_api_key", ""),
    )

    if data.auto_create:
        slug = f"{slugify(gen['title'])}-{secrets.token_hex(2)}"
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO products (category_id, title, slug, description, price, old_price, cost_price, badge, image_url, delivery_type, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                gen["category_id"],
                gen["title"],
                slug,
                gen["description"],
                gen["price"],
                gen["old_price"],
                gen["cost_price"],
                gen["badge"],
                gen["image_url"],
                gen["delivery_type"],
                utc_now(),
            ),
        )
        gen["id"] = cur.lastrowid
        conn.commit()

    conn.close()
    return {"product": gen, "created": data.auto_create}


UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@app.post("/api/admin/upload-image")
async def admin_upload_image(
    file: UploadFile = File(...), admin: dict = Depends(require_admin)
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg"}:
        raise HTTPException(
            status_code=400,
            detail="Sadece PNG, JPG, WEBP, GIF, ICO veya SVG görseller yüklenebilir.",
        )
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Görsel boyutu en fazla 5 MB olabilir.")
    filename = f"{secrets.token_hex(8)}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(content)
    return {"url": f"/static/uploads/{filename}"}


@app.post("/api/admin/integrations/test-smtp")
def admin_test_smtp(admin: dict = Depends(require_admin)):
    conn = get_db()
    s = get_settings_dict(conn)
    conn.close()
    try:
        ok, msg = send_order_email(
            s,
            admin["email"],
            "TEST-2026",
            [{"product_title": "SMTP Test Ürünü", "quantity": 1, "keys": ["TEST-KEY-1234"]}],
            0.0,
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"message": f"Test e-postası {admin['email']} adresine gönderildi."}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"SMTP Hatası: {exc}")


@app.post("/api/admin/integrations/test-supplier")
def admin_test_supplier(admin: dict = Depends(require_admin)):
    conn = get_db()
    s = get_settings_dict(conn)
    conn.close()
    try:
        msg = test_supplier_connection(s)
        return {"message": msg}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Tedarikçi API Hatası: {exc}")


@app.post("/api/admin/integrations/sync-foxreload-prices")
def admin_sync_foxreload_prices(admin: dict = Depends(require_admin)):
    updated = _run_foxreload_sync_internal()
    log_activity(admin["username"], "YÖNETİM", f"FoxReload canlı fiyatları eşitlendi ({updated} ürün)")
    return {"updated": updated, "message": f"{updated} ürünün alış maliyeti ve satış fiyatı FoxReload canlı USD kuruna göre güncellendi!"}


@app.get("/sitemap.xml", response_class=PlainTextResponse)
def serve_sitemap(request: Request):
    base = str(request.base_url).rstrip("/")
    conn = get_db()
    prods = [r["slug"] for r in conn.execute("SELECT slug FROM products WHERE is_active = 1").fetchall()]
    posts = [r["slug"] for r in conn.execute("SELECT slug FROM blog_posts WHERE is_published = 1").fetchall()]
    conn.close()
    urls = [f"{base}/", f"{base}/blog", f"{base}/sss", f"{base}/cuzdan", f"{base}/destek"]
    urls += [f"{base}/urun/{s}" for s in prods]
    urls += [f"{base}/blog/{s}" for s in posts]
    xml_items = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return PlainTextResponse(
        content=f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml_items}</urlset>',
        media_type="application/xml",
    )


@app.get("/robots.txt", response_class=PlainTextResponse)
def serve_robots(request: Request):
    base = str(request.base_url).rstrip("/")
    return f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n"


# ---------------- Public Blog APIs ---------------- #


@app.get("/api/blog")
def list_blog_posts(category: Optional[str] = Query(None)):
    conn = get_db()
    sql = "SELECT * FROM blog_posts WHERE is_published = 1"
    params: list = []
    if category and category != "all":
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY id DESC"
    posts = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return {"posts": posts}


@app.get("/api/blog/{slug}")
def get_blog_post(slug: str):
    conn = get_db()
    post = conn.execute(
        "SELECT * FROM blog_posts WHERE slug = ? AND is_published = 1", (slug,)
    ).fetchone()
    if not post:
        conn.close()
        raise HTTPException(status_code=404, detail="Blog yazısı bulunamadı.")
    conn.execute("UPDATE blog_posts SET views = views + 1 WHERE id = ?", (post["id"],))
    conn.commit()
    res = dict(post)
    res["views"] = res["views"] + 1
    conn.close()
    return {"post": res}


# ---------------- Admin Blog APIs ---------------- #


@app.get("/api/admin/blog")
def admin_list_blog(admin: dict = Depends(require_admin)):
    conn = get_db()
    rows = [
        dict(r)
        for r in conn.execute("SELECT * FROM blog_posts ORDER BY id DESC").fetchall()
    ]
    conn.close()
    return {"posts": rows}


@app.post("/api/admin/blog")
def admin_create_blog(data: BlogPostIn, admin: dict = Depends(require_admin)):
    conn = get_db()
    slug = f"{slugify(data.title)}-{secrets.token_hex(2)}"
    now = utc_now()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO blog_posts (title, slug, summary, content, cover_image, category, is_published, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.title.strip(),
            slug,
            data.summary.strip(),
            data.content.strip(),
            data.cover_image or "/static/images/chatgpt.jpg",
            data.category.strip() or "Rehber",
            data.is_published,
            now,
        ),
    )
    conn.commit()
    conn.close()
    return {"message": "Blog yazısı yayınlandı."}


@app.post("/api/admin/blog/{post_id}/toggle")
def admin_toggle_blog(post_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "UPDATE blog_posts SET is_published = CASE WHEN is_published = 1 THEN 0 ELSE 1 END WHERE id = ?",
        (post_id,),
    )
    conn.commit()
    conn.close()
    return {"message": "Yayın durumu güncellendi."}


@app.delete("/api/admin/blog/{post_id}")
def admin_delete_blog(post_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute("DELETE FROM blog_posts WHERE id = ?", (post_id,))
    conn.commit()
    conn.close()
    return {"message": "Blog yazısı silindi."}


# ---------------- Admin Finance & Profit/Loss APIs ---------------- #


@app.get("/api/admin/finance")
def admin_finance(admin: dict = Depends(require_admin)):
    conn = get_db()
    gross_revenue = conn.execute(
        "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE status = 'completed'"
    ).fetchone()[0]
    product_cogs = conn.execute(
        """
        SELECT COALESCE(SUM(oi.unit_cost * oi.quantity), 0)
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        WHERE o.status = 'completed'
        """
    ).fetchone()[0]
    total_expenses = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses"
    ).fetchone()[0]

    gross_profit = round(gross_revenue - product_cogs, 2)
    total_outflow = round(product_cogs + total_expenses, 2)
    net_profit = round(gross_revenue - total_outflow, 2)
    gross_margin_pct = (
        round((gross_profit / gross_revenue) * 100, 1) if gross_revenue > 0 else 0.0
    )
    net_margin_pct = (
        round((net_profit / gross_revenue) * 100, 1) if gross_revenue > 0 else 0.0
    )

    product_breakdown = []
    products = conn.execute(
        "SELECT id, title, price, cost_price, sales_count FROM products ORDER BY sales_count DESC"
    ).fetchall()
    for p in products:
        unit_profit = round(p["price"] - p["cost_price"], 2)
        margin_pct = (
            round((unit_profit / p["price"]) * 100, 1) if p["price"] > 0 else 0.0
        )
        sold_stats = conn.execute(
            """
            SELECT COALESCE(SUM(oi.quantity), 0) AS qty,
                   COALESCE(SUM(oi.unit_price * oi.quantity), 0) AS rev,
                   COALESCE(SUM(oi.unit_cost * oi.quantity), 0) AS cost
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE oi.product_id = ? AND o.status = 'completed'
            """,
            (p["id"],),
        ).fetchone()
        product_breakdown.append(
            {
                "id": p["id"],
                "title": p["title"],
                "price": round(p["price"], 2),
                "cost_price": round(p["cost_price"], 2),
                "unit_profit": unit_profit,
                "margin_pct": margin_pct,
                "sold_qty": sold_stats["qty"],
                "total_rev": round(sold_stats["rev"], 2),
                "total_cost": round(sold_stats["cost"], 2),
                "total_profit": round(sold_stats["rev"] - sold_stats["cost"], 2),
            }
        )

    expenses = [
        dict(r)
        for r in conn.execute("SELECT * FROM expenses ORDER BY id DESC").fetchall()
    ]
    settings = get_settings_dict(conn)
    conn.close()
    return {
        "summary": {
            "gross_revenue": round(gross_revenue, 2),
            "product_cogs": round(product_cogs, 2),
            "total_expenses": round(total_expenses, 2),
            "total_outflow": total_outflow,
            "gross_profit": gross_profit,
            "net_profit": net_profit,
            "gross_margin_pct": gross_margin_pct,
            "net_margin_pct": net_margin_pct,
        },
        "rules": {
            "max_profit_pct": float(settings.get("max_profit_pct", "30") or 30),
            "auto_pos_fee_pct": float(settings.get("auto_pos_fee_pct", "2.5") or 0),
        },
        "products": product_breakdown,
        "expenses": expenses,
    }


class FinanceRulesIn(BaseModel):
    max_profit_pct: float = Field(30.0, ge=1.0, le=100.0)
    auto_pos_fee_pct: float = Field(2.5, ge=0.0, le=20.0)


@app.post("/api/admin/finance/auto-rules")
def admin_apply_finance_rules(
    data: FinanceRulesIn, admin: dict = Depends(require_admin)
):
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO site_settings (key, value) VALUES ('max_profit_pct', ?)",
        (str(data.max_profit_pct),),
    )
    conn.execute(
        "INSERT OR REPLACE INTO site_settings (key, value) VALUES ('auto_pos_fee_pct', ?)",
        (str(data.auto_pos_fee_pct),),
    )
    factor = 1.0 + (data.max_profit_pct / 100.0)
    conn.execute(
        """
        UPDATE products
        SET price = ROUND(cost_price * ?, 2)
        WHERE cost_price > 0 AND price > ROUND(cost_price * ?, 2)
        """,
        (factor, factor),
    )
    conn.commit()
    conn.close()
    return {
        "message": f"Kurallar kaydedildi! Tüm ürünlerde kâr tavanı en fazla %{data.max_profit_pct:.0f} olarak ayarlandı."
    }


@app.post("/api/admin/expenses")
def admin_add_expense(data: ExpenseIn, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "INSERT INTO expenses (title, category, amount, note, created_at) VALUES (?, ?, ?, ?, ?)",
        (
            data.title.strip(),
            data.category.strip() or "Genel",
            round(data.amount, 2),
            data.note or "",
            utc_now(),
        ),
    )
    conn.commit()
    conn.close()
    return {"message": "Gider kaydı eklendi."}


@app.delete("/api/admin/expenses/{expense_id}")
def admin_delete_expense(expense_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()
    return {"message": "Gider kaydı silindi."}


# ---------------- Static & Frontend Routes ---------------- #

os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/favicon.ico")
def serve_favicon():
    conn = get_db()
    row = conn.execute(
        "SELECT value FROM site_settings WHERE key = 'site_favicon'"
    ).fetchone()
    conn.close()
    fav = row["value"] if row else "/static/images/favicon.svg"
    rel = fav.lstrip("/").replace("/", os.sep)
    if rel.startswith("static" + os.sep):
        rel = rel[len("static" + os.sep) :]
    target = os.path.join(STATIC_DIR, rel)
    if os.path.exists(target):
        return FileResponse(target)
    return FileResponse(os.path.join(STATIC_DIR, "images", "favicon.svg"))


@app.get("/")
def serve_storefront():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/urun/{slug}")
def serve_product_detail(slug: str):
    return FileResponse(os.path.join(STATIC_DIR, "product.html"))


@app.get("/siparislerim")
def serve_orders():
    return FileResponse(os.path.join(STATIC_DIR, "orders.html"))


@app.get("/cuzdan")
def serve_wallet():
    return FileResponse(os.path.join(STATIC_DIR, "wallet.html"))


@app.get("/destek")
def serve_tickets():
    return FileResponse(os.path.join(STATIC_DIR, "tickets.html"))


@app.get("/sss")
def serve_faq():
    return FileResponse(os.path.join(STATIC_DIR, "faq.html"))


@app.get("/blog")
def serve_blog():
    return FileResponse(os.path.join(STATIC_DIR, "blog.html"))


@app.get("/blog/{slug}")
def serve_blog_post(slug: str):
    return FileResponse(os.path.join(STATIC_DIR, "blog-post.html"))


@app.get("/admin")
def serve_admin():
    return FileResponse(os.path.join(STATIC_DIR, "admin.html"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
