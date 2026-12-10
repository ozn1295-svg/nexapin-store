import json
import secrets
from auth import hash_password
from database import get_db, utc_now


def seed_demo_data() -> None:
    conn = get_db()
    cur = conn.cursor()

    existing_users = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing_users > 0:
        conn.close()
        return

    now = utc_now()

    # 1. Demo Admin & Customer
    cur.execute(
        """
        INSERT INTO users (username, email, password_hash, role, balance, total_spent, created_at)
        VALUES (?, ?, ?, 'admin', 5000.0, 0.0, ?)
        """,
        ("admin", "admin@nexapin.com", hash_password("Admin123!"), now),
    )
    cur.execute(
        """
        INSERT INTO users (username, email, password_hash, role, balance, total_spent, created_at)
        VALUES (?, ?, ?, 'user', 1250.0, 489.90, ?)
        """,
        ("demo", "demo@nexapin.com", hash_password("Demo123!"), now),
    )
    demo_uid = cur.lastrowid

    # 2. Categories
    categories = [
        ("Oyun & EPIN", "oyun-epin", "gamepad-2", 1),
        ("Yapay Zeka & SaaS", "yapay-zeka-saas", "sparkles", 2),
        ("Dijital Abonelik", "dijital-abonelik", "tv", 3),
        ("Yazılım & Lisans", "yazilim-lisans", "key-round", 4),
    ]
    cat_ids = {}
    for name, slug, icon, order in categories:
        cur.execute(
            "INSERT INTO categories (name, slug, icon, sort_order) VALUES (?, ?, ?, ?)",
            (name, slug, icon, order),
        )
        cat_ids[slug] = cur.lastrowid

    # 3. Products
    products = [
        (
            cat_ids["oyun-epin"],
            "Valorant 1450 VP (TR)",
            "valorant-1450-vp",
            "Türkiye (TR) sunucularında geçerli orijinal Valorant Point EPIN kodudur. Ödeme onaylandığı anda stoktan otomatik olarak teslim edilir. Kullanım: Oyun içi Mağaza -> VP Satın Al -> Riot PIN ve Kodlar bölümüne kodunuzu yapıştırarak saniyeler içinde hesabınıza tanımlayabilirsiniz.",
            289.90,
            340.00,
            "ÇOK SATAN",
            "/static/images/valorant.jpg",
            "auto",
            142,
        ),
        (
            cat_ids["oyun-epin"],
            "Steam 20 USD Cüzdan Kodu",
            "steam-20-usd",
            "Global ve Türkiye USD mağazalarında geçerli 20 USD değerinde dijital Steam Cüzdan Kodudur. 7/24 otomatik sistemle anında teslim edilir. Steam istemcisinden 'Oyunlar -> Steam Cüzdan Kodu Kullan' adımını izleyerek bakiyenizi hemen aktif edebilirsiniz.",
            689.00,
            740.00,
            "ANINDA TESLİMAT",
            "/static/images/steam.jpg",
            "auto",
            87,
        ),
        (
            cat_ids["yapay-zeka-saas"],
            "ChatGPT Plus 1 Aylık Özel Hesap",
            "chatgpt-plus-1-ay",
            "Sadece size özel açılmış, e-posta ve şifre bilgileriyle teslim edilen 1 aylık ChatGPT Plus aboneliğidir. GPT-4o, gelişmiş veri analizi, dosya yükleme ve görsel oluşturma özelliklerinin tamamı aktiftir. Teslimat sonrası şifrenizi güvenle değiştirebilirsiniz.",
            249.00,
            650.00,
            "%60 İNDİRİM",
            "/static/images/chatgpt.jpg",
            "auto",
            215,
        ),
        (
            cat_ids["yapay-zeka-saas"],
            "Canva Pro 1 Yıllık Davet",
            "canva-pro-1-yil",
            "Mevcut kişisel Canva hesabınıza tanımlanan 12 aylık kesintisiz Canva Pro lisansıdır. Arka plan kaldırma, tüm premium şablonlar, marka kiti ve milyonlarca stok görsele tam erişim sağlar. Sipariş sonrası teslim edilen davet linkine tıklamanız yeterlidir.",
            149.90,
            399.00,
            "FIRSAT",
            "/static/images/canva.jpg",
            "auto",
            190,
        ),
        (
            cat_ids["dijital-abonelik"],
            "Spotify Premium Bireysel 3 Ay",
            "spotify-premium-3-ay",
            "Reklamsız, çevrimdışı ve yüksek ses kalitesinde müzik deneyimi sunan 3 aylık Spotify Premium dijital aktivasyon kodudur. Mevcut bireysel hesabınızda geçerlidir ve ödeme sonrası anında teslim edilir.",
            119.00,
            180.00,
            "HIZLI TESLİMAT",
            "/static/images/spotify.jpg",
            "auto",
            64,
        ),
        (
            cat_ids["yazilim-lisans"],
            "Windows 11 Pro Retail Lisans Key",
            "windows-11-pro-key",
            "Tek bilgisayar için ömür boyu geçerli, Microsoft sunucularından çevrimiçi etkinleştirilen orijinal Windows 11 Pro Retail ürün anahtarıdır. Temiz kurulum veya yükseltme sonrası 'Ayarlar -> Etkinleştirme' bölümünden saniyeler içinde aktif edilir.",
            1327.05,
            1658.80,
            "ORİJİNAL KEY",
            "/static/images/windows11.jpg",
            "auto",
            118,
        ),
        (
            cat_ids["dijital-abonelik"],
            "Google Play 100 TL Hediye Kodu (TR)",
            "google-play-100-tl-tr",
            "Türkiye Google Play Store hesaplarında geçerli orijinal 100 TL dijital hediye kodudur.",
            91.25,
            100.00,
            "TR FIRSAT",
            "/static/images/prod-gplay.svg",
            "auto",
            45,
        ),
        (
            cat_ids["dijital-abonelik"],
            "Discord Nitro 1 Aylık (Global)",
            "discord-nitro-1-ay",
            "Tüm Discord sunucularında geçerli 1 aylık Global Discord Nitro aktivasyon kodu.",
            417.90,
            460.00,
            "POPÜLER",
            "/static/images/prod-discord.svg",
            "auto",
            72,
        ),
        (
            cat_ids["oyun-epin"],
            "PUBG: New State 1580 NC (Global)",
            "pubg-new-state-1580-nc",
            "Global PUBG: New State hesaplarında geçerli 1580 NC dijital oyun kodu.",
            209.80,
            250.00,
            "ANINDA EPIN",
            "/static/images/prod-pubg.svg",
            "auto",
            53,
        ),
        (
            cat_ids["oyun-epin"],
            "EA SPORTS FC 25 — 1050 Points (Xbox)",
            "ea-fc-25-1050-points",
            "Xbox One ve Xbox Series X/S için orijinal EA SPORTS FC 25 1050 Ultimate Team Points dijital kodu.",
            328.40,
            390.00,
            "XBOX KEY",
            "/static/images/prod-eafc.svg",
            "auto",
            31,
        ),
        (
            cat_ids["oyun-epin"],
            "Minecraft: Dungeons (PC Key)",
            "minecraft-dungeons-pc",
            "Orijinal Minecraft: Dungeons dijital PC oyun anahtarıdır.",
            486.45,
            560.00,
            "ORİJİNAL KEY",
            "/static/images/prod-mcdungeons.svg",
            "auto",
            28,
        ),
        (
            cat_ids["oyun-epin"],
            "Steam 100 TWD Cüzdan Kodu",
            "steam-100-twd",
            "Steam cüzdan bakiyenizi hızlıca artırmak için 100 TWD değerinde dijital Steam cüzdan kodu.",
            143.90,
            175.00,
            "UYGUN FİYAT",
            "/static/images/prod-steam-twd.svg",
            "auto",
            40,
        ),
        (
            cat_ids["oyun-epin"],
            "Razer Gold 250 INR Hediye Kodu",
            "razer-gold-250-inr",
            "Yüzlerce oyunda ve dijital platformda geçerli Razer Gold dijital cüzdan kodu.",
            128.20,
            160.00,
            "RAZER GOLD",
            "/static/images/prod-razer250.svg",
            "auto",
            37,
        ),
        (
            cat_ids["oyun-epin"],
            "Fortnite: Graffiti Revolution Paketi",
            "fortnite-graffiti-pack",
            "Fortnite oyun içi özel kostüm ve V-Bucks görev paketi (Xbox dijital kod).",
            224.90,
            280.00,
            "FORTNITE",
            "/static/images/prod-fortnite.svg",
            "auto",
            25,
        ),
        (
            cat_ids["dijital-abonelik"],
            "Netflix 500 MXN Hediye Kartı",
            "netflix-500-mxn",
            "Netflix abonelik ödemelerinde kullanılabilen 500 MXN değerinde dijital hediye kartı kodu.",
            1206.90,
            1450.00,
            "NETFLIX",
            "/static/images/prod-netflix.svg",
            "auto",
            19,
        ),
        (
            cat_ids["oyun-epin"],
            "Steam 1000 PHP Cüzdan Kodu",
            "steam-1000-php",
            "Oyun ve DLC satın alımlarında kullanılabilen 1000 PHP değerinde dijital Steam Cüzdan kodu.",
            746.55,
            890.00,
            "STEAM",
            "/static/images/prod-steam-php.svg",
            "auto",
            22,
        ),
        (
            cat_ids["oyun-epin"],
            "Steam 50 THB Cüzdan Kodu",
            "steam-50-thb",
            "Steam bakiyenizi hızlıca artırmak için 50 THB değerinde orijinal Steam Cüzdan kodu.",
            69.60,
            90.00,
            "EKONOMİK",
            "/static/images/prod-steam-thb.svg",
            "auto",
            51,
        ),
        (
            cat_ids["oyun-epin"],
            "Razer Gold 100 TWD Pin",
            "razer-gold-100-twd",
            "Oyun ve dijital mağazalarda geçerli 100 TWD Razer Gold PIN kodu.",
            144.10,
            180.00,
            "RAZER GOLD",
            "/static/images/prod-razer100.svg",
            "auto",
            29,
        ),
        (
            cat_ids["oyun-epin"],
            "PlayStation Store 50 GBP (UK)",
            "psn-50-gbp-uk",
            "İngiltere PSN hesaplarında geçerli 50 GBP değerinde PlayStation Store hediye kartı.",
            2705.40,
            3100.00,
            "PSN UK",
            "/static/images/prod-psn.svg",
            "auto",
            14,
        ),
        (
            cat_ids["yapay-zeka-saas"],
            "ChatGPT Go Global Abonelik",
            "chatgpt-go-global",
            "Uygun maliyetli ChatGPT Go Global dijital abonelik yükseltmesi.",
            519.75,
            650.00,
            "YAPAY ZEKA",
            "/static/images/prod-chatgpt-go.svg",
            "auto",
            44,
        ),
        (
            cat_ids["oyun-epin"],
            "Minecraft: Java & Bedrock Collection",
            "minecraft-java-bedrock",
            "PC için hem Java hem Bedrock sürümlerini içeren resmi Minecraft paketi.",
            1672.20,
            1990.00,
            "BUNDLE",
            "/static/images/prod-mcbundle.svg",
            "auto",
            17,
        ),
    ]

    prod_ids = []
    for (
        cid,
        title,
        slug,
        desc,
        price,
        old_price,
        badge,
        img,
        dtype,
        sales,
    ) in products:
        cur.execute(
            """
            INSERT INTO products (category_id, title, slug, description, price, old_price, badge, image_url, delivery_type, sales_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, title, slug, desc, price, old_price, badge, img, dtype, sales, now),
        )
        pid = cur.lastrowid
        prod_ids.append((pid, title, slug))

    # 4. Coupons
    cur.execute(
        "INSERT INTO coupons (code, discount_percent, max_uses, used_count, is_active) VALUES ('NEXA15', 15, 500, 12, 1)"
    )
    cur.execute(
        "INSERT INTO coupons (code, discount_percent, max_uses, used_count, is_active) VALUES ('VIP25', 25, 50, 4, 1)"
    )

    # 5. Sample Completed Order for Demo User
    cur.execute(
        """
        INSERT INTO orders (order_code, user_id, total_amount, discount_amount, coupon_code, status, created_at)
        VALUES ('NX-2026-1001', ?, 249.00, 0.0, NULL, 'completed', ?)
        """,
        (demo_uid, now),
    )
    oid = cur.lastrowid
    cur.execute(
        """
        INSERT INTO order_items (order_id, product_id, product_title, quantity, unit_price, delivered_keys)
        VALUES (?, ?, 'ChatGPT Plus 1 Aylık Özel Hesap', 1, 249.00, ?)
        """,
        (oid, prod_ids[2][0], json.dumps(["demo_gpt@nexamail.io:NexaPass#9921"])),
    )

    # 6. Sample Wallet Transactions
    cur.execute(
        """
        INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
        VALUES (?, 1500.00, 'deposit', 'Kredi Kartı (PayTR)', 'approved', 'Başlangıç bakiyesi', ?)
        """,
        (demo_uid, now),
    )
    cur.execute(
        """
        INSERT INTO wallet_transactions (user_id, amount, tx_type, payment_method, status, note, created_at)
        VALUES (?, -249.00, 'purchase', 'Site Bakiyesi', 'approved', 'Sipariş #NX-2026-1001', ?)
        """,
        (demo_uid, now),
    )

    # 7. Sample Support Ticket
    cur.execute(
        """
        INSERT INTO tickets (user_id, subject, status, priority, created_at, updated_at)
        VALUES (?, 'Valorant VP kodu nasıl aktif edilir?', 'answered', 'normal', ?, ?)
        """,
        (demo_uid, now, now),
    )
    tid = cur.lastrowid
    cur.execute(
        """
        INSERT INTO ticket_messages (ticket_id, sender_id, sender_role, message, created_at)
        VALUES (?, ?, 'user', 'Merhaba, aldığım Valorant VP kodunu oyun içinden nereden girebilirim?', ?)
        """,
        (tid, demo_uid, now),
    )
    cur.execute(
        """
        INSERT INTO ticket_messages (ticket_id, sender_id, sender_role, message, created_at)
        VALUES (?, 1, 'admin', 'Merhaba! Oyun içi Mağaza -> VP Satın Al -> Riot PIN ve Kodlar sekmesinden kodunuzu anında aktif edebilirsiniz.', ?)
        """,
        (tid, now),
    )

    conn.commit()
    conn.close()
    seed_blog_posts()
    seed_finance_defaults()


def seed_finance_defaults() -> None:
    conn = get_db()
    cur = conn.cursor()
    costs = {
        "valorant-1450-vp": 235.00,
        "steam-20-usd": 580.00,
        "chatgpt-plus-1-ay": 140.00,
        "canva-pro-1-yil": 55.00,
        "spotify-premium-3-ay": 75.00,
        "windows-11-pro-key": 65.00,
    }
    for slug, cost in costs.items():
        cur.execute(
            "UPDATE products SET cost_price = ? WHERE slug = ? AND cost_price = 0",
            (cost, slug),
        )
    # Enforce max 30% markup cap on seeded products so prices stay very affordable
    cur.execute(
        """
        UPDATE products
        SET price = ROUND(cost_price * 1.30, 2)
        WHERE cost_price > 0 AND price > ROUND(cost_price * 1.30, 2)
        """
    )
    # Backfill unit_cost on existing order_items where unit_cost is 0
    cur.execute(
        """
        UPDATE order_items
        SET unit_cost = COALESCE((SELECT cost_price FROM products WHERE products.id = order_items.product_id), 0)
        WHERE unit_cost = 0
        """
    )
    if cur.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0:
        now = utc_now()
        cur.execute(
            "INSERT INTO expenses (title, category, amount, note, created_at) VALUES ('VPS Sunucu & Domain', 'Sunucu / Hosting', 150.00, 'Aylık sunucu gideri', ?)",
            (now,),
        )
        cur.execute(
            "INSERT INTO expenses (title, category, amount, note, created_at) VALUES ('Instagram / Google Reklam', 'Reklam & Pazarlama', 200.00, 'Haftalık kampanya', ?)",
            (now,),
        )
    conn.commit()
    conn.close()


def seed_blog_posts() -> None:
    conn = get_db()
    cur = conn.cursor()
    existing_posts = cur.execute("SELECT COUNT(*) FROM blog_posts").fetchone()[0]
    if existing_posts >= 188:
        conn.close()
        return

    now = utc_now()
    base_posts = [
        (
            "Valorant VP Kodu Nasıl Aktif Edilir? (Adım Adım Rehber)",
            "valorant-vp-kodu-nasil-aktif-edilir",
            "NexaPin üzerinden aldığınız Valorant Point (VP) EPIN kodlarını oyun içinden saniyeler içinde nasıl yükleyeceğinizi öğrenin.",
            "Valorant VP kodunuzu satın aldıktan sonra hemen kullanmak için şu adımları izleyin:\n\n1. Valorant istemcisini açın ve sağ üst köşedeki VP (Valorant Point) simgesine tıklayın.\n2. Ödeme yöntemleri listesinden 'Riot PIN ve Kodlar' seçeneğini seçin.\n3. NexaPin Siparişlerim sayfasından kopyaladığınız kodu kutucuğa yapıştırın ve 'Gönder' butonuna basın.\n\nBakiyeniz anında hesabınıza tanımlanacaktır.",
            "/static/images/valorant.jpg",
            "Oyun Rehberi",
            148,
        ),
        (
            "ChatGPT Plus ile Üretkenliğinizi 10 Kat Artırmanın Yolları",
            "chatgpt-plus-ile-uretkenlik",
            "GPT-4o, veri analizi ve özel GPT araçlarıyla iş ve eğitim hayatınızda nasıl zaman kazanabileceğinizi keşfedin.",
            "ChatGPT Plus aboneliği yalnızca sohbet etmekle sınırlı değildir. Doğru kullanıldığında günlük işlerinizi saatlerden dakikalara indirebilirsiniz:\n\n- Dosya & Excel Analizi: Raporlarınızı yükleyip anında özet ve grafik çıkarın.\n- Görsel Üretim: Sunumlarınız ve sosyal medya gönderileriniz için özgün görseller oluşturun.\n- Kodlama & Hata Ayıklama: Yazılım projelerinizde saniyeler içinde çözüm üretin.",
            "/static/images/chatgpt.jpg",
            "Yapay Zeka",
            215,
        ),
        (
            "Windows 11 Pro Retail Lisans ile OEM Lisans Arasındaki Fark Nedir?",
            "windows-11-pro-retail-oem-farki",
            "Bilgisayarınıza orijinal Windows 11 Pro lisansı almadan önce Retail ve OEM anahtarlar arasındaki kritik farkları öğrenin.",
            "Dijital lisans satın alırken en sık sorulan sorulardan biri Retail ve OEM farkıdır:\n\n- Retail Lisans: Microsoft hesabınıza bağlanabilir. Bilgisayarınızı değiştirdiğinizde veya format attığınızda tekrar etkinleştirebilirsiniz.\n- OEM Lisans: İlk kurulduğu anakarta kalıcı olarak bağlanır.\n\nNexaPin üzerinden sunduğumuz Windows 11 Pro Retail anahtarları ömür boyu geçerlidir.",
            "/static/images/windows11.jpg",
            "Yazılım",
            94,
        ),
    ]
    for title, slug, summary, content, img, cat, views in base_posts:
        cur.execute(
            """
            INSERT OR IGNORE INTO blog_posts (title, slug, summary, content, cover_image, category, is_published, views, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (title, slug, summary, content, img, cat, views, now),
        )

    # Generate 135+ SEO-friendly Turkish guides across gaming, AI, software, and subscriptions
    topics = [
        ("Valorant", "Oyun Rehberi", "/static/images/valorant.jpg"),
        ("Steam Cüzdan", "Oyun Rehberi", "/static/images/steam.jpg"),
        ("PUBG Mobile UC", "Oyun Rehberi", "/static/images/valorant.jpg"),
        ("League of Legends RP", "Oyun Rehberi", "/static/images/valorant.jpg"),
        ("Roblox Robux", "Oyun Rehberi", "/static/images/steam.jpg"),
        ("PlayStation PSN", "Oyun Rehberi", "/static/images/steam.jpg"),
        ("Xbox Game Pass", "Oyun Rehberi", "/static/images/steam.jpg"),
        ("ChatGPT Plus", "Yapay Zeka", "/static/images/chatgpt.jpg"),
        ("Canva Pro", "Yapay Zeka", "/static/images/canva.jpg"),
        ("Claude & Yapay Zeka", "Yapay Zeka", "/static/images/chatgpt.jpg"),
        ("Spotify Premium", "Dijital Abonelik", "/static/images/spotify.jpg"),
        ("YouTube Premium", "Dijital Abonelik", "/static/images/spotify.jpg"),
        ("Windows 11 Pro", "Yazılım", "/static/images/windows11.jpg"),
        ("Microsoft Office 365", "Yazılım", "/static/images/windows11.jpg"),
        ("Antivirüs & Güvenlik", "Yazılım", "/static/images/windows11.jpg"),
    ]
    angles = [
        ("Nasıl Satın Alınır ve Aktif Edilir?", "Adım adım güvenli satın alma, kod aktivasyonu ve dikkat edilmesi gerekenler."),
        ("2026 Güncel Fiyat Rehberi ve Avantajları", "En uygun fiyatlarla dijital kod ve abonelik edinmenin pratik yolları."),
        ("Güvenilir EPIN ve Lisans Seçerken Nelere Dikkat Edilmeli?", "Sahte kodlardan korunma, bölge kilidi kontrolü ve orijinal lisans doğrulama."),
        ("Hızlı Teslimat ve Cüzdan ile İndirimli Alma Taktikleri", "Kupon kodları, VIP indirimi ve anında teslimat avantajlarıyla tasarruf rehberi."),
        ("Sık Karşılaşılan Hatalar ve Çözüm Yolları", "Kod kullanırken karşılaşılan bölge/hesap uyarılarının kesin çözümleri."),
        ("Yeni Başlayanlar İçin Kapsamlı Kullanım Kılavuzu", "Hesap güvenliği, 2FA koruması ve verimli kullanım ipuçları."),
        ("Performans, Tasarım ve Üretkenlik İpuçları", "Profesyonel kullanıcıların tercih ettiği ayarlar ve zaman kazandıran özellikler."),
        ("Hediye Kodu Gönderme ve Aktivasyon Kuralları", "Arkadaşlarınıza dijital hediye kodu gönderirken bilmeniz gereken detaylar."),
        ("Aylık vs Yıllık Paket Karşılaştırması", "Bütçenize göre en kârlı abonelik veya lisans paketini seçme rehberi."),
    ]
    idx = 1
    for brand, cat, img in topics:
        for angle_title, angle_desc in angles:
            t = f"{brand} {angle_title}"
            s = f"rehber-{idx}-{brand.lower().replace(' ', '-')}"
            s = "".join(c for c in s.translate(str.maketrans("çğıöşü", "cgiosu")) if c.isalnum() or c == "-")
            body = (
                f"{t}\n\n"
                f"{brand} kullanıcıları için hazırladığımız bu rehberde {angle_desc.lower()}\n\n"
                f"1. Bölge ve Uyumluluk Kontrolü: Satın alacağınız {brand} ürününün hesabınızın ülkesiyle (TR / Global) uyumlu olduğundan emin olun.\n"
                f"2. Anında Otomatik Teslimat: NexaPin üzerinden verilen siparişlerde kodunuz saniyeler içinde Siparişlerim ekranına düşer.\n"
                f"3. Güvenli Ödeme ve Destek: Shopier, FAST/Havale veya kayıtlı kartınızla güvenle işlem yapabilir, 7/24 Destek Merkezimizden yardım alabilirsiniz."
            )
            cover_path = f"/static/images/blog/c{((idx - 1) % 24) + 1}.svg"
            cur.execute(
                """
                INSERT OR IGNORE INTO blog_posts (title, slug, summary, content, cover_image, category, is_published, views, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (t, s, f"{brand}: {angle_desc}", body, cover_path, cat, 20 + (idx * 3) % 180, now),
            )
            idx += 1

    # 50 additional unique long-tail Turkish SEO articles
    extra_seo = [
        ("Valorant Gece Pazarı 2026: En İyi Skinler ve VP Hesaplama", "Oyun Rehberi", "Gece Pazarı indirimlerinde VP maliyetinizi en aza indirmenin yolları."),
        ("Steam Aile Paylaşımı Nasıl Açılır? Adım Adım Kurulum", "Oyun Rehberi", "Tek kütüphaneyi arkadaşlarınız ve ailenizle paylaşma rehberi."),
        ("CS2 Seçkin (Prime) Durumu Ne İşe Yarar ve Nasıl Alınır?", "Oyun Rehberi", "Counter-Strike 2 haftalık kasa düşürme ve dereceli maç avantajları."),
        ("Discord Nitro Sunucu Takviyesi (Boost) Avantajları Nelerdir?", "Dijital Abonelik", "Sunucunuzu seviye 3'e çıkarmanın ve HD yayın açmanın detayları."),
        ("ChatGPT Plus vs Ücretsiz Sürüm: Aradaki Farklar", "Yapay Zeka", "GPT-4o limitleri, dosya analizi ve görsel üretim karşılaştırması."),
        ("Canva Pro ile Tek Tıkla Arka Plan Silme ve Marka Kiti", "Yapay Zeka", "Sosyal medya tasarımlarınızı dakikalar içinde profesyonel hale getirin."),
        ("Windows 11 Format Sonrası Dijital Lisans Etkinleştirme", "Yazılım", "Temiz kurulum sonrası Retail ürün anahtarınızı tekrar girme rehberi."),
        ("Razer Gold Pin Nerelerde Kullanılır? Tüm Oyunlar Listesi", "Oyun Rehberi", "PUBG, Mobile Legends, Knight Online ve yüzlerce oyunda Razer Gold."),
        ("Spotify Aile Planı vs Bireysel Plan: Hangisi Daha Kârlı?", "Dijital Abonelik", "2026 Spotify abonelik seçenekleri ve dijital kodla uzatma."),
        ("Fortnite V-Papel ve Paket Kodları Güvenle Nasıl Yüklenir?", "Oyun Rehberi", "Epic Games ve Xbox üzerinden Fortnite paketlerini aktif etme adımları."),
        ("Minecraft Java Edition ile Bedrock Edition Arasındaki Farklar", "Oyun Rehberi", "PC ve konsol oyuncuları için doğru Minecraft sürümünü seçme kılavuzu."),
        ("EA SPORTS FC 25 Ultimate Team Points ile Paket Açma Taktikleri", "Oyun Rehberi", "FC 25 kadro kurma görevleri ve puan harcama stratejileri."),
        ("Google Play Hediye Kodu Nasıl Bozdurulur ve Kullanılır?", "Dijital Abonelik", "Android cihazlarda oyun içi satın alma ve uygulama ödeme rehberi."),
        ("Hesap Güvenliği İçin 2FA (İki Aşamalı Doğrulama) Nasıl Açılır?", "Güvenlik", "Steam Guard, Riot 2FA ve Discord Authenticator kurulumu."),
        ("Steam Bölge ve Para Birimi Değişikliği Kuralları", "Oyun Rehberi", "Global ve yerel Steam cüzdan kodları hakkında bilmeniz gerekenler."),
        ("Valorant Crosshair (Nişangah) Kodları ve Pro Oyuncu Ayarları", "Oyun Rehberi", "Nişangah kodlarını içe aktarma ve FPS artırma ayarları."),
        ("Windows 11 Pro BitLocker Şifreleme ve Uzak Masaüstü", "Yazılım", "Home ve Pro sürümleri arasındaki profesyonel farklar."),
        ("Canva Pro ile YouTube Küçük Resmi (Thumbnail) Tasarlama", "Yapay Zeka", "Tıklanma oranını artıran kapak tasarımı şablonları."),
        ("ChatGPT ile Python ve Web Kodlama Asistanı Kullanımı", "Yapay Zeka", "Yazılım geliştiriciler için en etkili prompt teknikleri."),
        ("Discord Nitro İle 4K 60FPS Ekran Paylaşımı Nasıl Yapılır?", "Dijital Abonelik", "Yayın kalitesi ve ses ayarlarını optimize etme rehberi."),
        ("Netflix Hediye Kartı ile Kredi Kartsız Abonelik Başlatma", "Dijital Abonelik", "Kart bilgisi paylaşmadan güvenli Netflix ödemesi yapma."),
        ("PUBG New State NC Kodları Nasıl Aktif Edilir?", "Oyun Rehberi", "Resmi web sitesi üzerinden ID ile anında NC yükleme."),
        ("Steam İndirim Takvimi 2026: En Büyük İndirim Dönemleri", "Oyun Rehberi", "Yaz, Kış ve Sonbahar Steam indirim tarihleri."),
        ("Orijinal Yazılım Lisansı Kullanmanın Sistem Performansına Etkisi", "Yazılım", "Korsan/crack yazılımların riskleri ve orijinal key avantajı."),
        ("Roblox Robux Hediye Kartı İle Avatar Eşyası Alma", "Oyun Rehberi", "Roblox.com/redeem üzerinden güvenli kod kullanımı."),
        ("League of Legends Şampiyon Kostümleri İçin En Uygun RP Paketleri", "Oyun Rehberi", "Sandık ve etkinlik kartları için RP planlaması."),
        ("PlayStation Plus Essential, Extra ve Deluxe Karşılaştırması", "Oyun Rehberi", "Hangi PS Plus paketinin size uygun olduğunu öğrenin."),
        ("Xbox Game Pass Ultimate ile Hem PC Hem Konsolda Oyun Oynama", "Oyun Rehberi", "Yüzlerce oyuna tek abonelikle erişim rehberi."),
        ("YouTube Premium Aile ve Bireysel Kod Avantajları", "Dijital Abonelik", "Reklamsız video ve YouTube Music kullanımı."),
        ("Dijital Ürün Alırken Dolandırıcılıktan Korunmanın 5 Altın Kuralı", "Güvenlik", "Güvenli ödeme, 3D Secure ve anında teslimat kontrolü."),
        ("Valorant FPS Artırma ve Ping Düşürme Rehberi", "Oyun Rehberi", "En iyi grafik ayarları ve ağ optimizasyonu."),
        ("Steam Cüzdan Bakiyesi ile Topluluk Pazarı Kullanımı", "Oyun Rehberi", "CS2 ve Dota 2 eşya alım satım kuralları."),
        ("ChatGPT Plus Özel GPT'ler (Custom GPTs) Nasıl Kullanılır?", "Yapay Zeka", "SEO, çeviri ve ders çalışma için hazır yapay zeka botları."),
        ("Canva Pro Takım Daveti Nedir? Kendi Hesabıma Zarar Verir mi?", "Yapay Zeka", "Mevcut projelerinizi kaybetmeden Pro özelliklere geçin."),
        ("Windows 11 Hızlandırma ve Gereksiz Arka Plan Servislerini Kapatma", "Yazılım", "Oyun ve iş bilgisayarları için temiz performans ayarları."),
        ("Microsoft Office 365 vs Office 2021 Tek Seferlik Lisans", "Yazılım", "Bulut depolama ve Word/Excel güncellemeleri karşılaştırması."),
        ("Apple App Store ve iTunes Hediye Kartı Nasıl Kullanılır?", "Dijital Abonelik", "iPhone ve iPad'de bakiye yükleme adımları."),
        ("Spotify Çalma Listesi Kapakları ve Ses Kalitesi Ayarları", "Dijital Abonelik", "Çok yüksek kalite akış ve çevrimdışı indirme."),
        ("Discord Profil Özelleştirme: Hareketli Avatar ve Bannerlar", "Dijital Abonelik", "Nitro ile profilinize özel efektler ekleyin."),
        ("EA Play Üyeliği ile FIFA / FC 25 Erken Erişim ve %10 İndirim", "Oyun Rehberi", "EA oyunlarında ek avantajlar ve indirimler."),
        ("Minecraft Sunucu Kurma ve Arkadaşlarla Oynama Rehberi", "Oyun Rehberi", "Realms ve özel sunucu kurulum ipuçları."),
        ("Razer Gold Cüzdan Güvenliği ve PIN Koruma İpuçları", "Güvenlik", "Kodlarınızı tek kullanımlık şifrelerle koruyun."),
        ("Steam Guard Mobil Kimlik Doğrulayıcı Taşıma Rehberi", "Güvenlik", "Telefon değiştirdiğinizde Steam hesabınızı kaybetmeyin."),
        ("Valorant Hesap Kurtarma ve E-posta Doğrulama Adımları", "Güvenlik", "Riot hesabınızı güvenceye alma yöntemleri."),
        ("FAST ve Havale ile 7/24 Güvenli Bakiye Yükleme Nasıl Yapılır?", "Güvenlik", "Transfer açıklama kodu ile saniyeler içinde bakiye onayı."),
        ("VIP Üyelik Seviyeleri ve İndirim Oranları Nasıl Çalışır?", "Güvenlik", "Silver, Gold ve Elmas VIP avantajlarıyla her alışverişte kâr edin."),
        ("Google Play Ebeveyn Denetimi ve Harcama Limiti Koyma", "Dijital Abonelik", "Çocukların cihazlarında güvenli uygulama kontrolü."),
        ("Netflix 4K Ultra HD İzleme İçin İnternet Hızı ve Cihaz Ayarları", "Dijital Abonelik", "En yüksek görüntü kalitesi için gereken ayarlar."),
        ("ChatGPT ile Etkili CV Hazırlama ve Mülakat Simülasyonu", "Yapay Zeka", "İş başvurularında yapay zekadan profesyonel destek alın."),
        ("Dijital Lisans ve EPIN Mağazası Kurmak İsteyenler İçin İpuçları", "Yazılım", "Otomatik stok ve tedarikçi API entegrasyonunun önemi."),
    ]
    for j, (etitle, ecat, esum) in enumerate(extra_seo, 1):
        eslug = f"ozel-rehber-{j}-" + "".join(
            c for c in etitle.lower().translate(str.maketrans("çğıöşü ", "cgiosu-")) if c.isalnum() or c == "-"
        )[:45].strip("-")
        ecover = f"/static/images/blog/c{((j + 7) % 24) + 1}.svg"
        ebody = (
            f"{etitle}\n\n{esum}\n\n"
            f"Bu kapsamlı rehberde {etitle.split(':')[0]} konusundaki tüm güncel detayları, "
            f"dikkat edilmesi gereken güvenlik adımlarını ve en uygun fiyatlı çözüm yollarını bulabilirsiniz.\n\n"
            f"• 7/24 Otomatik Teslimat: NexaPin üzerinden sipariş verdiğinizde kodlarınız anında hesabınıza ulaşır.\n"
            f"• Güvenli Ödeme: FAST/Havale, Shopier veya kayıtlı kartınızla komisyonsuz veya düşük maliyetle bakiye yükleyebilirsiniz.\n"
            f"• Canlı Destek: Takıldığınız her noktada Destek Merkezi üzerinden ekibimize ulaşabilirsiniz."
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO blog_posts (title, slug, summary, content, cover_image, category, is_published, views, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (etitle, eslug, esum, ebody, ecover, ecat, 35 + (j * 7) % 210, now),
        )

    # Ensure every existing post in DB gets its own unique post-{id}.svg cover
    all_ids = [r[0] for r in cur.execute("SELECT id FROM blog_posts ORDER BY id ASC").fetchall()]
    for pid in all_ids:
        cur.execute(
            "UPDATE blog_posts SET cover_image = ? WHERE id = ?",
            (f"/static/images/blog/post-{pid}.svg", pid),
        )

    conn.commit()
    conn.close()
