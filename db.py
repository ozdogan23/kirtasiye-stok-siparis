"""
Veritabanı katmanı (Aşama 3: ham SQL + parametreli sorgular)

- Her HTTP isteği kendi bağlantısını kullanır (flask.g içinde tutulur).
- SQL'e kullanıcıdan gelen değer ASLA string birleştirme ile eklenmez;
  her zaman %s yer tutucusu + ayrı bir parametre listesi kullanılır.
  Böylece SQL Injection mümkün olmaz.
"""
import psycopg2
import psycopg2.extras
from flask import current_app, g


def get_db():
    """Bu isteğe ait veritabanı bağlantısını döndürür (yoksa açar)."""
    if "db" not in g:
        url = current_app.config.get("DATABASE_URL")
        if url:   # ör. yayındaki sunucu tek bir bağlantı adresi verir
            g.db = psycopg2.connect(url, client_encoding="UTF8")
        else:     # yerelde: .env içindeki DB_HOST, DB_NAME, DB_USER, DB_PASSWORD
            g.db = psycopg2.connect(**current_app.config["DB"], client_encoding="UTF8")
    return g.db


def close_db(e=None):
    """İstek bitince bağlantıyı kapatır (app.teardown_appcontext ile çağrılır)."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def sorgu(sql, params=(), tek=False):
    """SELECT çalıştırır. Satırları sözlük olarak döndürür: satir["ad"]."""
    with get_db().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params)
        return cur.fetchone() if tek else cur.fetchall()


def calistir(sql, params=(), donen=False):
    """INSERT / UPDATE / DELETE çalıştırır ve kaydeder (commit).
    Hata olursa yapılan her şey geri alınır (rollback) ve hata yukarı iletilir.
    donen=True ise RETURNING ile gelen ilk satırı döndürür."""
    db = get_db()
    try:
        with db.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            sonuc = cur.fetchone() if donen else None
        db.commit()
        return sonuc
    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------------------------
# Veritabanı hatalarını kullanıcının anlayacağı Türkçe mesajlara çevirme
# ---------------------------------------------------------------------------
# Kısıt (constraint) adlarını PostgreSQL otomatik verir: tablo_sutun_key / _check / _fkey
KISIT_MESAJLARI = {
    "kategori_ad_key": "Bu kategori adı zaten var.",
    "urun_urun_kodu_key": "Bu ürün kodu zaten kullanılıyor.",
    "tedarikci_firma_adi_key": "Bu firma zaten kayıtlı.",
    "kullanici_email_key": "Bu e-posta adresiyle zaten bir hesap var.",
    "urun_satis_fiyati_check": "Satış fiyatı eksi olamaz.",
    "urun_stok_miktari_check": "Stok yetersiz: stok eksiye düşemez.",
    "urun_kritik_seviye_check": "Kritik seviye eksi olamaz.",
    "stok_hareketi_miktar_check": "Miktar 0'dan büyük olmalı.",
    "stok_hareketi_birim_maliyet_check": "Birim maliyet eksi olamaz.",
    "siparis_kalemi_miktar_check": "Miktar 0'dan büyük olmalı.",
    "chk_hareket_kaynagi": "Stok girişi için tedarikçi ve birim maliyet zorunludur.",
}


def hata_mesaji(e, silme=False):
    """psycopg2 hatasını (UNIQUE / FOREIGN KEY / CHECK / trigger) Türkçe mesaja çevirir.
    silme=True: hata bir DELETE sırasında oluştu demektir."""
    kod = getattr(e, "pgcode", None)
    diag = getattr(e, "diag", None)
    kisit = diag.constraint_name if diag else None

    if kod == "23503":   # FOREIGN KEY ihlali
        if silme:
            return "Bu kayıt başka kayıtlarda kullanıldığı için silinemez."
        return "Seçilen bağlantılı kayıt bulunamadı."
    if kisit in KISIT_MESAJLARI:
        return KISIT_MESAJLARI[kisit]
    if kod == "23505":   # UNIQUE ihlali
        return "Bu bilgi zaten kayıtlı (tekrar edemez)."
    if kod == "23514":   # CHECK ihlali
        return "Girilen değer kurallara uymuyor."
    if kod == "23502":   # NOT NULL ihlali
        return "Zorunlu bir alan boş bırakıldı."
    if kod == "P0001":   # Trigger / fonksiyondaki RAISE EXCEPTION mesajı
        return diag.message_primary if diag else str(e)
    return "Veritabanı hatası oluştu."
