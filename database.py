import json
import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nexapin.db")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            panel_title TEXT NOT NULL DEFAULT '',
            vip_tier TEXT NOT NULL DEFAULT 'Standart',
            vip_discount INTEGER NOT NULL DEFAULT 0,
            balance REAL NOT NULL DEFAULT 0.0,
            total_spent REAL NOT NULL DEFAULT 0.0,
            is_banned INTEGER NOT NULL DEFAULT 0,
            last_ip TEXT DEFAULT '',
            last_user_agent TEXT DEFAULT '',
            last_login_at TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            icon TEXT NOT NULL DEFAULT 'gamepad-2',
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            description TEXT NOT NULL,
            price REAL NOT NULL,
            old_price REAL,
            cost_price REAL NOT NULL DEFAULT 0.0,
            badge TEXT,
            image_url TEXT,
            delivery_type TEXT NOT NULL DEFAULT 'auto',
            supplier_product_id TEXT DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1,
            sales_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS product_keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            key_value TEXT NOT NULL,
            is_sold INTEGER NOT NULL DEFAULT 0,
            order_id INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS coupons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            discount_percent INTEGER NOT NULL,
            max_uses INTEGER NOT NULL DEFAULT 100,
            used_count INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            discount_amount REAL NOT NULL DEFAULT 0.0,
            coupon_code TEXT,
            status TEXT NOT NULL DEFAULT 'completed',
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_title TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            unit_cost REAL NOT NULL DEFAULT 0.0,
            delivered_keys TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS wallet_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            tx_type TEXT NOT NULL,
            payment_method TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'approved',
            note TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            priority TEXT NOT NULL DEFAULT 'normal',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ticket_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            sender_role TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS site_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS blog_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            summary TEXT NOT NULL,
            content TEXT NOT NULL,
            cover_image TEXT,
            category TEXT NOT NULL DEFAULT 'Rehber',
            is_published INTEGER NOT NULL DEFAULT 1,
            views INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Genel',
            amount REAL NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_username TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT NOT NULL,
            ip_address TEXT DEFAULT '127.0.0.1',
            user_agent TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS saved_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            card_alias TEXT NOT NULL,
            card_brand TEXT NOT NULL DEFAULT 'Kart',
            card_holder TEXT NOT NULL,
            last4 TEXT NOT NULL,
            exp_date TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """
    )

    # Safe column migrations for existing databases
    prod_cols = [r["name"] for r in cur.execute("PRAGMA table_info(products)").fetchall()]
    if "cost_price" not in prod_cols:
        cur.execute("ALTER TABLE products ADD COLUMN cost_price REAL NOT NULL DEFAULT 0.0")
    if "supplier_product_id" not in prod_cols:
        cur.execute("ALTER TABLE products ADD COLUMN supplier_product_id TEXT DEFAULT ''")
    item_cols = [r["name"] for r in cur.execute("PRAGMA table_info(order_items)").fetchall()]
    if "unit_cost" not in item_cols:
        cur.execute("ALTER TABLE order_items ADD COLUMN unit_cost REAL NOT NULL DEFAULT 0.0")
    user_cols = [r["name"] for r in cur.execute("PRAGMA table_info(users)").fetchall()]
    if "vip_tier" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN vip_tier TEXT NOT NULL DEFAULT 'Standart'")
    if "vip_discount" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN vip_discount INTEGER NOT NULL DEFAULT 0")
    if "last_ip" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN last_ip TEXT DEFAULT ''")
    if "last_user_agent" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN last_user_agent TEXT DEFAULT ''")
    if "last_login_at" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN last_login_at TEXT DEFAULT ''")
    if "panel_title" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN panel_title TEXT NOT NULL DEFAULT ''")
    log_cols = [r["name"] for r in cur.execute("PRAGMA table_info(activity_logs)").fetchall()]
    if "user_agent" not in log_cols:
        cur.execute("ALTER TABLE activity_logs ADD COLUMN user_agent TEXT DEFAULT ''")

    default_settings = {
        "site_name": "NexaPin",
        "site_tagline": "Anında Otomatik Dijital Ürün, EPIN & Lisans Mağazası",
        "announcement": "Tüm Valorant VP ve Yapay Zeka Hesaplarında %15 İndirim! Kupon: NEXA15",
        "currency": "₺",
        "support_email": "destek@nexapin.com",
        "site_favicon": "/static/images/favicon.svg",
        "iban_info": "TR00 0000 0000 0000 0000 0000 00 - NexaPin Bilişim",
        "paytr_enabled": "1",
        "paytr_merchant_id": "",
        "paytr_merchant_key": "",
        "paytr_merchant_salt": "",
        "paytr_test_mode": "1",
        "smtp_host": "",
        "smtp_port": "587",
        "smtp_user": "",
        "smtp_pass": "",
        "supplier_provider": "reloadly_sandbox",
        "supplier_api_url": "https://giftcards-sandbox.reloadly.com",
        "supplier_api_key": "",
        "max_profit_pct": "30",
        "auto_pos_fee_pct": "2.5",
        "gemini_api_key": "",
        "google_client_id": "",
        "google_client_secret": "",
        "shopier_api_key": "",
        "shopier_api_secret": "",
    }
    for k, v in default_settings.items():
        cur.execute(
            "INSERT OR IGNORE INTO site_settings (key, value) VALUES (?, ?)", (k, v)
        )

    conn.commit()
    conn.close()
