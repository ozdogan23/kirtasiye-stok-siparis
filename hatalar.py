"""
Veritabanı hatalarını kullanıcının anlayacağı Türkçe mesajlara çevirme.

SQLAlchemy, PostgreSQL'den gelen hatayı kendi sınıfına sarar
(IntegrityError, InternalError...). Asıl hata e.orig içindedir;
hata kodu (pgcode) ve kısıt adı (constraint_name) oradan okunur.
"""
from sqlalchemy.exc import DBAPIError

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

# Hata kodu -> REST API'de dönecek HTTP durum kodu
HTTP_KODLARI = {
    "23505": 409,  # UNIQUE: kayıt zaten var -> Conflict
    "23503": 409,  # FOREIGN KEY: bağlı kayıt var / yok -> Conflict
    "23514": 422,  # CHECK: değer kurala uymuyor -> Unprocessable Entity
    "23502": 422,  # NOT NULL
    "P0001": 409,  # trigger / fonksiyon iş kuralı (ör. geçersiz durum geçişi)
}


def _orijinal(e):
    return e.orig if isinstance(e, DBAPIError) else e


def hata_kodu(e):
    return getattr(_orijinal(e), "pgcode", None)


def http_kodu(e):
    return HTTP_KODLARI.get(hata_kodu(e), 400)


def hata_mesaji(e, silme=False):
    """UNIQUE / FOREIGN KEY / CHECK / trigger hatasını Türkçe mesaja çevirir.
    silme=True: hata bir silme işlemi sırasında oluştu demektir."""
    asil = _orijinal(e)
    kod = getattr(asil, "pgcode", None)
    diag = getattr(asil, "diag", None)
    kisit = diag.constraint_name if diag else None

    if kod == "23503":   # FOREIGN KEY ihlali
        if silme:
            return "Bu kayıt başka kayıtlarda kullanıldığı için silinemez."
        return "Seçilen bağlantılı kayıt bulunamadı."
    if kisit in KISIT_MESAJLARI:
        return KISIT_MESAJLARI[kisit]
    if kod == "23505":
        return "Bu bilgi zaten kayıtlı (tekrar edemez)."
    if kod == "23514":
        return "Girilen değer kurallara uymuyor."
    if kod == "23502":
        return "Zorunlu bir alan boş bırakıldı."
    if kod == "P0001":   # Trigger / fonksiyondaki RAISE EXCEPTION mesajı
        return diag.message_primary if diag else str(asil)
    return "Veritabanı hatası oluştu."
